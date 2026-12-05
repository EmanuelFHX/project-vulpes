from __future__ import annotations

import sys
from unittest.mock import Mock

import pytest

import run_world_010


def test_godot_launcher_passes_requested_local_session_arguments(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        run_world_010.subprocess, "Popen",
        lambda command, **kwargs: captured.update(command=command, kwargs=kwargs) or Mock(),
    )

    run_world_010._launch_godot(
        run_world_010.Path("Godot.exe"), session_id="0123456789abcdef0123456789abcdef", port=8123,
        environment_id="rap-world-001-geography-v2-ecosystem-v1-physiology-v2-continuous-life-v1",
    )

    assert captured["command"][-4:] == [
        "--", "--vulpes-session=0123456789abcdef0123456789abcdef", "--vulpes-port=8123",
        "--vulpes-environment=rap-world-001-geography-v2-ecosystem-v1-physiology-v2-continuous-life-v1",
    ]


def test_observatory_token_is_only_bootstrapped_in_fragment(monkeypatch):
    opened = []
    monkeypatch.setattr(run_world_010.webbrowser, "open", lambda url, **kwargs: opened.append(url))
    result = run_world_010._open_observatory(
        8123, "0123456789abcdef0123456789abcdef", "ephemeral-token",
    )
    assert "ephemeral-token" not in result
    assert "access_token=ephemeral-token" in opened[0].split("#", 1)[1]
    assert "ephemeral-token" not in opened[0].split("?", 1)[1].split("#", 1)[0]


def test_offline_existence_uses_launcher_token_to_create_and_run(monkeypatch, tmp_path):
    token = "test-launcher-token"
    requests = []
    server = Mock()
    viewer = Mock()
    viewer.poll.side_effect = [None, None, 0]
    snapshot = {"session_id": "0123456789abcdef0123456789abcdef",
                "spatial": {"environment_id": "environment-v3"}}

    def request(_port, path, method="GET", payload=None, **kwargs):
        requests.append((path, method, kwargs.get("token")))
        if path == "/v1/existences?start_time=06:00&physiology_contract_version=3&max_total_cycles=100&max_total_inferences=100":
            return snapshot
        return {"operation_id": "offline-operation", "status": "completed"}

    monkeypatch.setattr(run_world_010, "_port_is_free", lambda _port: True)
    monkeypatch.setattr(run_world_010.subprocess, "Popen", lambda *args, **kwargs: server)
    monkeypatch.setattr(run_world_010, "_wait_ready", lambda *_args: None)
    monkeypatch.setattr(run_world_010, "_request", request)
    monkeypatch.setattr(run_world_010.secrets, "token_urlsafe", lambda _size: token)
    monkeypatch.setattr(run_world_010, "_launch_godot", lambda *_args, **_kwargs: viewer)
    monkeypatch.setattr(run_world_010, "_open_observatory", lambda *_args: pytest.fail("HTML não abre automaticamente"))
    monkeypatch.setattr(run_world_010, "_stop_server", lambda *_args: None)
    monkeypatch.setattr("builtins.input", lambda *_args: "")

    args = run_world_010.argparse.Namespace(
        port=8138, database=tmp_path / "offline.sqlite3", resume_session=None,
        start_time="06:00", physiology_contract_version=3,
        max_total_cycles=100, max_total_inferences=100, cycles=1, timeout_seconds=5,
    )
    run_world_010._run_offline_existence(args, run_world_010.Path(sys.executable))

    assert requests == [
        ("/v1/existences?start_time=06:00&physiology_contract_version=3&max_total_cycles=100&max_total_inferences=100", "POST", token),
        ("/v1/existences/0123456789abcdef0123456789abcdef/runs", "POST", token),
    ]


def test_real_launcher_requires_finite_limits_before_starting(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["run_world_010.py", "--mode", "existence-real"])
    monkeypatch.setenv("RAPOSA_GODOT_EXE", sys.executable)

    with pytest.raises(SystemExit) as error:
        run_world_010.main()
    assert error.value.code == 2
    assert "requires --real-max-calls" in capsys.readouterr().err
