"""Launcher local supervisionado para RAP-WORLD-010 (Windows)."""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import signal
import socket
import subprocess
import sys
import time
import webbrowser
from queue import Empty, Queue
from pathlib import Path
from threading import Thread
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
GODOT_DEFAULT = Path(
    r"C:\Users\User\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe"
)
SCENE = "res://scenes/SimulationWorld3D.tscn"
MANIFEST = ROOT / "godot" / "data" / "ecosystem_initial_v1.json"
READY_TIMEOUT = 30
JOB_TIMEOUT = 300
EXISTENCE_DATABASE = ROOT / "brain" / "data" / "vulpes-v1-existence.sqlite3"


def _request(port: int, path: str, method: str = "GET", payload: dict | None = None,
             *, timeout: float = 5, token: str | None = None) -> dict:
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(
        f"http://127.0.0.1:{port}{path}", data=body, method=method,
        headers=headers,
    )
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def _wait_ready(server: subprocess.Popen, port: int) -> None:
    deadline = time.monotonic() + READY_TIMEOUT
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError(f"Backend encerrou antes de ficar pronto (código {server.returncode}).")
        try:
            if _request(port, "/health").get("status") == "ok":
                return
        except (OSError, URLError, TimeoutError, ValueError):
            time.sleep(0.2)
    raise TimeoutError(f"Backend não ficou pronto em {READY_TIMEOUT}s.")


def _port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _stop_server(server: subprocess.Popen | None) -> None:
    if server is None or server.poll() is not None:
        return
    if os.name == "nt":
        try:
            server.send_signal(signal.CTRL_BREAK_EVENT)
        except OSError:
            pass
    try:
        server.wait(timeout=8)
    except subprocess.TimeoutExpired:
        # Popen owns this exact PID; never terminate by process image or process tree.
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


def _stop_viewer(viewer: subprocess.Popen | None) -> None:
    if viewer is None or viewer.poll() is not None:
        return
    if os.name == "nt":
        try:
            viewer.send_signal(signal.CTRL_BREAK_EVENT)
        except OSError:
            pass
    try:
        viewer.wait(timeout=8)
    except subprocess.TimeoutExpired:
        viewer.terminate()
        try:
            viewer.wait(timeout=5)
        except subprocess.TimeoutExpired:
            viewer.kill()
            viewer.wait()


def _launch_godot(executable: Path, *, session_id: str | None = None, port: int = 8000,
                  environment_id: str | None = None,
                  env: dict[str, str] | None = None) -> subprocess.Popen:
    command = [str(executable), "--path", str(ROOT / "godot"), SCENE]
    if session_id is not None:
        command.extend(["--", f"--vulpes-session={session_id}", f"--vulpes-port={port}"])
        if environment_id is not None:
            command.append(f"--vulpes-environment={environment_id}")
    return subprocess.Popen(
        command,
        cwd=ROOT, env=env,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )


def _open_observatory(port: int, session_id: str, token: str) -> str:
    url = f"http://127.0.0.1:{port}/observatory/cognitive?session_id={session_id}#access_token={token}"
    try:
        webbrowser.open(url, new=2)
    except Exception:
        pass
    print("Cognitive Observatory aberto; token de acesso é efêmero e não foi registrado no terminal.", flush=True)
    return f"http://127.0.0.1:{port}/observatory/cognitive?session_id={session_id}"


