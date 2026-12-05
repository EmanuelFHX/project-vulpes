from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
from unittest.mock import Mock

import pytest

import run_world_010


def test_launcher_detects_loopback_port_occupancy() -> None:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen()
    port = listener.getsockname()[1]
    try:
        assert not run_world_010._port_is_free(port)
    finally:
        listener.close()
    assert run_world_010._port_is_free(port)


@pytest.mark.skipif(os.name != "nt", reason="cleanup signal is Windows-specific")
def test_launcher_stops_only_its_backend_process_gracefully() -> None:
    server = Mock()
    server.poll.return_value = None
    server.wait.return_value = 0

    run_world_010._stop_server(server)

    server.send_signal.assert_called_once_with(signal.CTRL_BREAK_EVENT)
    server.wait.assert_called_once_with(timeout=8)
    server.terminate.assert_not_called()
    server.kill.assert_not_called()


@pytest.mark.skipif(os.name != "nt", reason="cleanup fallback is Windows-specific")
def test_launcher_fallback_targets_only_its_backend_pid() -> None:
    server = Mock()
    server.poll.return_value = None
    server.send_signal.side_effect = OSError("console event unavailable")
    server.wait.side_effect = [subprocess.TimeoutExpired("owned-server", 8), None]

    run_world_010._stop_server(server)

    server.terminate.assert_called_once_with()
    server.kill.assert_not_called()
    assert [call.kwargs["timeout"] for call in server.wait.call_args_list] == [8, 5]


def test_launcher_forces_exit_only_after_its_pid_times_out() -> None:
    server = Mock()
    server.poll.return_value = None
    server.send_signal.side_effect = OSError("console event unavailable")
    server.wait.side_effect = [
        subprocess.TimeoutExpired("owned-server", 8),
        subprocess.TimeoutExpired("owned-server", 5), None,
    ]

    run_world_010._stop_server(server)

    server.terminate.assert_called_once_with()
    server.kill.assert_called_once_with()
    assert server.wait.call_count == 3


def test_demo_propagates_godot_exit_code(monkeypatch: pytest.MonkeyPatch) -> None:
    viewer = Mock()
    viewer.returncode = 7
    viewer.poll.return_value = 7
    viewer.wait.return_value = 7
    monkeypatch.setattr(sys, "argv", ["run_world_010.py", "--mode", "demo"])
    monkeypatch.setenv("RAPOSA_GODOT_EXE", sys.executable)
    monkeypatch.setattr(run_world_010, "_launch_godot", lambda _exe, **_kwargs: viewer)

    assert run_world_010.main() == 7


def test_launcher_accepts_extended_offline_cycle_cap_without_entering_real_mode(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured = {}
    monkeypatch.setattr(sys, "argv", ["run_world_010.py", "--mode", "existence-offline", "--cycles", "4",
                                      "--physiology-contract-version", "2"])
    monkeypatch.setenv("RAPOSA_GODOT_EXE", sys.executable)
    monkeypatch.setattr(run_world_010, "_run_offline_existence", lambda args, _exe: captured.update(vars(args)))

    assert run_world_010.main() == 0
    assert captured["mode"] == "existence-offline"
    assert captured["cycles"] == 4
    assert captured["physiology_contract_version"] == 2


def test_launcher_caps_offline_run_cycles(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["run_world_010.py", "--mode", "existence-offline", "--cycles", "10001"])
    monkeypatch.setenv("RAPOSA_GODOT_EXE", sys.executable)

    with pytest.raises(SystemExit) as error:
        run_world_010.main()

    assert error.value.code == 2


def test_launcher_caps_lifetime_offline_cycle_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["run_world_010.py", "--mode", "existence-offline",
                                      "--max-total-cycles", "1000001"])
    monkeypatch.setenv("RAPOSA_GODOT_EXE", sys.executable)

    with pytest.raises(SystemExit) as error:
        run_world_010.main()

    assert error.value.code == 2


def test_launcher_caps_lifetime_offline_inference_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "argv", ["run_world_010.py", "--mode", "existence-offline",
                                      "--max-total-inferences", "1000001"])
    monkeypatch.setenv("RAPOSA_GODOT_EXE", sys.executable)

    with pytest.raises(SystemExit) as error:
        run_world_010.main()

    assert error.value.code == 2


def test_mock_aborts_if_viewer_exits_before_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = Mock()
    server.poll.return_value = None
    viewer = Mock()
    viewer.poll.return_value = 4
    monkeypatch.setattr(run_world_010, "_port_is_free", lambda _port: True)
    monkeypatch.setattr(run_world_010.subprocess, "Popen", lambda *a, **k: server)
    monkeypatch.setattr(run_world_010, "_wait_ready", lambda *_a: None)
    monkeypatch.setattr(run_world_010, "_request", lambda *_a, **_k: {"session_id": "mock-session"})
    monkeypatch.setattr(run_world_010, "_launch_godot", lambda _exe, **_kwargs: viewer)
    monkeypatch.setattr(run_world_010, "_stop_server", lambda proc: proc.wait())

    with pytest.raises(RuntimeError, match="Godot encerrou antes de conectar"):
        run_world_010._run_mock(
            run_world_010.argparse.Namespace(port=8120, cycles=1),
            run_world_010.Path(sys.executable),
        )

    server.wait.assert_called_once()


def test_mock_aborts_if_viewer_exits_during_job(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = Mock()
    server.poll.return_value = None
    viewer = Mock()
    viewer.poll.side_effect = [None, None, 4]
    requests = iter([
        {"session_id": "mock-session"},
        {"job_id": "mock-job", "status": "running"},
    ])
    monkeypatch.setattr(run_world_010, "_port_is_free", lambda _port: True)
    monkeypatch.setattr(run_world_010.subprocess, "Popen", lambda *a, **k: server)
    monkeypatch.setattr(run_world_010, "_wait_ready", lambda *_a: None)
    monkeypatch.setattr(run_world_010, "_request", lambda *_a, **_k: next(requests))
    monkeypatch.setattr(run_world_010, "_launch_godot", lambda _exe, **_kwargs: viewer)
    monkeypatch.setattr(run_world_010, "_stop_viewer", lambda _proc: None)
    monkeypatch.setattr(run_world_010, "_stop_server", lambda _proc: None)
    monkeypatch.setattr("builtins.input", lambda _prompt: "")

    with pytest.raises(RuntimeError, match="Godot encerrou antes da conclusão"):
        run_world_010._run_mock(
            run_world_010.argparse.Namespace(port=8120, cycles=1),
            run_world_010.Path(sys.executable),
        )
