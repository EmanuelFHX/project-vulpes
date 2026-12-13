"""Loopback API for an explicitly started, persistent, offline 3D existence."""

from __future__ import annotations

import asyncio
import hmac
import json
import os
import secrets
from contextlib import asynccontextmanager
from ipaddress import ip_address
from pathlib import Path
from typing import Any, Callable, Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import Field

from app.api.routes import live_session_websocket
from app.config import Settings
from app.experiments.persistent_world3d import (
    MAX_CYCLES_PER_RUN, DEFAULT_MAX_TOTAL_CYCLES, DEFAULT_MAX_TOTAL_INFERENCES,
    DEFAULT_SCENARIO, PersistentWorld3DRuntime,
)
from app.live.events import LiveEventHub
from app.memory.sqlite_store import MemoryStoreError
from app.observability.existence_diary import existence_diary
from app.providers.base import RealExecutionBlocked
from app.providers.nvidia_nim import NvidiaNimProvider, ProviderConfigurationError
from app.providers.persistent_real_operation import (
    PersistentRealNimProvider, PersistentRealOperationScope,
)
from app.security.local_authorization import LocalOperatorApproval
from app.security.single_real_operation_lock import SingleRealOperationLock
from app.schemas.contracts import ContractModel

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE = ROOT / "brain" / "data" / "vulpes-v1-existence.sqlite3"
DEFAULT_DATABASE = Path(os.environ.get("VULPES_V1_DATABASE", str(DEFAULT_DATABASE)))
DEFAULT_SCENARIO = Path(os.environ.get("VULPES_V1_SCENARIO", str(DEFAULT_SCENARIO)))
NIM_MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
NIM_ENDPOINT = "https://integrate.api.nvidia.com/v1"


class RunRequest(ContractModel):
    cycles: int = Field(strict=True, ge=1, le=MAX_CYCLES_PER_RUN)
    timeout_seconds: float = Field(default=3600, gt=0, le=3600)
    presentation_mode: Literal["live", "accelerated"] = "live"
    simulation_speed: Literal[0.5, 1.0, 2.0, 5.0, 10.0] = 1.0
    passive_activity_acceleration: bool = False


class PresentationUpdate(ContractModel):
    presentation_mode: Literal["live", "accelerated"] | None = None
    simulation_speed: Literal[0.5, 1.0, 2.0, 5.0, 10.0] | None = None
    passive_activity_acceleration: bool | None = None


class RunOperation(ContractModel):
    operation_id: UUID
    session_id: str
    status: str
    requested_cycles: int
    presentation_mode: Literal["live", "accelerated"] = "live"
    cycles_completed: int = 0
    stop_reason: str | None = None
    error: str | None = None
    result: dict[str, Any] | None = None


class RealOperationRequest(ContractModel):
    max_calls: int = Field(strict=True, ge=1, le=10_000)
    max_tokens: int = Field(strict=True, ge=1, le=1_000_000)
    max_real_seconds: int = Field(strict=True, ge=1, le=3600)
    max_simulation_seconds: int = Field(strict=True, ge=1, le=604_800)
    max_actions: int = Field(strict=True, ge=1, le=10_000)


