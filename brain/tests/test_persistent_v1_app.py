import asyncio
import time

from fastapi.testclient import TestClient

from app.persistent_v1_app import create_app
from app.experiments.persistent_world3d import PersistentWorld3DRuntime


def _authorized_client(app, client):
    return TestClient(app, client=client, headers={
        "Authorization": f"Bearer {app.state.observatory_token}",
    })


def test_persistent_3d_existence_can_be_closed_and_resumed(tmp_path):
    database = tmp_path / "vulpes-v1.sqlite3"
    first = create_app(database_path=database)
    with _authorized_client(first, ("127.0.0.1", 45000)) as client:
        created = client.post("/v1/existences?start_time=07:15&physiology_contract_version=1&max_total_cycles=1&max_total_inferences=2")
        assert created.status_code == 200, created.text
        snapshot = created.json()
        session_id = snapshot["session_id"]
        assert snapshot["simulation_time"]["day"] == 1
        assert snapshot["execution_budget"] == {"max_cycles": 1, "cycles_reserved": 0}
        assert snapshot["inference_budget"] == {"max_inferences": 2, "inferences_reserved": 0}
        assert len(snapshot["functional_entities"]) == 20
        assert snapshot["spatial"]["environment_id"] == "rap-world-001-geography-v2-ecosystem-v1"
        assert client.get(f"/v1/existences/{session_id}").status_code == 200
        with client.websocket_connect(f"/ws/sessions/{session_id}") as socket:
            event = socket.receive_json()
            assert event["event_type"] == "session.snapshot"
            assert event["payload"]["session_id"] == session_id
            assert event["payload"]["spatial"]["environment_id"] == snapshot["spatial"]["environment_id"]
            first_stream_epoch = event["stream_epoch"]
            first_snapshot_id = event["event_id"]
        operation = client.post(f"/v1/existences/{session_id}/runs",
                                json={"cycles": 1, "timeout_seconds": 20})
        assert operation.status_code == 200, operation.text
        operation_id = operation.json()["operation_id"]
        for _ in range(100):
            response = client.get(f"/v1/existences/{session_id}/runs/{operation_id}")
            assert response.status_code == 200
            if response.json()["status"] != "running":
                break
            time.sleep(0.02)
        assert response.json()["status"] == "completed", response.json()
        assert response.json()["cycles_completed"] == 1
        diary = client.get(f"/v1/existences/{session_id}/diary")
        assert diary.status_code == 200
        assert any(entry["source"] == "cycle" for entry in diary.json())
        snapshot = response.json()["result"]["snapshot"]

    second = create_app(database_path=database)
    with _authorized_client(second, ("127.0.0.1", 45001)) as client:
        resumed = client.post(f"/v1/existences/{session_id}/resume")
        assert resumed.status_code == 200, resumed.text
        assert resumed.json()["session_id"] == session_id
        restored = resumed.json()
        for key in ("fox_position", "fox_heading_degrees", "biology", "resources", "tick",
                    "functional_entities", "simulation_time", "checkpoint_revision", "execution_budget",
                    "inference_budget"):
            assert restored[key] == snapshot[key], key
        operation = client.post(f"/v1/existences/{session_id}/runs",
                                json={"cycles": 1, "timeout_seconds": 20})
        operation_id = operation.json()["operation_id"]
        for _ in range(100):
            response = client.get(f"/v1/existences/{session_id}/runs/{operation_id}")
            if response.json()["status"] != "running":
                break
            time.sleep(0.02)
        assert response.json()["status"] == "budget_exhausted"
        assert response.json()["cycles_completed"] == 0
        with client.websocket_connect(f"/ws/sessions/{session_id}") as socket:
            event = socket.receive_json()
            assert event["event_type"] == "session.snapshot"
            assert event["sequence"] == 1  # resumed run publishes its selected time scale
            assert event["stream_epoch"] != first_stream_epoch
            assert event["event_id"] != first_snapshot_id


