import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock
from types import SimpleNamespace

import pytest

from app.experiments.persistent_world3d import DEFAULT_SCENARIO, PersistentWorld3DRuntime
from app.memory.sqlite_store import MemoryStoreError
from app.live.events import LiveEventHub
from app.providers.offline_policy import OfflinePolicyProvider
from app.schemas.contracts import ModelFinalResponse
from app.simulation.biology_v2 import BiologyStateV2


@pytest.mark.asyncio
async def test_world3d_action_close_resume_preserves_checkpoint_and_clock(tmp_path: Path):
    database = tmp_path / "persistent-world.sqlite3"
    runtime = await PersistentWorld3DRuntime.create(database)
    start = await runtime.snapshot()
    assert start["biology"]["version"] == 2
    assert start["biology"]["life_status"] == "NORMAL"
    assert {"status", "agent_id", "fox_position", "fox_heading_degrees", "objects", "biology",
            "resources", "simulation_time", "current_goal", "active_goal", "goal_transitions",
            "motivations", "learning", "behavior", "last_cycle_completed", "last_sequence",
            "functional_entities"} <= start.keys()
    result = await runtime.run(cycles=1, timeout_seconds=10)
    assert result["cycles_completed"] == 1
    assert result["last_cycle_completed"] is not None
    assert not hasattr(result, "cycles") and "cycles" not in result
    before_close = await runtime.snapshot()
    assert before_close["last_cycle_completed"] == result["last_cycle_completed"]
    session_id = runtime.session_id
    await runtime.close()

    resumed = await PersistentWorld3DRuntime.resume(database, session_id)
    after_resume = await resumed.snapshot()
    assert after_resume["fox_position"] == before_close["fox_position"]
    assert after_resume["resources"] == before_close["resources"]
    assert after_resume["simulation_time"] == before_close["simulation_time"]
    await resumed.close()


@pytest.mark.asyncio
async def test_snapshot_keeps_events_published_during_capture_after_its_boundary(tmp_path: Path):
    hub = LiveEventHub()
    runtime = await PersistentWorld3DRuntime.create(
        tmp_path / "snapshot-boundary.sqlite3", event_publisher=hub.publish,
    )
    original = runtime.memory.load_world_checkpoint

    async def publish_during_snapshot(*args, **kwargs):
        hub.publish(runtime.session_id, "test.snapshot_boundary", {})
        return await original(*args, **kwargs)

    runtime.memory.load_world_checkpoint = publish_during_snapshot
    queue = hub.subscribe(runtime.session_id)
    try:
        snapshot = await runtime.snapshot()
        assert snapshot["last_sequence"] == 0
        assert hub.last_sequence(runtime.session_id) == 1
        assert queue.get_nowait().sequence == 1
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_continuous_life_recovers_without_provider_and_survives_restart(tmp_path: Path):
    from app.simulation.continuous_life import ContinuousLifeState, LifeStatus

    database = tmp_path / "continuous-life.sqlite3"
    published = []
    runtime = await PersistentWorld3DRuntime.create(
        database, event_publisher=lambda session_id, kind, payload: published.append((kind, payload)),
    )
    assert runtime.world.physiology_contract_version == 3
    life = ContinuousLifeState(
        status=LifeStatus.COLLAPSED, health=0, energy=0, hunger=99, thirst=99,
        collapse_start_elapsed_us=0, recovery_origin={"health": 0, "energy": 0,
                                                       "hunger": 99, "thirst": 99},
        collapse_count=1,
    )
    runtime.world._continuous_life = life
    runtime.world._biology_v2 = BiologyStateV2(health=0, energy=0, hunger=99, thirst=99)
    runtime.world._objects["fox-01"].state["posture"] = "lying"
    await runtime.memory.save_world_checkpoint(runtime.world, 1)
    runtime.orchestrator.run_manual = AsyncMock(side_effect=AssertionError("must not infer while collapsed"))

    first = await runtime.run(cycles=1, timeout_seconds=10)
    assert first["snapshot"]["life_status"] == "RECOVERING"
    assert first["snapshot"]["simulation_time"]["elapsed_simulation_microseconds"] == 1_800_000_000
    assert runtime.orchestrator.run_manual.await_count == 0
    session_id = runtime.session_id
    await runtime.close()

    resumed = await PersistentWorld3DRuntime.resume(database, session_id,
                                                   event_publisher=lambda session, kind, payload: published.append((kind, payload)))
    after_restart = await resumed.snapshot()
    assert after_restart["life_status"] == "RECOVERING"
    assert after_restart["biology"]["health"] > 0
    assert after_restart["fox_posture"] == "lying"
    resumed.orchestrator.run_manual = AsyncMock(side_effect=AssertionError("must not infer during recovery"))
    result = await resumed.run(cycles=7, timeout_seconds=10)
    snapshot = result["snapshot"]
    assert snapshot["life_status"] == "DEBILITATED"
    assert snapshot["biology"]["health"] >= 10
    assert snapshot["biology"]["energy"] >= 10
    assert snapshot["biology"]["hunger"] < 90 and snapshot["biology"]["thirst"] < 90
    assert snapshot["simulation_time"]["elapsed_simulation_microseconds"] == 14_400_000_000
    assert resumed.orchestrator.run_manual.await_count == 0
    events = await resumed.memory.recent_existence_lifecycle_events(limit=20)
    assert len(events) == 8
    assert events[0]["kind"] == "recovered"
    assert any(kind == "life.recovery.updated" for kind, _ in published)
    from app.observability.existence_diary import existence_diary
    diary = await existence_diary(resumed.memory, session_id=session_id)
    recovered = next(item for item in diary if item.source == "lifecycle" and item.evidence["kind"] == "recovered")
    assert recovered.day == 1
    assert recovered.simulation_time["time_of_day"] == "10:00:00"
    await resumed.close()


