from __future__ import annotations

import json
from uuid import uuid4
from uuid import UUID

import pytest

from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.experiments.live_demo import LiveDemoService
from app.live.events import LiveEventHub
from app.memory.sqlite_store import SQLiteMemoryStore
from app.memory.sqlite_store import InvalidMemoryRecord, MemoryStoreError
from app.schemas.contracts import ModelFinalResponse
from app.schemas.contracts import ActionExecutionResult, ActionStatus
from app.simulation.world import create_experimental_clearing
from app.simulation.world import create_biological_clearing
from app.simulation.biology_v2 import BiologyConfigV2
from app.simulation.world import SimulationWorld


class _WaitProvider:
    async def complete(self, _prompt: str) -> ModelFinalResponse:
        return ModelFinalResponse(final_response=json.dumps({
            "objective": "wait mock",
            "action": {"kind": "wait", "parameters": {"ticks": 2}},
            "operational_rationale": "decisão fixa mock",
            "hypothesis": None,
        }))


class _SequenceProvider:
    def __init__(self, actions: list[dict]) -> None:
        self.actions = iter(actions)

    async def complete(self, _prompt: str) -> ModelFinalResponse:
        action = next(self.actions)
        return ModelFinalResponse(final_response=json.dumps({
            "objective": "ação biológica mock", "action": action,
            "operational_rationale": "sequência local fixa", "hypothesis": None,
        }))


def _biology_v2_clearing() -> SimulationWorld:
    historical = create_biological_clearing()
    objects = [item for item in historical.internal_snapshot().objects
               if item.object_id in {"fox-01", "water-01"}]
    return SimulationWorld(
        objects,
        biology_v2=BiologyConfigV2(),
        environment_id="biological-clearing-v2-test",
    )


@pytest.mark.asyncio
async def test_clock_commits_once_with_action_and_survives_store_reopen(tmp_path) -> None:
    path = tmp_path / "clock-session.sqlite3"
    store = await SQLiteMemoryStore.open(path, agent_id="clock-test", session_id="session-clock-1")
    settings = Settings(
        _env_file=None, simulation_start_time="23:59",
        simulation_wait_seconds_per_tick=31,
    )
    runtime = CognitiveOrchestrator(create_experimental_clearing(), store, _WaitProvider(), settings)

    cycle = await runtime.run_manual(idempotency_key="wait-once")
    assert cycle.status == "completed"
    assert cycle.result_status == "succeeded"
    assert cycle.simulation_time["day"] == 2, cycle.simulation_time
    assert cycle.simulation_time["time_of_day_microseconds"] == 2_000_000
    assert cycle.simulation_time["elapsed_simulation_microseconds"] == 62_000_000
    assert cycle.simulation_time["revision"] == 1
    assert cycle.perception_tick == 0
    assert cycle.result_perception.tick == 2

    repeated = await runtime.run_manual(idempotency_key="wait-once")
    assert repeated.cycle_id == cycle.cycle_id
    state = await store.simulation_clock_state()
    assert state["revision"] == 1
    assert state["elapsed_simulation_microseconds"] == 62_000_000
    reopened = await SQLiteMemoryStore.open(path, agent_id="clock-test", session_id="session-clock-1")
    persisted = await reopened.simulation_clock_state()
    assert persisted["revision"] == 1
    assert persisted["day"] == 2
    assert persisted["time_of_day_microseconds"] == 2_000_000
    await reopened.close()
    await store.close()


@pytest.mark.asyncio
async def test_world_checkpoint_restores_tick_and_clock_on_explicit_session_resume(tmp_path) -> None:
    path = tmp_path / "world-resume.sqlite3"
    session_id = "world-resume-session"
    settings = Settings(_env_file=None)
    store = await SQLiteMemoryStore.open(path, agent_id="resume-fox", session_id=session_id)
    runtime = CognitiveOrchestrator(create_experimental_clearing(), store, _WaitProvider(), settings)
    completed = await runtime.run_manual()
    expected_tick = completed.result_perception.tick
    expected_clock = await store.simulation_clock_state()
    await store.close()

    reopened = await SQLiteMemoryStore.open(
        path, agent_id="resume-fox", session_id=session_id, resume_session=True,
    )
    resumed = CognitiveOrchestrator(
        create_experimental_clearing(), reopened, _WaitProvider(), settings,
    )
    await resumed._ensure_simulation_clock()
    assert resumed.world.perceive().tick == expected_tick
    assert (await reopened.simulation_clock_state())["revision"] == expected_clock["revision"]
    assert resumed.world.checkpoint_payload()["event_sequence"] > 0
    await reopened.close()