def test_live_mode_backpressures_run_and_accelerated_mode_does_not(tmp_path):
    app = create_app(database_path=tmp_path / "presentation-backpressure.sqlite3")
    with _authorized_client(app, ("127.0.0.1", 45010)) as client:
        created = client.post("/v1/existences")
        session_id = created.json()["session_id"]
        with client.websocket_connect(f"/ws/sessions/{session_id}") as socket:
            assert socket.receive_json()["event_type"] == "session.snapshot"
            socket.send_json({"type": "viewer.playback", "pending_actions": 1,
                              "pending_virtual_microseconds": 3_600_000_000})

            accelerated = client.post(
                f"/v1/existences/{session_id}/runs",
                json={"cycles": 1, "timeout_seconds": 20, "presentation_mode": "accelerated"},
            )
            assert accelerated.status_code == 200, accelerated.text
            accelerated_id = accelerated.json()["operation_id"]
            for _ in range(200):
                accelerated_status = client.get(
                    f"/v1/existences/{session_id}/runs/{accelerated_id}"
                ).json()
                if accelerated_status["status"] != "running":
                    break
                time.sleep(0.02)
            assert accelerated_status["status"] == "completed"

            live = client.post(
                f"/v1/existences/{session_id}/runs",
                json={"cycles": 1, "timeout_seconds": 20},
            )
            assert live.status_code == 200, live.text
            live_id = live.json()["operation_id"]
            time.sleep(0.3)
            assert client.get(f"/v1/existences/{session_id}/runs/{live_id}").json()["status"] == "running"

            socket.send_json({"type": "viewer.playback", "pending_actions": 0,
                              "pending_virtual_microseconds": 0})
            for _ in range(200):
                live_status = client.get(f"/v1/existences/{session_id}/runs/{live_id}").json()
                if live_status["status"] != "running":
                    break
                time.sleep(0.02)
            assert live_status["status"] == "completed"


def test_presentation_controls_require_auth_and_update_passive_speed(tmp_path):
    app = create_app(database_path=tmp_path / "presentation-controls.sqlite3")
    with _authorized_client(app, ("127.0.0.1", 45011)) as client:
        session_id = client.post("/v1/existences").json()["session_id"]
        client.headers.pop("Authorization")
        assert client.post(
            f"/v1/existences/{session_id}/presentation",
            json={"simulation_speed": 5.0},
        ).status_code == 401
        client.headers["Authorization"] = f"Bearer {app.state.observatory_token}"
        response = client.post(
            f"/v1/existences/{session_id}/presentation",
            json={"simulation_speed": 5.0, "passive_activity_acceleration": True},
        )
        assert response.status_code == 200, response.text
        assert response.json()["selected_simulation_speed"] == 5.0
        assert response.json()["passive_activity_acceleration"] is True



def test_app_creates_and_resumes_v2_without_a_version_on_resume(tmp_path):
    app = create_app(database_path=tmp_path / "v2.sqlite3")
    with _authorized_client(app, ("127.0.0.1", 45003)) as client:
        created = client.post("/v1/existences?physiology_contract_version=2")
        assert created.status_code == 200, created.text
        snapshot = created.json()
        assert snapshot["biology"]["version"] == 2
        resumed = client.post(f"/v1/existences/{snapshot['session_id']}/resume")
        assert resumed.status_code == 200, resumed.text
        assert resumed.json()["biology"]["version"] == 2


def test_new_existence_defaults_to_versioned_continuous_life(tmp_path):
    app = create_app(database_path=tmp_path / "continuous-default.sqlite3")
    with _authorized_client(app, ("127.0.0.1", 45005)) as client:
        created = client.post("/v1/existences")
        assert created.status_code == 200, created.text
        snapshot = created.json()
        assert snapshot["spatial"]["environment_id"].endswith("-physiology-v2-continuous-life-v1")
        assert snapshot["biology"]["version"] == 2
        assert snapshot["biology"]["life_contract_version"] == 1
        assert snapshot["biology"]["life_status"] == "NORMAL"