@pytest.mark.asyncio
async def test_physiology_v2_survives_runtime_reopen_and_restores_checkpoint(tmp_path: Path):
    database = tmp_path / "persistent-world-v2.sqlite3"
    runtime = await PersistentWorld3DRuntime.create(database, physiology_contract_version=2)
    before = await runtime.snapshot()
    assert before["biology"]["version"] == 2
    assert before["simulation_time"]["environment_id"].endswith("-physiology-v2")
    result = await runtime.run(cycles=1, timeout_seconds=10)
    assert result["cycles_completed"] == 1
    after_cycle = await runtime.snapshot()
    assert after_cycle["biology"]["transition_sequence"] == 1
    session_id = runtime.session_id
    await runtime.close()

    # A fresh runtime/store instance models restarting the persistent service process.
    resumed = await PersistentWorld3DRuntime.resume(database, session_id)
    after_restart = await resumed.snapshot()
    assert after_restart["biology"]["version"] == 2
    assert after_restart["biology"] == after_cycle["biology"]
    assert after_restart["fox_position"] == after_cycle["fox_position"]
    assert after_restart["tick"] == after_cycle["tick"]
    assert after_restart["simulation_time"] == after_cycle["simulation_time"]
    assert after_restart["checkpoint_revision"] == after_cycle["checkpoint_revision"]
    await resumed.close()


@pytest.mark.asyncio
async def test_v2_to_v3_migration_is_copy_only_and_preserves_world_and_clock(tmp_path: Path):
    import sqlite3

    from app.memory.physiology_migration import migrate_v2_existence_copy

    source = tmp_path / "existence-v2.sqlite3"
    destination = tmp_path / "existence-v3-copy.sqlite3"
    runtime = await PersistentWorld3DRuntime.create(source, physiology_contract_version=2)
    await runtime.run(cycles=1, timeout_seconds=10)
    before = await runtime.snapshot()
    session_id = runtime.session_id
    await runtime.close()

    migration = migrate_v2_existence_copy(source, destination, session_id)
    assert migration["source_environment_id"].endswith("-physiology-v2")
    assert migration["environment_id"].endswith("-physiology-v2-continuous-life-v1")
    original = await PersistentWorld3DRuntime.resume(source, session_id)
    original_snapshot = await original.snapshot()
    assert original_snapshot["biology"]["version"] == 2
    assert original_snapshot["fox_position"] == before["fox_position"]
    await original.close()

    migrated = await PersistentWorld3DRuntime.resume(destination, session_id)
    after = await migrated.snapshot()
    assert after["biology"]["version"] == 2
    assert after["life_status"] == "NORMAL"
    assert after["fox_position"] == before["fox_position"]
    assert after["resources"] == before["resources"]
    assert after["simulation_time"]["elapsed_simulation_microseconds"] == before["simulation_time"]["elapsed_simulation_microseconds"]
    assert after["simulation_time"]["day"] == before["simulation_time"]["day"]
    await migrated.close()

    src = sqlite3.connect(source)
    dst = sqlite3.connect(destination)
    try:
        assert src.execute("SELECT environment_id,payload_json FROM world_checkpoints WHERE session_id=?", (session_id,)).fetchone()[0].endswith("-physiology-v2")
        assert dst.execute("SELECT COUNT(*) FROM persistent_real_operations WHERE session_id=?", (session_id,)).fetchone()[0] == 0
    finally:
        src.close()
        dst.close()


def test_v2_to_v3_copy_migration_refuses_overwrite(tmp_path: Path):
    from app.memory.physiology_migration import migrate_v2_existence_copy

    source = tmp_path / "source.sqlite3"
    destination = tmp_path / "destination.sqlite3"
    source.touch()
    destination.touch()
    with pytest.raises(ValueError, match="new destination"):
        migrate_v2_existence_copy(source, destination, "session")


