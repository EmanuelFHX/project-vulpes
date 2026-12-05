"""Run bounded 009F completion profiles against isolated local mock sessions."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[3]
PROFILES = ("water-river-02", "water-lake-01", "food-exhaust", "water-exhaust", "structure-inspect")
PORT = 8120
GODOT = Path(os.environ.get(
    "RAPOSA_GODOT_EXE",
    r"C:\Users\User\Downloads\Godot_v4.4-stable_win64.exe\Godot_v4.4-stable_win64.exe",
))
PYTHON = ROOT / "brain" / ".venv" / "Scripts" / "python.exe"
OUTPUT = ROOT / "godot" / "screenshots" / "rap-world-009f-supplement"


def _request(path: str, method: str = "GET", payload: dict | None = None) -> dict:
    body = json.dumps(payload).encode() if payload is not None else None
    request = Request(f"http://127.0.0.1:{PORT}{path}", data=body, method=method,
                      headers={"Content-Type": "application/json"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def _wait_ready(process: subprocess.Popen, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Mock backend exited early ({process.returncode}).")
        try:
            _request("/openapi.json")
            return
        except (URLError, TimeoutError):
            time.sleep(0.2)
    raise TimeoutError("Local mock backend did not become ready.")


def run() -> list[dict]:
    global PORT
    if not shutil.which("rtk") or not PYTHON.is_file() or not GODOT.is_file():
        raise FileNotFoundError("rtk, the project venv, or Godot 4.4 is unavailable.")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    results = []
    for index, profile in enumerate(PROFILES):
        PORT = 8120 + index
        bundle = ROOT / "godot" / "data" / "rap-world-009f-run2" / profile / "ecosystem_initial_v1.json"
        if not bundle.is_file():
            raise FileNotFoundError(f"Disposable {profile} bundle is missing.")
        env = os.environ.copy()
        env["RAPOSA_WORLD3D_MANIFEST"] = str(bundle)
        server_log_path = OUTPUT / f"{profile}-backend.log"
        with server_log_path.open("w", encoding="utf-8") as server_log:
            server = subprocess.Popen([
                "rtk", "proxy", str(PYTHON), "-X", "utf8", "-m", "uvicorn",
                "app.experiments.rap_world_009f_mock_app:app", "--app-dir", str(ROOT / "brain"),
                "--host", "127.0.0.1", "--port", str(PORT), "--log-level", "warning",
            ], cwd=ROOT, env=env, stdout=server_log, stderr=subprocess.STDOUT)
            try:
                _wait_ready(server)
                session = _request("/live-demo/sessions?scenario=world3d&start_time=06:00", "POST")
                session_id = str(session["session_id"])
                godot_log_path = OUTPUT / f"{profile}-godot.log"
                with godot_log_path.open("w", encoding="utf-8") as godot_log:
                    completed = subprocess.run([
                        "rtk", "proxy", str(GODOT), "--path", str(ROOT / "godot"),
                        "--script", "res://tests/capture_rap_world_009f_completion.gd", "--",
                        profile, session_id, str(PORT),
                    ], cwd=ROOT, env=env, stdout=godot_log, stderr=subprocess.STDOUT, timeout=300)
                if completed.returncode:
                    raise RuntimeError(f"Godot completion runner failed for {profile}; see {godot_log_path}.")
                evidence_path = OUTPUT / f"009f-{profile}-evidence.json"
                evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
                result = evidence["run_result"]
                row = {
                    "profile": profile,
                    "session_id": session_id,
                    "environment_id": session.get("perception", {}).get("environment_id"),
                    "cycles_executed": result.get("cycles_executed"),
                    "cycle_statuses": [cycle.get("status") for cycle in result.get("cycles", [])],
                    "quantities": result.get("functional_quantities"),
                    "provider_context_audit": result.get("provider_context_audit"),
                    "initial_sync_ms": evidence["latencies_ms"]["initial_sync"],
                    "reconnect_sync_ms": evidence["latencies_ms"]["reconnect_sync"],
                    "benchmark": evidence["benchmark"],
                    "godot_log": godot_log_path.name,
                    "backend_log": server_log_path.name,
                }
                results.append(row)
                print(json.dumps(row, ensure_ascii=False))
            finally:
                subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.terminate()
                    server.wait(timeout=5)
    (OUTPUT / "009f-complement-summary.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return results


if __name__ == "__main__":
    run()
