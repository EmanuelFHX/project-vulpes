from __future__ import annotations

import json

import pytest

from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.memory.sqlite_store import SQLiteMemoryStore
from app.memory.models import BeliefStatus
from app.memory.integration import PersistentSimulation
from app.schemas.contracts import WorldPosition
from app.providers.nvidia_nim import ProviderRequestError
from app.simulation.world import create_biological_clearing, create_experimental_clearing
from app.perception.sensor import SensorConfig


class FakeProvider:
    def __init__(self, responses: list[str | Exception]) -> None:
        self.responses = responses
        self.prompts: list[str] = []
        self.last_latency_ms = 2.5
        self.last_token_usage = {"total_tokens": 24}

    async def complete(self, prompt: str):
        self.prompts.append(prompt)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        from app.schemas.contracts import ModelFinalResponse

        return ModelFinalResponse(final_response=response)


def response(action: dict, *, hypothesis: dict | None = None) -> str:
    return json.dumps({
        "objective": "Investigar a clareira",
        "action": action,
        "operational_rationale": "A ação é compatível com os dados perceptíveis.",
        "hypothesis": hypothesis,
    }, ensure_ascii=False)


@pytest.fixture
async def store(tmp_path):
    value = await SQLiteMemoryStore.open(tmp_path / "cognition.sqlite3")
    yield value
    await value.close()


@pytest.mark.asyncio
async def test_complete_cycle_validates_executes_and_persists_goal(store):
    provider = FakeProvider([response({"kind": "wait", "parameters": {"ticks": 1}})])
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, provider, Settings(_env_file=None)
    )
    cycle = await runtime.run_manual()
    assert cycle.status == "completed"
    assert cycle.action_kind == "wait"
    assert cycle.result_status == "succeeded"
    assert await store.current_goal() == "Investigar a clareira"
    assert cycle.provider_latency_ms == 2.5
    assert "reasoning_content" not in provider.prompts[0]


@pytest.mark.asyncio
async def test_context_uses_perception_and_never_hidden_world_properties(store):
    provider = FakeProvider([response({"kind": "wait", "parameters": {}})])
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, provider, Settings(_env_file=None)
    )
    await runtime.run_manual()
    prompt = provider.prompts[0]
    assert "stone-01" in prompt
    assert "basalto" not in prompt
    assert '"mass":"8 kg"' not in prompt


@pytest.mark.asyncio
async def test_recovered_behavior_changes_are_published_before_new_cycle(store, monkeypatch):
    published = []
    async def reconciled(**kwargs):
        return [{
            "cycle_id": "previous-cycle", "source_session_id": "previous-session",
            "profile": {"compact": {"curiosity": 51}},
            "updates": [{"trait": "curiosity", "before": 50, "after": 51,
                         "experience_id": "previous-experience"}],
        }]

    monkeypatch.setattr(store, "reconcile_behavior_profile", reconciled)
    provider = FakeProvider([response({"kind": "wait", "parameters": {}})])
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, provider, Settings(_env_file=None),
        event_publisher=lambda session_id, event_type, payload:
            published.append((session_id, event_type, payload)),
    )
    await runtime.run_manual()
    behavior = [item for item in published if item[1] == "behavior.trait.changed"]
    cycle_start = next(i for i, item in enumerate(published) if item[1] == "cycle.started")
    assert len(behavior) == 1
    assert behavior[0][0] == store.session_id
    assert behavior[0][2]["source_session_id"] == "previous-session"
    assert behavior[0][2]["recovered"] is True
    assert published.index(behavior[0]) < cycle_start


@pytest.mark.asyncio
async def test_context_offers_intermediate_approach_then_inspection(store):
    provider = FakeProvider([
        response({"kind": "approach", "parameters": {"target": {"object_id": "stone-01"}}}),
        response({"kind": "inspect", "parameters": {"target": {"object_id": "stone-01"}}}),
    ])
    world = create_experimental_clearing()
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None, cognition_max_cycles=2)
    )
    cycles = await runtime.run_limited(2)
    first_context = json.loads(provider.prompts[0].split("CONTEXTO:\n", 1)[1])
    second_context = json.loads(provider.prompts[1].split("CONTEXTO:\n", 1)[1])

    assert [cycle.status for cycle in cycles] == ["completed", "completed"]
    assert cycles[0].objective == cycles[1].objective
    assert cycles[0].action_kind == "approach"
    assert cycles[1].action_kind == "inspect"
    stone_inspection = next(
        option for option in first_context["available_actions"]
        if option["kind"] == "inspect" and option["target"]["object_id"] == "stone-01"
    )
    assert stone_inspection["available"] is False
    assert stone_inspection["distance_m"] == 3
    assert stone_inspection["required_reach_m"] == 1.5
    assert second_context["prior_action_results"][0]["action"]["kind"] == "approach"
    assert second_context["prior_action_results"][0]["status"] == "succeeded"
    assert second_context["prior_action_results"][0]["result_perception"]["tick"] == 1