@pytest.mark.asyncio
async def test_strategic_plan_executes_across_resume_without_another_provider_call(tmp_path: Path):
    database = tmp_path / "persistent-plan.sqlite3"
    runtime = await PersistentWorld3DRuntime.create(database)
    first = {"kind": "observe", "parameters": {}}
    second = {"kind": "wait", "parameters": {"ticks": 1}}
    completion = ModelFinalResponse(final_response=json.dumps({
        "objective": "Explorar a percepção atual",
        "declared_intention": "Quero observar melhor esta região.",
        "action": first,
        "operational_rationale": "Plano curto de validação offline.",
        "hypothesis": None,
        "plan": [{"action": first, "preconditions": ["observação permitida"]},
                 {"action": second, "preconditions": ["agente ativo"]}],
    }))
    provider = SimpleNamespace(provider_id="test.plan", complete=AsyncMock(return_value=completion))
    runtime.orchestrator.provider = provider

    first_run = await runtime.run(cycles=1, timeout_seconds=10)
    assert first_run["last_cycle_completed"]["action_kind"] == "observe"
    assert first_run["last_cycle_completed"]["declared_intention"] == "Quero observar melhor esta região."
    assert first_run["last_cycle_completed"]["declared_intention_source"] == "provider"
    plan = first_run["snapshot"]["strategic_plan"]
    assert plan["status"] == "active" and plan["index"] == 1
    assert plan["declared_intention"] == "Quero observar melhor esta região."
    assert plan["actions"][0]["preconditions"] == ["action_available"]
    assert plan["actions"][0]["completion_criteria"] == ["action_succeeded"]
    assert set(plan["actions"][0]["interruption_criteria"]) == {
        "target_unavailable", "new_discovery", "critical_goal_changed",
    }
    assert provider.complete.await_count == 1
    session_id = runtime.session_id
    await runtime.close()

    resumed = await PersistentWorld3DRuntime.resume(database, session_id)
    resumed_provider = SimpleNamespace(
        provider_id="test.no-call", complete=AsyncMock(side_effect=AssertionError("provider was called"))
    )
    resumed.orchestrator.provider = resumed_provider
    second_run = await resumed.run(cycles=1, timeout_seconds=10)
    assert second_run["last_cycle_completed"]["action_kind"] == "wait"
    assert second_run["last_cycle_completed"]["declared_intention_source"] == "active_plan"
    assert second_run["snapshot"]["strategic_plan"]["status"] == "completed"
    assert resumed_provider.complete.await_count == 0
    await resumed.close()


@pytest.mark.asyncio
async def test_v3_movement_applies_authoritative_physiology_and_checkpoint(tmp_path: Path):
    database = tmp_path / "physiology-v3-movement.sqlite3"
    runtime = await PersistentWorld3DRuntime.create(database)
    published = []

    class MoveProvider:
        provider_id = "offline.v3-movement-test"

        async def complete(self, prompt: str):
            context = json.loads(prompt.partition("CONTEXTO:")[2].lstrip())
            option = next(item for item in context["available_actions"]
                          if item.get("kind") == "approach" and item.get("available") is True
                          and item.get("exploration") is True)
            parameters = {"position": option["position"]}
            return ModelFinalResponse(final_response=json.dumps({
                "objective": "Explorar a região perceptível",
                "action": {"kind": "approach", "parameters": parameters},
                "operational_rationale": "Teste offline de movimentação V3.",
            }))

    runtime.event_publisher = lambda session, kind, payload: published.append((kind, payload))
    runtime.orchestrator.event_publisher = runtime.event_publisher
    runtime.orchestrator.provider = MoveProvider()
    before = await runtime.snapshot()
    try:
        result = await runtime.run(cycles=1, timeout_seconds=10)
        after = result["snapshot"]
        assert result["last_cycle_completed"]["action_kind"] == "approach"
        assert result["last_cycle_completed"]["result_status"] == "succeeded"
        assert after["biology"]["energy"] < before["biology"]["energy"]
        assert any("biology.changed" in kind for kind, _ in published)
        biology_events = await runtime.memory._fetchall(
            "SELECT kind,payload_json FROM biological_events WHERE session_id=? AND kind='biology.changed'",
            (runtime.session_id,),
        )
        assert biology_events
        session_id = runtime.session_id
        await runtime.close()
        resumed = await PersistentWorld3DRuntime.resume(database, session_id)
        recovered = await resumed.snapshot()
        assert recovered["biology"]["energy"] == after["biology"]["energy"]
        assert recovered["fox_position"] == after["fox_position"]
        await resumed.close()
    finally:
        if not runtime._closed:
            await runtime.close()


