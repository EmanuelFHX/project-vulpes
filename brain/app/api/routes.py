"""Control, observatory and transport routes for local experiments."""

import asyncio
import hmac
import json
from ipaddress import ip_address
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import Field, ValidationError

from app.cognition.controller import (
    ExperimentController,
    ExperimentJob,
    ExperimentSession,
    RuntimeBusy,
)
from app.cognition.models import CycleRecord
from app.memory.models import BeliefStatus, HypothesisRecord
from app.memory.sqlite_store import MemoryStoreError
from app.providers.base import RealExecutionBlocked
from app.schemas.contracts import ClientMessage, ContractModel, ServerMessage

router = APIRouter()


class LiveDemoRunRequest(ContractModel):
    cycles: int = Field(default=3, ge=1, le=3)


class LimitedCyclesRequest(ContractModel):
    cycles: int | None = Field(default=None, ge=1, le=20)


@router.get("/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok"}


def _controller(request: Request) -> ExperimentController:
    return request.app.state.experiments


@router.post("/cognition/cycle", response_model=CycleRecord, tags=["cognition"])
async def run_manual_cycle(
    request: Request, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")
) -> CycleRecord:
    """Executa exatamente um ciclo cognitivo; nenhuma ação é aceita do cliente."""
    controller = _controller(request)
    try:
        return await controller.run_manual(idempotency_key)
    except RealExecutionBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except MemoryStoreError:
        raise HTTPException(status_code=503, detail="Ciclo executado, mas persistência falhou.") from None
    except RuntimeBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.post("/cognition/run-limited", response_model=list[CycleRecord], tags=["cognition"])
async def run_limited_cycles(
    payload: LimitedCyclesRequest, request: Request
) -> list[CycleRecord]:
    """Executa quantidade finita de ciclos, limitada também pela configuração."""
    controller = _controller(request)
    try:
        return await controller.run_limited(payload.cycles)
    except RealExecutionBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except RuntimeBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.post("/experiments/sessions", response_model=ExperimentSession, tags=["experiments"])
async def start_session(request: Request) -> ExperimentSession:
    try:
        return await _controller(request).start_session()
    except RuntimeBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.post("/experiments/sessions/{session_id}/resume", response_model=ExperimentSession,
             tags=["experiments"])
async def resume_session(session_id: str, request: Request) -> ExperimentSession:
    try:
        return await _controller(request).resume_session(session_id)
    except RuntimeBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except MemoryStoreError:
        raise HTTPException(status_code=409, detail="Sessão sem checkpoint compatível para retomada.") from None


@router.get("/experiments/session", response_model=ExperimentSession, tags=["experiments"])
async def session_state(request: Request) -> ExperimentSession:
    return await _controller(request).session_state()


@router.post("/experiments/cycles", response_model=CycleRecord, tags=["experiments"])
async def run_experiment_cycle(
    request: Request, idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")
) -> CycleRecord:
    try:
        return await _controller(request).run_manual(idempotency_key)
    except RealExecutionBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except RuntimeBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except MemoryStoreError:
        raise HTTPException(status_code=503, detail="Ciclo não pôde ser persistido com segurança.") from None


@router.post("/experiments/runs", response_model=ExperimentJob, tags=["experiments"])
async def start_limited_run(payload: LimitedCyclesRequest, request: Request) -> ExperimentJob:
    try:
        return _controller(request).start_limited_run(payload.cycles)
    except RealExecutionBlocked as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from None
    except RuntimeBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.get("/experiments/runs/{job_id}", response_model=ExperimentJob, tags=["experiments"])
