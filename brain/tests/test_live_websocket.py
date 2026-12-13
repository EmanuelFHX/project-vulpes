from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.routes import live_session_websocket
from app.api.routes import _live_snapshot
from app.cognition.controller import RuntimeBusy
from app.cognition.controller import ExperimentController
from app.config import Settings
from app.experiments.live_demo import LiveDemoService
from app.providers.mock import ScriptedMockProvider
from app.live.events import LiveEvent, LiveEventHub
from app.live_demo_app import app as live_demo_app


def test_live_demo_starts_without_constructing_a_provider(tmp_path: Path):
    service = LiveDemoService(Settings(_env_file=None), LiveEventHub(), tmp_path / "demo.sqlite3")
    assert service.provider is None


def test_live_event_contract_and_monotonic_session_sequences():
    hub = LiveEventHub()
    first = hub.publish("s1", "cycle.started", {"cycle_id": "c1"})
    second = hub.publish("s1", "cycle.completed", {"cycle_id": "c1"})
    other = hub.publish("s2", "cycle.started", {})

    assert first.schema_version == 1
    assert [first.sequence, second.sequence, other.sequence] == [1, 2, 1]
    assert first.event_id != second.event_id
    assert LiveEvent.model_validate(first.model_dump(mode="json")) == first


@pytest.mark.asyncio
async def test_playback_telemetry_backpressures_only_while_authenticated_viewer_is_current():
    hub = LiveEventHub()
    queue = hub.subscribe("session")
    stop = asyncio.Event()
    assert hub.report_playback_depth("session", queue, 1, 3_600_000_000)
    task = asyncio.create_task(hub.wait_for_playback_capacity(
        "session", stop, asyncio.get_running_loop().time() + 2
    ))
    await asyncio.sleep(0.25)
    assert not task.done()
    assert hub.report_playback_depth("session", queue, 0, 0)
    assert await task
    assert not hub.report_playback_depth("other", queue, 0)
    assert not hub.report_playback_depth("session", queue, True)
    assert not hub.report_playback_depth("session", queue, 0, 1)
    assert hub.report_playback_depth("session", queue, 1, 3_600_000_000)
    hub.unsubscribe("session", queue)
    assert await hub.wait_for_playback_capacity(
        "session", stop, asyncio.get_running_loop().time() + 1
    )


@pytest.mark.asyncio
async def test_playback_backpressure_reserves_steps_between_heartbeats():
    hub = LiveEventHub()
    queue = hub.subscribe("session")
    stop = asyncio.Event()
    assert hub.report_playback_depth("session", queue, 0)
    deadline = asyncio.get_running_loop().time() + 2
    for _ in range(1):
        assert await hub.wait_for_playback_capacity("session", stop, deadline)
    blocked = asyncio.create_task(hub.wait_for_playback_capacity("session", stop, deadline))
    await asyncio.sleep(0.25)
    assert not blocked.done()
    assert hub.report_playback_depth("session", queue, 0, 0)
    assert await blocked
    waiting = asyncio.create_task(hub.wait_for_playback_capacity("session", stop, deadline))
    await asyncio.sleep(0.25)
    assert not waiting.done()
    stop.set()
    assert not await waiting
    hub.unsubscribe("session", queue)


def test_restarted_event_stream_has_an_explicit_epoch_and_nonrepeating_ids():
    session_id = "persistent-session"
    old_hub = LiveEventHub()
    prior = old_hub.publish(session_id, "action.completed", {})
    new_hub = LiveEventHub()
    resumed = new_hub.publish(session_id, "action.completed", {})
    snapshot = new_hub.make_snapshot(session_id, {})

    assert prior.sequence == resumed.sequence == 1
    assert prior.stream_epoch != resumed.stream_epoch == snapshot.stream_epoch
    assert prior.event_id != resumed.event_id