@pytest.mark.asyncio
async def test_biology_and_persisted_resource_experience_reach_later_cycle(store):
    provider = FakeProvider([
        response({"kind": "approach", "parameters": {"target": {"object_id": "water-01"}}}),
        response({"kind": "drink", "parameters": {"target": {"object_id": "water-01"}}}),
        response({"kind": "observe", "parameters": {}}),
    ])
    world = create_biological_clearing()
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None, cognition_max_cycles=3)
    )
    cycles = await runtime.run_limited(3)
    context = json.loads(provider.prompts[2].split("CONTEXTO:\n", 1)[1])
    assert [cycle.action_kind for cycle in cycles] == ["approach", "drink", "observe"]
    assert [cycle.result_status for cycle in cycles] == ["succeeded", "succeeded", "succeeded"], [
        (cycle.status, cycle.action_kind, cycle.result_error, cycle.result_error_code) for cycle in cycles
    ]
    assert context["perception"]["biology"]["thirst"] < 25
    assert any(event["kind"] == "resource.consumed" for event in context["recent_biological_events"])
    assert context["prior_action_results"][0]["biological_transition"] is not None
    assert "potability" not in json.dumps(context)
    assert "true_name" not in json.dumps(context)


@pytest.mark.asyncio
async def test_internal_hydration_goal_persists_through_approach_and_completes_on_result(store):
    from app.simulation.biology import BiologyConfig

    provider = FakeProvider([
        response({"kind": "approach", "parameters": {"target": {"object_id": "water-01"}}}),
        response({"kind": "drink", "parameters": {"target": {"object_id": "water-01"}}}),
    ])
    world = create_biological_clearing(biology=BiologyConfig(initial_thirst=40))
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None, cognition_max_cycles=2)
    )
    cycles = await runtime.run_limited(2)
    first_context = json.loads(provider.prompts[0].split("CONTEXTO:\n", 1)[1])
    second_context = json.loads(provider.prompts[1].split("CONTEXTO:\n", 1)[1])

    assert first_context["active_goal"]["goal_type"] == "hydration"
    assert second_context["active_goal"]["goal_id"] == first_context["active_goal"]["goal_id"]
    assert "water-01" not in first_context["active_goal"]["objective"]
    assert [item["kind"] for item in first_context["motivations"]] == ["hydration", "exploration"]
    assert cycles[0].active_goal["goal_type"] == "hydration"
    assert cycles[1].action_kind == "drink"
    assert cycles[1].result_perception.biology["thirst"] <= 20
    assert any(item["lifecycle"] == "completed" for item in cycles[1].goal_transitions)
    assert (await store.current_goal_record())["goal_type"] == "exploration"
    assert cycles[1].post_action_goal["goal_type"] == "exploration"
    transitions = await store.goal_transitions()
    assert [item["to_lifecycle"] for item in transitions] == ["active", "completed", "active"]


@pytest.mark.asyncio
async def test_biological_context_keeps_unknown_properties_out_and_reports_motives(store):
    provider = FakeProvider([response({"kind": "wait", "parameters": {"ticks": 1}})])
    runtime = CognitiveOrchestrator(
        create_biological_clearing(), store, provider, Settings(_env_file=None)
    )
    cycle = await runtime.run_manual()
    context = json.loads(provider.prompts[0].split("CONTEXTO:\n", 1)[1])
    serialized = json.dumps(context, ensure_ascii=False)
    assert context["active_goal"]["goal_type"] == "exploration"
    assert context["motivations"][0]["kind"] == "exploration"
    assert cycle.motivation_snapshot
    assert "potability" not in serialized
    assert "true_name" not in serialized
    assert "hidden_properties" not in serialized


