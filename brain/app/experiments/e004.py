"""One-shot E-004 preparation and locally authorized real experiment runner."""

from __future__ import annotations

import argparse
import asyncio
import json
from math import hypot
import os
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Iterator
from uuid import uuid4

import uvicorn
from fastapi import FastAPI

from app.api.routes import live_session_websocket
from app.cognition.models import CycleRecord
from app.config import Settings, get_settings
from app.experiments.supervised import SupervisedExecutionService
from app.live.events import LiveEventHub
from app.memory.sqlite_store import CURRENT_SCHEMA_VERSION, MemoryStoreError, SQLiteMemoryStore
from app.providers.endpoints import canonicalize_nvidia_endpoint
from app.providers.nvidia_nim import NvidiaNimProvider
from app.security.local_authorization import AuthorizationScope
from app.simulation.world import SimulationWorld, create_experimental_clearing

EXPERIMENT_ID = "E-004"
AGENT_ID = "fox-e004"
DISPLAY_NAME = "Raposa E-004"
MODEL_ID = "nvidia/nemotron-3-ultra-550b-a55b"
NIM_ENDPOINT = "https://integrate.api.nvidia.com/v1"
MAX_CYCLES = 3
MAX_CALLS = 3
ROOT = Path(__file__).resolve().parents[3]
DB_PATH = ROOT / "data" / "experiments" / "E-004.sqlite3"
MANIFEST_PATH = ROOT / "data" / "experiments" / "E-004-prepared.json"
REPORT_PATH = ROOT / "docs" / "rap-007b2c-e004-real-experiment.md"
LOCK_PATH = ROOT / "data" / "experiments" / ".E-004.lock"
VIEW_HOST = "127.0.0.1"
VIEW_PORT = 8000
EXPLORATION_GUIDANCE = (
    "Explore o ambiente de forma livre e prudente, usando apenas o que está perceptível "
    "e respeitando as ações disponíveis. Escolha por conta própria o que investigar; "
    "nenhum objeto ou sequência é preferido."
)


def _validate_settings(settings: Settings) -> NvidiaNimProvider:
    if settings.nvidia_model != MODEL_ID:
        raise ValueError("E-004 requires the specifically authorized NVIDIA model.")
    if canonicalize_nvidia_endpoint(settings.nvidia_base_url) != NIM_ENDPOINT:
        raise ValueError("E-004 requires the specifically authorized NVIDIA endpoint.")
    if settings.cognition_max_cycles < MAX_CYCLES:
        raise ValueError("Configured cognition cycle ceiling is below the E-004 limit.")
    provider = NvidiaNimProvider(settings)
    # Local configuration check only. This creates no HTTP request and prints no secret.
    provider.validate_configuration()
    if provider.base_url != NIM_ENDPOINT:
        raise ValueError("Canonical provider endpoint differs from the E-004 authorization.")
    return provider


def _fresh_paths(db_path: Path, manifest_path: Path, report_path: Path) -> None:
    existing = [path for path in (db_path, manifest_path, report_path) if path.exists()]
    if existing:
        raise RuntimeError(
            "E-004 artifacts already exist; the budget will not be reset or reused: "
            + ", ".join(str(path) for path in existing)
        )


def _initial_memory_state() -> dict[str, Any]:
    return {
        "recent_experiences": [],
        "pending_hypotheses": [],
        "discoveries": [],
        "active_goal": None,
    }


