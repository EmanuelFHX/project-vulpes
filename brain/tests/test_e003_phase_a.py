from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.cognition.orchestrator import CognitiveOrchestrator
from app.api.routes import router
from app.config import Settings
from app.experiments.e003_phase_a import run_e003_phase_a
from app.memory.integration import PersistentSimulation
from app.memory.models import BeliefStatus
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.nvidia_nim import ProviderRequestError
from app.schemas.contracts import ModelFinalResponse
from app.simulation.world import create_experimental_clearing


@pytest.fixture
async def store(tmp_path):
    value = await SQLiteMemoryStore.open(tmp_path / "e003-phase-a.sqlite3")
    yield value
    await value.close()


class ScriptedMock:
    provider_id = "mock.e003.scripted"

    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts: list[str] = []

    async def complete(self, prompt: str) -> ModelFinalResponse:
        self.prompts.append(prompt)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return ModelFinalResponse(final_response=reply)


def decision(kind: str, parameters: dict | None = None, hypothesis: dict | None = None) -> str:
    return json.dumps({
        "objective": "Investigar stone-01",
        "action": {"kind": kind, "parameters": parameters or {}},
        "operational_rationale": "Decisão determinística do mock E-003.",
        "hypothesis": hypothesis,
    })


@pytest.mark.asyncio
async def test_e003_three_cycles_approach_inspect_and_contextual_continuity(store):
    result = await run_e003_phase_a(
        store, Settings(_env_file=None, cognition_max_cycles=3)
    )
    cycles = result.cycles

    assert result.provider_id == "mock.e003.deterministic-context-aware"
    assert result.provider.calls == len(cycles) == 3
    assert {cycle.provider_id for cycle in cycles} == {result.provider_id}
    assert [item.action_kind for item in cycles] == ["approach", "inspect", "observe"]
    assert [item.status for item in cycles] == ["completed"] * 3
    assert result.initial_position.model_dump() == {"x": 0.0, "y": 0.0}
    assert result.final_position != result.initial_position
    assert cycles[0].result_perception.fox_position == result.final_position
    assert cycles[0].action_available_at_decision is True
    assert cycles[1].action_available_at_decision is True
    assert cycles[0].objective == cycles[1].objective == cycles[2].objective

    first_options = cycles[0].action_availability
    initial_inspect = next(
        item for item in first_options
        if item["kind"] == "inspect" and item["target"]["object_id"] == "stone-01"
    )
    assert initial_inspect["available"] is False
    assert initial_inspect["distance_m"] == 3.0
    second_context = result.provider.contexts[1]
    after_approach = next(
        item for item in second_context["available_actions"]
        if item["kind"] == "inspect" and item["target"]["object_id"] == "stone-01"
    )
    assert after_approach["available"] is True

    stored_discoveries = await store.discoveries_for_object("stone-01")
    assert len(stored_discoveries) == 1
    discovery = stored_discoveries[0]
    assert cycles[1].discoveries[0]["discovery_id"] == discovery.discovery.discovery_id
    third_context = result.provider.contexts[2]
    assert any(
        item["memory_type"] == "discovery"
        and item["source_event_id"] == discovery.source_event_id
        and item["source_discovery_id"] == discovery.discovery.discovery_id
        for item in third_context["memory_context"]
    )
    assert discovery.discovery.discovery_id in cycles[2].memories_used
    assert any(discovery.discovery.property.description in item
               for item in third_context["memory_summaries"])
    prompt = result.provider.contexts
    assert len(prompt) == 3
    all_context = json.dumps(prompt, ensure_ascii=False)
    assert all(name not in all_context for name in ("hidden_properties", "physical_properties", "true_name"))
    assert "memory_context" in result.provider.contexts[2]
    app = FastAPI()
    app.include_router(router)
    app.state.experiments = SimpleNamespace(runtime=SimpleNamespace(memory=store))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get(f"/observatory/cycles?session_id={cycles[0].session_id}&limit=5")
    assert response.status_code == 200
    observed_cycles = response.json()
    assert len(observed_cycles) == 3
    assert {cycle["provider_id"] for cycle in observed_cycles} == {result.provider_id}
    assert any(cycle["discoveries"] for cycle in observed_cycles)


