"""Preparation and bounded, locally authorized E-005 experiment runner."""

from __future__ import annotations

import json
import argparse
import asyncio
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from math import hypot
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI
import uvicorn

from app.api.routes import live_session_websocket
from app.cognition.motivation import Evidence, Goal, GoalKind, MotivationConfig, motivation_goals, select_goal
from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.experiments.supervised import SupervisedExecutionService
from app.live.events import LiveEventHub
from app.memory.sqlite_store import CURRENT_SCHEMA_VERSION, MemoryStoreError, SQLiteMemoryStore
from app.providers.endpoints import canonicalize_nvidia_endpoint
from app.providers.nvidia_nim import NvidiaNimProvider
from app.security.local_authorization import AuthorizationScope
from app.perception.sensor import SensorConfig
from app.simulation.biology import BiologyConfig, BiologyState
from app.simulation.world import SimulationWorld, create_biological_clearing

EXPERIMENT_ID = "E-005"
AGENT_ID = "fox-e005"
DISPLAY_NAME = "Raposa E-005"
MODEL_ID = "nvidia/nemotron-3-ultra-550b-a55b"
NIM_ENDPOINT = "https://integrate.api.nvidia.com/v1"
MAX_CYCLES = MAX_CALLS = 3
MAX_TOKENS = 384
TIMEOUT_SECONDS = 60
NEUTRAL_PROMPT = (
    "Explore o ambiente de forma livre e prudente, usando apenas o que está perceptível "
    "e respeitando as ações disponíveis. Escolha por conta própria o que investigar; "
    "nenhum objeto ou sequência é preferido."
)
ROOT = Path(__file__).resolve().parents[3]
DB_PATH = ROOT / "data" / "experiments" / "E-005.sqlite3"
MANIFEST_PATH = ROOT / "data" / "experiments" / "E-005-prepared.json"
REPORT_PATH = ROOT / "docs" / "e005-motivated-behavior-experiment.md"
LOCK_PATH = ROOT / "data" / "experiments" / ".E-005.lock"


def create_e005_world() -> SimulationWorld:
    """Use the established biological scene and only override initial physiology."""
    biology = BiologyConfig(initial_health=100, initial_energy=65, initial_hunger=45, initial_thirst=80)
    return create_biological_clearing(sensor=SensorConfig(), biology=biology)