def test_live_event_sequences_are_unique_for_concurrent_publishers():
    hub = LiveEventHub()
    with ThreadPoolExecutor(max_workers=8) as pool:
        published = list(pool.map(
            lambda index: hub.publish("concurrent-session", "probe", {"index": index}),
            range(200),
        ))
    assert sorted(event.sequence for event in published) == list(range(1, 201))
    assert len({event.event_id for event in published}) == 200
    assert hub.last_sequence("concurrent-session") == 200


@pytest.mark.asyncio
async def test_live_event_concurrent_fanout_preserves_sequence_order():
    hub = LiveEventHub(queue_size=300)
    queue = hub.subscribe("threaded-session")
    loop = asyncio.get_running_loop()
    def publish_all():
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(lambda index: hub.publish("threaded-session", "probe", {"i": index}), range(200)))
    await loop.run_in_executor(None, publish_all)
    events = [queue.get_nowait() for _ in range(queue.qsize())]
    assert [event.sequence for event in events] == list(range(1, 201))


def test_hub_is_session_scoped_and_forces_snapshot_after_queue_overflow():
    hub = LiveEventHub(queue_size=1)
    fox = hub.subscribe("fox")
    other = hub.subscribe("other")
    hub.publish("fox", "cycle.started", {})
    hub.publish("fox", "cycle.completed", {})

    assert fox.get_nowait() is None
    assert other.empty()
    assert hub.make_snapshot("fox", {"status": "active"}).sequence == 2
    hub.unsubscribe("fox", fox)
    hub.unsubscribe("other", other)