@pytest.mark.asyncio
async def test_inference_budget_is_separate_and_stays_reserved_after_resume(tmp_path: Path):
    database = tmp_path / "inference-budget.sqlite3"
    runtime = await PersistentWorld3DRuntime.create(database, max_total_inferences=1)
    first = {"kind": "observe", "parameters": {}}
    completion = ModelFinalResponse(final_response=json.dumps({
        "objective": "Executar uma etapa offline",
        "action": first,
        "operational_rationale": "Teste do limite persistente de inferências.",
        "hypothesis": None,
        "plan": [{"action": first}, {"action": {"kind": "wait", "parameters": {"ticks": 1}}}],
    }))
    provider = SimpleNamespace(provider_id="test.inference-budget",
                               complete=AsyncMock(return_value=completion))
    runtime.orchestrator.provider = provider
    first_run = await runtime.run(cycles=1, timeout_seconds=10)
    assert first_run["snapshot"]["execution_budget"]["cycles_reserved"] == 1
    assert first_run["snapshot"]["inference_budget"] == {
        "max_inferences": 1, "inferences_reserved": 1,
    }
    session_id = runtime.session_id
    await runtime.close()

    resumed = await PersistentWorld3DRuntime.resume(database, session_id)
    no_more_inference = SimpleNamespace(
        provider_id="test.exhausted", complete=AsyncMock(side_effect=AssertionError("provider was called"))
    )
    resumed.orchestrator.provider = no_more_inference
    second = await resumed.run(cycles=2, timeout_seconds=10)
    assert second["cycles_completed"] == 1
    assert second["stop_reason"] == "inference_budget_exhausted"
    assert second["last_cycle_completed"]["action_kind"] == "wait"
    assert second["snapshot"]["inference_budget"] == {
        "max_inferences": 1, "inferences_reserved": 1,
    }
    assert second["snapshot"]["tick"] == 2
    assert no_more_inference.complete.await_count == 0
    await resumed.close()


