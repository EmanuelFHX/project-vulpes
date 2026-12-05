from __future__ import annotations

import json
from uuid import uuid4

import pytest
from app.memory.sqlite_store import _now

from app.cognition.models import CycleRecord
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.simulation.world import create_biological_clearing


async def save_cycle(store, *, discoveries=None, action_kind="inspect", status="completed",
                     result_status="succeeded", goal_id="goal-explore", target="water-01",
                     action_delta=None, result_error_code=None, plan_status=None, plan_step=None):
    world = create_biological_clearing()
    state = world.perceive()
    normalized_discoveries = [
        {
            "discovery_id": item.get("discovery_id", f"{uuid4().hex}-{index}"),
            "object_ref": {"object_id": target or "stone-01"},
            "property": {"property_key": "fact", "value": "observed", "description": "mock discovery"},
            "tick": state.tick,
        }
        for index, item in enumerate(discoveries or [])
    ]
    cycle = CycleRecord(
        cycle_id=uuid4(), agent_id=store.agent_id, session_id=store.session_id,
        experiment_id=None, status=status, action_id=uuid4(),
        action_kind=action_kind, action_parameters={"target": {"object_id": target}},
        perception_tick=state.tick, perception=state, result_perception=state,
        result_status=result_status, discoveries=normalized_discoveries,
        result_error_code=result_error_code,
        active_goal={"goal_id": goal_id, "goal_type": "exploration"},
        strategic_plan_status=plan_status, strategic_plan_step=plan_step,
        biological_transition={"action_delta": action_delta or {}},
    )
    await store.save_cognitive_cycle(cycle)
    if status == "completed" and result_status == "succeeded":
        event_id = f"behavior-event:{cycle.cycle_id.hex}"
        async with store._transaction():
            await store._db.execute(
                """INSERT INTO action_events
                (session_id,event_id,agent_id,action_id,kind,status,tick,object_id,occurred_at,payload_json,cycle_id)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (store.session_id, event_id, store.agent_id, str(cycle.action_id),
                 {"inspect": "inspection", "observe": "observation", "approach": "approach",
                  "wait": "wait"}.get(action_kind, "observation"),
                 "succeeded", state.tick, target, _now(), "{}", str(cycle.cycle_id)),
            )
            if action_delta:
                await store._db.execute(
                    """INSERT INTO biological_events
                    (session_id,event_id,agent_id,cycle_id,action_id,tick,kind,payload_json,occurred_at)
                    VALUES (?,?,?,?,?,?,?,?,?)""",
                    (store.session_id, f"biology:{cycle.cycle_id.hex}", store.agent_id,
                     str(cycle.cycle_id), str(cycle.action_id), state.tick, "biology.changed",
                     json.dumps({
                         "transition": cycle.biological_transition,
                         "event": {"kind": "biology.changed", "data": {"action": cycle.action_kind}},
                     }), _now()),
                )
            for index, discovery in enumerate(cycle.discoveries):
                await store._db.execute(
                    """INSERT INTO discoveries
                    (session_id,discovery_id,agent_id,source_event_id,object_id,property_key,
                     property_value,description,tick,discovered_at)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (store.session_id, discovery["discovery_id"], store.agent_id,
                     event_id, discovery["object_ref"]["object_id"],
                     discovery["property"]["property_key"], discovery["property"]["value"],
                     discovery["property"]["description"],
                     state.tick, _now()),
                )
    return cycle


@pytest.mark.asyncio
async def test_profile_starts_neutral_and_persists_only_with_explicit_continuity(tmp_path):
    path = tmp_path / "behavior.sqlite3"
    first = await SQLiteMemoryStore.open(
        path, agent_id="fox-one", learning_continuity_id="lineage-one",
    )
    first_profile = await first.behavior_profile()
    assert first_profile["compact"] == {
        "curiosity": 50, "caution": 50, "persistence": 50,
        "familiarity": 50, "flexibility": 50,
    }
    first_cycle = await save_cycle(first, discoveries=[{"discovery_id": "d1"}])
    await first.adapt_behavior_from_cycle(str(first_cycle.cycle_id))
    second_cycle = await save_cycle(first, discoveries=[{"discovery_id": "d2"}])
    learned = await first.adapt_behavior_from_cycle(
        str(second_cycle.cycle_id),
    )
    assert learned["profile"]["compact"]["curiosity"] == 51
    assert learned["updates"][0]["experience_id"] == str(second_cycle.cycle_id)
    await first.close()

    continued = await SQLiteMemoryStore.open(
        path, agent_id="fox-one", learning_continuity_id="lineage-one",
    )
    isolated_agent = await SQLiteMemoryStore.open(
        path, agent_id="fox-two", learning_continuity_id="lineage-one",
    )
    other_experiment = await continued.behavior_profile(experiment_id="other-run")
    try:
        assert (await continued.behavior_profile())["compact"]["curiosity"] == 51
        assert (await isolated_agent.behavior_profile())["compact"]["curiosity"] == 50
        assert other_experiment["compact"]["curiosity"] == 50
    finally:
        await continued.close()
        await isolated_agent.close()