def create_app(
    *, database_path: str | Path = DEFAULT_DATABASE,
    scenario_path: str | Path = DEFAULT_SCENARIO,
    settings: Settings | None = None,
    real_provider_factory: Callable[[Settings], NvidiaNimProvider] | None = None,
    real_operation_lock_path: str | Path = ROOT / "brain" / "data" / ".persistent-real-operation.lock",
    observatory_token: str | None = None,
) -> FastAPI:
    raw_db_path = Path(database_path)
    if str(database_path) == ":memory:" or not raw_db_path.is_absolute():
        raise ValueError("a persistent absolute SQLite database path is required")
    db_path = raw_db_path.resolve()
    world_path = Path(scenario_path).resolve()
    safe_settings = settings or Settings(_env_file=None, nvidia_api_key=None)
    access_token = observatory_token or os.environ.get("VULPES_OBSERVATORY_TOKEN") or secrets.token_urlsafe(32)

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        hub = LiveEventHub()
        application.state.live_events = hub
        application.state.existence_runtime = None
        application.state.live_demo = _SnapshotAdapter(application)
        application.state.existence_operations = {}
        application.state.existence_tasks = {}
        application.state.real_operation_providers = {}
        application.state.real_operation_tasks = {}
        application.state.real_provider_factory = real_provider_factory or NvidiaNimProvider
        application.state.real_operation_lock = SingleRealOperationLock(real_operation_lock_path)
        application.state.existence_lock = asyncio.Lock()
        yield
        runtime = application.state.existence_runtime
        if runtime is not None:
            await runtime.close()
        application.state.real_operation_lock.release()

    app = FastAPI(title="Project Vulpes — existência offline persistente", version="1.0.0",
                  lifespan=lifespan)
    app.state.observatory_token = access_token

    @app.middleware("http")
    async def loopback_only(request: Request, call_next):
        host = request.client.host if request.client else ""
        try:
            local = ip_address(host).is_loopback
        except ValueError:
            local = False
        if not local:
            return JSONResponse(status_code=403, content={"detail": "Local access only."})
        if ((request.url.path == "/v1/existences"
             or request.url.path.startswith(("/v1/existences/", "/observatory/existences/")))
                and not _has_bearer_token(request.headers.get("authorization"), access_token)):
            return JSONResponse(status_code=401, content={"detail": "Local session authorization required."})
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response

    app.get("/health")(lambda: {"status": "ok", "mode": "offline-persistent"})

    @app.post("/v1/existences")
    async def create_existence(
        request: Request,
        start_time: str | None = Query(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$"),
        physiology_contract_version: int = Query(default=3, ge=1, le=3),
        max_total_cycles: int = Query(default=DEFAULT_MAX_TOTAL_CYCLES, ge=1, le=1_000_000),
        max_total_inferences: int = Query(default=DEFAULT_MAX_TOTAL_INFERENCES, ge=1, le=1_000_000),
    ) -> dict[str, Any]:
        async with request.app.state.existence_lock:
            old = request.app.state.existence_runtime
            if old is not None and (old.status == "running" or any(
                not task.done() for task in request.app.state.existence_tasks.values()
            )):
                raise HTTPException(409, "Pause the active existence before creating another.")
            if old is not None:
                await old.close()
                request.app.state.real_operation_lock.release()
                request.app.state.real_operation_providers.clear()
            try:
                runtime = await PersistentWorld3DRuntime.create(
                    db_path, scenario_path=world_path,
                    settings=safe_settings.model_copy(update={
                        "simulation_start_time": start_time or safe_settings.simulation_start_time,
                    }),
                    physiology_contract_version=physiology_contract_version,
                    max_total_cycles=max_total_cycles,
                    max_total_inferences=max_total_inferences,
                    event_publisher=request.app.state.live_events.publish,
                    presentation_gate=request.app.state.live_events.wait_for_playback_capacity,
                )
            except (ValueError, MemoryStoreError, OSError) as exc:
                raise HTTPException(409, str(exc)) from None
            request.app.state.existence_runtime = runtime
            return await runtime.snapshot()

    @app.post("/v1/existences/{session_id}/resume")
    async def resume_existence(session_id: str, request: Request) -> dict[str, Any]:
        async with request.app.state.existence_lock:
            old = request.app.state.existence_runtime
            if old is not None and (old.status == "running" or any(
                not task.done() for task in request.app.state.existence_tasks.values()
            )):
                raise HTTPException(409, "Pause the active existence before resuming another.")
            if old is not None:
                await old.close()
                request.app.state.real_operation_lock.release()
                request.app.state.real_operation_providers.clear()
            try:
                runtime = await PersistentWorld3DRuntime.resume(
                    db_path, session_id, scenario_path=world_path, settings=safe_settings,
                    event_publisher=request.app.state.live_events.publish,
                    presentation_gate=request.app.state.live_events.wait_for_playback_capacity,
                )
            except (ValueError, MemoryStoreError, OSError) as exc:
                raise HTTPException(409, "No compatible durable existence is available.") from None
            request.app.state.existence_runtime = runtime
            return await runtime.snapshot()

    @app.get("/v1/existences/{session_id}")
    async def existence_snapshot(session_id: str, request: Request) -> dict[str, Any]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        return await runtime.snapshot()

    @app.get("/observatory/cognitive")
    async def cognitive_observatory() -> FileResponse:
        page = Path(__file__).with_name("cognitive_observatory.html")
        if not page.is_file():
            raise HTTPException(404, "Cognitive Observatory page is unavailable.")
        return FileResponse(page, media_type="text/html; charset=utf-8", headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
        })

    @app.get("/observatory/existences/{session_id}")
    async def observatory_existence(session_id: str, request: Request,
                                   response: Response) -> dict[str, Any]:
        response.headers["Cache-Control"] = "no-store"
        response.headers["Referrer-Policy"] = "no-referrer"
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        snapshot = await runtime.snapshot()
        snapshot.pop("functional_entities", None)
        cycles = await runtime.memory.list_cognitive_cycles(limit=100, session_id=session_id)
        diary = await existence_diary(runtime.memory, session_id=session_id, limit=300)
        episodes = await runtime.memory.recent_experiences(limit=30, session_id=session_id)
        hypotheses = [item for item in await runtime.memory.pending_hypotheses(limit=100)
                      if item.session_id == session_id]
        safe_cycles = [{
            "cycle_id": str(item.cycle_id),
            "started_at": item.started_at.isoformat(),
            "completed_at": item.completed_at.isoformat() if item.completed_at else None,
            "status": item.status,
            "objective": item.objective,
            "declared_intention": item.declared_intention,
            "declared_intention_source": item.declared_intention_source,
            "operational_rationale": item.operational_rationale,
            "action_kind": item.action_kind,
            "action_parameters": item.action_parameters,
            "result_status": item.result_status,
            "result_error": item.result_error,
            "validation_reason_code": item.validation_reason_code,
            "decision_diagnostics": item.decision_diagnostics,
            "simulation_time": item.simulation_time,
            "perception_tick": item.perception_tick,
            "discoveries": item.discoveries,
            "memory_summaries": item.memory_summaries,
            "behavior_profile": item.behavior_profile,
            "behavior_updates": item.behavior_updates,
        } for item in reversed(cycles)]
        discoveries: dict[str, dict[str, Any]] = {}
        for item in safe_cycles:
            for discovery in item["discoveries"]:
                if isinstance(discovery, dict):
                    key = str(discovery.get("discovery_id") or repr(sorted(discovery.items())))
                    discoveries[key] = {**discovery, "cycle_id": item["cycle_id"],
                                        "simulation_time": item["simulation_time"]}
        return {
            "snapshot": snapshot,
            "cycles": safe_cycles,
            "diary": [entry.__dict__ for entry in diary],
            "memories": [item.model_dump(mode="json") for item in episodes],
            "hypotheses": [item.model_dump(mode="json") for item in hypotheses],
            "discoveries": list(discoveries.values()),
        }

    @app.post("/v1/existences/{session_id}/runs")
    async def start_existence_run(session_id: str, payload: RunRequest,
                                  request: Request) -> RunOperation:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        async with request.app.state.existence_lock:
            active_real = await runtime.memory.active_persistent_real_operation()
            if active_real is not None:
                raise HTTPException(409, "An explicitly prepared real operation blocks offline cycles.")
            if runtime.status == "running" or any(
                not task.done() for task in request.app.state.existence_tasks.values()
            ):
                raise HTTPException(409, "Existence is already running.")
            operation = RunOperation(operation_id=uuid4(), session_id=session_id,
                                     status="running", requested_cycles=payload.cycles,
                                     presentation_mode=payload.presentation_mode)
            request.app.state.existence_operations[str(operation.operation_id)] = operation
            task = asyncio.create_task(
                _run_operation(runtime, operation, payload), name=f"vulpes-v1-{operation.operation_id}"
            )
            request.app.state.existence_tasks[str(operation.operation_id)] = task
        return operation

    @app.get("/v1/existences/{session_id}/runs/{operation_id}")
    async def existence_run_status(session_id: str, operation_id: UUID,
                                   request: Request) -> RunOperation:
        operation = request.app.state.existence_operations.get(str(operation_id))
        if operation is None or operation.session_id != session_id:
            raise HTTPException(404, "Run operation not found.")
        return operation

    @app.post("/v1/existences/{session_id}/pause")
    async def pause_existence(session_id: str, request: Request) -> dict[str, Any]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        await runtime.pause()
        task = next((task for task in request.app.state.existence_tasks.values()
                     if not task.done()), None)
        if task is None:
            task = next((task for task in request.app.state.real_operation_tasks.values()
                         if not task.done()), None)
        if task is not None:
            await task
        return await runtime.snapshot()

    @app.post("/v1/existences/{session_id}/presentation")
    async def update_existence_presentation(session_id: str, payload: PresentationUpdate,
                                             request: Request) -> dict[str, Any]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        try:
            runtime.update_presentation(**payload.model_dump(exclude_unset=True))
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return await runtime.snapshot()

    @app.post("/v1/existences/{session_id}/plans/cancel")
    async def cancel_existence_plan(session_id: str, request: Request) -> dict[str, Any]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        try:
            await runtime.cancel_plan()
        except MemoryStoreError as exc:
            raise HTTPException(409, str(exc)) from None
        return await runtime.snapshot()

    @app.get("/v1/existences/{session_id}/diary")
    async def diary(session_id: str, request: Request,
                    day: int | None = Query(default=None, ge=1),
                    limit: int = Query(default=500, ge=1, le=5000)) -> list[dict[str, Any]]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        try:
            entries = await existence_diary(runtime.memory, session_id=session_id,
                                            day=day, limit=limit)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        return [entry.__dict__ for entry in entries]

    @app.post("/v1/existences/{session_id}/real-operations")
    async def prepare_real_operation(session_id: str, payload: RealOperationRequest,
                                    request: Request) -> dict[str, Any]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        if runtime.status == "running":
            raise HTTPException(409, "Pause the existence before preparing a real operation.")
        if safe_settings.nvidia_model != NIM_MODEL or safe_settings.nvidia_base_url.rstrip("/") != NIM_ENDPOINT:
            raise HTTPException(409, "The configured provider does not match the approved NIM model and endpoint.")
        operation_id = uuid4().hex
        scope = PersistentRealOperationScope(
            operation_id=operation_id, session_id=runtime.session_id, agent_id=runtime.memory.agent_id,
            environment_id=runtime.world.environment_id, provider="nvidia-nim", model=NIM_MODEL,
            endpoint=NIM_ENDPOINT, max_calls=payload.max_calls, max_tokens=payload.max_tokens,
            max_output_tokens=safe_settings.nvidia_max_tokens,
            max_real_seconds=payload.max_real_seconds,
            max_simulation_us=payload.max_simulation_seconds * 1_000_000,
            max_actions=payload.max_actions,
            request_timeout_seconds=safe_settings.nvidia_timeout_seconds,
        )
        try:
            stored = await runtime.memory.prepare_persistent_real_operation(scope.as_record())
        except (ValueError, MemoryStoreError) as exc:
            raise HTTPException(409, str(exc)) from None
        return {
            "operation_id": operation_id, "status": stored["status"],
            "scope": json.loads(stored["scope_json"]),
            "confirmation_phrase": LocalOperatorApproval.confirmation_phrase(scope),
            "authorization_required": True,
        }

    @app.post("/v1/existences/{session_id}/real-operations/{operation_id}/authorize")
    async def authorize_real_operation(session_id: str, operation_id: str,
                                       request: Request) -> dict[str, Any]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        lock = request.app.state.real_operation_lock
        lock_acquired = False
        try:
            stored = await runtime.memory.persistent_real_operation(operation_id)
            scope = PersistentRealOperationScope(**json.loads(stored["scope_json"]))
            if scope.digest() != stored["scope_hash"] or scope.session_id != session_id:
                raise RealExecutionBlocked("The durable operation scope is inconsistent.")
            approval = LocalOperatorApproval.request(scope)
            # The secret is read only after the operator confirms this exact scope on a TTY.
            real_settings = Settings()
            if (real_settings.nvidia_model != scope.model
                    or real_settings.nvidia_base_url.rstrip("/") != scope.endpoint
                    or real_settings.nvidia_max_tokens != scope.max_output_tokens
                    or real_settings.nvidia_timeout_seconds != scope.request_timeout_seconds):
                raise RealExecutionBlocked("Provider model or endpoint changed after the scope was prepared.")
            provider = request.app.state.real_provider_factory(real_settings)
            if type(provider) is not NvidiaNimProvider:
                raise RealExecutionBlocked("Only the NVIDIA NIM provider is allowed for this operation.")
            provider.validate_configuration()
            if not lock.acquire():
                raise RealExecutionBlocked("Another supervised real operation is already active on this project.")
            lock_acquired = True
            approval.consume(scope)
            stored = await runtime.memory.authorize_persistent_real_operation(
                operation_id, scope.digest(), approval.operator_id,
            )
            request.app.state.real_operation_providers[operation_id] = PersistentRealNimProvider(
                provider, runtime.memory, operation_id, max_tokens=scope.max_tokens,
                max_output_tokens=scope.max_output_tokens,
            )
        except RealExecutionBlocked as exc:
            if lock_acquired:
                lock.release()
            raise HTTPException(403, str(exc)) from None
        except ProviderConfigurationError as exc:
            if lock_acquired:
                lock.release()
            raise HTTPException(409, str(exc)) from None
        except (MemoryStoreError, TypeError, ValueError) as exc:
            if lock_acquired:
                lock.release()
            raise HTTPException(409, "Real operation authorization failed closed.") from exc
        return _public_real_operation(stored)

    @app.post("/v1/existences/{session_id}/real-operations/{operation_id}/start")
    async def start_real_operation(session_id: str, operation_id: str,
                                   request: Request) -> dict[str, Any]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        async with request.app.state.existence_lock:
            provider = request.app.state.real_operation_providers.get(operation_id)
            if provider is None:
                raise HTTPException(403, "This process has no current operator authorization for that operation.")
            try:
                stored = await runtime.memory.persistent_real_operation(operation_id)
                if json.loads(stored["scope_json"]).get("session_id") != session_id:
                    raise HTTPException(404, "Real operation does not belong to this existence.")
                runtime.install_real_provider(provider, stored)
                stored = await runtime.memory.start_persistent_real_operation(operation_id)
                remaining = await runtime.memory.persistent_real_operation_remaining_seconds(operation_id)
                cycles = stored["max_actions"] - stored["actions_reserved"]
                if remaining <= 0 or cycles <= 0:
                    stored = await runtime.memory.set_persistent_real_operation_status(
                        operation_id, "limit_reached",
                    )
                    runtime.detach_real_provider()
                    request.app.state.real_operation_lock.release()
                    return _public_real_operation(stored)
                task = asyncio.create_task(
                    _run_real_operation(runtime, operation_id, cycles, remaining,
                                        request.app.state.real_operation_lock),
                    name=f"vulpes-real-{operation_id}",
                )
                request.app.state.real_operation_tasks[operation_id] = task
            except HTTPException:
                raise
            except Exception as exc:
                try:
                    current = await runtime.memory.persistent_real_operation(operation_id)
                    if current["status"] in {"prepared", "authorized", "running", "paused"}:
                        await runtime.memory.set_persistent_real_operation_status(
                            operation_id, "interrupted",
                        )
                except MemoryStoreError:
                    pass
                if runtime.status != "running" and runtime._real_operation_id == operation_id:
                    runtime.detach_real_provider()
                request.app.state.real_operation_providers.pop(operation_id, None)
                request.app.state.real_operation_lock.release()
                raise HTTPException(409, "Real operation could not start; authorization was invalidated.") from exc
        return _public_real_operation(stored)

    @app.get("/v1/existences/{session_id}/real-operations/{operation_id}")
    async def real_operation_status(session_id: str, operation_id: str,
                                    request: Request) -> dict[str, Any]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        try:
            stored = await runtime.memory.persistent_real_operation(operation_id)
        except MemoryStoreError as exc:
            raise HTTPException(404, str(exc)) from None
        if json.loads(stored["scope_json"]).get("session_id") != session_id:
            raise HTTPException(404, "Real operation does not belong to this existence.")
        return _public_real_operation(stored)

    @app.post("/v1/existences/{session_id}/real-operations/{operation_id}/interrupt")
    async def interrupt_real_operation(session_id: str, operation_id: str,
                                       request: Request) -> dict[str, Any]:
        runtime = request.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            raise HTTPException(404, "Existence is not active in this process.")
        try:
            stored = await runtime.memory.persistent_real_operation(operation_id)
        except MemoryStoreError as exc:
            raise HTTPException(404, str(exc)) from None
        if json.loads(stored["scope_json"]).get("session_id") != session_id:
            raise HTTPException(404, "Real operation does not belong to this existence.")
        task = request.app.state.real_operation_tasks.get(operation_id)
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        if stored["status"] in {"prepared", "authorized", "paused", "running"}:
            stored = await runtime.memory.set_persistent_real_operation_status(operation_id, "cancelled")
        if stored["status"] in {"cancelled", "interrupted", "completed", "limit_reached", "failed"}:
            request.app.state.real_operation_lock.release()
        return _public_real_operation(stored)

    app.add_api_websocket_route("/ws/sessions/{session_id}", live_session_websocket)
    return app