@pytest.mark.asyncio
async def test_incapacitated_existence_stops_without_another_inference_or_cycle_reservation(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(
        tmp_path / "incapacitated.sqlite3", physiology_contract_version=2,
    )
    runtime.world._biology_v2 = BiologyStateV2(health=0)
    before_cycles = await runtime.memory.persistent_cycle_budget()
    before_inferences = await runtime.memory.persistent_inference_budget()

    result = await runtime.run(cycles=3, timeout_seconds=10)

    assert result["stop_reason"] == "incapacitated"
    assert result["cycles_completed"] == 0
    assert (await runtime.memory.persistent_cycle_budget()) == before_cycles
    assert (await runtime.memory.persistent_inference_budget()) == before_inferences
    await runtime.close()


@pytest.mark.asyncio
async def test_unavailable_persisted_plan_step_is_interrupted_before_provider_replans(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "stale-plan.sqlite3")
    state = runtime.world.perceive()
    from app.cognition.plans import StrategicPlan, StrategicPlanStep

    stale = StrategicPlan(
        plan_id="stale-hidden-target", objective="Alvo fora da percepção", max_actions=1,
        actions=[StrategicPlanStep(index=0, action="approach",
                                   parameters={"target": {"object_id": "hidden-resource"}})],
        created_tick=state.tick, updated_tick=state.tick,
    )
    await runtime.memory.save_strategic_plan(stale)
    response = ModelFinalResponse(final_response=json.dumps({
        "objective": "Reavaliar a situação", "action": {"kind": "observe", "parameters": {}},
        "operational_rationale": "A etapa anterior não está disponível.", "hypothesis": None,
    }))
    provider = SimpleNamespace(provider_id="test.replan", complete=AsyncMock(return_value=response))
    runtime.orchestrator.provider = provider

    result = await runtime.run(cycles=1, timeout_seconds=10)
    assert result["last_cycle_completed"]["action_kind"] == "observe"
    assert provider.complete.await_count == 1
    plan = result["snapshot"]["strategic_plan"]
    assert plan["plan_id"] == "stale-hidden-target"
    assert plan["status"] == "interrupted"
    await runtime.close()


@pytest.mark.asyncio
async def test_invalid_future_plan_step_does_not_execute_selected_action(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "invalid-plan.sqlite3")
    initial_tick = runtime.world.perceive().tick
    observe = {"kind": "observe", "parameters": {}}
    hidden_approach = {"kind": "approach", "parameters": {"target": {"object_id": "hidden"}}}
    response = ModelFinalResponse(final_response=json.dumps({
        "objective": "Proposta inválida", "action": observe,
        "operational_rationale": "A segunda etapa usa alvo não perceptível.",
        "hypothesis": None,
        "plan": [{"action": observe}, {"action": hidden_approach}],
    }))
    provider = SimpleNamespace(provider_id="test.invalid-plan", complete=AsyncMock(return_value=response))
    runtime.orchestrator.provider = provider

    result = await runtime.run(cycles=1, timeout_seconds=10)
    assert result["last_cycle_completed"]["status"] == "invalid_response"
    assert result["last_cycle_completed"]["action_kind"] is None
    assert result["snapshot"]["tick"] == initial_tick
    assert result["snapshot"]["strategic_plan"] is None
    await runtime.close()


@pytest.mark.asyncio
async def test_new_discovery_interrupts_active_plan_for_reassessment(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "discovery-plan.sqlite3")
    initial = await runtime.run(cycles=1, timeout_seconds=10)
    cycle_id = initial["last_cycle_completed"]["cycle_id"]
    cycle = await runtime.memory.cognitive_cycle(cycle_id)
    await runtime.memory.save_cognitive_cycle(cycle.model_copy(update={
        "discoveries": [{"object_ref": {"object_id": "rock-visible"},
                         "property": {"description": "Propriedade recém-observada"}}],
    }))
    from app.cognition.plans import StrategicPlan, StrategicPlanStep

    plan = StrategicPlan(
        plan_id="plan-before-discovery", objective="Continuar o plano antigo", max_actions=2,
        actions=[StrategicPlanStep(index=0, action="wait", parameters={"ticks": 1}),
                 StrategicPlanStep(index=1, action="wait", parameters={"ticks": 1})],
        created_tick=cycle.perception_tick, updated_tick=cycle.perception_tick,
    )
    await runtime.memory.save_strategic_plan(plan)
    response = ModelFinalResponse(final_response=json.dumps({
        "objective": "Reavaliar descoberta", "action": {"kind": "observe", "parameters": {}},
        "operational_rationale": "Uma descoberta requer nova decisão.", "hypothesis": None,
    }))
    provider = SimpleNamespace(provider_id="test.discovery", complete=AsyncMock(return_value=response))
    runtime.orchestrator.provider = provider

    result = await runtime.run(cycles=1, timeout_seconds=10)
    assert result["last_cycle_completed"]["action_kind"] == "observe"
    assert provider.complete.await_count == 1
    assert result["snapshot"]["strategic_plan"]["status"] == "interrupted"
    await runtime.close()


@pytest.mark.asyncio
async def test_operator_cancels_active_plan_durably(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "cancel-plan.sqlite3")
    from app.cognition.plans import StrategicPlan, StrategicPlanStep

    tick = runtime.world.perceive().tick
    await runtime.memory.save_strategic_plan(StrategicPlan(
        plan_id="operator-cancel", objective="Explorar", max_actions=1,
        actions=[StrategicPlanStep(index=0, action="wait", parameters={"ticks": 1})],
        created_tick=tick, updated_tick=tick,
    ))
    plan = await runtime.cancel_plan()
    assert plan["status"] == "cancelled"
    snapshot = await runtime.snapshot()
    assert snapshot["strategic_plan"]["status"] == "cancelled"
    await runtime.close()


@pytest.mark.asyncio
async def test_plan_cancellation_waits_for_inflight_cycle_before_committing(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "cancel-plan-inflight.sqlite3")
    from app.cognition.plans import StrategicPlan, StrategicPlanStep

    tick = runtime.world.perceive().tick
    await runtime.memory.save_strategic_plan(StrategicPlan(
        plan_id="cancel-inflight", objective="Explorar", max_actions=1,
        actions=[StrategicPlanStep(index=0, action="observe")],
        created_tick=tick, updated_tick=tick,
    ))
    cycle_started = asyncio.Event()
    finish_cycle = asyncio.Event()

    async def in_flight_cycle():
        cycle_started.set()
        await finish_cycle.wait()
        return SimpleNamespace(
            cycle_id="offline-test-cycle", status="completed", objective="Explorar",
            action_kind="observe", result_status="succeeded", result_error_code=None,
        )

    runtime.orchestrator.run_manual = in_flight_cycle
    run = asyncio.create_task(runtime.run(cycles=2, timeout_seconds=10))
    await cycle_started.wait()
    cancel = asyncio.create_task(runtime.cancel_plan())
    await asyncio.sleep(0)
    assert not cancel.done()
    finish_cycle.set()
    cancelled = await cancel
    run_result = await run
    assert cancelled["status"] == "cancelled"
    assert run_result["stop_reason"] == "paused"
    assert run_result["cycles_completed"] == 1
    await runtime.close()


@pytest.mark.asyncio
async def test_resume_blocks_a_cycle_with_an_ambiguous_action_intent(tmp_path: Path):
    database = tmp_path / "ambiguous-cycle.sqlite3"
    runtime = await PersistentWorld3DRuntime.create(database)
    completed = await runtime.run(cycles=1, timeout_seconds=10)
    cycle_id = completed["last_cycle_completed"]["cycle_id"]
    cycle = await runtime.memory.cognitive_cycle(cycle_id)
    await runtime.memory.save_cognitive_cycle(cycle.model_copy(update={"status": "execution_started"}))
    session_id = runtime.session_id
    await runtime.close()

    with pytest.raises(MemoryStoreError, match="unresolved cognitive cycle"):
        await PersistentWorld3DRuntime.resume(database, session_id)


@pytest.mark.asyncio
async def test_persistent_runner_replans_after_failure_and_stops_after_five(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "failure-limit.sqlite3")
    initial = await runtime.run(cycles=1, timeout_seconds=10)
    source = await runtime.memory.cognitive_cycle(initial["last_cycle_completed"]["cycle_id"])
    failed = source.model_copy(update={"status": "rejected", "result_status": "rejected"})
    success = source.model_copy(update={"status": "completed", "result_status": "succeeded"})
    run_cycle = AsyncMock(side_effect=[failed, success, failed, failed, failed, failed, failed])
    runtime.orchestrator.run_manual = run_cycle

    recovered = await runtime.run(cycles=2, timeout_seconds=10)
    assert recovered["cycles_completed"] == 2
    assert recovered["stop_reason"] == "cycles"
    stopped = await runtime.run(cycles=20, timeout_seconds=10)
    assert stopped["cycles_completed"] == 5
    assert stopped["stop_reason"] == "failure_limit"
    await runtime.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(("need", "kind"), [("hunger", "eat"), ("thirst", "drink"), ("energy", "rest")])
async def test_offline_policy_reacts_to_context_and_only_uses_available_actions(need, kind):
    provider = OfflinePolicyProvider()
    available = [{"kind": "observe", "available": True}, {"kind": "eat", "available": True,
                 "target": {"object_id": "food-1"}}, {"kind": "drink", "available": True,
                 "target": {"object_id": "water-1"}}, {"kind": "rest", "available": True}]
    context = {"perception": {"biology": {"hunger": "moderado", "thirst": "normal", "energy": "normal"},
                              "resources": [{"object_id": "food-1", "type": "food"},
                                            {"object_id": "water-1", "type": "water"}]},
               "motivations": [{"kind": "feeding", "critical": need == "hunger",
                                "priority": 90 if need == "hunger" else 10,
                                "score": 85 if need == "hunger" else 10, "intensity": 90},
                               {"kind": "hydration", "critical": need == "thirst",
                                "priority": 90 if need == "thirst" else 10,
                                "score": 85 if need == "thirst" else 10, "intensity": 90},
                               {"kind": "rest", "critical": need == "energy",
                                "priority": 90 if need == "energy" else 10,
                                "score": 85 if need == "energy" else 10, "intensity": 90}],
               "available_actions": available}
    response = await provider.complete("CONTEXTO:\n" + json.dumps(context))
    decision = json.loads(response.final_response)
    assert decision["action"]["kind"] == kind
    assert decision["action"]["kind"] in {action["kind"] for action in available if action["available"]}


@pytest.mark.asyncio
async def test_offline_policy_recovers_energy_before_attempting_forbidden_movement():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"biology": {"energy": 0}, "resources": []},
        "motivations": [
            {"kind": "hydration", "critical": True, "priority": 90, "score": 90, "intensity": 100},
            {"kind": "rest", "critical": True, "priority": 50, "score": 50, "intensity": 100},
        ],
        "available_actions": [
            {"kind": "rest", "available": True},
            {"kind": "wait", "available": True},
        ],
    }
    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)
    assert decision["action"]["kind"] == "rest"


