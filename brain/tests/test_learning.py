from __future__ import annotations

import json
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.memory.learning import build_learning_context, confidence_state
from app.memory.sqlite_store import SQLiteMemoryStore
from app.schemas.contracts import ModelFinalResponse
from app.simulation.world import create_biological_clearing


class Provider:
    provider_id = "offline-learning-test"

    def __init__(self, actions):
        self.actions = list(actions)
        self.prompts = []

    async def complete(self, prompt):
        self.prompts.append(prompt)
        return ModelFinalResponse(final_response=json.dumps({
            "objective": "Explorar o ambiente",
            "action": self.actions.pop(0),
            "operational_rationale": "Decisão mock para validação da infraestrutura.",
            "hypothesis": None,
        }))


def _action(kind: str) -> dict:
    params = {"target": {"object_id": "water-01"}} if kind in {"approach", "drink"} else {}
    return {"kind": kind, "parameters": params}


@pytest.mark.asyncio
async def test_learning_scenario_a_acquires_and_b_reinforces_idempotently(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "learning.sqlite3")
    try:
        world = create_biological_clearing()
        world._objects["fox-01"].position = world._objects["water-01"].position
        await store.create_call_budget("demo-learning", max_calls=3)
        provider = Provider([_action("drink"), _action("drink")])
        runtime = CognitiveOrchestrator(
            world, store, provider, Settings(_env_file=None, cognition_max_cycles=2),
            experiment_id="demo-learning",
        )
        first, second = await runtime.run_limited(2)
        assert first.learning_updates[0]["transition"] == "created"
        assert second.learning_updates[0]["transition"] == "reinforced"
        assert second.learning_updates[0]["support_count"] == 2
        repeated = await store.consolidate_persisted_cycle(
            str(second.cycle_id), experiment_id="demo-learning"
        )
        assert repeated["updates"] == []
        rows, _ = await store.relevant_learning_knowledge(
            topics=["hydration"], experiment_id="demo-learning", evidence_limit=10,
        )
        unrelated, _ = await store.relevant_learning_knowledge(
            topics=["feeding"], experiment_id="demo-learning",
        )
        assert unrelated == []
        assert rows[0]["support_count"] == 2
        assert len(rows[0]["evidence_details"]) == 2
        assert first.biological_transition["action_delta"]["thirst"] < 0
        assert first.biological_transition["metabolic_delta"]["thirst"] >= 0
        synthetic_transition = json.loads(json.dumps(second.biological_transition))
        synthetic_transition["action_delta"]["thirst"] = 1.0
        synthetic_transition["metabolic_delta"]["thirst"] = 0.25
        synthetic_transition["delta"]["thirst"] = 1.25
        synthetic_transition["state_after"]["thirst"] = (
            synthetic_transition["state_before"]["thirst"] + 1.25
        )
        synthetic = second.model_copy(update={
            "cycle_id": uuid4(), "action_id": uuid4(),
            "completed_at": datetime.now(UTC), "biological_transition": synthetic_transition,
            "learning_updates": [], "learning_classification": None,
        })
        await store.save_cognitive_cycle(synthetic)
        state_event_id, resource_event_id = uuid4().hex, uuid4().hex
        synthetic_events = [
            (state_event_id, "biology.changed", {
                "event": {"kind": "biology.changed", "object_id": None,
                          "data": {"action": "drink", "state": synthetic_transition["state_after"],
                                   "delta": synthetic_transition["delta"]}},
                "transition": synthetic_transition,
            }),
            (resource_event_id, "resource.consumed", {
                "event": {"kind": "resource.consumed", "object_id": "water-01",
                          "data": {"resource_type": "water",
                                   "units_consumed": synthetic_transition["resource_units_consumed"],
                                   "remaining": 1.0}},
                "transition": synthetic_transition,
            }),
        ]
        async with store._transaction():
            for event_id, kind, payload in synthetic_events:
                await store._db.execute(
                    """INSERT INTO biological_events
                    (session_id,event_id,agent_id,cycle_id,action_id,tick,kind,payload_json,occurred_at)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (store.session_id, event_id, store.agent_id, str(synthetic.cycle_id),
                     str(synthetic.action_id), synthetic.perception_tick, kind,
                     json.dumps(payload), datetime.now(UTC).isoformat()),
                )
        contradiction = await store.consolidate_persisted_cycle(
            str(synthetic.cycle_id), experiment_id="demo-learning"
        )
        assert contradiction["updates"][0]["transition"] == "revised"
        revised, _ = await store.relevant_learning_knowledge(
            topics=["hydration"], experiment_id="demo-learning",
        )
        assert revised[0]["contradiction_count"] == 1
        assert revised[0]["validity_state"] == "uncertain"
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_learning_scenario_c_precondition_failure_is_not_counter_evidence(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "precondition.sqlite3")
    try:
        provider = Provider([_action("drink")])
        await store.create_call_budget("precondition-demo", max_calls=3)
        runtime = CognitiveOrchestrator(
            create_biological_clearing(), store, provider,
            Settings(_env_file=None), experiment_id="precondition-demo",
        )
        cycle = await runtime.run_manual()
        assert cycle.status == "rejected"
        assert cycle.learning_classification == "precondition_failed"
        assert cycle.learning_updates == []
        knowledge, _ = await store.relevant_learning_knowledge(
            topics=["hydration"], experiment_id="precondition-demo",
        )
        assert knowledge == []
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_learning_scenario_e_procedural_knowledge_uses_observed_approach(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "procedural.sqlite3")
    try:
        provider = Provider([_action("approach"), _action("drink")])
        await store.create_call_budget("procedural-demo", max_calls=3)
        runtime = CognitiveOrchestrator(
            create_biological_clearing(), store, provider,
            Settings(_env_file=None, cognition_max_cycles=2), experiment_id="procedural-demo",
        )
        cycles = await runtime.run_limited(2)
        assert [cycle.action_kind for cycle in cycles] == ["approach", "drink"]
        assert any(update["type"] == "procedural" for update in cycles[1].learning_updates)
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_learning_scenario_f_explicit_session_continuity_is_scoped(tmp_path):
    path = tmp_path / "continuity.sqlite3"
    first = await SQLiteMemoryStore.open(
        path, agent_id="persistent-fox", session_id="learn-session-a",
        learning_continuity_id="fox-lineage-a",
    )
    try:
        world = create_biological_clearing()
        world._objects["fox-01"].position = world._objects["water-01"].position
        await first.create_call_budget("continuity-exp", max_calls=3)
        runtime = CognitiveOrchestrator(
            world, first, Provider([_action("drink")]), Settings(_env_file=None),
            experiment_id="continuity-exp",
        )
        await runtime.run_manual()
    finally:
        await first.close()

    continued = await SQLiteMemoryStore.open(
        path, agent_id="persistent-fox", session_id="learn-session-b",
        learning_continuity_id="fox-lineage-a",
    )
    isolated = await SQLiteMemoryStore.open(
        path, agent_id="persistent-fox", session_id="learn-session-c",
    )
    try:
        reused, _ = await continued.relevant_learning_knowledge(
            topics=["hydration"], experiment_id="continuity-exp",
        )
        wrong_experiment, _ = await continued.relevant_learning_knowledge(
            topics=["hydration"], experiment_id="independent-exp",
        )
        no_continuity, _ = await isolated.relevant_learning_knowledge(
            topics=["hydration"], experiment_id="continuity-exp",
        )
        assert len(reused) == 1
        assert wrong_experiment == []
        assert no_continuity == []
    finally:
        await continued.close()
        await isolated.close()


def test_learning_scenario_h_context_is_bounded_without_invalid_json():
    candidates = [
        {"knowledge_id": str(index), "type": "semantic", "statement": "x" * 180,
         "evidence_details": [{"cycle_id": str(index), "payload": "y" * 180}]}
        for index in range(40)
    ] + [
        {"knowledge_id": f"p{index}", "type": "procedural", "statement": "z" * 180,
         "evidence_details": []}
        for index in range(40)
    ]
    bounded, metrics = build_learning_context(
        candidates, semantic_limit=5, procedural_limit=4, context_max_chars=900,
    )
    serialized = json.dumps(bounded, ensure_ascii=False)
    assert len(json.dumps(bounded, ensure_ascii=False, separators=(",", ":"))) <= 900
    assert json.loads(serialized) == bounded
    assert metrics["semantic_omitted"] > 0
    assert metrics["procedural_omitted"] > 0


def test_learning_confidence_marks_single_evidence_insufficient():
    assert confidence_state(1, 0)[2] == "insufficient"
    assert confidence_state(2, 0)[2] == "supported"
    assert confidence_state(2, 1)[2] == "uncertain"


@pytest.mark.asyncio
async def test_learning_consolidation_failure_does_not_repeat_action_or_inference(tmp_path, monkeypatch):
    store = await SQLiteMemoryStore.open(tmp_path / "consolidation-failure.sqlite3")
    try:
        world = create_biological_clearing()
        provider = Provider([{"kind": "observe", "parameters": {}}])
        async def fail_consolidation(*args, **kwargs):
            raise RuntimeError("synthetic consolidation failure")
        monkeypatch.setattr(store, "consolidate_persisted_cycle", fail_consolidation)
        runtime = CognitiveOrchestrator(world, store, provider, Settings(_env_file=None))
        cycle = await runtime.run_manual()
        assert cycle.learning_classification == "consolidation_error"
        assert len(provider.prompts) == 1
        assert world.tick == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_learning_requires_biology_event_to_match_action_id(tmp_path, monkeypatch):
    store = await SQLiteMemoryStore.open(tmp_path / "action-link.sqlite3")
    try:
        world = create_biological_clearing()
        world._objects["fox-01"].position = world._objects["water-01"].position
        await store.create_call_budget("action-link-demo", max_calls=3)
        runtime = CognitiveOrchestrator(
            world, store, Provider([_action("drink")]), Settings(_env_file=None),
            experiment_id="action-link-demo",
        )
        original = store.consolidate_persisted_cycle
        async def defer_learning(*args, **kwargs):
            return {"classification": "deferred", "reason": "test", "updates": []}
        monkeypatch.setattr(store, "consolidate_persisted_cycle", defer_learning)
        cycle = await runtime.run_manual()
        monkeypatch.setattr(store, "consolidate_persisted_cycle", original)
        async with store._transaction():
            await store._db.execute(
                "UPDATE biological_events SET action_id=? WHERE cycle_id=? AND kind='biology.changed'",
                (uuid4().hex, str(cycle.cycle_id)),
            )
        outcome = await store.consolidate_persisted_cycle(
            str(cycle.cycle_id), experiment_id="action-link-demo"
        )
        assert outcome["classification"] == "insufficient_evidence"
        assert outcome["updates"] == []
    finally:
        await store.close()