@pytest.mark.asyncio
async def test_resume_of_clocked_history_without_world_checkpoint_fails_closed(tmp_path) -> None:
    from app.simulation.clock import SimulationClock

    path = tmp_path / "legacy-no-world-checkpoint.sqlite3"
    session_id = "legacy-no-world-checkpoint"
    store = await SQLiteMemoryStore.open(path, agent_id="legacy-fox", session_id=session_id)
    await store.initialize_simulation_clock(SimulationClock.from_hhmm(
        session_id=session_id, environment_id="clearing-v1",
    ))
    await store.close()

    with pytest.raises(MemoryStoreError, match="no durable world checkpoint"):
        await SQLiteMemoryStore.open(
            path, agent_id="legacy-fox", session_id=session_id, resume_session=True,
        )


@pytest.mark.asyncio
async def test_finalized_cycle_replay_is_idempotent_only_for_identical_result(tmp_path) -> None:
    store = await SQLiteMemoryStore.open(tmp_path / "clock-idempotency.sqlite3")
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, _WaitProvider(), Settings(_env_file=None),
    )
    original_commit = store.record_action_result
    committed: dict = {}

    async def capture(result, **kwargs):
        committed.update(result=result, kwargs=kwargs)
        return await original_commit(result, **kwargs)

    store.record_action_result = capture
    await runtime.run_manual()
    assert await original_commit(committed["result"], **committed["kwargs"]) == 0
    altered = committed["result"].model_copy(update={"action_id": uuid4()})
    with pytest.raises(InvalidMemoryRecord, match="conflicts"):
        await original_commit(altered, **committed["kwargs"])
    assert (await store.simulation_clock_state())["revision"] == 1
    await store.close()


@pytest.mark.asyncio
async def test_attempted_failed_action_advances_clock_without_biological_effects(tmp_path, monkeypatch) -> None:
    store = await SQLiteMemoryStore.open(tmp_path / "failed-clock.sqlite3")
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, _WaitProvider(), Settings(_env_file=None),
    )

    def fail_after_attempt(action_request, **_kwargs):
        return ActionExecutionResult(
            action_id=UUID(str(action_request["id"])), status=ActionStatus.FAILED,
            error="mock execution failure", state=runtime.world.perceive(),
        )

    monkeypatch.setattr(runtime.world, "execute", fail_after_attempt)
    cycle = await runtime.run_manual()
    assert cycle.result_status == "failed"
    assert cycle.simulation_time["last_action_duration_microseconds"] == 120_000_000
    assert (await store.simulation_clock_state())["revision"] == 1
    assert runtime.world.tick == cycle.result_perception.tick == cycle.perception_tick
    await store.close()


@pytest.mark.asyncio
async def test_historical_clockless_session_keeps_failed_action_without_creating_clock(tmp_path, monkeypatch) -> None:
    path = tmp_path / "historical-failed-clock.sqlite3"
    original = await SQLiteMemoryStore.open(path, session_id="historical-clockless")
    store = await SQLiteMemoryStore.open(path, session_id="historical-clockless")
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, _WaitProvider(), Settings(_env_file=None),
    )

    def fail_after_attempt(action_request, **_kwargs):
        return ActionExecutionResult(
            action_id=UUID(str(action_request["id"])), status=ActionStatus.FAILED,
            error="mock execution failure", state=runtime.world.perceive(),
        )

    monkeypatch.setattr(runtime.world, "execute", fail_after_attempt)
    cycle = await runtime.run_manual()
    assert cycle.result_status == "failed" and cycle.simulation_time is None
    assert await store.simulation_clock_state() is None
    await store.close()
    await original.close()