@pytest.mark.asyncio
async def test_offline_policy_explores_only_with_an_explicit_available_waypoint():
    provider = OfflinePolicyProvider()
    context = {"perception": {"biology": {"hunger": "normal"}, "resources": []},
               "motivations": [{"kind": "exploration", "critical": False, "priority": 10, "score": 2}],
               "available_actions": [{"kind": "observe", "available": True},
                                     {"kind": "approach", "available": True, "exploration": True,
                                      "position": {"x": 1, "y": 0}}]}
    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)
    assert decision["action"] == {"kind": "approach", "parameters": {"position": {"x": 1, "y": 0}}}


@pytest.mark.asyncio
async def test_offline_exploration_prefers_forward_waypoint_to_avoid_local_orbit():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"fox_position": {"x": 0, "y": 0}, "fox_heading_degrees": 0},
        "motivations": [],
        "available_actions": [
            {"kind": "observe", "available": True},
            {"kind": "approach", "available": True, "exploration": True,
             "position": {"x": 1, "y": -2}},
            {"kind": "approach", "available": True, "exploration": True,
             "position": {"x": 3, "y": 0}},
            {"kind": "approach", "available": True, "exploration": True,
             "position": {"x": 1, "y": 2}},
        ],
    }
    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)
    assert decision["action"]["parameters"]["position"] == {"x": 3, "y": 0}


@pytest.mark.asyncio
async def test_offline_exploration_prefers_backend_ranked_unvisited_frontier():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"fox_position": {"x": 0, "y": 0}, "fox_heading_degrees": 0},
        "motivations": [],
        "available_actions": [
            {"kind": "observe", "available": True},
            {"kind": "approach", "available": True, "exploration": True,
             "exploration_rank": 0, "position": {"x": 1, "y": 2}},
            {"kind": "approach", "available": True, "exploration": True,
             "exploration_rank": 1, "position": {"x": 3, "y": 0}},
        ],
    }
    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)
    assert decision["action"]["parameters"]["position"] == {"x": 1, "y": 2}