@pytest.mark.asyncio
async def test_same_experience_is_idempotent_and_provider_error_does_not_adapt(tmp_path):
    store = await SQLiteMemoryStore.open(
        tmp_path / "idempotent.sqlite3", agent_id="fox-idempotent",
    )
    try:
        cycle = await save_cycle(store, discoveries=[{"discovery_id": "only-once"}])
        first = await store.adapt_behavior_from_cycle(
            str(cycle.cycle_id),
        )
        second = await store.adapt_behavior_from_cycle(
            str(cycle.cycle_id),
        )
        assert first["signals_processed"] == 1
        assert second["signals_processed"] == 0
        assert second["already_processed"] is True
        assert second["updates"] == []

        failed = await save_cycle(
            store, status="provider_error", result_status=None,
            discoveries=[{"discovery_id": "must-not-count"}],
        )
        result = await store.adapt_behavior_from_cycle(
            str(failed.cycle_id),
        )
        assert result["signals_processed"] == 0
        assert result["profile"]["compact"]["curiosity"] == 50
        async with store._lock:
            async with store._db.execute("SELECT count(*) FROM behavior_adjustments") as cursor:
                count = (await cursor.fetchone())[0]
        assert count == 0
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_reconcile_atomically_persists_profile_with_committed_cycle(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "behavior-recovery.sqlite3", agent_id="fox-recovery")
    try:
        await store.behavior_profile()
        cycles = [
            await save_cycle(store, discoveries=[{"discovery_id": f"recover-{index}"}])
            for index in range(2)
        ]
        async with store._transaction():
            await store._db.execute(
                "CREATE TRIGGER fail_behavior_profile BEFORE UPDATE ON behavior_profiles "
                "BEGIN SELECT RAISE(ABORT, 'simulated persistence fault'); END"
            )
        with pytest.raises(MemoryStoreError, match="rolled back"):
            await store.adapt_behavior_from_cycle(str(cycles[1].cycle_id))
        async with store._lock:
            async with store._db.execute(
                "SELECT count(*) FROM behavior_processed_cycles"
            ) as cursor:
                assert (await cursor.fetchone())[0] == 0
            async with store._db.execute(
                "SELECT payload_json FROM cognitive_cycles WHERE cycle_id=?",
                (str(cycles[1].cycle_id),),
            ) as cursor:
                persisted_cycle = CycleRecord.model_validate_json((await cursor.fetchone())[0])
            await store._db.execute("DROP TRIGGER fail_behavior_profile")
            await store._db.commit()
        assert persisted_cycle.behavior_updates == []
        recovered = await store.reconcile_behavior_profile()
        profile = await store.behavior_profile()
        assert profile["compact"]["curiosity"] == 51
        async with store._lock:
            async with store._db.execute(
                "SELECT payload_json FROM cognitive_cycles WHERE cycle_id=?",
                (str(cycles[1].cycle_id),),
            ) as cursor:
                reconciled_cycle = CycleRecord.model_validate_json((await cursor.fetchone())[0])
            async with store._db.execute("SELECT count(*) FROM behavior_processed_cycles") as cursor:
                assert (await cursor.fetchone())[0] == 2
        assert reconciled_cycle.behavior_profile["curiosity"] == 51
        assert {item["trait"] for item in reconciled_cycle.behavior_updates} == {
            "curiosity", "familiarity",
        }
        assert len(recovered) == 1
        assert await store.reconcile_behavior_profile() == []
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_behavior_signal_history_uses_explicitly_linked_sessions(tmp_path):
    path = tmp_path / "behavior-lineage.sqlite3"
    first = await SQLiteMemoryStore.open(
        path, agent_id="fox-lineage", learning_continuity_id="same-agent-history",
    )
    first_cycle = await save_cycle(first, action_kind="approach", target="familiar-rock")
    await first.adapt_behavior_from_cycle(str(first_cycle.cycle_id))
    await first.close()

    continued = await SQLiteMemoryStore.open(
        path, agent_id="fox-lineage", learning_continuity_id="same-agent-history",
    )
    try:
        for _ in range(2):
            cycle = await save_cycle(continued, action_kind="approach", target="familiar-rock")
            await continued.adapt_behavior_from_cycle(str(cycle.cycle_id))
        profile = await continued.behavior_profile()
        assert profile["compact"]["familiarity"] == 51
        history_sessions = {item["session_id"] for item in profile["recent_changes"]}
        assert history_sessions == {continued.session_id}
    finally:
        await continued.close()


@pytest.mark.asyncio
async def test_reconciliation_validates_discovery_in_its_source_session(tmp_path):
    path = tmp_path / "behavior-discovery-lineage.sqlite3"
    source = await SQLiteMemoryStore.open(
        path, agent_id="fox-discovery-lineage", learning_continuity_id="lineage-discovery",
    )
    await source.behavior_profile()
    await save_cycle(source, discoveries=[{"discovery_id": "source-discovery-1"}])
    cycle = await save_cycle(source, discoveries=[{"discovery_id": "source-discovery-2"}])
    await source.close()
    continuation = await SQLiteMemoryStore.open(
        path, agent_id="fox-discovery-lineage", learning_continuity_id="lineage-discovery",
    )
    try:
        recovered = await continuation.reconcile_behavior_profile()
        assert len(recovered) == 1
        assert recovered[0]["source_session_id"] != continuation.session_id
        assert recovered[0]["updates"][0]["trait"] == "curiosity"
        assert recovered[0]["updates"][0]["experience_id"] == str(cycle.cycle_id)
    finally:
        await continuation.close()