@pytest.mark.asyncio
async def test_finalized_inspection_replay_checks_discoveries(tmp_path) -> None:
    store = await SQLiteMemoryStore.open(tmp_path / "discovery-idempotency.sqlite3")
    provider = _SequenceProvider([
        {"kind": "approach", "parameters": {"target": {"object_id": "stone-01"}}},
        {"kind": "inspect", "parameters": {"target": {"object_id": "stone-01"}}},
    ])
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, provider, Settings(_env_file=None),
    )
    original_commit = store.record_action_result
    committed: dict = {}

    async def capture(result, **kwargs):
        committed.update(result=result, kwargs=kwargs)
        return await original_commit(result, **kwargs)

    store.record_action_result = capture
    cycles = await runtime.run_limited(2)
    cycle = cycles[-1]
    assert cycle.result_status == "succeeded" and cycle.discoveries, cycle.model_dump(mode="json")
    altered = committed["result"].model_copy(update={"discoveries": []})
    with pytest.raises(InvalidMemoryRecord, match="discoveries"):
        await original_commit(altered, **committed["kwargs"])
    assert (await store.simulation_clock_state())["revision"] == 2
    await store.close()


@pytest.mark.asyncio
async def test_existing_session_without_clock_is_not_silently_upgraded(tmp_path) -> None:
    path = tmp_path / "historical-session.sqlite3"
    first = await SQLiteMemoryStore.open(path, agent_id="clock-test", session_id="historical-1")
    historical = await SQLiteMemoryStore.open(path, agent_id="clock-test", session_id="historical-1")
    from app.simulation.clock import SimulationClock

    proposal = SimulationClock.from_hhmm(
        session_id="historical-1", environment_id="clearing-demo-v1",
    )
    assert await historical.initialize_simulation_clock(proposal) is None
    assert await historical.simulation_clock_state() is None
    await historical.close()
    await first.close()


@pytest.mark.asyncio
async def test_biological_action_time_commits_with_existing_biology_transition(tmp_path) -> None:
    store = await SQLiteMemoryStore.open(tmp_path / "biology-clock.sqlite3")
    provider = _SequenceProvider([
        {"kind": "approach", "parameters": {"target": {"object_id": "water-01"}}},
        {"kind": "drink", "parameters": {"target": {"object_id": "water-01"}}},
    ])
    runtime = CognitiveOrchestrator(
        create_biological_clearing(), store, provider,
        Settings(_env_file=None, cognition_max_cycles=2),
    )

    cycles = await runtime.run_limited(2)
    assert [cycle.action_kind for cycle in cycles] == ["approach", "drink"]
    assert cycles[1].result_status == "succeeded"
    assert cycles[1].biological_transition is not None
    assert cycles[1].simulation_time["revision"] == 2
    assert cycles[1].simulation_time["last_action_duration_microseconds"] == 30_000_000
    assert (await store.simulation_clock_state())["revision"] == 2
    await store.close()


@pytest.mark.asyncio
async def test_v2_physiology_commits_with_authoritative_action_clock_and_checkpoint(tmp_path) -> None:
    store = await SQLiteMemoryStore.open(tmp_path / "biology-v2-clock.sqlite3")
    runtime = CognitiveOrchestrator(
        _biology_v2_clearing(), store, _WaitProvider(),
        Settings(_env_file=None, simulation_wait_seconds_per_tick=31),
    )

    cycle = await runtime.run_manual()

    assert cycle.result_status == "succeeded"
    assert cycle.simulation_time["revision"] == 1
    assert cycle.simulation_time["last_action_duration_microseconds"] == 62_000_000
    transition = cycle.biological_transition
    assert transition is not None and transition["contract_version"] == 2
    assert transition["duration_us"] == cycle.simulation_time["last_action_duration_microseconds"]
    assert transition["state_after"]["transition_sequence"] == 1
    assert cycle.result_perception.biology["version"] == 2
    assert (await store.simulation_clock_state())["revision"] == 1
    checkpoint = await store.load_world_checkpoint(
        runtime.world.environment_id, runtime.world.content_fingerprint(),
    )
    assert checkpoint["payload"]["version"] == 2
    assert checkpoint["payload"]["biology"]["last_action_id"] == transition["action_id"]
    await store.close()