def _run_mock(args: argparse.Namespace, godot_exe: Path) -> None:
    python = ROOT / "brain" / ".venv" / "Scripts" / "python.exe"
    if not python.is_file():
        raise FileNotFoundError(f"Ambiente virtual do projeto ausente: {python}")
    if not MANIFEST.is_file():
        raise FileNotFoundError(f"Manifesto do mundo ausente: {MANIFEST}")
    if not 1 <= args.port <= 65535:
        raise ValueError("A porta deve estar entre 1 e 65535.")
    if not _port_is_free(args.port):
        raise OSError(f"Porta loopback já ocupada: {args.port}")

    child_env = os.environ.copy()
    for key in tuple(child_env):
        if "NVIDIA" in key.upper():
            child_env.pop(key)
    child_env["RAPOSA_WORLD3D_MANIFEST"] = str(MANIFEST)
    creationflags = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    server = subprocess.Popen(
        [str(python), "-m", "uvicorn", "app.live_demo_app:app", "--app-dir",
         str(ROOT / "brain"), "--host", "127.0.0.1", "--port", str(args.port),
         "--log-level", "warning"],
        cwd=ROOT, env=child_env, creationflags=creationflags,
    )
    viewer = None
    try:
        _wait_ready(server, args.port)
        session = _request(
            args.port, "/live-demo/sessions?scenario=world3d&start_time=06:00", "POST"
        )
        session_id = session["session_id"]
        viewer = _launch_godot(godot_exe, session_id=session_id, port=args.port)
        if viewer.poll() is not None:
            raise RuntimeError(f"Godot encerrou antes de conectar (código {viewer.returncode}).")
        print(f"Session ID: {session_id}\nPorta: {args.port}", flush=True)
        print("O Godot conectará automaticamente ao backend e aguardará o snapshot.", flush=True)
        input("Após confirmar a conexão no HUD, pressione Enter para executar o mock: ")
        if viewer.poll() is not None:
            raise RuntimeError(f"Godot encerrou antes do início do mock (código {viewer.returncode}).")
        job = _request(args.port, f"/live-demo/sessions/{session_id}/run", "POST",
                       {"cycles": args.cycles})
        job_id = job["job_id"]
        deadline = time.monotonic() + JOB_TIMEOUT
        while job.get("status") == "running":
            if server.poll() is not None:
                raise RuntimeError("Backend encerrou durante a execução do job.")
            if viewer.poll() is not None:
                raise RuntimeError("Godot encerrou antes da conclusão do job mock.")
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Job não terminou em {JOB_TIMEOUT}s.")
            time.sleep(0.5)
            job = _request(
                args.port, f"/live-demo/sessions/{session_id}/runs/{job_id}"
            )
        print(json.dumps(job, ensure_ascii=False, indent=2), flush=True)
        if job.get("status") != "completed":
            raise RuntimeError(f"Execução mock terminou com status: {job.get('status')}")
        print("Viewer mantido aberto; encerre a janela Godot quando terminar.", flush=True)
        while viewer.poll() is None:
            if server.poll() is not None:
                raise RuntimeError("Backend encerrou enquanto o viewer permanecia aberto.")
            time.sleep(0.5)
        viewer = None
    finally:
        _stop_viewer(viewer)
        _stop_server(server)


