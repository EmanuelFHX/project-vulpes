import asyncio
import json
from pathlib import Path
from unittest.mock import AsyncMock
from types import SimpleNamespace

import pytest
from uuid import uuid4

from app.experiments.persistent_world3d import DEFAULT_SCENARIO, PersistentWorld3DRuntime
from app.memory.sqlite_store import MemoryStoreError
from app.live.events import LiveEventHub
from app.providers.offline_policy import OfflinePolicyProvider
from app.schemas.contracts import ModelFinalResponse
from app.simulation.biology_v2 import BiologyStateV2
from app.schemas.contracts import WorldPosition
from app.perception.sensor import distance_between


@pytest.mark.parametrize(("strategy", "target_id", "expected_action"), [
    ("explore", None, "approach"),
    ("observe", None, "observe"),
    ("investigate", "rock-01", "inspect"),
    ("seek_water", "water-01", "drink"),
    ("seek_food", "food-01", "eat"),
    ("return_known", "known-place", "approach"),
    ("rest", None, "rest"),
    ("reconsider", None, "observe"),
])
def test_high_level_strategies_resolve_only_to_authorized_options(strategy, target_id, expected_action):
    from app.cognition.models import CognitiveDecision
    from app.cognition.orchestrator import _resolve_high_level_decision

    options = [
        {"kind": "observe", "heading_degrees": 0, "scan": True, "scan_rank": 0, "available": True},
        {"kind": "inspect", "target": {"object_id": "rock-01"}, "available": True},
        {"kind": "drink", "target": {"object_id": "water-01"}, "available": True},
        {"kind": "eat", "target": {"object_id": "food-01"}, "available": True},
        {"kind": "approach", "position": {"x": 2.0, "y": 1.0},
         "memory_object_id": "known-place", "remembered": True, "available": True},
        {"kind": "rest", "available": True},
        {"kind": "approach", "position": {"x": 3.0, "y": 0.0},
         "exploration": True, "exploration_rank": 0,
         "exploration_direction_degrees": 0, "available": True},
    ]
    decision = CognitiveDecision(strategy=strategy, target_id=target_id)
    resolved, plan = _resolve_high_level_decision(
        decision, options=options, tick=0, provider_id="offline-test",
        cycle_id=uuid4(), goal_kind=None, fox_heading_degrees=0,
        visible_resources=[
            {"object_id": "water-01", "type": "water", "available": True},
            {"object_id": "food-01", "type": "food", "available": True},
        ],
    )
    assert resolved.action.kind == expected_action
    if strategy == "explore":
        assert plan is not None and plan.max_actions == 3
    elif strategy == "rest":
        assert plan is not None and plan.max_actions == 8
        assert all(step.action == "rest" for step in plan.actions)
        assert "critical_goal_changed" in plan.actions[0].interruption_criteria
    else:
        assert plan is None


def test_high_level_strategy_cannot_invent_a_target():
    from app.cognition.models import CognitiveDecision
    from app.cognition.orchestrator import StrategicPlanValidationError, _resolve_high_level_decision

    with pytest.raises(StrategicPlanValidationError, match="strategy-has-no-authorized-action"):
        _resolve_high_level_decision(
            CognitiveDecision(strategy="investigate", target_id="hidden-target"),
            options=[], tick=0, provider_id="offline-test", cycle_id=uuid4(),
            goal_kind=None, fox_heading_degrees=0, visible_resources=[],
        )


def test_explicit_observation_direction_is_not_silently_replaced():
    from app.cognition.models import CognitiveDecision
    from app.cognition.orchestrator import StrategicPlanValidationError, _resolve_high_level_decision

    with pytest.raises(StrategicPlanValidationError, match="observation-direction-not-authorized"):
        _resolve_high_level_decision(
            CognitiveDecision(strategy="observe", direction_degrees=91),
            options=[{"kind": "observe", "heading_degrees": 0, "scan": True, "available": True}],
            tick=0, provider_id="offline-test", cycle_id=uuid4(),
            goal_kind=None, fox_heading_degrees=0, visible_resources=[],
        )