@pytest.mark.asyncio
async def test_mock_live_demo_runs_real_cycles_and_publishes_confirmed_discovery(tmp_path: Path):
    hub = LiveEventHub()
    service = LiveDemoService(Settings(_env_file=None), hub, tmp_path / "live-demo.sqlite3")
    session = await service.create_session()
    assert session.tick == 0
    initial = await service.snapshot_payload(session.session_id)
    assert initial["spatial"]["environment_id"] == session.perception.environment_id
    assert initial["spatial"]["known_places"] == []
    assert initial is not None
    assert "basalto" not in json.dumps(initial, ensure_ascii=False).lower()
    assert initial["last_sequence"] == 0
    initial_distance = initial["objects"][0]["distance_m"]

    queue = hub.subscribe(session.session_id)
    job = await service.start_run(session.session_id, cycles=3)
    assert job.session_id == session.session_id
    assert service.execution is not None and service.world is not None
    world_identity = id(service.world)
    await service._job_task
    finished = service.job_state(session.session_id, job.job_id)

    assert finished.status == "completed"
    assert [cycle.action_kind for cycle in finished.results] == ["approach", "inspect", "observe"]
    events = []
    while not queue.empty():
        item = queue.get_nowait()
        if item is not None:
            events.append(item)
    assert [event.sequence for event in events] == list(range(1, len(events) + 1))
    discoveries = [i for i, event in enumerate(events) if event.event_type == "discovery.recorded"]
    completed_inspections = [
        i for i, event in enumerate(events)
        if event.event_type == "action.completed" and event.payload.get("kind") == "inspect"
    ]
    assert len(discoveries) == 1
    assert completed_inspections and completed_inspections[0] < discoveries[0]
    behavior_events = [event for event in events if event.event_type == "behavior.trait.changed"]
    assert behavior_events
    assert behavior_events[-1].payload["change"]["trait"] == "familiarity"
    assert behavior_events[-1].payload["change"]["experience_id"] == str(
        finished.results[-1].cycle_id
    )
    cycle_starts = [event for event in events if event.event_type == "cycle.started"]
    assert len(cycle_starts) == 3
    assert "basalto" not in json.dumps(
        [event.model_dump(mode="json") for event in cycle_starts[:2]], ensure_ascii=False
    ).lower()
    assert "basalto" in json.dumps(cycle_starts[2].model_dump(mode="json"), ensure_ascii=False).lower()
    assert all(cycle.provider_id == "mock.scripted" for cycle in finished.results)
    assert service.memory is not None and service.memory.database_path.endswith("live-demo.sqlite3")
    assert service.execution.world is service.world
    assert id(service.world) == world_identity
    assert type(service.provider) is ScriptedMockProvider
    assert service.provider.calls == 3
    persisted_cycles = await service.cycle_records(session.session_id)
    assert len(persisted_cycles) == len(finished.results) == 3
    budget = await service.budget_state(session.session_id)
    assert budget["execution_state"] == "completed"
    assert budget["calls_reserved"] == 3
    assert budget["remaining"] == 0
    contexts = [json.loads(prompt.split("CONTEXTO:\n", 1)[1]) for prompt in service.provider.prompts]
    assert all(set(context["behavior_profile"]) == {
        "curiosity", "caution", "persistence", "familiarity", "flexibility",
    } for context in contexts)
    assert all("actions" in context["perception"] or "visible_objects" in context["perception"]
               for context in contexts)
    assert all(result.context_metrics["behavior_context_delta_chars"] > 0
               for result in finished.results)
    assert all(result.context_metrics["context_chars"] <= 12000 for result in finished.results)
    assert all("basalto" not in json.dumps(item, ensure_ascii=False).lower() for item in contexts[:2])
    third_context = contexts[2]
    assert "basalto" in json.dumps(third_context, ensure_ascii=False).lower()
    assert third_context["goal"]
    assert service.world.tick == 3
    final_snapshot = await service.snapshot_payload(session.session_id)
    assert final_snapshot["spatial"]["known_places"]
    assert final_snapshot is not None
    assert final_snapshot["objects"][0]["distance_m"] < initial_distance
    assert final_snapshot["fox_position"] != initial["fox_position"]
    assert final_snapshot["simulation_time"]["revision"] == 3
    temporal_revisions = [
        event.payload["simulation_time"]["revision"] for event in events
        if event.event_type == "action.completed"
    ]
    assert temporal_revisions == [1, 2, 3]
    assert events[0].event_type == "operation.started"
    assert events[-1].event_type == "operation.completed"
    assert {"decision.accepted", "action.completed", "discovery.recorded", "cycle.completed"} <= {
        event.event_type for event in events
    }
    assert events[0].event_type == "operation.started"
    assert events[-1].event_type == "operation.completed"
    assert {"decision.accepted", "action.completed", "discovery.recorded", "cycle.completed"} <= {
        event.event_type for event in events
    }
    hub.unsubscribe(session.session_id, queue)
    await service.close()


class FakeSocket:
    def __init__(self, app: object, *, incoming: dict | None = None, host: str = "127.0.0.1") -> None:
        self.app = app
        self.client = SimpleNamespace(host=host)
        self.incoming = incoming or {"type": "websocket.disconnect"}
        self.sent: list[dict] = []
        self.closed: list[tuple[int, str]] = []

    async def accept(self) -> None:
        pass

    async def send_json(self, message: dict) -> None:
        self.sent.append(message)

    async def receive(self) -> dict:
        await asyncio.sleep(0)
        return self.incoming

    async def close(self, code: int, reason: str = "") -> None:
        self.closed.append((code, reason))


@pytest.mark.asyncio
async def test_websocket_sends_session_snapshot_and_accepts_no_client_commands(tmp_path: Path):
    hub = LiveEventHub()
    service = LiveDemoService(Settings(_env_file=None), hub, tmp_path / "isolated.sqlite3")
    session = await service.create_session()
    app = SimpleNamespace(state=SimpleNamespace(live_events=hub, live_demo=service))
    fake_socket = FakeSocket(app, incoming={"type": "websocket.receive", "text": "{}"})

    await live_session_websocket(fake_socket, session.session_id)

    assert fake_socket.sent[0]["event_type"] == "session.snapshot"
    assert fake_socket.sent[0]["payload"]["status"] == "active"
    assert fake_socket.closed[-1][0] == 1003
    await service.close()