async def run_state(job_id: UUID, request: Request) -> ExperimentJob:
    try:
        return _controller(request).job_state(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Execução não encontrada.") from None


@router.post("/experiments/runs/{job_id}/stop", response_model=ExperimentJob, tags=["experiments"])
async def stop_run(job_id: UUID, request: Request) -> ExperimentJob:
    try:
        return _controller(request).stop_run(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Execução não encontrada.") from None


@router.get("/observatory", response_class=FileResponse, include_in_schema=False)
async def observatory_page() -> FileResponse:
    page = Path(__file__).resolve().parents[1] / "observatory.html"
    return FileResponse(page, media_type="text/html; charset=utf-8")


@router.get("/observatory/sessions", tags=["observatory"])
async def observatory_sessions(
    request: Request, limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=1_000_000),
) -> list[dict]:
    return await _controller(request).runtime.memory.list_sessions(limit=limit, offset=offset)


@router.get("/observatory/cycles", tags=["observatory"])
async def observatory_cycles(
    request: Request, session_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=1_000_000),
) -> list[CycleRecord]:
    return await _controller(request).runtime.memory.list_cognitive_cycles(
        limit=limit, offset=offset, session_id=session_id
    )


@router.get("/observatory/cycles/{cycle_id}", response_model=CycleRecord, tags=["observatory"])
async def observatory_cycle(cycle_id: UUID, request: Request) -> CycleRecord:
    cycle = await _controller(request).runtime.memory.cognitive_cycle(str(cycle_id))
    if cycle is None:
        raise HTTPException(status_code=404, detail="Ciclo não encontrado.")
    return cycle


@router.get("/observatory/goals", tags=["observatory"])
async def observatory_goals(
    request: Request, limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=1_000_000),
) -> list[dict]:
    return await _controller(request).runtime.memory.list_goals(limit=limit, offset=offset)


@router.get("/observatory/hypotheses", response_model=list[HypothesisRecord], tags=["observatory"])
async def observatory_hypotheses(
    request: Request, status: BeliefStatus | None = None,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=1_000_000),
) -> list[HypothesisRecord]:
    return await _controller(request).runtime.memory.list_hypotheses(
        status=status, limit=limit, offset=offset
    )


@router.get("/observatory/metrics", tags=["observatory"])
async def observatory_metrics(request: Request) -> dict:
    return await _controller(request).runtime.memory.cognitive_metrics()


@router.get("/observatory/experiments/{experiment_id}", tags=["observatory"])
async def observatory_experiment(experiment_id: str, request: Request) -> dict:
    try:
        return await _controller(request).runtime.memory.call_budget_state(experiment_id)
    except MemoryStoreError:
        raise HTTPException(status_code=404, detail="Experimento não encontrado para este agente.") from None


@router.post("/live-demo/sessions", response_model=ExperimentSession, tags=["live"])
async def create_live_demo_session(
    request: Request,
    scenario: str = Query(default="clearing", pattern="^(clearing|biology|world3d)$"),
    start_time: str | None = Query(default=None, pattern=r"^(?:[01]\d|2[0-3]):[0-5]\d$"),
) -> ExperimentSession:
    """Create an isolated mock-provider session; it does not start cognitive cycles."""
    try:
        return await request.app.state.live_demo.create_session(scenario=scenario, start_time=start_time)
    except RuntimeBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.post("/live-demo/sessions/{session_id}/run", response_model=ExperimentJob, tags=["live"])