@pytest.mark.asyncio
async def test_offline_policy_retraces_own_visited_path_when_no_frontier_is_available():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"fox_position": {"x": 4, "y": 0}},
        "motivations": [{"kind": "hydration", "critical": True, "priority": 100}],
        "available_actions": [
            {"kind": "observe", "available": True},
            {"kind": "approach", "available": True, "remembered_visit": True,
             "memory_object_id": "visited-12-1000-0", "position": {"x": 1, "y": 0}},
        ],
    }

    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)

    assert decision["action"] == {
        "kind": "approach", "parameters": {
            "position": {"x": 1, "y": 0}, "memory_object_id": "visited-12-1000-0",
        },
    }


@pytest.mark.asyncio
async def test_offline_policy_scans_toward_unobserved_directions_for_active_needs():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"fox_position": {"x": 0, "y": 0}, "fox_heading_degrees": -90,
                       "resources": []},
        "motivations": [{"kind": "hydration", "critical": False, "priority": 60,
                         "score": 36, "intensity": 60}],
        "prior_action_results": [],
        "available_actions": [
            {"kind": "observe", "available": True},
            {"kind": "observe", "available": True, "scan": True,
             "scan_rank": 0, "heading_degrees": 0},
            {"kind": "observe", "available": True, "scan": True,
             "scan_rank": 1, "heading_degrees": 45},
            {"kind": "approach", "available": True, "exploration": True,
             "exploration_rank": 0, "position": {"x": 0, "y": -3}},
        ],
    }

    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)

    assert decision["action"] == {"kind": "observe", "parameters": {"heading_degrees": 0}}


@pytest.mark.asyncio
async def test_offline_policy_moves_after_one_unproductive_scan_at_a_location():
    provider = OfflinePolicyProvider()
    origin = {"x": 0.0, "y": 0.0}
    context = {
        "perception": {"fox_position": origin, "fox_heading_degrees": -90,
                       "resources": []},
        "motivations": [{"kind": "hydration", "critical": False, "priority": 60,
                         "score": 36, "intensity": 60}],
        "prior_action_results": [{
            "action": {"kind": "observe", "parameters": {"heading_degrees": 45}},
            "status": "succeeded", "result_perception": {"fox_position": origin},
        }],
        "available_actions": [
            {"kind": "observe", "available": True},
            {"kind": "observe", "available": True, "scan": True,
             "scan_rank": 0, "heading_degrees": -180},
            {"kind": "approach", "available": True, "exploration": True,
             "exploration_rank": 0, "position": {"x": 0.0, "y": -3.0}},
        ],
    }
    decision = json.loads((await provider.complete(
        "CONTEXTO:\n" + json.dumps(context)
    )).final_response)
    assert decision["action"] == {
        "kind": "approach", "parameters": {"position": {"x": 0.0, "y": -3.0}},
    }


@pytest.mark.asyncio
async def test_offline_policy_uses_another_critical_need_when_top_resource_is_unavailable():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"fox_position": {"x": 0, "y": 0}, "resources": [
            {"object_id": "food-1", "type": "food", "available": True,
             "distance_m": 5, "quantity": 2},
        ]},
        "motivations": [
            {"kind": "hydration", "critical": True, "priority": 100, "score": 95},
            {"kind": "feeding", "critical": True, "priority": 80, "score": 75},
        ],
        "navigation_step_m": 3,
        "available_actions": [
            {"kind": "observe", "available": True},
            {"kind": "approach", "available": True, "distance_m": 5,
             "required_reach_m": 1.5, "target": {"object_id": "food-1"}},
            {"kind": "eat", "available": False, "reason_code": "out_of_reach",
             "target": {"object_id": "food-1"}},
        ],
    }
    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)
    assert decision["action"] == {"kind": "approach", "parameters": {"target": {"object_id": "food-1"}}}
    assert decision["objective"] == "Atender à necessidade de alimentação"


@pytest.mark.asyncio
async def test_offline_policy_returns_to_a_perceived_resource_from_spatial_memory():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"fox_position": {"x": 30, "y": 20}, "resources": []},
        "motivations": [
            {"kind": "hydration", "critical": True, "priority": 100, "score": 95},
        ],
        "spatial_memory": {"remembered_places_outside_current_perception": [
            {"object_id": "water-remembered", "kind": "water", "stale": True,
             "availability": None, "availability_currently_known": False},
        ]},
        "available_actions": [
            {"kind": "observe", "available": True},
            {"kind": "approach", "available": True, "remembered": True,
             "memory_object_id": "water-remembered", "distance_m": 24,
             "position": {"x": 27, "y": 20}},
        ],
    }
    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)
    assert decision["action"] == {
        "kind": "approach",
        "parameters": {"position": {"x": 27, "y": 20}, "memory_object_id": "water-remembered"},
    }