@pytest.mark.asyncio
async def test_regular_controller_snapshot_contains_initial_authoritative_clock(tmp_path: Path):
    settings = Settings(_env_file=None, memory_db_path=tmp_path / "controller-clock.sqlite3")
    controller = await ExperimentController.open(settings)
    session = await controller.start_session()
    hub = LiveEventHub()

    async def no_demo_snapshot(_session_id):
        return None

    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(
        live_demo=SimpleNamespace(snapshot_payload=no_demo_snapshot),
        experiments=controller,
        live_events=hub,
    )))
    try:
        payload = await _live_snapshot(request, session.session_id)
        assert payload is not None
        assert payload["simulation_time"]["contract_version"] == 1
        assert payload["simulation_time"]["revision"] == 0
        assert payload["last_sequence"] == 0
    finally:
        await controller.runtime.memory.close()


@pytest.mark.asyncio
async def test_websocket_drops_events_already_covered_by_snapshot(tmp_path: Path, monkeypatch):
    hub = LiveEventHub()
    service = LiveDemoService(Settings(_env_file=None), hub, tmp_path / "snapshot-race.sqlite3")
    session = await service.create_session()
    app = SimpleNamespace(state=SimpleNamespace(live_events=hub, live_demo=service))
    fake_socket = FakeSocket(app)

    async def snapshot_with_interleaved_event(_websocket, session_id):
        hub.publish(session_id, "cycle.completed", {"cycle_id": "covered-by-snapshot"})
        return {"status": "active", "objects": [], "last_sequence": hub.last_sequence(session_id)}

    monkeypatch.setattr("app.api.routes._live_snapshot", snapshot_with_interleaved_event)
    try:
        await live_session_websocket(fake_socket, session.session_id)
        assert len(fake_socket.sent) == 1
        assert fake_socket.sent[0]["event_type"] == "session.snapshot"
        assert fake_socket.sent[0]["sequence"] == 1
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_unknown_session_receives_waiting_snapshot_without_private_data():
    hub = LiveEventHub()
    app = SimpleNamespace(state=SimpleNamespace(
        live_events=hub,
        live_demo=SimpleNamespace(snapshot_payload=lambda _sid: _none()),
        experiments=SimpleNamespace(runtime=SimpleNamespace(memory=SimpleNamespace(session_id="f" * 32))),
    ))
    fake_socket = FakeSocket(app)

    await live_session_websocket(fake_socket, "0" * 32)

    assert fake_socket.sent[0]["event_type"] == "session.snapshot"
    assert fake_socket.sent[0]["payload"]["status"] == "waiting"
    assert fake_socket.sent[0]["payload"]["objects"] == []
    assert fake_socket.closed[-1][0] == 1000


async def _none():
    return None