@pytest.mark.asyncio
async def test_hydration_goal_does_not_reveal_unperceived_water_location(store):
    from app.simulation.biology import BiologyConfig

    provider = FakeProvider([response({"kind": "observe", "parameters": {}})])
    world = create_biological_clearing(
        sensor=SensorConfig(max_distance_m=1.0),
        biology=BiologyConfig(initial_thirst=75),
    )
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None)
    )
    cycle = await runtime.run_manual()
    context = json.loads(provider.prompts[0].split("CONTEXTO:\n", 1)[1])

    assert cycle.active_goal["goal_type"] == "hydration"
    assert cycle.motivation_snapshot[0]["critical"] is True
    assert "water-01" not in json.dumps(context)
    assert "posição" not in cycle.active_goal["objective"].lower()
    assert context["active_goal"]["satisfaction"] == {"biology.thirst_lte": 20}


@pytest.mark.asyncio
async def test_discovery_completes_exploration_with_empty_post_action_motives(store):
    provider = FakeProvider([
        response({"kind": "approach", "parameters": {"target": {"object_id": "stone-01"}}}),
        response({"kind": "inspect", "parameters": {"target": {"object_id": "stone-01"}}}),
    ])
    runtime = CognitiveOrchestrator(
        create_biological_clearing(), store, provider,
        Settings(_env_file=None, cognition_max_cycles=2),
    )
    cycles = await runtime.run_limited(2)

    assert cycles[0].active_goal["goal_type"] == "exploration"
    assert cycles[1].result_status == "succeeded"
    assert cycles[1].discoveries
    assert any(
        item.get("to_lifecycle") == "completed" for item in cycles[1].goal_transitions
    )
    assert cycles[1].post_action_evaluated is True
    assert cycles[1].post_action_goal is None
    assert cycles[1].post_action_motivations == []
    assert await store.current_goal_record() is None


def test_context_limit_keeps_latest_biological_event_and_valid_json():
    runtime = CognitiveOrchestrator(
        create_biological_clearing(), object(), FakeProvider([]),
        Settings(_env_file=None, cognition_context_max_chars=1000),
    )
    context = {
        "required": "r" * 100,
        "recent_biological_events": [
            {"tick": 3, "detail": "n" * 500},
            {"tick": 2, "detail": "o" * 500},
            {"tick": 1, "detail": "x" * 500},
        ],
    }
    prompt = runtime._fit_context_prompt(context, "CONTEXTO:\n")
    decoded = json.loads(prompt.split("CONTEXTO:\n", 1)[1])
    assert [event["tick"] for event in decoded["recent_biological_events"]] == [3]


@pytest.mark.asyncio
async def test_rejected_out_of_reach_action_is_persisted_and_in_next_context(store):
    provider = FakeProvider([
        response({"kind": "inspect", "parameters": {"target": {"object_id": "stone-01"}}}),
        response({"kind": "approach", "parameters": {"target": {"object_id": "stone-01"}}}),
    ])
    world = create_experimental_clearing()
    tick_before = world.tick
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None, cognition_max_cycles=2)
    )
    cycles = await runtime.run_limited(2)
    second_context = json.loads(provider.prompts[1].split("CONTEXTO:\n", 1)[1])

    assert cycles[0].status == "rejected"
    assert cycles[0].action_available_at_decision is False
    assert cycles[0].result_error_code == "action_not_available"
    assert cycles[1].status == "completed"
    assert world.tick == tick_before + 1
    assert second_context["previously_rejected_actions"][0]["action"]["kind"] == "inspect"
    assert second_context["previously_rejected_actions"][0]["cause"]
    persisted = await store.list_cognitive_cycles(limit=2, session_id=store.session_id)
    rejected = next(item for item in persisted if item.status == "rejected")
    assert rejected.action_availability
    assert rejected.learning_classification == "precondition_failed"
    assert rejected.learning_updates == []


@pytest.mark.asyncio
async def test_unknown_action_is_rejected_without_executing_a_substitute(store):
    provider = FakeProvider([response({"kind": "teleport", "parameters": {}})])
    world = create_experimental_clearing()
    tick_before = world.tick
    runtime = CognitiveOrchestrator(world, store, provider, Settings(_env_file=None))
    cycle = await runtime.run_manual()
    assert cycle.status == "rejected"
    assert cycle.action_kind == "teleport"
    assert cycle.action_id is None
    assert cycle.result_status is None
    assert cycle.learning_classification == "no_result"
    assert cycle.learning_updates == []
    assert world.tick == tick_before