@pytest.mark.asyncio
async def test_unavailable_action_is_rejected_then_mock_replans_from_context(store):
    provider = ScriptedMock([
        decision("inspect", {"target": {"object_id": "stone-01"}}),
        decision("approach", {"target": {"object_id": "stone-01"}}),
    ])
    world = create_experimental_clearing()
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None, cognition_max_cycles=2),
        execute_fallback_on_error=False,
    )
    cycles = await runtime.run_limited(2)
    rejected_prompt_context = json.loads(provider.prompts[1].split("CONTEXTO:\n", 1)[1])

    assert [cycle.status for cycle in cycles] == ["rejected", "completed"]
    assert cycles[0].result_error_code == "action_not_available"
    assert cycles[0].result_status == "rejected"
    assert world.tick == 1
    assert len(provider.prompts) == 2
    assert rejected_prompt_context["previously_rejected_actions"][0]["action"]["kind"] == "inspect"
    assert rejected_prompt_context["previously_rejected_actions"][0]["cause"]
    assert next(
        item for item in rejected_prompt_context["available_actions"]
        if item["kind"] == "approach" and item["target"]["object_id"] == "stone-01"
    )["available"] is True


@pytest.mark.asyncio
async def test_environmental_discovery_confirms_and_contradicts_pending_hypotheses(store):
    world = create_experimental_clearing()
    simulation = PersistentSimulation(world, store)
    await simulation.execute({"kind": "approach", "parameters": {"target": {"object_id": "stone-01"}}})
    result = await simulation.execute({
        "kind": "inspect", "parameters": {"target": {"object_id": "stone-01"}}
    })
    discovery = result.discoveries[0]
    confirmed = await store.add_hypothesis(
        f"{discovery.property.property_key}={discovery.property.value}", 0.6,
        object_id="stone-01",
    )
    contradicted = await store.add_hypothesis(
        f"{discovery.property.property_key}=quartzo", 0.6, object_id="stone-01"
    )
    assert confirmed.status == contradicted.status == BeliefStatus.PENDING

    confirmed = await store.update_hypothesis_from_evidence(
        confirmed.memory_id, evidence_discovery_id=discovery.discovery_id
    )
    contradicted = await store.update_hypothesis_from_evidence(
        contradicted.memory_id, evidence_discovery_id=discovery.discovery_id
    )
    assert confirmed.status == BeliefStatus.CONFIRMED
    assert contradicted.status == BeliefStatus.REJECTED


@pytest.mark.asyncio
async def test_provider_failure_with_experiment_policy_executes_no_action(store):
    provider = ScriptedMock([ProviderRequestError("simulated timeout")])
    world = create_experimental_clearing()
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None), execute_fallback_on_error=False
    )
    cycle = await runtime.run_manual()
    assert cycle.status == "provider_error"
    assert cycle.action_id is None
    assert provider.provider_id.startswith("mock.")
    assert len(provider.prompts) == 1
    assert world.tick == 0


@pytest.mark.asyncio
async def test_persistence_failure_blocks_runtime_without_action_replay(store, monkeypatch):
    provider = ScriptedMock([decision("wait", {"ticks": 1}), decision("wait", {"ticks": 1})])
    world = create_experimental_clearing()
    runtime = CognitiveOrchestrator(
        world, store, provider, Settings(_env_file=None), execute_fallback_on_error=False
    )

    async def fail_commit(*args, **kwargs):
        raise MemoryStoreError("simulated SQLite commit failure")

    monkeypatch.setattr(store, "record_action_result", fail_commit)
    with pytest.raises(MemoryStoreError):
        await runtime.run_manual()
    assert world.tick == 1
    with pytest.raises(MemoryStoreError, match="requires restart/recovery"):
        await runtime.run_manual()
    assert len(provider.prompts) == 1
    pending_intents = await store.list_cognitive_cycles(limit=5, session_id=store.session_id)
    assert any(item.status == "execution_started" for item in pending_intents)