@pytest.mark.asyncio
async def test_reconnections_restore_snapshot_without_restarting_completed_run(tmp_path: Path):
    hub = LiveEventHub()
    service = LiveDemoService(Settings(_env_file=None), hub, tmp_path / "reconnect.sqlite3")
    session = await service.create_session()
    job = await service.start_run(session.session_id, cycles=3)
    assert service.memory is not None
    await service._job_task
    completed = service.job_state(session.session_id, job.job_id)
    before = await service.memory.list_cognitive_cycles(limit=500)
    async with service.memory._lock:
        async with service.memory._db.execute(
            "SELECT count(*) FROM behavior_processed_experiences"
        ) as cursor:
            processed_before = (await cursor.fetchone())[0]
    app = SimpleNamespace(state=SimpleNamespace(live_events=hub, live_demo=service))

    first_socket = FakeSocket(app)
    await live_session_websocket(first_socket, session.session_id)
    second_socket = FakeSocket(app)
    await live_session_websocket(second_socket, session.session_id)
    after = await service.memory.list_cognitive_cycles(limit=500)
    async with service.memory._lock:
        async with service.memory._db.execute(
            "SELECT count(*) FROM behavior_processed_experiences"
        ) as cursor:
            processed_after = (await cursor.fetchone())[0]

    assert completed.status == "completed"
    assert len(before) == len(after) == 3
    assert [record.cycle_id for record in before] == [record.cycle_id for record in after]
    assert processed_after == processed_before
    for socket in (first_socket, second_socket):
        snapshot = socket.sent[0]
        assert snapshot["event_type"] == "session.snapshot"
        assert snapshot["payload"]["status"] == "active"
        assert snapshot["payload"]["simulation_time"]["revision"] == 3
        assert snapshot["payload"]["operation_status"] == "completed"
        assert snapshot["payload"]["behavior"]["compact"] == completed.results[-1].behavior_profile
        assert snapshot["payload"]["last_cycle_completed"]["cycle_id"] == str(
            completed.results[-1].cycle_id
        )
    assert service.job_state(session.session_id, job.job_id).status == "completed"
    with pytest.raises(RuntimeBusy):
        await service.start_run(session.session_id, cycles=3)
    await service.close()


@pytest.mark.asyncio
async def test_supervised_live_demo_honors_stop_before_first_cycle(tmp_path: Path):
    service = LiveDemoService(Settings(_env_file=None), LiveEventHub(), tmp_path / "stop.sqlite3")
    session = await service.create_session()
    job = await service.start_run(session.session_id, cycles=3)
    requested = service.stop_run(session.session_id, job.job_id)
    assert requested.stop_requested is True
    await service._job_task
    result = service.job_state(session.session_id, job.job_id)
    assert result.status == "stopped"
    assert result.completed_cycles == 0
    assert service.provider is not None and service.provider.calls == 0
    await service.close()


@pytest.mark.asyncio
async def test_new_live_session_snapshot_cannot_leak_previous_session_cycle(tmp_path: Path):
    hub = LiveEventHub()
    service = LiveDemoService(Settings(_env_file=None), hub, tmp_path / "snapshot-scope.sqlite3")
    try:
        first = await service.create_session()
        await service.start_run(first.session_id, cycles=1)
        assert service.memory is not None
        await service._job_task
        first_snapshot = await service.snapshot_payload(first.session_id)
        assert first_snapshot is not None
        assert first_snapshot["last_cycle_completed"] is not None
        assert first_snapshot["current_goal"] is not None

        second = await service.create_session()
        second_snapshot = await service.snapshot_payload(second.session_id)

        assert second.session_id != first.session_id
        assert second_snapshot is not None
        assert second_snapshot["last_cycle_completed"] is None
        assert second_snapshot["current_goal"] is None
    finally:
        await service.close()


@pytest.mark.asyncio
async def test_observatory_runs_only_the_bounded_live_mock_flow():
    async with live_demo_app.router.lifespan_context(live_demo_app):
        async with AsyncClient(
            transport=ASGITransport(app=live_demo_app, client=("127.0.0.1", 12345)),
            base_url="http://127.0.0.1",
        ) as client:
            page = await client.get("/observatory")
            assert page.status_code == 200
            assert "/live-demo/sessions/${session.session_id}/run" in page.text
            assert "Iniciar 3 ciclos mock" in page.text
            assert "/experiments/runs" not in page.text

            created = await client.post("/live-demo/sessions")
            assert created.status_code == 200
            session_id = created.json()["session_id"]
            started = await client.post(
                f"/live-demo/sessions/{session_id}/run", json={"cycles": 3}
            )
            assert started.status_code == 200
            job_id = started.json()["job_id"]
            for _ in range(100):
                state = await client.get(
                    f"/live-demo/sessions/{session_id}/runs/{job_id}"
                )
                if state.json()["status"] not in {"queued", "running"}:
                    break
                await asyncio.sleep(0.01)

            assert state.json()["status"] == "completed"
            cycles = await client.get(f"/live-demo/sessions/{session_id}/cycles")
            budget = await client.get(f"/live-demo/sessions/{session_id}/budget")
            assert {cycle["action_kind"] for cycle in cycles.json()} == {
                "approach", "inspect", "observe"
            }
            assert len(cycles.json()) == 3
            assert budget.json()["calls_reserved"] == 3