async def prepare_e004(
    settings: Settings,
    *,
    db_path: Path,
    manifest_path: Path,
    report_path: Path,
    session_id: str | None = None,
    provider: NvidiaNimProvider | None = None,
) -> dict[str, Any]:
    """Create a fresh, unauthorized E-004 budget and safe initial-state manifest."""
    concrete = provider or _validate_settings(settings)
    if type(concrete) is not NvidiaNimProvider or concrete._settings is not settings:
        raise ValueError("E-004 requires the direct NVIDIA provider using its operation settings.")
    if concrete.model != MODEL_ID or concrete.base_url != NIM_ENDPOINT:
        raise ValueError("Provider configuration does not match the E-004 authorization.")
    concrete.validate_configuration()
    _fresh_paths(db_path, manifest_path, report_path)

    sid = session_id or uuid4().hex
    if len(sid) != 32 or any(char not in "0123456789abcdef" for char in sid.lower()):
        raise ValueError("E-004 session id must be a 32-character UUID hex string.")
    world = create_experimental_clearing()
    initial_state = world.perceive()
    store = await SQLiteMemoryStore.open(
        db_path, agent_id=AGENT_ID, display_name=DISPLAY_NAME, session_id=sid
    )
    suspended = False
    try:
        service = SupervisedExecutionService(
            store, settings, experiment_id=EXPERIMENT_ID,
            max_cycles=MAX_CYCLES, max_calls=MAX_CALLS,
            provider=concrete, mode="real", world=world,
            persist_provider_context=True,
            context_guidance=EXPLORATION_GUIDANCE,
        )
        budget = await service.prepare()
        schema_version = await store.schema_version()
        if (
            schema_version != CURRENT_SCHEMA_VERSION
            or budget["execution_state"] != "prepared"
            or budget["authorization_state"] != "blocked"
            or budget["calls_reserved"] != 0
            or await store.list_cognitive_cycles(limit=1)
            or await store.recent_experiences(100)
            or await store.pending_hypotheses(100)
        ):
            raise MemoryStoreError("Fresh E-004 database failed its preauthorization invariants.")
        discovered = []
        for obj in initial_state.visible_objects:
            discovered.extend(await store.discoveries_for_object(obj.object_ref.object_id))
        if discovered:
            raise MemoryStoreError("Fresh E-004 memory unexpectedly contains prior discoveries.")

        manifest = {
            "schema_version": 1,
            "experiment_id": EXPERIMENT_ID,
            "session_id": sid,
            "agent_id": AGENT_ID,
            "database": str(db_path.resolve()),
            "prepared_at": datetime.now(UTC).isoformat(),
            "provider": "NVIDIA NIM",
            "model": concrete.model,
            "endpoint": concrete.base_url,
            "max_cycles": MAX_CYCLES,
            "max_calls": MAX_CALLS,
            "retries": 0,
            "stream": False,
            "max_tokens": settings.nvidia_max_tokens,
            "timeout_seconds": settings.nvidia_timeout_seconds,
            "inference_settings_source": "existing brain/.env settings; no overrides",
            "schema_version_sqlite": schema_version,
            "initial_state": initial_state.model_dump(mode="json"),
            "initial_memory": _initial_memory_state(),
            "initial_budget": {
                "authorization_state": budget["authorization_state"],
                "execution_state": budget["execution_state"],
                "max_cycles": budget["max_cycles"],
                "max_calls": budget["max_calls"],
                "calls_reserved": budget["calls_reserved"],
            },
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        with manifest_path.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        report_path.write_text(_render_prepared_report(manifest), encoding="utf-8", newline="\n")
        await store.suspend_prepared_session(EXPERIMENT_ID)
        suspended = True
        return manifest
    finally:
        if not suspended:
            await store.close()


class _E004Snapshot:
    def __init__(
        self, store: SQLiteMemoryStore, world: SimulationWorld,
        hub: LiveEventHub, execution: SupervisedExecutionService | None,
    ) -> None:
        self.store = store
        self.world = world
        self.hub = hub
        self.execution = execution

    async def snapshot_payload(self, session_id: str) -> dict[str, Any] | None:
        if session_id != self.store.session_id:
            return None
        orchestrator = self.execution.orchestrator if self.execution else None
        if orchestrator is not None:
            async with orchestrator._execution_lock:
                return await self._payload()
        return await self._payload()

    async def _payload(self) -> dict[str, Any]:
        state = self.world.perceive()
        cycles = await self.store.list_cognitive_cycles(limit=1, session_id=self.store.session_id)
        last = cycles[0] if cycles else None
        budget = await self.store.call_budget_state(EXPERIMENT_ID)
        return {
            "status": "active",
            "operation_status": budget["execution_state"],
            "agent_id": self.store.agent_id,
            "fox_position": state.fox_position.model_dump(mode="json"),
            "fox_heading_degrees": state.fox_heading_degrees,
            "biology": state.biology,
            "resources": state.resources,
            "objects": [{
                "object_id": obj.object_ref.object_id,
                "appearance": obj.appearance,
                "distance_m": obj.distance_m,
                "bearing_degrees": obj.bearing_degrees,
                "apparent_properties": obj.apparent_properties,
                "apparent_state": obj.apparent_state,
                "discovered_properties": [p.model_dump(mode="json") for p in obj.discovered_properties],
            } for obj in state.visible_objects],
            "current_goal": await self.store.current_goal(),
            "active_goal": await self.store.current_goal_record(),
            "goal_transitions": await self.store.goal_transitions(limit=50),
            "motivations": (
                last.post_action_motivations
                if last and last.post_action_evaluated
                else (last.motivation_snapshot if last else [])
            ),
            "last_cycle_completed": ({
                "cycle_id": str(last.cycle_id), "status": last.status,
                "objective": last.objective, "action_kind": last.action_kind,
            } if last else None),
            "last_sequence": self.hub.last_sequence(self.store.session_id),
        }


def _observer_app(
    session_id: str, store: SQLiteMemoryStore, world: SimulationWorld,
    hub: LiveEventHub, execution: SupervisedExecutionService | None,
) -> FastAPI:
    application = FastAPI(
        title="E-004 local read-only viewer",
        openapi_url=None, docs_url=None, redoc_url=None,
    )
    application.state.live_events = hub
    application.state.live_demo = _E004Snapshot(store, world, hub, execution)
    application.add_api_websocket_route("/ws/sessions/{session_id}", live_session_websocket)
    return application


async def _start_viewer(application: FastAPI, port: int = VIEW_PORT) -> tuple[uvicorn.Server, asyncio.Task]:
    config = uvicorn.Config(application, host=VIEW_HOST, port=port, log_level="warning")
    server = uvicorn.Server(config)
    task = asyncio.create_task(server.serve(), name="e004-read-only-websocket")
    for _ in range(200):
        if server.started:
            return server, task
        if task.done():
            await task
            raise RuntimeError("E-004 local viewer server stopped before startup.")
        await asyncio.sleep(0.025)
    server.should_exit = True
    await asyncio.gather(task, return_exceptions=True)
    raise RuntimeError("E-004 local viewer did not start; no authorization was requested.")


async def viewer_preflight(
    *, db_path: Path = DB_PATH, manifest_path: Path = MANIFEST_PATH, port: int = VIEW_PORT
) -> None:
    manifest = _load_manifest(manifest_path, db_path)
    store = await SQLiteMemoryStore.open(
        db_path, agent_id=AGENT_ID, display_name=DISPLAY_NAME,
        session_id=manifest["session_id"],
    )
    server = None
    task = None
    suspend_after_view = False
    try:
        state = await store.call_budget_state(EXPERIMENT_ID)
        if (state["execution_state"] != "prepared" or state["authorization_state"] != "blocked"
                or state["calls_reserved"] != 0):
            raise MemoryStoreError("Viewer preflight only accepts the untouched, unauthorized E-004.")
        suspend_after_view = True
        hub = LiveEventHub()
        world = create_experimental_clearing()
        application = _observer_app(manifest["session_id"], store, world, hub, None)
        server, task = await _start_viewer(application, port)
        print("E-004 viewer-only preflight; no provider, authorization, or cognitive cycle started.")
        print(f"Session: {manifest['session_id']}")
        print(f"WebSocket: ws://{VIEW_HOST}:{port}/ws/sessions/{manifest['session_id']}")
        print("Connect the open Godot viewer, verify the initial snapshot, then press Ctrl+C here.")
        await task
    finally:
        if server is not None and not task.done():
            server.should_exit = True
            await asyncio.gather(task, return_exceptions=True)
        if suspend_after_view:
            await store.suspend_prepared_session(EXPERIMENT_ID)
        else:
            await store.close()


async def run_e004(
    settings: Settings,
    *,
    db_path: Path,
    manifest_path: Path,
    report_path: Path,
    port: int = VIEW_PORT,
) -> dict[str, Any]:
    manifest = _load_manifest(manifest_path, db_path)
    provider = _validate_settings(settings)
    if (
        settings.nvidia_max_tokens != manifest["max_tokens"]
        or settings.nvidia_timeout_seconds != manifest["timeout_seconds"]
    ):
        raise ValueError("E-004 inference settings changed since preparation; no call was made.")
    store = await SQLiteMemoryStore.open(
        db_path, agent_id=AGENT_ID, display_name=DISPLAY_NAME,
        session_id=manifest["session_id"],
    )
    server = None
    server_task = None
    event_queue = None
    collector_task = None
    recorded_events: list[dict[str, Any]] = []
    try:
        state = await store.call_budget_state(EXPERIMENT_ID)
        existing_cycles = await store.list_cognitive_cycles(limit=1, session_id=manifest["session_id"])
        if (
            state["execution_state"] != "prepared"
            or state["authorization_state"] != "blocked"
            or state["calls_reserved"] != 0
            or state["status"] != "active"
            or existing_cycles
        ):
            raise MemoryStoreError("E-004 is not a fresh unauthorized operation; it will not be reset.")
        world = create_experimental_clearing()
        if world.perceive().model_dump(mode="json") != manifest["initial_state"]:
            raise MemoryStoreError("E-004 initial world differs from its prepared manifest.")
        hub = LiveEventHub()
        execution = SupervisedExecutionService(
            store, settings, experiment_id=EXPERIMENT_ID,
            max_cycles=MAX_CYCLES, max_calls=MAX_CALLS,
            provider=provider, mode="real", event_publisher=hub.publish,
            world=world, persist_provider_context=True,
            context_guidance=EXPLORATION_GUIDANCE,
        )
        scope = execution.authorization_scope()
        _check_scope(scope, manifest)
        observer = _observer_app(manifest["session_id"], store, world, hub, execution)
        server, server_task = await _start_viewer(observer, port)

        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise RuntimeError("Run E-004 in an interactive local terminal; no authorization was requested.")
        print("E-004 is prepared and still unauthorized. No cycle starts on viewer connection.")
        print(f"Operation: {EXPERIMENT_ID}; session: {manifest['session_id']}")
        print(f"Model: {MODEL_ID}; endpoint: {NIM_ENDPOINT}; cycles/calls: 3/3; retries: 0")
        print(f"Database: {db_path.resolve()}")
        print(f"Godot WebSocket: ws://{VIEW_HOST}:{port}/ws/sessions/{manifest['session_id']}")
        print("Connect Godot and verify the initial snapshot before proceeding.")
        await _wait_for_console_enter("After the viewer is connected, press Enter to continue: ")
        if hub.subscriber_count(manifest["session_id"]) < 1:
            raise RuntimeError("Godot viewer is not connected; authorization and execution were not started.")

        # This is the existing local TTY consent mechanism. Never synthesize this input.
        approval = execution.request_local_authorization()
        authorized = await execution.authorize(approval)
        if authorized["calls_reserved"] != 0 or authorized["execution_state"] != "prepared":
            raise MemoryStoreError("E-004 changed before its first provider admission.")

        event_queue = hub.subscribe(manifest["session_id"])
        collector_task = asyncio.create_task(_collect_events(event_queue, recorded_events))
        hub.publish(manifest["session_id"], "operation.started", {
            "operation_id": EXPERIMENT_ID, "max_cycles": MAX_CYCLES,
            "max_calls": MAX_CALLS, "mode": "real",
        })
        started_at = datetime.now(UTC)
        status = "aborted"
        stop_reason = "execution_error"
        try:
            result = await execution.run()
            status, stop_reason = result.status, result.stop_reason
        except asyncio.CancelledError:
            # SupervisedExecutionService marks the operation aborted and never refunds
            # a potentially transmitted reservation. Persist the interrupted report.
            await asyncio.sleep(0)
            current = await execution.status()
            status = current["execution_state"]
            stop_reason = current["stop_reason"] or "operator_interrupt"
        except Exception as exc:
            current = await execution.status()
            status = current["execution_state"]
            stop_reason = current["stop_reason"] or f"execution_error:{type(exc).__name__}"
        finished_at = datetime.now(UTC)
        hub.publish(manifest["session_id"], "operation.completed", {
            "operation_id": EXPERIMENT_ID, "status": status, "stop_reason": stop_reason,
        })
        await asyncio.sleep(0)
        cycles = await store.list_cognitive_cycles(
            limit=500, session_id=manifest["session_id"], experiment_id=EXPERIMENT_ID
        )
        cycles.reverse()
        budget = await store.call_budget_state(EXPERIMENT_ID)
        output = _render_result_report(
            manifest, cycles, budget, recorded_events,
            started_at=started_at, completed_at=finished_at,
            status=status, stop_reason=stop_reason, final_position=world.perceive().fox_position.model_dump(mode="json"),
        )
        _replace_report(report_path, output)
        return {"experiment_id": EXPERIMENT_ID, "session_id": manifest["session_id"],
                "status": status, "stop_reason": stop_reason,
                "calls_reserved": budget["calls_reserved"], "cycles": len(cycles),
                "report": str(report_path)}
    finally:
        if collector_task is not None:
            collector_task.cancel()
            await asyncio.gather(collector_task, return_exceptions=True)
        if event_queue is not None:
            hub.unsubscribe(manifest["session_id"], event_queue)
        if server is not None and not server_task.done():
            server.should_exit = True
            await asyncio.gather(server_task, return_exceptions=True)
        try:
            await store.suspend_prepared_session(EXPERIMENT_ID)
        except MemoryStoreError:
            await store.close()


async def _collect_events(queue: asyncio.Queue, destination: list[dict[str, Any]]) -> None:
    while True:
        event = await queue.get()
        if event is None:
            return
        destination.append(event.model_dump(mode="json"))


async def _wait_for_console_enter(prompt: str) -> None:
    """Read an interactive Windows console line without blocking the WebSocket loop."""
    if os.name != "nt":
        await asyncio.to_thread(input, prompt)
        return
    import msvcrt

    print(prompt, end="", flush=True)
    line: list[str] = []
    while True:
        if not msvcrt.kbhit():
            await asyncio.sleep(0.05)
            continue
        char = msvcrt.getwch()
        if char in {"\r", "\n"}:
            print()
            return
        if char == "\x03":
            raise KeyboardInterrupt
        if char == "\b":
            if line:
                line.pop()
                print("\b \b", end="", flush=True)
            continue
        line.append(char)
        print(char, end="", flush=True)


def _check_scope(scope: AuthorizationScope, manifest: dict[str, Any]) -> None:
    if (
        scope.experiment_id != manifest["experiment_id"]
        or scope.session_id != manifest["session_id"]
        or scope.max_cycles != MAX_CYCLES
        or scope.max_calls != MAX_CALLS
        or scope.model != manifest["model"]
        or scope.base_url != manifest["endpoint"]
    ):
        raise MemoryStoreError("E-004 authorization scope differs from its prepared manifest.")


def _load_manifest(manifest_path: Path, db_path: Path) -> dict[str, Any]:
    if not db_path.is_file() or not manifest_path.is_file():
        raise FileNotFoundError("Run --prepare once before E-004 viewer or execution commands.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        manifest.get("experiment_id") != EXPERIMENT_ID
        or manifest.get("database") != str(db_path.resolve())
        or manifest.get("max_cycles") != MAX_CYCLES
        or manifest.get("max_calls") != MAX_CALLS
        or manifest.get("retries") != 0
        or manifest.get("model") != MODEL_ID
        or manifest.get("endpoint") != NIM_ENDPOINT
    ):
        raise MemoryStoreError("E-004 manifest does not match the fixed one-shot experiment scope.")
    return manifest


def _render_result_report(
    manifest: dict[str, Any], cycles: list[CycleRecord], budget: dict[str, Any],
    events: list[dict[str, Any]], *, started_at: datetime, completed_at: datetime,
    status: str, stop_reason: str, final_position: dict[str, float],
) -> str:
    attempts = budget.get("attempts", [])
    def sum_optional(key: str) -> int | float | str:
        values = [item[key] for item in attempts if item.get(key) is not None]
        return sum(values) if values else "indisponível"

    input_tokens = sum_optional("prompt_tokens")
    output_tokens = sum_optional("completion_tokens")
    total_tokens = sum_optional("total_tokens")
    latency_values = [item["latency_ms"] for item in attempts if item.get("latency_ms") is not None]
    latency_total: int | float | str = sum(latency_values) if latency_values else "indisponível"
    latency_average: int | float | str = (
        sum(latency_values) / len(latency_values) if latency_values else "indisponível"
    )
    targets = set()
    explored_targets = set()
    for cycle in cycles:
        target = cycle.action_parameters.get("target")
        if isinstance(target, dict) and target.get("object_id") and cycle.result_status == "succeeded":
            targets.add(target["object_id"])
            if cycle.action_kind in {"inspect", "observe"}:
                explored_targets.add(target["object_id"])
    discoveries = [d for cycle in cycles for d in cycle.discoveries]
    positions = [manifest["initial_state"]["fox_position"]]
    positions.extend(
        cycle.result_perception.fox_position.model_dump(mode="json")
        for cycle in cycles if cycle.result_perception is not None
    )
    distance_traveled = sum(
        hypot(second["x"] - first["x"], second["y"] - first["y"])
        for first, second in zip(positions, positions[1:])
    )
    lines = [
        "# RAP-007B.2C — E-004: Exploração cognitiva real integrada", "",
        f"**Estado: EXPERIMENTO {('CONCLUÍDO' if status == 'completed' else 'INTERROMPIDO')}.**", "",
        "## Configuração e autorização", "",
        f"- Início/fim UTC: {started_at.isoformat()} / {completed_at.isoformat()}.",
        f"- Operação/sessão/agente: `{EXPERIMENT_ID}` / `{manifest['session_id']}` / `{AGENT_ID}`.",
        f"- Modelo/endpoint: `{manifest['model']}` / `{manifest['endpoint']}`.",
        f"- Limites: {MAX_CYCLES} ciclos, {MAX_CALLS} chamadas; retries=0; max_tokens={manifest['max_tokens']}; stream=false.",
        f"- Banco: `{manifest['database']}`; status `{budget['execution_state']}`; motivo `{stop_reason}`.",
        "- Autorização local foi solicitada pelo TTY do runner para esta operação; nenhum dado de credencial foi registrado.", "",
        "## Estado inicial e resultados por ciclo", "",
        f"- Estado inicial: posição `{manifest['initial_state']['fox_position']}`, tick 0, "
        "objetivo ativo nenhum, sem experiências, hipóteses ou descobertas anteriores.",
        "- Estado final da raposa: posição `" + json.dumps(final_position) + "`; "
        f"ciclos registrados: {len(cycles)}.", "",
    ]
    for index, cycle in enumerate(cycles, 1):
        decision = {
            "objective": cycle.objective,
            "action": {"kind": cycle.action_kind, "parameters": cycle.action_parameters},
            "operational_rationale": cycle.operational_rationale,
            "hypothesis": cycle.hypothesis_statement,
        }
        lines.extend([
            f"### Ciclo {index} — `{cycle.cycle_id}`", "",
            f"- Tick/percepção: {cycle.perception_tick}; fox={cycle.perception.fox_position.model_dump_json()}.",
            f"- Objetivo: {cycle.objective or 'nenhum'}; memórias relevantes: `{json.dumps(cycle.memories_used, ensure_ascii=False)}`.",
            f"- Contexto efetivamente enviado (segmento CONTEXTO do prompt, após limite local): `{len(cycle.provider_context or '')}` caracteres.",
            "", "```text", cycle.provider_context or "indisponível", "```", "",
            f"- Decisão estruturada: `{json.dumps(decision, ensure_ascii=False)}`.",
            f"- Resultado: cycle={cycle.status}; action={cycle.result_status or 'nenhuma'}; "
            f"erro={cycle.result_error_code or 'nenhum'}; posição após={cycle.result_perception.fox_position.model_dump_json() if cycle.result_perception else 'indisponível'}.",
            f"- Descobertas: `{json.dumps(cycle.discoveries, ensure_ascii=False)}`.",
            f"- Finish reason={cycle.finish_reason or 'indisponível'}; tokens={json.dumps(cycle.token_usage, ensure_ascii=False)}; "
            f"latência_ms={cycle.provider_latency_ms if cycle.provider_latency_ms is not None else 'indisponível'}; "
            f"fallback={'sim' if cycle.validation_error_type else 'não'}.", "",
        ])
    lines.extend([
        "## Métricas", "",
        f"- Limite autorizado: {MAX_CALLS}; tentativas reservadas: {budget['calls_reserved']}; "
        f"respostas provider estruturais/recebidas: {sum(1 for item in attempts if item.get('outcome') in {'succeeded', 'invalid_response'})}; "
        f"ciclos concluídos: {sum(1 for cycle in cycles if cycle.status == 'completed')}.",
        f"- Ações aceitas: {sum(1 for cycle in cycles if cycle.action_available_at_decision and cycle.result_status == 'succeeded')}; "
        f"rejeitadas: {sum(1 for cycle in cycles if cycle.status == 'rejected' or cycle.result_status == 'rejected')}.",
        f"- Alvos de ações bem-sucedidas: {', '.join(sorted(targets)) or 'nenhum'}; "
        f"objetos inspecionados/observados com sucesso: {', '.join(sorted(explored_targets)) or 'nenhum'}; "
        f"descobertas: {len(discoveries)}; memórias recuperadas por ciclo: "
        f"{sum(len(cycle.memories_used) for cycle in cycles)}.",
        f"- Tokens entrada/saída/total reportados: {input_tokens}/{output_tokens}/{total_tokens}.",
        f"- Latências individuais (ms): {[item.get('latency_ms') for item in attempts]}; "
        f"acumulada: {latency_total}; média: {latency_average}.",
        f"- Distância percorrida calculada pelas posições autoritativas inicial e pós-ciclo: {distance_traveled:.3f} m.",
        "", "## Eventos WebSocket", "",
        "| Sequência | Evento | Timestamp |", "|---:|---|---|",
    ])
    lines.extend(
        f"| {event['sequence']} | `{event['event_type']}` | {event['timestamp']} |"
        for event in events
    )
    lines.extend([
        "", "## Avaliação científica", "",
        "Separe decisões observadas das interpretações. A presença de um item no contexto demonstra que foi fornecido, "
        "não que causou a decisão. A justificativa operacional é texto declarado pelo modelo, não acesso ao seu raciocínio interno.",
        "A descoberta de basalto não é critério de sucesso; ausência de descoberta não invalida a operação.",
        "Três ciclos nesta sessão não demonstram consciência, emoções, aprendizado generalizável ou autonomia.",
        "A comparação com E-001, E-002 e E-003 deve considerar seus registros históricos e diferenças de metodologia; "
        "os experimentos anteriores não foram executados nem alterados.",
        "", "### Referência histórica", "",
        "| Experimento | Tentativas/ciclos | Observação registrada | Tokens in/out/total | Latência acumulada |",
        "|---|---:|---|---:|---:|",
        "| E-001 | 1/1 | Resposta inválida; nenhuma ação | 570/128/698 | 6.309 ms |",
        "| E-002 | 1/1 | Inspect rejeitado fora do alcance; parada | 659/185/844 | 5.336 ms |",
        "| E-003 Fase B | 3/3 | Approach, inspect e observe; descoberta e memória usadas | 5.848/494/6.342 | 18.183 ms |",
        f"| E-004 | {budget['calls_reserved']}/{len(cycles)} | {status}/{stop_reason} | "
        f"{input_tokens}/{output_tokens}/{total_tokens} | {latency_total} ms |",
        "", "## Integridade", "",
        f"- Orçamento final: {budget['calls_reserved']}/3; restantes={budget['remaining']}; "
        f"estado={budget['execution_state']}; stop_reason={budget['stop_reason']}.",
        "- Todas as tentativas contam, inclusive falhas; nenhuma reserva é reembolsada ou reutilizada.",
        "- Raw response e reasoning_content não são preservados pelo adaptador. A decisão estruturada validada e os metadados estão registrados.",
        "- API key não foi incluída no banco, eventos ou relatório.",
    ])
    return "\n".join(lines) + "\n"


def _render_prepared_report(manifest: dict[str, Any]) -> str:
    initial = manifest["initial_state"]
    return "\n".join([
        "# RAP-007B.2C — E-004: Exploração cognitiva real integrada", "",
        "**Estado: EXPERIMENTO NÃO EXECUTADO — preparado, aguardando confirmação local do operador.**", "",
        "## Hipótese e metodologia", "",
        "Avaliar em até três ciclos a coerência perceptiva e física, continuidade entre decisões, "
        "uso de memória e iniciativa de exploração do modelo real. O modelo não recebeu instrução "
        "sobre alvo ou sequência de ações. A execução é serial, sem retries e para na primeira falha, "
        "resposta inválida ou ação rejeitada.", "",
        "## Configuração", "",
        f"- Operação/sessão/agente: `{manifest['experiment_id']}` / `{manifest['session_id']}` / `{manifest['agent_id']}`.",
        f"- Provider/modelo/endpoint: `{manifest['provider']}` / `{manifest['model']}` / `{manifest['endpoint']}`.",
        f"- Limites: 3 ciclos, 3 chamadas, retries 0; max_tokens={manifest['max_tokens']}; stream=false; timeout={manifest['timeout_seconds']}s.",
        f"- SQLite exclusivo: `{manifest['database']}`; schema v{manifest['schema_version_sqlite']}.",
        f"- Estado da operação: prepared/blocked; chamadas reservadas: 0; preparado UTC: {manifest['prepared_at']}.",
        "- Credencial validada localmente sem exibição; nenhum transporte externo realizado.", "",
        "## Estado inicial", "",
        f"- Posição: `{initial['fox_position']}`; tick={initial['tick']}; objetivo ativo: nenhum; "
        "primeiro objetivo livre para o modelo.",
        "- A percepção é limitada a objetos visíveis e propriedades aparentes. Memória inicial sem experiências, hipóteses ou descobertas.",
        f"- Orientação neutra transmitida em cada contexto: `{EXPLORATION_GUIDANCE}`",
        "- Basalto não está na percepção nem na memória; não foi indicado ao modelo.",
        "", "```json", json.dumps(initial, ensure_ascii=False, indent=2), "```", "",
        "## Procedimento", "",
        "Execute `python -m app.experiments.e004 --run` em terminal PowerShell interativo. "
        "Conecte o Godot ao ID de sessão exibido, confirme o snapshot inicial e pressione Enter no terminal. "
        "Depois, digite pessoalmente a frase de autorização exibida pelo mecanismo local. Ctrl+C solicita parada.",
        "", "## Resultado", "", "Pendente; nenhuma inferência foi realizada.", "",
    ])


def _replace_report(path: Path, content: str) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(content)
    temp.replace(path)


@contextmanager
def _exclusive_lock(path: Path = LOCK_PATH) -> Iterator[None]:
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
                raise RuntimeError("Outra instância já controla a operação E-004.") from None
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
                raise RuntimeError("Outra instância já controla a operação E-004.") from None
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare and run one locally authorized E-004.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prepare", action="store_true", help="Create the fresh blocked E-004 database.")
    group.add_argument("--viewer-preflight", action="store_true", help="Serve only the read-only initial snapshot.")
    group.add_argument("--run", action="store_true", help="Require local TTY approval, then run once.")
    args = parser.parse_args()
    try:
        with _exclusive_lock():
            if args.prepare:
                manifest = asyncio.run(prepare_e004(
                    get_settings(), db_path=DB_PATH,
                    manifest_path=MANIFEST_PATH, report_path=REPORT_PATH,
                ))
                print(json.dumps({
                    "experiment_id": EXPERIMENT_ID, "session_id": manifest["session_id"],
                    "model": manifest["model"], "endpoint": manifest["endpoint"],
                    "max_cycles": MAX_CYCLES, "max_calls": MAX_CALLS, "retries": 0,
                    "database": str(DB_PATH), "report": str(REPORT_PATH),
                    "authorization_state": "blocked", "calls_reserved": 0,
                }, ensure_ascii=False, indent=2))
            elif args.viewer_preflight:
                asyncio.run(viewer_preflight())
            else:
                result = asyncio.run(run_e004(
                    get_settings(), db_path=DB_PATH,
                    manifest_path=MANIFEST_PATH, report_path=REPORT_PATH,
                ))
                print(json.dumps(result, ensure_ascii=False, indent=2))
    except KeyboardInterrupt:
        print("E-004 viewer/control interrupted locally; no retry was attempted.")


if __name__ == "__main__":
    main()