def test_creating_existence_requires_launcher_token(tmp_path):
    app = create_app(database_path=tmp_path / "unauthorized-create.sqlite3")
    with TestClient(app, client=("127.0.0.1", 45006)) as client:
        response = client.post("/v1/existences")
        assert response.status_code == 401
        assert app.state.existence_runtime is None


def test_cognitive_observatory_is_read_only_scoped_and_serves_dashboard(tmp_path):
    app = create_app(database_path=tmp_path / "observatory.sqlite3")
    with _authorized_client(app, ("127.0.0.1", 45004)) as client:
        created = client.post("/v1/existences")
        assert created.status_code == 200, created.text
        session_id = created.json()["session_id"]

        auth = client.headers.pop("Authorization")
        assert client.get(f"/observatory/existences/{session_id}").status_code == 401
        assert client.get(f"/v1/existences/{session_id}").status_code == 401
        client.headers["Authorization"] = auth

        page = client.get("/observatory/cognitive")
        assert page.status_code == 200
        assert "Cognitive Observatory" in page.text
        assert "O que a raposa está fazendo" in page.text
        assert "Relato declarado mais recente" in page.text
        assert "Estado fisiológico e horário" in page.text
        assert page.headers["cache-control"] == "no-store"
        assert page.headers["referrer-policy"] == "no-referrer"

        snapshot_response = client.get(f"/v1/existences/{session_id}")
        before = snapshot_response.json()
        assert snapshot_response.headers["cache-control"] == "no-store"
        assert client.get(f"/v1/existences/{session_id}/diary").headers["cache-control"] == "no-store"
        response = client.get(f"/observatory/existences/{session_id}")
        assert response.status_code == 200, response.text
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["referrer-policy"] == "no-referrer"
        payload = response.json()
        assert payload["snapshot"]["session_id"] == session_id
        assert "functional_entities" not in payload["snapshot"]
        assert "provider_context" not in payload["snapshot"]
        assert "functional_entities" not in payload
        assert payload["cycles"] == []
        assert payload["memories"] == []
        assert payload["discoveries"] == []
        assert payload["hypotheses"] == []
        assert payload["diary"] == []
        after = client.get(f"/v1/existences/{session_id}").json()
        assert after["tick"] == before["tick"]
        assert after["simulation_time"] == before["simulation_time"]
        assert after["biology"] == before["biology"]
        assert client.get("/observatory/existences/not-active").status_code == 404


def test_persistent_runtime_api_rejects_non_loopback(tmp_path):
    app = create_app(database_path=tmp_path / "vulpes-v1.sqlite3")
    with _authorized_client(app, ("192.0.2.4", 45000)) as client:
        response = client.post("/v1/existences")
        assert response.status_code == 403


def test_operator_can_cancel_a_persisted_plan_after_resuming(tmp_path):
    database = tmp_path / "vulpes-plan-cancel.sqlite3"

    async def seed_plan():
        runtime = await PersistentWorld3DRuntime.create(database)
        session_id = runtime.session_id
        await runtime.memory.save_strategic_plan({
            "plan_id": "cancel-from-api", "objective": "Testar cancelamento",
            "max_actions": 1, "actions": [{"index": 0, "action": "observe"}],
            "created_tick": 0, "updated_tick": 0,
            "provenance": {"source": "test"},
        })
        await runtime.close()
        return session_id

    session_id = asyncio.run(seed_plan())
    app = create_app(database_path=database)
    with _authorized_client(app, ("127.0.0.1", 45002)) as client:
        resumed = client.post(f"/v1/existences/{session_id}/resume")
        assert resumed.status_code == 200, resumed.text
        cancelled = client.post(f"/v1/existences/{session_id}/plans/cancel")
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["strategic_plan"]["status"] == "cancelled"