@pytest.mark.asyncio
async def test_offline_policy_uses_memory_waypoint_when_place_is_currently_visible():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"resources": []},
        "motivations": [
            {"kind": "hydration", "critical": True, "priority": 100, "score": 95},
            {"kind": "feeding", "critical": True, "priority": 80, "score": 75},
        ],
        "spatial_memory": {"remembered_places_outside_current_perception": []},
        "available_actions": [
            {"kind": "rest", "available": True},
            {"kind": "approach", "available": True, "remembered": True,
             "memory_object_id": "food-remembered", "memory_kind": "food", "distance_m": 12,
             "position": {"x": 3, "y": 0}},
        ],
    }
    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)
    assert decision["action"] == {
        "kind": "approach",
        "parameters": {"position": {"x": 3, "y": 0}, "memory_object_id": "food-remembered"},
    }
    assert decision["objective"] == "Atender à necessidade de alimentação"


@pytest.mark.asyncio
async def test_offline_policy_plans_bounded_approach_then_visible_resource_consumption():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"resources": [{"object_id": "water-visible", "type": "water", "available": True}]},
        "motivations": [{"kind": "hydration", "critical": True, "priority": 90,
                         "score": 90, "intensity": 90}],
        "navigation_step_m": 3.0,
        "available_actions": [
            {"kind": "approach", "available": True, "target": {"object_id": "water-visible"},
             "distance_m": 8.0, "required_reach_m": 1.5},
            {"kind": "drink", "available": False, "target": {"object_id": "water-visible"},
             "distance_m": 8.0, "required_reach_m": 1.5, "reason_code": "out_of_reach"},
        ],
    }
    response = await provider.complete("CONTEXTO:\n" + json.dumps(context))
    decision = json.loads(response.final_response)
    assert len(decision["plan"]) == 4
    assert all(step["action"]["kind"] == "approach" for step in decision["plan"][:3])
    assert decision["plan"][-1]["action"] == {
        "kind": "drink", "parameters": {"target": {"object_id": "water-visible"}}
    }
    assert decision["plan"][0]["action"] == decision["action"]


@pytest.mark.asyncio
async def test_offline_policy_rechecks_visible_resource_when_distance_is_unknown():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"resources": [{"object_id": "food-visible", "type": "food",
                                       "available": True, "distance_m": None}]},
        "motivations": [{"kind": "feeding", "critical": True, "priority": 90,
                         "score": 90, "intensity": 90}],
        "available_actions": [
            {"kind": "approach", "available": True, "target": {"object_id": "food-visible"},
             "distance_m": None, "required_reach_m": 1.5},
            {"kind": "eat", "available": False, "target": {"object_id": "food-visible"},
             "distance_m": None, "required_reach_m": 1.5, "reason_code": "out_of_reach"},
        ],
    }
    response = await provider.complete("CONTEXTO:\n" + json.dumps(context))
    decision = json.loads(response.final_response)
    assert decision["action"] == {"kind": "approach", "parameters": {"target": {"object_id": "food-visible"}}}
    assert decision["plan"] == [{"action": decision["action"]}]


@pytest.mark.asyncio
async def test_resume_requires_explicit_existing_session_and_absolute_db_path(tmp_path: Path):
    with pytest.raises(ValueError, match="explicit session_id"):
        await PersistentWorld3DRuntime.resume(tmp_path / "db.sqlite", " ")
    with pytest.raises(ValueError, match="absolute SQLite"):
        await PersistentWorld3DRuntime.create("relative.sqlite", scenario_path=DEFAULT_SCENARIO)


@pytest.mark.asyncio
async def test_run_enforces_integer_cycle_count_and_hard_cap(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "bounded.sqlite3")
    with pytest.raises(ValueError, match="integer between 1 and 10000"):
        await runtime.run(cycles=10_001, timeout_seconds=1)
    with pytest.raises(ValueError, match="integer between 1 and 10000"):
        await runtime.run(cycles=1.5, timeout_seconds=1)
    await runtime.close()


@pytest.mark.asyncio
async def test_remembered_resource_approach_stops_in_reach_and_keeps_resource_visible(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "memory-approach.sqlite3")
    try:
        world = runtime.world
        source = world._objects["food-berries-01"]
        fox = world._objects["fox-01"]
        remembered = source.interaction_position
        start = fox.position.model_copy(update={"x": remembered.x - 4.0, "y": remembered.y})
        world._objects["fox-01"] = fox.model_copy(update={
            "position": start, "heading_degrees": 0,
        }, deep=True)
        destination = world.remembered_approach_waypoint(start, remembered)
        assert destination is not None
        result = world.execute({
            "kind": "approach",
            "parameters": {"position": destination.model_dump(),
                           "memory_object_id": source.object_id},
        }, known_destinations={source.object_id: remembered})
        assert result.state is not None
        assert result.state.fox_heading_degrees == pytest.approx(0)
        assert source.object_id in {
            item.object_ref.object_id for item in result.state.visible_objects
        }
        eat = next(item for item in world.available_actions()
                   if item.kind == "eat" and item.target is not None
                   and item.target.object_id == source.object_id)
        assert eat.available is True
        assert eat.distance_m == pytest.approx(world.interaction_reach_m - 0.01)
    finally:
        await runtime.close()