@pytest.mark.asyncio
async def test_v2_consumption_uses_authoritative_units_and_keeps_v1_clock_contract(tmp_path) -> None:
    store = await SQLiteMemoryStore.open(tmp_path / "biology-v2-consumption.sqlite3")
    provider = _SequenceProvider([
        {"kind": "approach", "parameters": {"target": {"object_id": "water-01"}}},
        {"kind": "drink", "parameters": {"target": {"object_id": "water-01"}}},
    ])
    runtime = CognitiveOrchestrator(
        _biology_v2_clearing(), store, provider,
        Settings(_env_file=None, cognition_max_cycles=2),
    )
    initial_thirst = runtime.world.perceive().biology["thirst"]

    cycles = await runtime.run_limited(2)

    drink = cycles[-1]
    assert [cycle.result_status for cycle in cycles] == ["succeeded", "succeeded"]
    assert drink.action_kind == "drink"
    assert drink.biological_transition["resource_units_consumed"] == 1.0
    assert drink.biological_transition["state_after"]["thirst"] < initial_thirst
    assert drink.simulation_time["contract_version"] == 1
    assert drink.simulation_time["revision"] == 2
    assert drink.biological_transition["state_after"]["transition_sequence"] == 2
    await store.close()


@pytest.mark.asyncio
async def test_action_rejected_before_execution_keeps_clock_unchanged(tmp_path) -> None:
    store = await SQLiteMemoryStore.open(tmp_path / "rejected-clock.sqlite3")
    provider = _SequenceProvider([
        {"kind": "invented_action", "parameters": {}},
    ])
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, provider, Settings(_env_file=None),
    )

    result = await runtime.run_manual()
    clock = await store.simulation_clock_state()
    assert result.status == "rejected"
    assert result.simulation_time["revision"] == 0
    assert clock["revision"] == 0
    assert clock["elapsed_simulation_microseconds"] == 0
    await store.close()


@pytest.mark.asyncio
async def test_live_mock_snapshot_contains_configured_authoritative_time(tmp_path) -> None:
    service = LiveDemoService(Settings(_env_file=None), LiveEventHub(), tmp_path / "live-mock.sqlite3")
    session = await service.create_session("clearing", start_time="12:34")
    snapshot = await service.snapshot_payload(session.session_id)
    assert snapshot is not None
    assert snapshot["simulation_time"]["contract_version"] == 1
    assert snapshot["simulation_time"]["solar_boundaries"]["amanhecer_end_hour"] == 7
    assert snapshot["simulation_time"]["time_of_day_microseconds"] == (
        12 * 3600 + 34 * 60
    ) * 1_000_000
    assert snapshot["simulation_time"]["origin"] == "backend_action_commit"
    await service.close()


@pytest.mark.asyncio
async def test_action_result_and_clock_rollback_together_on_commit_failure(tmp_path, monkeypatch) -> None:
    store = await SQLiteMemoryStore.open(tmp_path / "atomic-clock.sqlite3")
    runtime = CognitiveOrchestrator(
        create_experimental_clearing(), store, _WaitProvider(), Settings(_env_file=None),
    )

    async def fail_clock_commit(*_args, **_kwargs) -> None:
        raise InvalidMemoryRecord("mock transaction failure")

    monkeypatch.setattr(store, "_commit_simulation_time_unlocked", fail_clock_commit)
    with pytest.raises(MemoryStoreError):
        await runtime.run_manual()
    clock = await store.simulation_clock_state()
    assert clock["revision"] == 0
    assert clock["elapsed_simulation_microseconds"] == 0
    checkpoint = await store.load_world_checkpoint(
        runtime.world.environment_id, runtime.world.content_fingerprint(),
    )
    assert checkpoint is not None and checkpoint["revision"] == 0
    assert checkpoint["payload"]["tick"] == 0
    cycles = await store.list_cognitive_cycles(limit=1)
    assert cycles[0].status == "execution_started"
    await store.close()