def initial_motivation_snapshot(
    state: dict[str, Any], *, tick: int = 0,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Calculate and select RAP-009 motives without executing an action."""
    config = MotivationConfig()
    biology = BiologyState.model_validate({key: state[key] for key in
                                            ("health", "energy", "hunger", "thirst", "critical_need_ticks")})
    candidates = motivation_goals(biology, config, Evidence())
    chosen = select_goal(candidates, state=biology, hysteresis=config.hysteresis,
                         critical_threshold=config.critical_threshold,
                         critical_rest_threshold=config.critical_rest_threshold,
                         critical_health_threshold=config.critical_health_threshold)
    if not isinstance(chosen, Goal):
        raise MemoryStoreError("E-005 initial motivation assessment did not select an internal goal.")
    motives = [{"kind": item.kind.value, "intensity": item.intensity,
                "priority": item.priority, "score": item.score,
                "critical": item.kind in {GoalKind.HYDRATION, GoalKind.FEEDING}
                and item.intensity >= config.critical_threshold,
                "active": item.kind == chosen.kind} for item in candidates]
    goal = {"goal_id": chosen.id, "goal_type": chosen.kind.value, "origin": "internal",
            "objective": CognitiveOrchestrator._goal_objective(chosen.kind, config),
            "intensity": chosen.intensity, "priority": chosen.priority,
            "satisfaction": CognitiveOrchestrator._goal_satisfaction(chosen.kind, config),
            "lifecycle": "active", "tick": tick}
    return motives, goal


class _E005Snapshot:
    """Read-only initial snapshot includes goal and motives before cycle one."""

    def __init__(self, store: SQLiteMemoryStore, world: SimulationWorld, hub: LiveEventHub) -> None:
        self.store, self.world, self.hub = store, world, hub

    async def snapshot_payload(self, session_id: str) -> dict[str, Any] | None:
        if session_id != self.store.session_id:
            return None
        state = self.world.perceive()
        motives, _ = initial_motivation_snapshot(state.biology, tick=state.tick)
        budget = await self.store.call_budget_state(EXPERIMENT_ID)
        return {"status": "active", "operation_status": budget["execution_state"],
                "agent_id": self.store.agent_id, "fox_position": state.fox_position.model_dump(mode="json"),
                "fox_heading_degrees": state.fox_heading_degrees, "biology": state.biology,
                "resources": state.resources,
                "available_actions": [item.model_dump(mode="json") for item in self.world.available_actions()],
                "objects": [{"object_id": obj.object_ref.object_id, "appearance": obj.appearance,
                             "distance_m": obj.distance_m, "bearing_degrees": obj.bearing_degrees,
                             "apparent_properties": obj.apparent_properties,
                             "apparent_state": obj.apparent_state,
                             "discovered_properties": [p.model_dump(mode="json") for p in obj.discovered_properties]}
                            for obj in state.visible_objects],
                "active_goal": await self.store.current_goal_record(), "motivations": motives,
                "last_cycle_completed": None, "last_sequence": self.hub.last_sequence(session_id)}


def _observer_app(session_id: str, store: SQLiteMemoryStore,
                  world: SimulationWorld, hub: LiveEventHub) -> FastAPI:
    app = FastAPI(title="E-005 local read-only viewer", openapi_url=None, docs_url=None, redoc_url=None)
    app.state.live_events = hub
    app.state.live_demo = _E005Snapshot(store, world, hub)
    app.add_api_websocket_route("/ws/sessions/{session_id}", live_session_websocket)
    return app


async def _start_viewer(app: FastAPI, port: int) -> tuple[uvicorn.Server, asyncio.Task]:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve(), name="e005-read-only-websocket")
    for _ in range(200):
        if server.started:
            return server, task
        if task.done():
            await task
            raise RuntimeError("E-005 viewer failed to start; authorization was not requested.")
        await asyncio.sleep(0.025)
    server.should_exit = True
    await asyncio.gather(task, return_exceptions=True)
    raise RuntimeError("E-005 viewer startup timed out; authorization was not requested.")


async def viewer_preflight(*, db_path: Path = DB_PATH, manifest_path: Path = MANIFEST_PATH,
                           port: int = 8000) -> None:
    manifest = _load_manifest(manifest_path, db_path)
    store = await SQLiteMemoryStore.open(db_path, agent_id=AGENT_ID,
                                         display_name=DISPLAY_NAME, session_id=manifest["session_id"])
    server = task = None
    try:
        await _assert_fresh_state(store, manifest)
        world = create_e005_world()
        hub = LiveEventHub()
        server, task = await _start_viewer(_observer_app(manifest["session_id"], store, world, hub), port)
        print("E-005 viewer preflight only; no authorization or cognitive cycle started.")
        print(f"Session: {manifest['session_id']}")
        print(f"WebSocket: ws://127.0.0.1:{port}/ws/sessions/{manifest['session_id']}")
        await task
    finally:
        if server is not None and not task.done():
            server.should_exit = True
            await asyncio.gather(task, return_exceptions=True)
        await store.suspend_prepared_session(EXPERIMENT_ID)


async def run_e005(settings: Settings, *, db_path: Path, manifest_path: Path,
                   report_path: Path, port: int = 8000) -> dict[str, Any]:
    manifest = _load_manifest(manifest_path, db_path)
    provider = _validate_settings(settings)
    store = await SQLiteMemoryStore.open(db_path, agent_id=AGENT_ID,
                                         display_name=DISPLAY_NAME, session_id=manifest["session_id"])
    server = server_task = collector = None
    queue = None
    events: list[dict[str, Any]] = []
    hub = LiveEventHub()
    execution = None
    try:
        await _assert_fresh_state(store, manifest)
        world = create_e005_world()
        if world.perceive().model_dump(mode="json") != manifest["initial_state"]:
            raise MemoryStoreError("E-005 initial world differs from its prepared manifest.")
        execution = SupervisedExecutionService(
            store, settings, experiment_id=EXPERIMENT_ID, max_cycles=MAX_CYCLES,
            max_calls=MAX_CALLS, provider=provider, mode="real", event_publisher=hub.publish,
            world=world, persist_provider_context=True, context_guidance=NEUTRAL_PROMPT,
        )
        scope = execution.authorization_scope()
        _check_scope(scope, manifest)
        server, server_task = await _start_viewer(_observer_app(manifest["session_id"], store, world, hub), port)
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise RuntimeError("E-005 requires an interactive local terminal; authorization was not requested.")
        print(f"E-005 prepared and blocked. Session: {manifest['session_id']}")
        print(f"Model: {MODEL_ID}; endpoint: {NIM_ENDPOINT}; cycles/calls: 3/3; retries: 0")
        print(f"WebSocket: ws://127.0.0.1:{port}/ws/sessions/{manifest['session_id']}")
        print("Connect Godot and verify the initial snapshot before proceeding.")
        await _wait_for_console_enter("After viewer connection, press Enter to continue: ")
        if hub.subscriber_count(manifest["session_id"]) < 1:
            raise RuntimeError("Godot viewer is not connected; execution was not authorized.")
        approval = execution.request_local_authorization()
        authorized = await execution.authorize(approval)
        if authorized["calls_reserved"] != 0 or authorized["execution_state"] != "prepared":
            raise MemoryStoreError("E-005 changed before the first provider admission.")
        queue = hub.subscribe(manifest["session_id"])
        collector = asyncio.create_task(_collect_events(queue, events))
        hub.publish(manifest["session_id"], "operation.started", {
            "operation_id": EXPERIMENT_ID, "max_cycles": MAX_CYCLES,
            "max_calls": MAX_CALLS, "mode": "real"})
        started = datetime.now(UTC)
        status, stop_reason = "aborted", "execution_error"
        try:
            result = await execution.run()
            status, stop_reason = result.status, result.stop_reason
        except asyncio.CancelledError:
            await asyncio.sleep(0)
            state = await execution.status()
            status, stop_reason = state["execution_state"], state["stop_reason"] or "operator_interrupt"
        except Exception as exc:
            state = await execution.status()
            status, stop_reason = state["execution_state"], state["stop_reason"] or f"execution_error:{type(exc).__name__}"
        finished = datetime.now(UTC)
        hub.publish(manifest["session_id"], "operation.completed", {
            "operation_id": EXPERIMENT_ID, "status": status, "stop_reason": stop_reason})
        await asyncio.sleep(0)
        cycles = await store.list_cognitive_cycles(limit=500, session_id=manifest["session_id"],
                                                   experiment_id=EXPERIMENT_ID)
        cycles.reverse()
        budget = await store.call_budget_state(EXPERIMENT_ID)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        _replace_report(report_path, _render_report(manifest, cycles, budget, events,
                                                    started, finished, status, stop_reason))
        return {"experiment_id": EXPERIMENT_ID, "session_id": manifest["session_id"],
                "status": status, "stop_reason": stop_reason,
                "calls_reserved": budget["calls_reserved"], "cycles": len(cycles),
                "report": str(report_path)}
    finally:
        if collector is not None:
            collector.cancel()
            await asyncio.gather(collector, return_exceptions=True)
        if queue is not None:
            hub.unsubscribe(manifest["session_id"], queue)
        if server is not None and not server_task.done():
            server.should_exit = True
            await asyncio.gather(server_task, return_exceptions=True)
        try:
            await store.suspend_prepared_session(EXPERIMENT_ID)
        except MemoryStoreError:
            pass
        finally:
            await store.close()


def _validate_settings(settings: Settings) -> NvidiaNimProvider:
    if settings.nvidia_model != MODEL_ID:
        raise ValueError("E-005 model differs from the fixed authorized model.")
    if canonicalize_nvidia_endpoint(settings.nvidia_base_url) != NIM_ENDPOINT:
        raise ValueError("E-005 endpoint must be the exact approved HTTPS host and /v1 path.")
    if settings.nvidia_max_tokens != MAX_TOKENS or settings.nvidia_timeout_seconds != TIMEOUT_SECONDS:
        raise ValueError("E-005 inference settings differ from the prepared manifest.")
    if settings.cognition_max_cycles < MAX_CYCLES:
        raise ValueError("Configured cycle ceiling is below E-005's fixed limit.")
    provider = NvidiaNimProvider(settings)
    provider.validate_configuration()
    if provider.base_url != NIM_ENDPOINT:
        raise ValueError("Canonical provider endpoint differs from E-005 authorization.")
    return provider


async def _assert_fresh_state(store: SQLiteMemoryStore, manifest: dict[str, Any]) -> None:
    state = await store.call_budget_state(EXPERIMENT_ID)
    cycles = await store.list_cognitive_cycles(limit=1, session_id=manifest["session_id"])
    attempts = state.get("attempts", [])
    events = await store.recent_biological_events(100)
    experiences = await store.recent_experiences(100)
    hypotheses = await store.pending_hypotheses(100)
    discoveries = []
    for obj in manifest["initial_state"]["visible_objects"]:
        discoveries.extend(await store.discoveries_for_object(obj["object_ref"]["object_id"]))
    goal = await store.current_goal_record()
    transitions = await store.goal_transitions(limit=10)
    expected_goal = manifest["initial_goal"]
    if (state["session_id"] != manifest["session_id"] or state["agent_id"] != AGENT_ID
            or state["execution_mode"] != "real" or state["max_cycles"] != MAX_CYCLES
            or state["max_calls"] != MAX_CALLS
            or state["execution_state"] != "prepared" or state["authorization_state"] != "blocked"
            or state["calls_reserved"] != 0 or state["status"] != "active" or cycles or attempts
            or events or experiences or hypotheses or discoveries or goal != expected_goal
            or transitions != manifest["initial_goal_transitions"]):
        raise MemoryStoreError("E-005 database is not fresh, blocked and untouched; it will not be reset.")


async def prepare_e005(settings: Settings, *, db_path: Path, manifest_path: Path,
                       session_id: str | None = None) -> dict[str, Any]:
    """Create an isolated v9 database and blocked supervised budget; no provider call."""
    provider = _validate_settings(settings)
    if db_path.exists() or manifest_path.exists():
        raise RuntimeError("E-005 database and manifest paths must both be new.")
    sid = session_id or uuid4().hex
    if len(sid) != 32 or any(char not in "0123456789abcdef" for char in sid.lower()):
        raise ValueError("E-005 session id must be a 32-character UUID hex string.")

    world = create_e005_world()
    initial = world.perceive()
    water = next((r for r in initial.resources if r["type"] == "water"), None)
    water_obj = next((o for o in initial.visible_objects if o.object_ref.object_id == "water-01"), None)
    if water is None or water_obj is None or not water["available"]:
        raise MemoryStoreError("E-005 water must be visible and available in the initial perception.")
    if water_obj.distance_m != 1.5811388300841898 or water_obj.distance_m <= SensorConfig().interaction_reach_m:
        raise MemoryStoreError("E-005 standard water geometry must remain visible and outside drink reach.")

    store = await SQLiteMemoryStore.open(db_path, agent_id=AGENT_ID, display_name=DISPLAY_NAME, session_id=sid)
    suspended = False
    try:
        service = SupervisedExecutionService(store, settings, experiment_id=EXPERIMENT_ID,
                                             max_cycles=MAX_CYCLES, max_calls=MAX_CALLS,
                                             provider=provider, mode="real", world=world)
        budget = await service.prepare()
        motives, selected = initial_motivation_snapshot(initial.biology, tick=initial.tick)
        await store.activate_cognitive_goal(
            goal_id=selected["goal_id"], goal_type=selected["goal_type"], origin=selected["origin"],
            objective=selected["objective"], intensity=selected["intensity"], priority=selected["priority"],
            satisfaction=selected["satisfaction"], tick=initial.tick,
            reason="initial E-005 motivation assessment", previous_status="candidate")
        version = await store.schema_version()
        budget_after = await store.call_budget_state(EXPERIMENT_ID)
        attempts = budget_after.get("attempts", [])
        events = await store.recent_biological_events(100)
        experiences = await store.recent_experiences(100)
        discoveries = []
        for obj in initial.visible_objects:
            discoveries.extend(await store.discoveries_for_object(obj.object_ref.object_id))
        if (version != CURRENT_SCHEMA_VERSION
                or budget["execution_state"] != "prepared" or budget["authorization_state"] != "blocked"
                or budget["calls_reserved"] != 0 or attempts or events or experiences or discoveries
                or await store.list_cognitive_cycles(limit=1)):
            raise MemoryStoreError("Fresh E-005 database failed its blocked schema preflight invariants.")
        goal_record = await store.current_goal_record()
        manifest = {
            "schema_version": 1, "experiment_id": EXPERIMENT_ID, "session_id": sid,
            "agent_id": AGENT_ID, "database": str(db_path.resolve()),
            "prepared_at": datetime.now(UTC).isoformat(), "provider": "NVIDIA NIM",
            "model": MODEL_ID, "endpoint": NIM_ENDPOINT, "max_cycles": MAX_CYCLES,
            "max_calls": MAX_CALLS, "max_tokens": MAX_TOKENS, "timeout_seconds": TIMEOUT_SECONDS,
            "stream": False, "retries": 0, "prompt": NEUTRAL_PROMPT,
            "schema_version_sqlite": version, "initial_state": initial.model_dump(mode="json"),
            "initial_resources": initial.resources, "initial_motivations": motives,
            "initial_goal": goal_record, "initial_goal_transitions": await store.goal_transitions(limit=10),
            "initial_budget": {key: budget[key] for key in
                               ("authorization_state", "execution_state", "max_cycles", "max_calls", "calls_reserved")},
            "authorization": "interactive local human approval required; not automated",
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with manifest_path.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        await store.suspend_prepared_session(EXPERIMENT_ID)
        suspended = True
        return manifest
    finally:
        if not suspended:
            await store.close()


def _load_manifest(manifest_path: Path, db_path: Path) -> dict[str, Any]:
    if not manifest_path.is_file() or not db_path.is_file():
        raise RuntimeError("E-005 has not been prepared; run --prepare once first.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise RuntimeError("E-005 prepared manifest is unreadable; it will not be recreated.") from None
    expected = {
        "experiment_id": EXPERIMENT_ID, "model": MODEL_ID, "endpoint": NIM_ENDPOINT,
        "max_cycles": MAX_CYCLES, "max_calls": MAX_CALLS, "max_tokens": MAX_TOKENS,
        "timeout_seconds": TIMEOUT_SECONDS, "stream": False, "retries": 0,
        "schema_version_sqlite": CURRENT_SCHEMA_VERSION,
    }
    if any(manifest.get(key) != value for key, value in expected.items()):
        raise MemoryStoreError("E-005 prepared manifest differs from the fixed authorized scope.")
    if Path(manifest.get("database", "")).resolve() != db_path.resolve():
        raise MemoryStoreError("E-005 manifest points to a different database.")
    sid = manifest.get("session_id", "")
    if len(sid) != 32 or any(char not in "0123456789abcdef" for char in sid.lower()):
        raise MemoryStoreError("E-005 manifest session id is invalid.")
    try:
        with sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=1) as connection:
            actual_schema_version = connection.execute("PRAGMA user_version").fetchone()[0]
            if actual_schema_version != CURRENT_SCHEMA_VERSION:
                raise MemoryStoreError(
                    "E-005 database schema version differs from v9; it will not be opened or migrated."
                )
            budget = connection.execute(
                """SELECT session_id,max_cycles,max_calls,execution_mode,authorization_state,
                execution_state,calls_reserved FROM experiment_budgets
                WHERE experiment_id=? AND agent_id=?""",
                (EXPERIMENT_ID, AGENT_ID),
            ).fetchone()
    except sqlite3.Error:
        raise MemoryStoreError("E-005 database budget is unreadable; it will not be reset.") from None
    if budget != (sid, MAX_CYCLES, MAX_CALLS, "real", "blocked", "prepared", 0):
        raise MemoryStoreError("E-005 manifest session or scope differs from the persisted blocked budget.")
    initial = create_e005_world().perceive()
    if manifest.get("initial_state") != initial.model_dump(mode="json"):
        raise MemoryStoreError("E-005 initial state differs from the fixed biological scenario.")
    if manifest.get("prompt") != NEUTRAL_PROMPT:
        raise MemoryStoreError("E-005 prompt differs from the neutral registered guidance.")
    motives, expected_goal = initial_motivation_snapshot(initial.biology, tick=initial.tick)
    if manifest.get("initial_motivations") != motives:
        raise MemoryStoreError("E-005 motivation snapshot differs from RAP-009 parameters.")
    registered_goal = manifest.get("initial_goal") or {}
    goal_fields = {
        "goal_id": expected_goal["goal_id"], "goal_type": expected_goal["goal_type"],
        "origin": expected_goal["origin"], "objective": expected_goal["objective"],
        "intensity": expected_goal["intensity"], "priority": expected_goal["priority"],
        "satisfaction": expected_goal["satisfaction"], "lifecycle": "active",
        "updated_tick": initial.tick,
    }
    if any(registered_goal.get(key) != value for key, value in goal_fields.items()):
        raise MemoryStoreError("E-005 initial goal differs from deterministic motivation selection.")
    if manifest.get("initial_resources") != initial.resources:
        raise MemoryStoreError("E-005 resources differ from the fixed perceptible scenario.")
    return manifest


def _check_scope(scope: AuthorizationScope, manifest: dict[str, Any]) -> None:
    expected = (
        EXPERIMENT_ID, manifest["session_id"], MAX_CYCLES, MAX_CALLS,
        MODEL_ID, NIM_ENDPOINT,
    )
    actual = (
        scope.experiment_id, scope.session_id, scope.max_cycles, scope.max_calls,
        scope.model, scope.base_url,
    )
    if actual != expected:
        raise MemoryStoreError("E-005 authorization scope differs from the prepared manifest.")


async def _collect_events(queue: asyncio.Queue, destination: list[dict[str, Any]]) -> None:
    while True:
        event = await queue.get()
        if event is None:
            return
        destination.append(event.model_dump(mode="json"))


async def _wait_for_console_enter(prompt: str) -> None:
    """Wait for the operator's Enter while leaving the local WebSocket loop alive."""
    if os.name == "nt":
        import msvcrt

        print(prompt, end="", flush=True)
        while True:
            if msvcrt.kbhit():
                key = msvcrt.getwch()
                if key in {"\r", "\n"}:
                    print()
                    return
                if key == "\x03":
                    raise KeyboardInterrupt
            await asyncio.sleep(0.025)
    await asyncio.to_thread(input, prompt)


def _render_report(
    manifest: dict[str, Any], cycles: list[Any], budget: dict[str, Any],
    events: list[dict[str, Any]], started: datetime, finished: datetime,
    status: str, stop_reason: str,
) -> str:
    attempts = budget.get("attempts", [])
    initial = manifest["initial_state"]
    final = (cycles[-1].result_perception.model_dump(mode="json")
             if cycles and cycles[-1].result_perception else initial)
    initial_biology = initial.get("biology") or {}
    final_biology = final.get("biology") or initial_biology
    keys = ("health", "energy", "hunger", "thirst")
    delta = {key: (final_biology.get(key) - initial_biology.get(key)
                   if key in final_biology and key in initial_biology else None) for key in keys}
    latencies = [item["latency_ms"] for item in attempts if item.get("latency_ms") is not None]
    token_fields = ("prompt_tokens", "completion_tokens", "total_tokens")
    token_totals = {
        key: (sum(item[key] for item in attempts if item.get(key) is not None)
              if any(item.get(key) is not None for item in attempts) else "indisponível")
        for key in token_fields
    }
    accepted = sum(cycle.result_status == "succeeded" for cycle in cycles)
    rejected = sum(cycle.status == "rejected" or cycle.result_status == "rejected" for cycle in cycles)
    distance = 0.0
    positions = [initial["fox_position"]]
    positions.extend(cycle.result_perception.fox_position.model_dump(mode="json")
                     for cycle in cycles if cycle.result_perception is not None)
    for first, second in zip(positions, positions[1:]):
        distance += hypot(second["x"] - first["x"], second["y"] - first["y"])
    resources_consumed = sum(
        (cycle.biological_transition or {}).get("resource_units_consumed", 0.0)
        for cycle in cycles
    )
    discoveries = [discovery for cycle in cycles for discovery in cycle.discoveries]
    memories = [memory for cycle in cycles for memory in cycle.memories_used]
    lines = [
        "# E-005 — Experimento de comportamento motivado", "",
        f"**Estado: {'EXPERIMENTO CONCLUÍDO' if status == 'completed' else 'EXPERIMENTO INTERROMPIDO'}.**", "",
        "## Hipótese e método", "",
        "Avaliar como o modelo usa fisiologia, motivações, objetivo e resultados anteriores em uma única operação supervisionada, "
        "com no máximo três ciclos/chamadas, sem retries. Uma resposta coerente não demonstra consciência nem causalidade motivacional.", "",
        "## Configuração e autorização", "",
        f"- Operação/sessão/agente: `{EXPERIMENT_ID}` / `{manifest['session_id']}` / `{AGENT_ID}`.",
        f"- Período UTC: {started.isoformat()} — {finished.isoformat()}.",
        f"- Modelo/endpoint: `{MODEL_ID}` / `{NIM_ENDPOINT}`.",
        f"- Escopo: {MAX_CYCLES} ciclos, {MAX_CALLS} chamadas, retries 0; max_tokens {MAX_TOKENS}; timeout {TIMEOUT_SECONDS}s; stream=false.",
        f"- Banco exclusivo: `{manifest['database']}`; schema v{manifest['schema_version_sqlite']}.",
        f"- Encerramento: `{status}` / `{stop_reason}`.",
        "- A autorização foi solicitada ao operador pelo terminal local; nenhum segredo é incluído neste relatório.", "",
        "## Estado e motivações iniciais", "",
        f"- Tick {initial['tick']}; posição `{json.dumps(initial['fox_position'], ensure_ascii=False)}`.",
        f"- Fisiologia: `{json.dumps(initial_biology, ensure_ascii=False)}`.",
        f"- Motivações: `{json.dumps(manifest['initial_motivations'], ensure_ascii=False)}`.",
        f"- Objetivo interno: `{json.dumps(manifest['initial_goal'], ensure_ascii=False)}`.",
        f"- Recursos perceptíveis: `{json.dumps(manifest['initial_resources'], ensure_ascii=False)}`.",
        "- A sede ativou hidratação; a prioridade selecionada foi calculada pelos pesos RAP-009 sem alteração.", "",
        "## Resultados por ciclo", "",
    ]
    for index, cycle in enumerate(cycles, 1):
        before = cycle.perception.model_dump(mode="json")
        after = cycle.result_perception.model_dump(mode="json") if cycle.result_perception else None
        decision = {
            "objective": cycle.objective,
            "action": {"kind": cycle.action_kind, "parameters": cycle.action_parameters},
            "operational_rationale": cycle.operational_rationale,
        }
        lines.extend([
            f"### Ciclo {index}", "",
            f"- Tick/posição antes: {cycle.perception_tick} / `{json.dumps(before.get('fox_position'), ensure_ascii=False)}`.",
            f"- Fisiologia antes: `{json.dumps(before.get('biology'), ensure_ascii=False)}`.",
            f"- Motivações: `{json.dumps(cycle.motivation_snapshot, ensure_ascii=False)}`.",
            f"- Objetivo ativo: `{json.dumps(cycle.active_goal, ensure_ascii=False)}`.",
            f"- Memórias fornecidas: `{json.dumps(cycle.memory_summaries, ensure_ascii=False)}`; IDs `{json.dumps(cycle.memories_used, ensure_ascii=False)}`.",
            f"- Contexto efetivo (JSON após compactação): {len(cycle.provider_context or '')} caracteres.",
            "```json", cycle.provider_context or "indisponível", "```",
            f"- Decisão estruturada: `{json.dumps(decision, ensure_ascii=False)}`.",
            f"- Resultado: ciclo `{cycle.status}`; ação `{cycle.result_status or 'nenhuma'}`; erro `{cycle.result_error_code or 'nenhum'}`.",
            f"- Posição/fisiologia depois: `{json.dumps(after.get('fox_position'), ensure_ascii=False) if after else 'indisponível'}` / `{json.dumps(after.get('biology'), ensure_ascii=False) if after else 'indisponível'}`.",
            f"- Transição fisiológica: `{json.dumps(cycle.biological_transition, ensure_ascii=False)}`.",
            f"- Objetivo/motivações após ação: `{json.dumps(cycle.post_action_goal, ensure_ascii=False)}` / `{json.dumps(cycle.post_action_motivations, ensure_ascii=False)}`.",
            f"- Transições de objetivo: `{json.dumps(cycle.goal_transitions, ensure_ascii=False)}`.",
            f"- Finish reason `{cycle.finish_reason or 'indisponível'}`; tokens `{json.dumps(cycle.token_usage, ensure_ascii=False)}`; latência `{cycle.provider_latency_ms if cycle.provider_latency_ms is not None else 'indisponível'} ms`.", "",
        ])
    lines.extend([
        "## Estado final e métricas", "",
        f"- Fisiologia final: `{json.dumps(final_biology, ensure_ascii=False)}`; variações: `{json.dumps(delta, ensure_ascii=False)}`.",
        f"- Motivações finais: `{json.dumps(cycles[-1].post_action_motivations if cycles else manifest['initial_motivations'], ensure_ascii=False)}`.",
        f"- Chamadas autorizadas: {MAX_CALLS}; reservadas/tentativas: {budget['calls_reserved']}/{len(attempts)}; respostas recebidas: {sum(item.get('outcome') in {'succeeded', 'invalid_response'} for item in attempts)}.",
        f"- Ciclos concluídos: {sum(cycle.status == 'completed' for cycle in cycles)}; ações aceitas/rejeitadas: {accepted}/{rejected}.",
        f"- Unidades de recurso consumidas: {resources_consumed:g}; distância percorrida: {distance:.3f} m; descobertas: {len(discoveries)}; referências de memória: {len(memories)}.",
        f"- Tokens provider prompt/completion/total: {token_totals['prompt_tokens']}/{token_totals['completion_tokens']}/{token_totals['total_tokens']}.",
        f"- Latências por tentativa: `{json.dumps(latencies)}` ms; média: {sum(latencies)/len(latencies) if latencies else 'indisponível'} ms.",
        f"- Eventos WebSocket capturados: {len(events)}.", "",
        "## Comparação histórica com E-004", "",
        "E-004 registrou três chamadas, três ações aceitas, uma descoberta, 6.089 tokens e latência média aproximada de 4,274 s, "
        "sem fisiologia ou objetivos motivacionais. O cenário e o contexto diferem; qualquer diferença observada não pode ser atribuída "
        "exclusivamente ao sistema motivacional.", "",
        "## Interpretação e limitações", "",
        "As decisões e justificativas são observáveis; justificativas são declarações do modelo, não acesso ao raciocínio interno. "
        "A presença de fisiologia/motivações no contexto comprova fornecimento, não uso causal. Os limiares e pesos são parâmetros de simulação, "
        "não biologicamente validados. Não beber água não invalida o experimento. Nenhuma conclusão sobre consciência, emoções ou vontade própria é sustentada.", "",
        "## Eventos WebSocket", "", "| Seq. | Evento |", "|---:|---|",
    ])
    lines.extend(f"| {event.get('sequence')} | `{event.get('event_type')}` |" for event in events)
    lines.extend(["", "## Recomendações para a RAP-010", "",
                  "Usar os registros observados para formular hipóteses que possam ser comparadas em sessões mock controladas; preservar a distinção entre estado computacional e experiência subjetiva.", ""])
    return "\n".join(lines)


def _replace_report(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        with temp.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        temp.replace(path)
    finally:
        if temp.exists():
            temp.unlink()


@contextmanager
def _exclusive_lock(path: Path = LOCK_PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        handle.seek(0, os.SEEK_END)
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise RuntimeError("Outra instância já controla a operação E-005.") from None
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise RuntimeError("Outra instância já controla a operação E-005.") from None
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare and run the one bounded E-005 operation.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prepare", action="store_true", help="Create the fresh blocked E-005 database.")
    group.add_argument("--viewer-preflight", action="store_true", help="Serve only its read-only initial snapshot.")
    group.add_argument("--run", action="store_true", help="Require an interactive operator's explicit consent, then run once.")
    args = parser.parse_args()
    try:
        with _exclusive_lock():
            if args.prepare:
                manifest = asyncio.run(prepare_e005(
                    Settings(), db_path=DB_PATH, manifest_path=MANIFEST_PATH,
                ))
                print(json.dumps({
                    "experiment_id": EXPERIMENT_ID, "session_id": manifest["session_id"],
                    "model": MODEL_ID, "endpoint": NIM_ENDPOINT,
                    "max_cycles": MAX_CYCLES, "max_calls": MAX_CALLS, "retries": 0,
                    "initial_biology": {key: manifest["initial_state"]["biology"][key]
                                        for key in ("health", "energy", "hunger", "thirst")},
                    "initial_motivation": manifest["initial_goal"]["goal_type"],
                    "database": str(DB_PATH), "report": str(REPORT_PATH),
                    "authorization_state": "blocked", "calls_reserved": 0,
                }, ensure_ascii=False, indent=2))
            elif args.viewer_preflight:
                asyncio.run(viewer_preflight())
            else:
                result = asyncio.run(run_e005(
                    Settings(), db_path=DB_PATH, manifest_path=MANIFEST_PATH,
                    report_path=REPORT_PATH,
                ))
                print(json.dumps(result, ensure_ascii=False, indent=2))
    except KeyboardInterrupt:
        print("E-005 stopped locally; no retry or additional call was attempted.")


if __name__ == "__main__":
    main()