@pytest.mark.asyncio
async def test_reconciliation_does_not_relearn_cycles_from_before_profile_creation(tmp_path):
    store = await SQLiteMemoryStore.open(
        tmp_path / "behavior-legacy-cycles.sqlite3", agent_id="fox-no-retroactive-learning",
    )
    try:
        for index in range(2):
            await save_cycle(store, discoveries=[{"discovery_id": f"legacy-{index}"}])
        await store.behavior_profile()
        assert await store.reconcile_behavior_profile() == []
        assert (await store.behavior_profile())["compact"]["curiosity"] == 50
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_distinct_authoritative_signals_gradually_update_and_record_provenance(tmp_path):
    store = await SQLiteMemoryStore.open(
        tmp_path / "behavior-signals.sqlite3", agent_id="fox-signals",
    )
    try:
        cycles = [
            await save_cycle(store, discoveries=[{"discovery_id": f"d{i}"}], action_kind="inspect")
            for i in range(2)
        ]
        for cycle in cycles:
            await store.adapt_behavior_from_cycle(
                str(cycle.cycle_id),
            )
        profile = await store.behavior_profile()
        assert profile["compact"]["curiosity"] == 51
        assert profile["compact"]["familiarity"] == 51
        assert profile["compact"]["persistence"] == 50
        assert profile["recent_changes"][0]["experience_id"] == str(cycles[-1].cycle_id)

        # Provider/contract failures and a successful but ordinary non-discovery
        # action do not constitute adaptation evidence for curiosity.
        rejected = await save_cycle(store, status="rejected", result_status="rejected")
        await store.adapt_behavior_from_cycle(
            str(rejected.cycle_id),
        )
        unchanged = await store.behavior_profile()
        assert unchanged["compact"]["curiosity"] == 51
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_persistence_evidence_requires_completed_multi_action_plan(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "behavior-plan-evidence.sqlite3", agent_id="fox-plan")
    try:
        ordinary = await save_cycle(store, action_kind="approach", discoveries=[])
        await store.adapt_behavior_from_cycle(str(ordinary.cycle_id))
        another_step = await save_cycle(store, action_kind="approach", discoveries=[])
        await store.adapt_behavior_from_cycle(str(another_step.cycle_id))
        assert (await store.behavior_profile())["compact"]["persistence"] == 50

        completed = await save_cycle(
            store, action_kind="approach", discoveries=[], plan_status="completed", plan_step=3,
        )
        first_evidence = await store.adapt_behavior_from_cycle(str(completed.cycle_id))
        assert first_evidence["profile"]["compact"]["persistence"] == 50
        completed_again = await save_cycle(
            store, action_kind="approach", discoveries=[], plan_status="completed", plan_step=3,
        )
        result = await store.adapt_behavior_from_cycle(str(completed_again.cycle_id))
        assert result["profile"]["compact"]["persistence"] == 51
        assert [item["trait"] for item in result["updates"]] == ["persistence"]
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_profile_snapshot_is_read_only_for_experiences_and_reports_compact_state(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "snapshot.sqlite3", agent_id="fox-snapshot")
    try:
        before = await store.behavior_profile()
        after = await store.behavior_profile()
        assert before == after
        async with store._lock:
            async with store._db.execute("SELECT count(*) FROM behavior_processed_experiences") as cursor:
                assert (await cursor.fetchone())[0] == 0
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_alternative_success_after_physical_precondition_failure_supports_flexibility(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "flexibility.sqlite3", agent_id="fox-flexible")
    try:
        failed = await save_cycle(
            store, status="rejected", result_status="rejected",
            action_kind="drink", result_error_code="out_of_reach",
        )
        await store.adapt_behavior_from_cycle(str(failed.cycle_id))
        for _ in range(2):
            alternative = await save_cycle(store, action_kind="approach")
            await store.adapt_behavior_from_cycle(str(alternative.cycle_id))
        profile = await store.behavior_profile()
        assert profile["compact"]["flexibility"] == 51
        assert profile["recent_changes"][0]["rationale"].startswith(
            "a different valid strategy succeeded"
        )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_authoritative_adverse_effect_supports_caution_but_not_model_claims(tmp_path):
    store = await SQLiteMemoryStore.open(tmp_path / "caution.sqlite3", agent_id="fox-cautious")
    try:
        cycles = [await save_cycle(store, action_delta={"health": -1}) for _ in range(2)]
        for cycle in cycles:
            result = await store.adapt_behavior_from_cycle(str(cycle.cycle_id))
        assert result["profile"]["compact"]["caution"] == 51
        caution_change = next(item for item in result["updates"] if item["trait"] == "caution")
        assert caution_change["rationale"].startswith("an authoritative action consequence reduced")
    finally:
        await store.close()