@pytest.mark.asyncio
async def test_biological_live_demo_snapshot_events_and_cycles(tmp_path: Path):
    hub = LiveEventHub()
    service = LiveDemoService(Settings(_env_file=None), hub, tmp_path / "biology-live.sqlite3")
    session = await service.create_session(scenario="biology")
    snapshot = await service.snapshot_payload(session.session_id)
    assert snapshot["biology"]["health"] == 100
    assert snapshot["behavior"]["compact"] == {
        "curiosity": 50, "caution": 50, "persistence": 50,
        "familiarity": 50, "flexibility": 50,
    }
    assert {resource["type"] for resource in snapshot["resources"]} == {"water", "food"}
    assert snapshot["active_goal"] is None
    assert snapshot["motivations"] == []
    queue = hub.subscribe(session.session_id)
    job = await service.start_run(session.session_id, cycles=3)
    await service._job_task
    completed = service.job_state(session.session_id, job.job_id)
    assert completed.status == "completed"
    assert [cycle.action_kind for cycle in completed.results] == ["approach", "drink", "approach"]
    learned_updates = completed.results[1].learning_updates
    assert any(update["topic"] == "hydration" for update in learned_updates)
    assert completed.results[1].biological_transition["action_delta"]["thirst"] < 0
    assert completed.results[1].biological_transition["metabolic_delta"]["thirst"] >= 0
    assert any("drinking water reduces thirst" in entry["statement"]
               for entry in completed.results[2].learning_context["semantic"])
    assert completed.results[2].context_metrics["context_chars"] <= completed.results[2].context_metrics["context_limit_chars"]
    assert completed.results[0].behavior_profile == snapshot["behavior"]["compact"]
    assert completed.results[0].context_metrics["behavior_profile_chars"] < 160
    assert completed.results[2].context_metrics["context_chars"] <= 12000
    final_snapshot = await service.snapshot_payload(session.session_id)
    assert final_snapshot["biology"]["thirst"] < 30
    assert final_snapshot["behavior"]["compact"] == completed.results[-1].behavior_profile
    assert final_snapshot["active_goal"]["origin"] == "internal"
    assert final_snapshot["motivations"]
    assert any(item["topic"] == "hydration" for item in final_snapshot["learning"]["knowledge"])
    assert final_snapshot["learning"]["recovered"] == completed.results[2].learning_context
    assert final_snapshot["learning"]["recent_experiences"]
    assert final_snapshot["learning"]["knowledge"]
    assert "context_metrics" in final_snapshot["learning"]
    assert final_snapshot["spatial"]["known_places"]
    assert completed.results[2].memories_used
    events = []
    while not queue.empty():
        event = queue.get_nowait()
        if event is not None:
            events.append(event)
    assert [event.sequence for event in events] == list(range(1, len(events) + 1))
    assert any(event.event_type == "environment.resource.consumed" for event in events)
    assert any(event.event_type == "environment.biology.changed" for event in events)
    assert any(event.event_type == "motivation.assessed" for event in events)
    assert any(event.event_type == "goal.transitioned" for event in events)
    assert any(event.event_type == "learning.experience.recorded" for event in events)
    assert any(event.event_type == "learning.knowledge.created" for event in events)
    assert events[-1].event_type == "operation.completed"
    if service.execution is not None:
        await service.execution.close()
    if service.memory is not None:
        await service.memory.close()