class _SnapshotAdapter:
    """Adapts the durable runtime to the existing read-only WebSocket snapshot route."""

    def __init__(self, application: FastAPI) -> None:
        self.app = application

    async def snapshot_payload(self, session_id: str) -> dict[str, Any] | None:
        runtime = self.app.state.existence_runtime
        if runtime is None or runtime.session_id != session_id:
            return None
        return await runtime.snapshot()


async def _run_operation(runtime: PersistentWorld3DRuntime, operation: RunOperation,
                         payload: RunRequest) -> None:
    try:
        result = await runtime.run(cycles=payload.cycles, timeout_seconds=payload.timeout_seconds,
                                   presentation_mode=payload.presentation_mode,
                                   simulation_speed=payload.simulation_speed,
                                   passive_activity_acceleration=payload.passive_activity_acceleration)
        operation.cycles_completed = result["cycles_completed"]
        operation.stop_reason = result["stop_reason"]
        operation.result = {key: value for key, value in result.items() if key != "cycles"}
        operation.status = {
            "cycles": "completed", "paused": "paused", "timeout": "timed_out",
            "cycle_error": "stopped_on_cycle_error", "budget_exhausted": "budget_exhausted",
            "inference_budget_exhausted": "budget_exhausted",
        }.get(result["stop_reason"], result["status"])
    except Exception as exc:
        operation.status = "failed"
        operation.error = type(exc).__name__