def _run_offline_existence(args: argparse.Namespace, godot_exe: Path) -> None:
    python = ROOT / "brain" / ".venv" / "Scripts" / "python.exe"
    if not python.is_file():
        raise FileNotFoundError(f"Ambiente virtual do projeto ausente: {python}")
    if not MANIFEST.is_file():
        raise FileNotFoundError(f"Manifesto funcional ausente: {MANIFEST}")
    if not 1 <= args.port <= 65535:
        raise ValueError("A porta deve estar entre 1 e 65535.")
    if not _port_is_free(args.port):
        raise OSError(f"Porta loopback jÃ¡ ocupada: {args.port}")
    database = Path(args.database).resolve()
    database.parent.mkdir(parents=True, exist_ok=True)
    access_token = secrets.token_urlsafe(32)
    child_env = os.environ.copy()
    for key in tuple(child_env):
        if "NVIDIA" in key.upper():
            child_env.pop(key)
    child_env["VULPES_V1_DATABASE"] = str(database)
    child_env["VULPES_V1_SCENARIO"] = str(MANIFEST)
    child_env["VULPES_OBSERVATORY_TOKEN"] = access_token
    child_env["VULPES_RUNTIME_MODE"] = "offline"
    server = subprocess.Popen(
        [str(python), "-m", "uvicorn", "app.persistent_v1_app:app", "--app-dir",
         str(ROOT / "brain"), "--host", "127.0.0.1", "--port", str(args.port),
         "--log-level", "warning"],
        cwd=ROOT, env=child_env,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )
    viewer = None
    try:
        _wait_ready(server, args.port)
        if args.resume_session:
            snapshot = _request(
                args.port, f"/v1/existences/{args.resume_session}/resume", "POST", token=access_token
            )
        else:
            snapshot = _request(
                args.port,
                f"/v1/existences?start_time={args.start_time}&physiology_contract_version={args.physiology_contract_version}&max_total_cycles={args.max_total_cycles}&max_total_inferences={args.max_total_inferences}",
                "POST", token=access_token,
            )
        session_id = snapshot["session_id"]
        viewer = _launch_godot(
            godot_exe, session_id=session_id, port=args.port,
            environment_id=snapshot["spatial"]["environment_id"], env=child_env,
        )
        if viewer.poll() is not None:
            raise RuntimeError(f"Godot encerrou antes de conectar (cÃ³digo {viewer.returncode}).")
        print(f"Session ID: {session_id}\nPorta: {args.port}", flush=True)
        print("O Godot conectará automaticamente ao backend e reconciliará o snapshot.", flush=True)
        print("A interface nativa do Observatório será atualizada no Godot. Pressione Enter para iniciar offline: ", flush=True)
        input()
        if viewer.poll() is not None:
            raise RuntimeError("Godot encerrou antes do inÃ­cio da existÃªncia.")
        operation = _request(
            args.port, f"/v1/existences/{session_id}/runs", "POST",
            {"cycles": args.cycles, "timeout_seconds": args.timeout_seconds},
            token=access_token,
        )
        operation_id = operation["operation_id"]
        deadline = time.monotonic() + args.timeout_seconds + 30
        while operation.get("status") == "running":
            if server.poll() is not None:
                raise RuntimeError("Backend encerrou durante a existÃªncia offline.")
            if viewer.poll() is not None:
                raise RuntimeError("Godot encerrou durante a existÃªncia offline.")
            if time.monotonic() >= deadline:
                _request(args.port, f"/v1/existences/{session_id}/pause", "POST", token=access_token)
                raise TimeoutError("OperaÃ§Ã£o offline excedeu o limite de espera do launcher.")
            time.sleep(0.5)
            operation = _request(
                args.port, f"/v1/existences/{session_id}/runs/{operation_id}", token=access_token
            )
        print(json.dumps(operation, ensure_ascii=False, indent=2), flush=True)
        if operation.get("status") not in {"completed", "paused", "timed_out", "budget_exhausted"}:
            raise RuntimeError(f"ExistÃªncia terminou com status: {operation.get('status')}")
        print(f"SessÃ£o persistida em {database}; ID para retomada: {session_id}", flush=True)
        print("Feche o viewer para encerrar o processo; a prÃ³xima inicializaÃ§Ã£o exige --resume-session.", flush=True)
        while viewer.poll() is None:
            if server.poll() is not None:
                raise RuntimeError("Backend encerrou enquanto o viewer permanecia aberto.")
            time.sleep(0.5)
        viewer = None
    finally:
        _stop_viewer(viewer)
        _stop_server(server)