@pytest.mark.asyncio
async def test_malformed_decision_uses_safe_wait(store):
    provider = FakeProvider(["not JSON"])
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, provider, Settings(_env_file=None)
    )
    cycle = await runtime.run_manual()
    assert cycle.status == "invalid_response"
    assert cycle.action_kind == "wait"
    assert cycle.result_status == "succeeded"


@pytest.mark.asyncio
async def test_provider_failure_falls_back_without_inventing_model_action(store):
    provider = FakeProvider([ProviderRequestError("unavailable")])
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, provider, Settings(_env_file=None)
    )
    cycle = await runtime.run_manual()
    assert cycle.status == "provider_error"
    assert cycle.action_kind == "wait"
    assert len(provider.prompts) == 1


@pytest.mark.asyncio
async def test_limited_mode_replans_after_rejection_and_does_not_repeat(store):
    provider = FakeProvider([
        response({"kind": "inspect", "parameters": {"target": {"object_id": "missing"}}}),
        response({"kind": "wait", "parameters": {}}),
    ])
    settings = Settings(_env_file=None, cognition_max_cycles=3)
    runtime = CognitiveOrchestrator(create_experimental_clearing(), store, provider, settings)
    cycles = await runtime.run_limited(2)
    assert len(cycles) == 2
    assert cycles[0].status == "rejected"
    assert cycles[0].replanning_required is True
    assert cycles[1].status == "completed"
    assert "previously_rejected_actions" in provider.prompts[1]


@pytest.mark.asyncio
async def test_limited_mode_enforces_configured_cycle_ceiling(store):
    provider = FakeProvider([
        response({"kind": "wait", "parameters": {}}) for _ in range(3)
    ])
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, provider,
        Settings(_env_file=None, cognition_max_cycles=2),
    )
    with pytest.raises(ValueError):
        await runtime.run_limited(3)
    cycles = await runtime.run_limited()
    assert len(cycles) == 2
    assert len(provider.prompts) == 2


@pytest.mark.asyncio
async def test_model_hypothesis_remains_pending(store):
    provider = FakeProvider([response(
        {"kind": "wait", "parameters": {}},
        hypothesis={"statement": "material=madeira", "confidence": 0.7, "object_id": "structure-01"},
    )])
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, provider, Settings(_env_file=None)
    )
    cycle = await runtime.run_manual()
    pending = await store.pending_hypotheses()
    assert cycle.hypothesis_id == pending[0].memory_id
    assert pending[0].status.value == "pending"
    assert pending[0].evidence_event_id is None


@pytest.mark.asyncio
async def test_environment_discovery_confirms_exact_hypothesis(store):
    world = create_experimental_clearing(
        fox_position=WorldPosition(x=4.0, y=2.5), fox_heading_degrees=0
    )
    result = await PersistentSimulation(world, store).execute({
        "kind": "inspect", "parameters": {"target": {"object_id": "tree-01"}}
    })
    discovery = result.discoveries[0]
    belief = await store.add_hypothesis(
        f"{discovery.property.property_key}={discovery.property.value}", 0.6,
        object_id="tree-01",
    )
    resolved = await store.update_hypothesis_from_evidence(
        belief.memory_id, evidence_discovery_id=discovery.discovery_id
    )
    assert resolved.status.value == "confirmed"
    assert len(await store.list_hypotheses(status=BeliefStatus.CONFIRMED)) == 1


@pytest.mark.asyncio
async def test_contradictory_environment_discovery_rejects_hypothesis(store):
    world = create_experimental_clearing(
        fox_position=WorldPosition(x=4.0, y=2.5), fox_heading_degrees=0
    )
    result = await PersistentSimulation(world, store).execute({
        "kind": "inspect", "parameters": {"target": {"object_id": "tree-01"}}
    })
    discovery = result.discoveries[0]
    belief = await store.add_hypothesis(
        f"{discovery.property.property_key}=smooth", 0.6, object_id="tree-01"
    )
    resolved = await store.update_hypothesis_from_evidence(
        belief.memory_id, evidence_discovery_id=discovery.discovery_id
    )
    assert resolved.status.value == "rejected"
    assert len(await store.list_hypotheses(status=BeliefStatus.REJECTED)) == 1