@pytest.mark.asyncio
async def test_real_ecosystem_has_no_functional_object_in_sensor_range_at_operation_position(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "perception-range.sqlite3")
    try:
        fox = runtime.world._objects["fox-01"]
        fox.position = WorldPosition(x=0, y=-3)
        fox.heading_degrees = -135
        perception = runtime.world.perceive()
        distances = [
            distance_between(fox.position, item.interaction_position or item.position)
            for object_id, item in runtime.world._objects.items()
            if object_id != "fox-01"
        ]
        assert perception.visible_objects == []
        assert min(distances) > runtime.world.sensor_max_distance_m
    finally:
        await runtime.close()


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


def test_configurable_existence_speed_matches_requested_virtual_day_scale():
    from app.experiments.persistent_world3d import SIMULATION_SPEED_RATES

    expected_real_seconds_per_day = {0.5: 14_400, 1.0: 7_200, 2.0: 3_600, 5.0: 1_440, 10.0: 720}
    for speed, virtual_seconds_per_real_second in SIMULATION_SPEED_RATES.items():
        assert 86_400 / virtual_seconds_per_real_second == expected_real_seconds_per_day[speed]


@pytest.mark.asyncio
async def test_presentation_mode_event_is_published_only_when_value_changes(tmp_path: Path):
    published: list[tuple[str, dict[str, object]]] = []
    runtime = await PersistentWorld3DRuntime.create(
        tmp_path / "presentation-mode-change.sqlite3",
        event_publisher=lambda _session, kind, payload: published.append((kind, payload)),
    )
    try:
        runtime.update_presentation(presentation_mode="live")
        runtime.update_presentation(presentation_mode="accelerated")
        runtime.update_presentation(presentation_mode="accelerated")
        mode_events = [payload for kind, payload in published if kind == "presentation.mode"]
        assert mode_events == [{"mode": "accelerated"}]
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_runtime_rejects_boolean_as_simulation_speed(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "invalid-speed.sqlite3")
    try:
        with pytest.raises(ValueError, match="simulation_speed"):
            await runtime.run(cycles=1, timeout_seconds=1, simulation_speed=True)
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
        # Regressão do formato emitido na terceira operação real: etapa espelhando
        # o objeto action diretamente, sem envelope aninhado.
        "plan": [{**first, "preconditions": ["observação permitida"]},
                 {**second, "preconditions": ["agente ativo"]}],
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
async def test_continuous_rest_commits_minute_intervals_and_resumes_without_new_actions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    import app.cognition.orchestrator as orchestrator_module

    monkeypatch.setattr(orchestrator_module, "CONTINUOUS_REST_DURATION_US", 240_000_000)
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "persistent-rest-plan.sqlite3")
    runtime.world._biology_v2 = BiologyStateV2(**(runtime.world._biology_v2.to_dict() | {"energy": 20.0}))
    decision = ModelFinalResponse(final_response=json.dumps({
        "strategy": "rest", "objective": "Recuperar energia",
        "declared_intention": "Quero descansar até recuperar forças.",
        "operational_rationale": "Pausa solicitada pela estratégia.",
    }))
    provider = SimpleNamespace(provider_id="test.rest", complete=AsyncMock(return_value=decision))
    runtime.orchestrator.provider = provider
    resumed = None
    progress_events = 0

    def pause_after_two_rest_commits(session_id: str, event_type: str, payload: dict[str, object]) -> None:
        nonlocal progress_events
        if event_type == "activity.progress":
            progress_events += 1
            if progress_events == 2:
                runtime._stop.set()

    runtime.event_publisher = pause_after_two_rest_commits
    runtime.orchestrator.event_publisher = pause_after_two_rest_commits
    try:
        first = await runtime.run(cycles=1, timeout_seconds=10, simulation_speed=10)
        plan = first["snapshot"]["strategic_plan"]
        assert plan is not None and plan["status"] == "active" and plan["index"] == 0
        assert len(plan["actions"]) == 1 and plan["declared_intention"] == "Quero descansar até recuperar forças."
        assert first["snapshot"]["active_activity"]["elapsed_simulation_microseconds"] == 120_000_000
        assert first["snapshot"]["simulation_time"]["elapsed_simulation_microseconds"] == 120_000_000
        assert first["cycles_completed"] == 1
        budget_before_resume = await runtime.memory.persistent_cycle_budget()
        energy_after_pause = runtime.world._biology_v2.energy
        session_id = runtime.session_id
        await runtime.close()
        resumed = await PersistentWorld3DRuntime.resume(tmp_path / "persistent-rest-plan.sqlite3", session_id)
        resumed_provider = SimpleNamespace(
            provider_id="test.no-reinference",
            complete=AsyncMock(side_effect=AssertionError("provider called during active rest plan")),
        )
        resumed.orchestrator.provider = resumed_provider
        followup = await resumed.run(cycles=1, timeout_seconds=5, simulation_speed=10)
        assert followup["snapshot"]["strategic_plan"]["status"] == "completed"
        assert followup["snapshot"]["simulation_time"]["elapsed_simulation_microseconds"] == 240_000_000
        assert followup["snapshot"]["biology"]["energy"] > energy_after_pause
        assert await resumed.memory.persistent_cycle_budget() == budget_before_resume
        events = await resumed.memory.recent_existence_lifecycle_events(limit=10)
        rest_steps = [event for event in events if event["kind"] == "rest_progress"]
        assert len(rest_steps) == 4
        assert all(event["duration_us"] <= 60_000_000 for event in rest_steps)
        assert provider.complete.await_count == 1 and resumed_provider.complete.await_count == 0
        explore = ModelFinalResponse(final_response=json.dumps({
            "strategy": "explore", "objective": "Conhecer uma nova região",
            "declared_intention": "Quero seguir explorando.",
        }))
        resumed_provider.complete.side_effect = None
        resumed_provider.complete.return_value = explore
        position_before = followup["snapshot"]["fox_position"]
        movement = await resumed.run(cycles=1, timeout_seconds=5, simulation_speed=10)
        assert movement["last_cycle_completed"]["action_kind"] == "approach"
        assert movement["snapshot"]["fox_position"] != position_before
    finally:
        if resumed is not None:
            await resumed.close()
        else:
            await runtime.close()