def _run_real_existence(args: argparse.Namespace, godot_exe: Path) -> None:
    """Prepare a bounded real operation; actual provider calls require the TTY approval route."""
    python = ROOT / "brain" / ".venv" / "Scripts" / "python.exe"
    if not python.is_file() or not MANIFEST.is_file():
        raise FileNotFoundError("O Python do projeto ou o manifesto funcional está ausente.")
    if not 1 <= args.port <= 65535 or not _port_is_free(args.port):
        raise OSError(f"Porta loopback já ocupada: {args.port}")
    database = Path(args.database).resolve()
    database.parent.mkdir(parents=True, exist_ok=True)
    access_token = secrets.token_urlsafe(32)
    child_env = os.environ.copy()
    child_env["VULPES_V1_DATABASE"] = str(database)
    child_env["VULPES_V1_SCENARIO"] = str(MANIFEST)
    child_env["VULPES_OBSERVATORY_TOKEN"] = access_token
    child_env["VULPES_RUNTIME_MODE"] = "real"
    server = subprocess.Popen(
        [str(python), "-m", "uvicorn", "app.persistent_v1_app:app", "--app-dir",
         str(ROOT / "brain"), "--host", "127.0.0.1", "--port", str(args.port),
         "--log-level", "warning"],
        cwd=ROOT, env=child_env,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )
    viewer = None
    session_id = None
    try:
        _wait_ready(server, args.port)
        if args.resume_session:
            snapshot = _request(args.port, f"/v1/existences/{args.resume_session}/resume", "POST",
                                token=access_token)
        else:
            snapshot = _request(
                args.port,
                f"/v1/existences?start_time={args.start_time}&physiology_contract_version={args.physiology_contract_version}"
                f"&max_total_cycles={args.max_total_cycles}&max_total_inferences={args.max_total_inferences}",
                "POST", token=access_token,
            )
        session_id = snapshot["session_id"]
        viewer = _launch_godot(
            godot_exe, session_id=session_id, port=args.port,
            environment_id=snapshot["spatial"]["environment_id"], env=child_env,
        )
        if viewer.poll() is not None:
            raise RuntimeError("Godot encerrou antes de conectar ao snapshot persistente.")
        limits = {
            "max_calls": args.real_max_calls, "max_tokens": args.real_max_tokens,
            "max_real_seconds": args.real_max_real_seconds,
            "max_simulation_seconds": args.real_max_sim_seconds,
            "max_actions": args.real_max_actions,
        }
        print(f"Session ID: {session_id}\nProvider: NVIDIA NIM\nModelo: nvidia/nemotron-3-ultra-550b-a55b", flush=True)
        print("Limites solicitados: " + json.dumps(limits, ensure_ascii=False, sort_keys=True), flush=True)
        input("Confira o snapshot no Godot; pressione Enter para preparar a autorização no terminal: ")
        prepared = _request(
            args.port, f"/v1/existences/{session_id}/real-operations", "POST", limits,
            token=access_token,
        )
        operation_id = prepared["operation_id"]
        # The API itself verifies an interactive TTY and asks for the operation-specific phrase.
        authorized = _request(
            args.port,
            f"/v1/existences/{session_id}/real-operations/{operation_id}/authorize",
            "POST", timeout=3600, token=access_token,
        )
        print("Operação autorizada para este processo: " + json.dumps(authorized, ensure_ascii=False), flush=True)
        operation = _request(
            args.port,
            f"/v1/existences/{session_id}/real-operations/{operation_id}/start", "POST",
            token=access_token,
        )
        commands: Queue[str] = Queue()

        def read_commands() -> None:
            while True:
                try:
                    commands.put(input("Comando [p pausa, r retoma, x encerra]: ").strip().lower())
                except EOFError:
                    return

        Thread(target=read_commands, daemon=True).start()
        deadline = time.monotonic() + max(
            0, args.real_max_real_seconds - operation.get("active_real_seconds", 0),
        ) + 15
        while operation.get("status") in {"running", "paused"}:
            try:
                command = commands.get_nowait()
            except Empty:
                command = ""
            if command == "p":
                _request(args.port, f"/v1/existences/{session_id}/pause", "POST", token=access_token)
            elif command == "r" and operation.get("status") == "paused":
                operation = _request(
                    args.port,
                    f"/v1/existences/{session_id}/real-operations/{operation_id}/start", "POST",
                    token=access_token,
                )
                deadline = time.monotonic() + max(
                    0, args.real_max_real_seconds - operation.get("active_real_seconds", 0),
                ) + 15
            elif command == "x":
                operation = _request(
                    args.port,
                    f"/v1/existences/{session_id}/real-operations/{operation_id}/interrupt", "POST",
                    token=access_token,
                )
                break
            if server.poll() is not None:
                raise RuntimeError("Backend encerrou durante a operação real supervisionada.")
            if viewer.poll() is not None:
                _request(
                    args.port,
                    f"/v1/existences/{session_id}/real-operations/{operation_id}/interrupt", "POST",
                    token=access_token,
                )
                raise RuntimeError("Godot fechou; operação real interrompida e orçamento preservado.")
            if time.monotonic() >= deadline:
                _request(
                    args.port,
                    f"/v1/existences/{session_id}/real-operations/{operation_id}/interrupt", "POST",
                    token=access_token,
                )
                raise TimeoutError("O limite de segurança do launcher foi atingido; operação interrompida.")
            if operation.get("status") == "paused":
                time.sleep(0.2)
                operation = _request(
                    args.port, f"/v1/existences/{session_id}/real-operations/{operation_id}", token=access_token,
                )
                continue
            time.sleep(0.5)
            operation = _request(
                args.port, f"/v1/existences/{session_id}/real-operations/{operation_id}", token=access_token,
            )
        print("Resultado da operação: " + json.dumps(operation, ensure_ascii=False, indent=2), flush=True)
        print(f"Existência persistida em {database}; retomada exige nova autorização real.", flush=True)
        print("Feche o Godot para encerrar esta sessão local.", flush=True)
        while viewer.poll() is None:
            if server.poll() is not None:
                raise RuntimeError("Backend encerrou enquanto o viewer permanecia aberto.")
            time.sleep(0.5)
        viewer = None
    finally:
        _stop_viewer(viewer)
        _stop_server(server)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True,
                        choices=("demo", "mock", "existence-offline", "existence-real"))
    parser.add_argument("--cycles", type=int)
    parser.add_argument("--timeout-seconds", type=float, default=3600)
    parser.add_argument("--max-total-cycles", type=int, default=100_000)
    parser.add_argument("--max-total-inferences", type=int, default=10_000)
    parser.add_argument("--database", type=Path, default=EXISTENCE_DATABASE)
    parser.add_argument("--resume-session")
    parser.add_argument("--start-time", default="06:00")
    parser.add_argument("--physiology-contract-version", type=int, choices=(1, 2, 3), default=3)
    parser.add_argument("--port", type=int, default=8120)
    parser.add_argument("--real-max-calls", type=int)
    parser.add_argument("--real-max-tokens", type=int)
    parser.add_argument("--real-max-real-seconds", type=int)
    parser.add_argument("--real-max-sim-seconds", type=int)
    parser.add_argument("--real-max-actions", type=int)
    args = parser.parse_args()
    args.cycles = args.cycles if args.cycles is not None else (3 if args.mode == "mock" else 1000)
    if args.mode == "mock" and not 1 <= args.cycles <= 3:
        parser.error("--mode mock accepts 1 to 3 cycles")
    if args.mode == "existence-offline" and not 1 <= args.cycles <= 10_000:
        parser.error("--mode existence-offline accepts 1 to 10000 cycles")
    if args.mode == "existence-offline" and not 1 <= args.max_total_cycles <= 1_000_000:
        parser.error("--max-total-cycles accepts 1 to 1000000 cycles")
    if args.mode == "existence-offline" and not 1 <= args.max_total_inferences <= 1_000_000:
        parser.error("--max-total-inferences accepts 1 to 1000000 inferences")
    if args.mode == "existence-real":
        limits = (args.real_max_calls, args.real_max_tokens, args.real_max_real_seconds,
                  args.real_max_sim_seconds, args.real_max_actions)
        if any(value is None for value in limits):
            parser.error("existence-real requires --real-max-calls, --real-max-tokens, "
                         "--real-max-real-seconds, --real-max-sim-seconds and --real-max-actions")
        if not 1 <= args.real_max_calls <= 10_000 or not 1 <= args.real_max_tokens <= 1_000_000:
            parser.error("real operation limits exceed the finite call/token ceilings")
        if not 1 <= args.real_max_real_seconds <= 3600:
            parser.error("--real-max-real-seconds accepts 1 to 3600 seconds")
        if not 1 <= args.real_max_sim_seconds <= 604_800:
            parser.error("--real-max-sim-seconds accepts 1 to 604800 seconds")
        if not 1 <= args.real_max_actions <= 10_000:
            parser.error("--real-max-actions accepts 1 to 10000 actions")
        if not 1 <= args.max_total_cycles <= 1_000_000 or not 1 <= args.max_total_inferences <= 1_000_000:
            parser.error("persistent existence budgets must be between 1 and 1000000")
    if not 0 < args.timeout_seconds <= 3600:
        parser.error("--timeout-seconds must be between 0 and 3600")
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", args.start_time):
        parser.error("--start-time must use HH:MM")
    godot_exe = Path(os.environ.get("RAPOSA_GODOT_EXE", str(GODOT_DEFAULT)))
    if not godot_exe.is_file():
        parser.error(f"Executável Godot não encontrado: {godot_exe}")

    viewer = None
    try:
        if args.mode == "demo":
            viewer = _launch_godot(godot_exe)
            viewer.wait()
            if viewer.returncode != 0:
                print(f"Godot encerrou com código {viewer.returncode}.", file=sys.stderr)
                return int(viewer.returncode or 1)
        elif args.mode == "mock":
            _run_mock(args, godot_exe)
        elif args.mode == "existence-real":
            _run_real_existence(args, godot_exe)
        else:
            _run_offline_existence(args, godot_exe)
    except KeyboardInterrupt:
        print("Interrompido pelo operador.", file=sys.stderr)
        return 130
    except (OSError, RuntimeError, TimeoutError, URLError, KeyError, ValueError, EOFError) as exc:
        print(f"Erro no launcher RAP-WORLD-010: {exc}", file=sys.stderr)
        return 1
    finally:
        _stop_viewer(viewer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