def _public_real_operation(stored: dict[str, Any]) -> dict[str, Any]:
    public = {key: stored[key] for key in (
        "operation_id", "session_id", "environment_id", "provider", "model", "status",
        "max_calls", "calls_reserved", "max_tokens", "max_output_tokens", "tokens_reserved", "tokens_reported",
        "max_real_seconds", "active_real_seconds", "max_simulation_us", "max_actions",
        "actions_reserved", "max_consecutive_failures", "authorized_at",
    )}
    public["request_timeout_seconds"] = json.loads(stored["scope_json"]).get("request_timeout_seconds", 60.0)
    return public


async def _run_real_operation(runtime: PersistentWorld3DRuntime, operation_id: str,
                              cycles: int, timeout_seconds: float,
                              operation_lock: SingleRealOperationLock) -> None:
    try:
        result = await runtime.run(
            cycles=cycles, timeout_seconds=min(timeout_seconds, 3600),
            real_operation_id=operation_id,
        )
        reason = result["stop_reason"]
        status = {
            "paused": "paused", "cycles": "limit_reached", "timeout": "limit_reached",
            "real_time_limit": "limit_reached", "simulation_time_limit": "limit_reached",
            "action_budget_exhausted": "limit_reached", "inference_budget_exhausted": "limit_reached",
            "budget_exhausted": "limit_reached", "real_provider_budget_exhausted": "limit_reached",
            "provider_timeout": "failed", "provider_unavailable": "failed",
            "incapacitated": "completed",
            "failure_limit": "failed",
        }.get(reason, "completed")
        await runtime.memory.set_persistent_real_operation_status(operation_id, status)
        if status != "paused":
            runtime.detach_real_provider()
            operation_lock.release()
    except asyncio.CancelledError:
        try:
            await runtime.memory.set_persistent_real_operation_status(operation_id, "cancelled")
            runtime.detach_real_provider()
            operation_lock.release()
        finally:
            raise
    except TimeoutError:
        try:
            await runtime.memory.set_persistent_real_operation_status(operation_id, "limit_reached")
            runtime.detach_real_provider()
            operation_lock.release()
        except Exception:
            pass
    except Exception:
        try:
            await runtime.memory.set_persistent_real_operation_status(operation_id, "interrupted")
            runtime.detach_real_provider()
            operation_lock.release()
        except Exception:
            pass


def _has_bearer_token(header: str | None, expected: str) -> bool:
    scheme, _, supplied = (header or "").partition(" ")
    return scheme.lower() == "bearer" and bool(supplied) and hmac.compare_digest(supplied, expected)


app = create_app(observatory_token=os.environ.get("VULPES_OBSERVATORY_TOKEN"))