@pytest.mark.asyncio
async def test_passive_rest_acceleration_is_temporary_and_finishes_at_energy_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
):
    import app.cognition.orchestrator as orchestrator_module

    monkeypatch.setattr(orchestrator_module, "CONTINUOUS_REST_DURATION_US", 8 * 60 * 60 * 1_000_000)
    events: list[tuple[str, dict[str, object]]] = []
    runtime = await PersistentWorld3DRuntime.create(
        tmp_path / "rest-acceleration.sqlite3",
        event_publisher=lambda _session, kind, payload: events.append((kind, payload)),
    )
    runtime.world._biology_v2 = BiologyStateV2(
        **(runtime.world._biology_v2.to_dict() | {"energy": 79.95})
    )
    decision = ModelFinalResponse(final_response=json.dumps({
        "strategy": "rest", "objective": "Recuperar energia",
        "declared_intention": "Quero repousar até recuperar energia suficiente.",
    }))
    provider = SimpleNamespace(provider_id="test.rest-acceleration", complete=AsyncMock(return_value=decision))
    runtime.orchestrator.provider = provider
    try:
        result = await runtime.run(
            cycles=1, timeout_seconds=5, simulation_speed=1.0,
            passive_activity_acceleration=True,
        )
        snapshot = result["snapshot"]
        assert snapshot["strategic_plan"]["status"] == "completed"
        assert snapshot["biology"]["energy"] >= 80.0
        assert snapshot["simulation_time"]["elapsed_simulation_microseconds"] < 60_000_000
        assert provider.complete.await_count == 1
        time_scales = [payload for kind, payload in events if kind == "presentation.time_scale"]
        assert any(item["simulation_speed"] == 10.0 and item["passive_activity_active"] for item in time_scales)
        assert time_scales[-1]["simulation_speed"] == 1.0
        assert time_scales[-1]["selected_simulation_speed"] == 1.0
    finally:
        await runtime.close()