async def start_live_demo_run(
    session_id: str, payload: LiveDemoRunRequest, request: Request
) -> ExperimentJob:
    try:
        return await request.app.state.live_demo.start_run(session_id, payload.cycles)
    except KeyError:
        raise HTTPException(status_code=404, detail="Demonstração não encontrada.") from None
    except (RuntimeBusy, ValueError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.get("/live-demo/sessions/{session_id}/runs/{job_id}", response_model=ExperimentJob, tags=["live"])
async def live_demo_run_state(session_id: str, job_id: UUID, request: Request) -> ExperimentJob:
    try:
        return request.app.state.live_demo.job_state(session_id, job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Execução não encontrada.") from None


@router.post("/live-demo/sessions/{session_id}/runs/{job_id}/stop", response_model=ExperimentJob, tags=["live"])
async def stop_live_demo_run(session_id: str, job_id: UUID, request: Request) -> ExperimentJob:
    try:
        return request.app.state.live_demo.stop_run(session_id, job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Execu\u00e7\u00e3o n\u00e3o encontrada.") from None


@router.get("/live-demo/sessions/{session_id}/cycles", response_model=list[CycleRecord], tags=["live"])
async def live_demo_cycles(session_id: str, request: Request) -> list[CycleRecord]:
    try:
        return await request.app.state.live_demo.cycle_records(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Sess\u00e3o n\u00e3o encontrada.") from None


@router.get("/live-demo/sessions/{session_id}/budget", tags=["live"])
async def live_demo_budget(session_id: str, request: Request) -> dict:
    try:
        return await request.app.state.live_demo.budget_state(session_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Opera\u00e7\u00e3o n\u00e3o encontrada.") from None


async def _live_snapshot(request: Request, session_id: str) -> dict | None:
    demo_payload = await request.app.state.live_demo.snapshot_payload(session_id)
    if demo_payload is not None:
        return demo_payload
    controller = getattr(request.app.state, "experiments", None)
    if controller is None:
        return None
    if controller.runtime.memory.session_id != session_id:
        return None
    async with controller.runtime._execution_lock:
        await controller.runtime._ensure_simulation_clock()
        state = await controller.session_state()
        records = await controller.runtime.memory.list_cognitive_cycles(limit=1, session_id=session_id)
        last_cycle = records[0] if records else None
        simulation_time = await controller.runtime.memory.simulation_clock_state()
        payload = {
        "status": "active", "agent_id": state.agent_id,
        "fox_position": state.perception.fox_position.model_dump(mode="json"),
        "fox_heading_degrees": state.perception.fox_heading_degrees,
        "spatial": (await controller.runtime.memory.spatial_context(
            controller.runtime.world.environment_id,
            current_tick=state.perception.tick,
            current_x=state.perception.fox_position.x,
            current_y=state.perception.fox_position.y,
            limit=100,
            max_age_ticks=controller.settings.cognition_spatial_stale_after_ticks,
        ))[0],
        "biology": state.perception.biology,
        "resources": state.perception.resources,
        "objects": [
            {
                "object_id": obj.object_ref.object_id, "appearance": obj.appearance,
                "distance_m": obj.distance_m, "bearing_degrees": obj.bearing_degrees,
                "apparent_properties": obj.apparent_properties,
                "apparent_state": obj.apparent_state,
                "discovered_properties": [item.model_dump(mode="json")
                                          for item in obj.discovered_properties],
            }
            for obj in state.perception.visible_objects
        ],
        "current_goal": state.current_goal,
        "active_goal": await controller.runtime.memory.current_goal_record(),
        "goal_transitions": await controller.runtime.memory.goal_transitions(limit=50),
        "motivations": (
            last_cycle.post_action_motivations
            if last_cycle and last_cycle.post_action_evaluated
            else (last_cycle.motivation_snapshot if last_cycle else [])
        ),
        "learning": {
            **await controller.runtime.memory.learning_summary(
                experiment_id=controller.runtime.experiment_id, limit=10
            ),
            "recovered": last_cycle.learning_context if last_cycle else {},
            "context_metrics": last_cycle.context_metrics if last_cycle else {},
        },
        "behavior": await controller.runtime.memory.behavior_profile(
            experiment_id=controller.runtime.experiment_id,
        ),
        "last_cycle_completed": (
            {"cycle_id": str(last_cycle.cycle_id), "status": last_cycle.status,
             "objective": last_cycle.objective, "action_kind": last_cycle.action_kind}
            if last_cycle else None
        ),
        "last_sequence": request.app.state.live_events.last_sequence(session_id),
        }
        if simulation_time is not None:
            payload["simulation_time"] = simulation_time
        return payload


@router.websocket("/ws/sessions/{session_id}")
async def live_session_websocket(websocket: WebSocket, session_id: str) -> None:
    """Read-only subscription: clients receive a snapshot and events, and cannot send actions."""
    remote_host = websocket.client.host if websocket.client else ""
    try:
        is_local = ip_address(remote_host).is_loopback
    except ValueError:
        is_local = False
    if not is_local:
        await websocket.close(code=1008, reason="Local connections only")
        return
    expected_token = getattr(websocket.app.state, "observatory_token", None)
    if expected_token is not None:
        scheme, _, supplied = websocket.headers.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not supplied or not hmac.compare_digest(supplied, expected_token):
            await websocket.close(code=1008, reason="Session authorization required")
            return
    if len(session_id) != 32 or any(char not in "0123456789abcdef" for char in session_id.lower()):
        await websocket.close(code=1008, reason="Invalid session identifier")
        return

    await websocket.accept()
    hub = websocket.app.state.live_events
    queue = hub.subscribe(session_id)
    try:
        payload = await _live_snapshot(websocket, session_id)
        if payload is None:
            payload = {
                "status": "waiting", "agent_id": None, "fox_position": None,
                "fox_heading_degrees": None, "objects": [], "current_goal": None,
                "biology": None, "resources": [],
                "active_goal": None, "goal_transitions": [], "motivations": [],
                  "learning": {"recent_experiences": [], "knowledge": [], "recovered": {},
                               "context_metrics": {}},
                  "last_cycle_completed": None, "last_sequence": hub.last_sequence(session_id),
            }
            snapshot_sequence = payload["last_sequence"]
            _discard_snapshot_covered_events(queue, snapshot_sequence)
            await websocket.send_json(
                hub.make_snapshot(session_id, payload, sequence=snapshot_sequence).model_dump(mode="json")
            )
            await websocket.close(code=1000, reason="Session is not active")
            return
        snapshot_sequence = int(payload["last_sequence"])
        _discard_snapshot_covered_events(queue, snapshot_sequence)
        await websocket.send_json(
            hub.make_snapshot(session_id, payload, sequence=snapshot_sequence).model_dump(mode="json")
        )

        sender = asyncio.create_task(_send_live_events(websocket, queue), name=f"live-ws-{session_id}")
        try:
            while True:
                incoming = await websocket.receive()
                if incoming["type"] == "websocket.disconnect":
                    break
                try:
                    message = json.loads(incoming.get("text") or "")
                except (TypeError, json.JSONDecodeError):
                    message = None
                if (isinstance(message, dict)
                        and set(message) in (
                            {"type", "pending_actions"},
                            {"type", "pending_actions", "pending_virtual_microseconds"},
                        )
                        and message.get("type") == "viewer.playback"
                        and type(message.get("pending_actions")) is int
                        and type(message.get("pending_virtual_microseconds", 0)) is int
                        and 0 <= message.get("pending_virtual_microseconds", 0) <= 604_800_000_000
                        and hub.report_playback_depth(
                            session_id, queue, message["pending_actions"],
                            message.get("pending_virtual_microseconds", 0),
                        )):
                    continue
                # Playback telemetry is the only accepted client message; it cannot control the simulation.
                await websocket.close(code=1003, reason="Observation socket is read-only")
                break
        finally:
            sender.cancel()
            await asyncio.gather(sender, return_exceptions=True)
    except WebSocketDisconnect:
        return
    finally:
        hub.unsubscribe(session_id, queue)


def _discard_snapshot_covered_events(queue: asyncio.Queue, snapshot_sequence: int) -> None:
    """Drop only queued events already represented by the just-captured snapshot."""
    retained = []
    while not queue.empty():
        event = queue.get_nowait()
        if event is None:
            retained.append(None)
            break
        if event.sequence > snapshot_sequence:
            retained.append(event)
    for event in retained:
        queue.put_nowait(event)


async def _send_live_events(websocket: WebSocket, queue: asyncio.Queue) -> None:
    while True:
        event = await queue.get()
        if event is None:
            await websocket.close(code=1013, reason="Event queue overflow; reconnect for a snapshot")
            return
        await websocket.send_json(event.model_dump(mode="json"))


@router.websocket("/ws")
async def websocket_transport(websocket: WebSocket) -> None:
    """Canal mínimo de conectividade; não executa ações nem ciclo cognitivo."""
    await websocket.accept()
    await websocket.send_json({"type": "connection.ready"})
    try:
        while True:
            raw_message = await websocket.receive_json()
            try:
                message = ClientMessage.model_validate(raw_message)
            except ValidationError:
                await websocket.close(code=1003, reason="Unsupported message")
                return
            response = ServerMessage(type="pong", request_id=message.request_id)
            await websocket.send_json(response.model_dump(mode="json"))
    except WebSocketDisconnect:
        return