def test_rest_physiology_is_invariant_to_sixty_second_subdivision():
    from app.simulation.biology_v2 import BiologyActionV2, apply_action_v2

    initial = BiologyStateV2(health=40, energy=63, hunger=89.9, thirst=89.8)
    whole = apply_action_v2(initial, BiologyActionV2("single-rest", "rest", 1), 3_600_000_000)
    divided_state = initial
    for index in range(60):
        divided_state = apply_action_v2(
            divided_state, BiologyActionV2(f"rest-{index}", "rest", index + 1), 60_000_000,
        ).state_after
    for field in ("health", "energy", "hunger", "thirst"):
        assert getattr(divided_state, field) == pytest.approx(getattr(whole.state_after, field), abs=1e-9)
    assert divided_state.critical_duration_us == whole.state_after.critical_duration_us


def test_plan_step_flat_provider_shape_normalizes_but_keeps_strict_validation():
    from pydantic import ValidationError

    from app.cognition.models import ProposedPlanStep

    flat = ProposedPlanStep.model_validate({"kind": "observe", "parameters": {"heading_degrees": -45}})
    nested = ProposedPlanStep.model_validate({"action": {"kind": "observe", "parameters": {"heading_degrees": -45}}})
    assert flat.action == nested.action
    with pytest.raises(ValidationError):
        ProposedPlanStep.model_validate({"kind": "observe", "parameters": {}, "unexpected": True})
    with pytest.raises(ValidationError):
        ProposedPlanStep.model_validate({
            "kind": "observe", "parameters": {}, "action": {"kind": "wait", "parameters": {}}
        })


@pytest.mark.parametrize(("kind", "parameters"), [
    ("observe", {"heading_degrees": 0}),
    ("inspect", {"target": {"object_id": "perceived-object"}}),
    ("approach", {"position": {"x": 3, "y": 0}}),
    ("wait", {"ticks": 1}),
    ("drink", {"target": {"object_id": "perceived-water"}}),
    ("eat", {"target": {"object_id": "perceived-food"}}),
    ("rest", {"ticks": 1}),
])
def test_flat_plan_steps_cover_supported_actions_and_still_require_authorized_options(kind, parameters):
    from app.cognition.models import ProposedPlanStep
    from app.cognition.orchestrator import _decision_action_is_available
    from app.schemas.contracts import ACTION_REQUEST_ADAPTER

    step = ProposedPlanStep.model_validate({"kind": kind, "parameters": parameters})
    ACTION_REQUEST_ADAPTER.validate_python({"kind": step.action.kind, "parameters": step.action.parameters})
    available = {"available": True, "kind": kind, **parameters}
    assert _decision_action_is_available(kind, parameters, [available])
    assert not _decision_action_is_available(kind, parameters, [])


@pytest.mark.parametrize(("failure", "expected_code"), [
    ("first_step", "plan-first-step-mismatch"),
    ("unauthorized_future", "plan-step-not-authorized"),
    ("unobserved_resource", "plan-resource-not-observed"),
])
def test_strategic_plan_rejections_keep_specific_safe_reason_code(failure, expected_code):
    from uuid import uuid4

    from app.cognition.models import CognitiveDecision
    from app.cognition.orchestrator import StrategicPlanValidationError, _build_strategic_plan

    observe_zero = {"kind": "observe", "parameters": {"heading_degrees": 0}}
    observe_45 = {"kind": "observe", "parameters": {"heading_degrees": 45}}
    drink = {"kind": "drink", "parameters": {"target": {"object_id": "perceived-water"}}}
    options = [
        {"available": True, "kind": "observe", "target": None, "position": None,
         "memory_object_id": None, "heading_degrees": 0},
        {"available": True, "kind": "observe", "target": None, "position": None,
         "memory_object_id": None, "heading_degrees": 45},
    ]
    visible_resources = []
    if failure == "first_step":
        action, steps = observe_zero, [observe_45]
    elif failure == "unauthorized_future":
        action, steps = observe_zero, [observe_zero, observe_45]
        options = options[:1]
    else:
        action, steps = drink, [drink]
        options = [{"available": True, "kind": "drink", "target": {"object_id": "perceived-water"},
                    "position": None, "memory_object_id": None, "heading_degrees": None}]

    decision = CognitiveDecision(
        objective="Explorar a percepção atual", action=action,
        operational_rationale="A decisão considera as informações disponíveis.", plan=steps,
    )
    with pytest.raises(StrategicPlanValidationError) as error:
        _build_strategic_plan(
            decision, tick=1, options=options, provider_id="mock", cycle_id=uuid4(),
            goal_kind=None, visible_resources=visible_resources,
        )
    assert str(error.value) == expected_code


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
async def test_high_level_exploration_executes_bounded_steps_and_discovers_visible_entity(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "strategic-exploration.sqlite3")
    calls = []

    class StrategicProvider:
        provider_id = "offline.strategic-exploration"

        async def complete(self, prompt: str):
            context = json.loads(prompt.partition("CONTEXTO:")[2].lstrip())
            calls.append(context)
            if len(calls) == 1:
                assert context["perception"]["visible_objects"] == []
                assert "food-berries-01" not in prompt
                assert 0 in context["exploration_directions_degrees"]
                payload = {"strategy": "explore", "direction_degrees": 0,
                           "declared_intention": "Quero conhecer melhor o entorno."}
            else:
                assert any(item["object_ref"]["object_id"] == "food-berries-01"
                           for item in context["perception"]["visible_objects"])
                payload = {"strategy": "observe", "direction_degrees": 0,
                           "declared_intention": "Quero observar o que percebi."}
            return ModelFinalResponse(final_response=json.dumps(payload))

    runtime.orchestrator.provider = StrategicProvider()
    try:
        first_three = await runtime.run(cycles=3, timeout_seconds=15)
        assert first_three["cycles_completed"] == 3
        assert len(calls) == 1
        cycles = await runtime.memory.list_cognitive_cycles(limit=3, session_id=runtime.session_id)
        assert [cycle.action_kind for cycle in cycles] == ["approach"] * 3
        assert first_three["snapshot"]["fox_position"]["x"] >= 8.9
        assert any(item["object_id"] == "food-berries-01"
                   for item in first_three["snapshot"]["spatial"]["known_places"])

        fourth = await runtime.run(cycles=1, timeout_seconds=15)
        assert fourth["cycles_completed"] == 1
        assert len(calls) == 2
        assert fourth["last_cycle_completed"]["action_kind"] == "observe"
        assert fourth["last_cycle_completed"]["declared_intention"] == "Quero observar o que percebi."
        plan = await runtime.memory.current_strategic_plan()
        assert plan["provenance"]["strategy"] == "explore"
        assert plan["actions_executed"] == 3
    finally:
        await runtime.close()


@pytest.mark.asyncio
async def test_invalid_strategic_direction_persists_bounded_diagnostics_without_action(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "invalid-strategy.sqlite3")
    runtime.orchestrator.execute_fallback_on_error = False

    class InvalidStrategyProvider:
        provider_id = "offline.invalid-strategy"
        operation_id = "offline-operation-fixture"
        last_sanitized_final_response_excerpt = '{"strategy":"explore","direction_degrees":91}'
        last_finish_reason = "stop"
        last_token_usage = {"prompt_tokens": 10, "completion_tokens": 8, "total_tokens": 18}

        async def complete(self, prompt: str):
            return ModelFinalResponse(final_response=json.dumps({
                "strategy": "explore", "direction_degrees": 91,
            }))

    runtime.orchestrator.provider = InvalidStrategyProvider()
    try:
        before = await runtime.snapshot()
        result = await runtime.run(cycles=1, timeout_seconds=10)
        cycle = result["last_cycle_completed"]
        assert cycle["status"] == "invalid_response"
        assert cycle["action_kind"] is None
        assert result["snapshot"]["tick"] == before["tick"]
        diagnostics = cycle["decision_diagnostics"]
        assert diagnostics["contract_version"] == "strategic-choice-v1"
        assert diagnostics["prompt_version"] == "persistent-world-strategy-v3"
        assert diagnostics["operation_id"] == "offline-operation-fixture"
        assert diagnostics["rule_violated"] == "exploration-direction-not-authorized"
        assert diagnostics["rejected_decision"]["direction_degrees"] == 91
        assert diagnostics["authorized_options"]
        assert "food-berries-01" not in json.dumps(diagnostics["authorized_options"])
        assert diagnostics["sanitized_final_response"]
    finally:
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
    database = tmp_path / "invalid-plan.sqlite3"
    runtime = await PersistentWorld3DRuntime.create(database)
    initial_tick = runtime.world.perceive().tick
    observe = {"kind": "observe", "parameters": {}}
    hidden_approach = {"kind": "approach", "parameters": {"target": {"object_id": "hidden"}}}
    response = ModelFinalResponse(final_response=json.dumps({
        "objective": "Proposta inválida", "action": observe,
        "operational_rationale": "A segunda etapa usa alvo não perceptível.",
        "hypothesis": None,
        "plan": [observe, hidden_approach],
    }))
    provider = SimpleNamespace(provider_id="test.invalid-plan", complete=AsyncMock(return_value=response))
    runtime.orchestrator.provider = provider

    result = await runtime.run(cycles=1, timeout_seconds=10)
    assert result["last_cycle_completed"]["status"] == "invalid_response"
    assert result["last_cycle_completed"]["result_error"] == (
        "Uma etapa do plano não estava autorizada pela percepção atual; nenhuma ação foi executada."
    )
    assert result["last_cycle_completed"]["validation_reason_code"] == "plan-step-not-authorized"
    assert result["last_cycle_completed"]["action_kind"] is None
    assert result["snapshot"]["tick"] == initial_tick
    assert result["snapshot"]["strategic_plan"] is None
    session_id = runtime.session_id
    await runtime.close()
    resumed = await PersistentWorld3DRuntime.resume(database, session_id)
    assert (await resumed.snapshot())["last_cycle_completed"]["validation_reason_code"] == "plan-step-not-authorized"
    await resumed.close()


@pytest.mark.asyncio
async def test_plan_rejection_diagnostics_do_not_leak_to_next_cycle_through_provider_proxy(tmp_path: Path):
    runtime = await PersistentWorld3DRuntime.create(tmp_path / "provider-diagnostics.sqlite3")
    observe = {"kind": "observe", "parameters": {"heading_degrees": 0}}
    invalid = ModelFinalResponse(final_response=json.dumps({
        "objective": "Explorar o entorno", "action": observe,
        "operational_rationale": "A etapa seguinte excede a percepção atual.",
        "plan": [observe, {"kind": "approach", "parameters": {"target": {"object_id": "hidden"}}}],
    }))
    valid = ModelFinalResponse(final_response=json.dumps({
        "objective": "Observar outra direção", "action": {"kind": "observe", "parameters": {"heading_degrees": 45}},
        "operational_rationale": "A direção atual pode mostrar outra parte do entorno.",
    }))

    class ProviderProxy:
        provider_id = "test.provider-proxy"

        def __init__(self):
            self._provider = SimpleNamespace(last_validation_error_type=None, last_validation_fields=[])
            self.responses = iter([invalid, valid])

        def __getattr__(self, name):
            return getattr(self._provider, name, None)

        def bind_cycle(self, _cycle_id):
            self._provider.last_validation_error_type = None
            self._provider.last_validation_fields = []

        async def complete(self, _prompt):
            return next(self.responses)

        async def mark_decision_invalid(self, **_kwargs):
            return None

    runtime.orchestrator.provider = ProviderProxy()
    result = await runtime.run(cycles=2, timeout_seconds=10)
    cycles = await runtime.memory.list_cognitive_cycles(limit=2, session_id=runtime.session_id)
    latest = next(item for item in cycles if item.status == "completed")
    assert result["last_cycle_completed"]["result_status"] == "succeeded"
    assert latest.validation_error_type is None
    assert latest.validation_reason_code is None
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
async def test_offline_policy_uses_continuous_rest_strategy_for_v3():
    provider = OfflinePolicyProvider()
    context = {
        "perception": {"biology": {"energy": 0, "life_contract_version": 1}, "resources": []},
        "motivations": [{"kind": "rest", "critical": True, "priority": 50,
                         "score": 50, "intensity": 100}],
        "available_actions": [{"kind": "rest", "available": True}],
    }
    decision = json.loads((await provider.complete("CONTEXTO:\n" + json.dumps(context))).final_response)
    assert decision["strategy"] == "rest"
    assert "action" not in decision and "plan" not in decision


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
