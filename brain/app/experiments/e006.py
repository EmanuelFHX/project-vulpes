"""Offline acquisition and explicitly authorized E-006 continuity runner."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI
import uvicorn

from app.api.routes import live_session_websocket
from app.cognition.orchestrator import CognitiveOrchestrator
from app.cognition.motivation import Evidence, Goal, GoalKind, MotivationConfig, motivation_goals, select_goal
from app.config import Settings
from app.experiments.live_demo import _scripted_outcomes
from app.experiments.supervised import SupervisedExecutionService
from app.memory.sqlite_store import CURRENT_SCHEMA_VERSION, MemoryStoreError, SQLiteMemoryStore
from app.providers.endpoints import canonicalize_nvidia_endpoint
from app.providers.mock import ScriptedMockProvider
from app.providers.nvidia_nim import NvidiaNimProvider
from app.security.local_authorization import LocalOperatorApproval
from app.live.events import LiveEventHub
from app.perception.sensor import SensorConfig
from app.simulation.biology import BiologyConfig, BiologyState
from app.simulation.world import SimulationWorld, create_biological_clearing

EXPERIMENT_ID = "E-006"
AGENT_ID = "fox-e006"
DISPLAY_NAME = "Raposa E-006"
CONTINUITY_ID = "e006-biological-clearing-v1"
ENVIRONMENT_ID = "biological-clearing-v1"
MODEL_ID = "nvidia/nemotron-3-ultra-550b-a55b"
ENDPOINT = "https://integrate.api.nvidia.com/v1"
MAX_CYCLES = 3
MAX_CALLS = 3
MAX_TOKENS = 384
TIMEOUT_SECONDS = 60
ROOT = Path(__file__).resolve().parents[3]
DB_PATH = ROOT / "data" / "experiments" / "E-006.sqlite3"
MANIFEST_PATH = ROOT / "data" / "experiments" / "E-006-prepared.json"
REPORT_PATH = ROOT / "docs" / "e006-learning-and-spatial-memory-experiment.md"
LOCK_PATH = ROOT / "data" / "experiments" / ".E-006.lock"
PORT = 8000


def create_e006_world(*, phase_b: bool = False) -> SimulationWorld:
    """Return the established scene without consulting hidden world state."""
    biology = (BiologyConfig(initial_health=100, initial_energy=85, initial_hunger=20, initial_thirst=80)
               if phase_b else BiologyConfig())
    world = create_biological_clearing(sensor=SensorConfig(), biology=biology,
                                       environment_id=ENVIRONMENT_ID)
    if world.environment_id != ENVIRONMENT_ID:
        raise MemoryStoreError("E-006 requires the registered biological clearing.")
    return world


def initial_motivation_snapshot(state: dict[str, Any], *, tick: int = 0) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    config = MotivationConfig()
    biology = BiologyState.model_validate({key: state[key] for key in
        ("health", "energy", "hunger", "thirst", "critical_need_ticks")})
    candidates = motivation_goals(biology, config, Evidence())
    selected = select_goal(candidates, state=biology, hysteresis=config.hysteresis,
        critical_threshold=config.critical_threshold,
        critical_rest_threshold=config.critical_rest_threshold,
        critical_health_threshold=config.critical_health_threshold)
    if not isinstance(selected, Goal):
        raise MemoryStoreError("E-006 initial RAP-009 motivation did not select an internal goal.")
    motives = [{"kind": item.kind.value, "intensity": item.intensity,
        "priority": item.priority, "score": item.score,
        "critical": item.kind in {GoalKind.HYDRATION, GoalKind.FEEDING}
                    and item.intensity >= config.critical_threshold,
        "active": item.kind == selected.kind} for item in candidates]
    goal = {"goal_id": selected.id, "goal_type": selected.kind.value, "origin": "internal",
        "objective": CognitiveOrchestrator._goal_objective(selected.kind, config),
        "intensity": selected.intensity, "priority": selected.priority,
        "satisfaction": CognitiveOrchestrator._goal_satisfaction(selected.kind, config),
        "lifecycle": "active", "tick": tick}
    return motives, goal


def _new_session_id() -> str:
    return uuid4().hex


class _E006Snapshot:
    """Read-only snapshot; a viewer connection never starts or repeats a cycle."""

    def __init__(self, store: SQLiteMemoryStore, world: SimulationWorld, hub: LiveEventHub) -> None:
        self.store, self.world, self.hub = store, world, hub

    async def snapshot_payload(self, session_id: str) -> dict[str, Any] | None:
        if session_id != self.store.session_id:
            return None
        state = self.world.perceive()
        spatial, _ = await self.store.spatial_context(
            ENVIRONMENT_ID, current_tick=state.tick,
            current_x=state.fox_position.x, current_y=state.fox_position.y,
            motivation="hydration", limit=5,
        )
        # A snapshot may show the last legitimately observed place, but must not
        # present its old stock/state as current after that record becomes stale.
        for place in spatial["known_places"]:
            if not place["stale"]:
                continue
            place["availability"] = None
            place["last_observed_availability"] = None
            known_state = dict(place.get("known_state") or {})
            known_state.pop("apparent_state", None)
            known_state.pop("resource", None)
            place["known_state"] = known_state
        episodes = await self.store.recent_experiences(
            3, experiment_id=EXPERIMENT_ID, session_id=session_id,
            include_continuity=True,
        )
        knowledge, _ = await self.store.relevant_learning_knowledge(
            topics=["hydration", "access"], experiment_id=EXPERIMENT_ID,
        )
        budget = await self.store.call_budget_state(EXPERIMENT_ID)
        cycles = await self.store.list_cognitive_cycles(
            limit=1, session_id=session_id, experiment_id=EXPERIMENT_ID,
        )
        motivations, _ = initial_motivation_snapshot(state.biology, tick=state.tick)
        active_goal = await self.store.current_goal_record()
        recovered = {
            "semantic": [item for item in knowledge if item.get("type") == "semantic"],
            "procedural": [item for item in knowledge if item.get("type") == "procedural"],
        }
        learning = {
            "recent_experiences": [item.model_dump(mode="json") for item in episodes],
            "knowledge": knowledge[:4],
            "recovered": recovered,
        }
        return {
            "status": "active", "operation_status": budget.get("execution_state", "prepared"),
            "agent_id": AGENT_ID, "environment_id": ENVIRONMENT_ID,
            "fox_position": state.fox_position.model_dump(mode="json"),
            "fox_heading_degrees": state.fox_heading_degrees, "tick": state.tick,
            "biology": state.biology, "resources": state.resources,
            "available_actions": [item.model_dump(mode="json") for item in self.world.available_actions()],
            "objects": [{"object_id": obj.object_ref.object_id, "appearance": obj.appearance,
                "distance_m": obj.distance_m, "bearing_degrees": obj.bearing_degrees,
                "apparent_properties": obj.apparent_properties, "apparent_state": obj.apparent_state,
                "discovered_properties": [p.model_dump(mode="json") for p in obj.discovered_properties]}
                for obj in state.visible_objects],
            # Keep the canonical memory field and the established Godot viewer
            # key. Both contain only fox-known spatial records.
            "spatial_memory": spatial, "spatial": spatial,
            "learning": learning,
            "active_goal": active_goal,
            "current_goal": active_goal.get("objective") if active_goal else None,
            "motivations": motivations,
            "last_cycle_completed": cycles[-1].model_dump(mode="json") if cycles else None,
            "last_sequence": self.hub.last_sequence(session_id),
        }


def _observer_app(session_id: str, store: SQLiteMemoryStore,
                  world: SimulationWorld, hub: LiveEventHub) -> FastAPI:
    app = FastAPI(title="E-006 read-only viewer", openapi_url=None, docs_url=None, redoc_url=None)
    app.state.live_events = hub
    app.state.live_demo = _E006Snapshot(store, world, hub)
    app.add_api_websocket_route("/ws/sessions/{session_id}", live_session_websocket)
    return app


async def _start_viewer(app: FastAPI, port: int = PORT) -> tuple[uvicorn.Server, asyncio.Task]:
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(server.serve(), name="e006-read-only-websocket")
    for _ in range(200):
        if server.started:
            return server, task
        if task.done():
            await task
            raise RuntimeError("E-006 viewer failed to start; no authorization was requested.")
        await asyncio.sleep(0.025)
    server.should_exit = True
    await asyncio.gather(task, return_exceptions=True)
    raise RuntimeError("E-006 viewer startup timed out; no authorization was requested.")


async def viewer_preflight(*, db_path: Path = DB_PATH, manifest_path: Path = MANIFEST_PATH,
                           port: int = PORT) -> None:
    manifest = _load_manifest(manifest_path, db_path)
    world = _phase_b_world(manifest)
    store = await SQLiteMemoryStore.open(
        db_path, agent_id=AGENT_ID, display_name=DISPLAY_NAME,
        session_id=manifest["real_session_id"], learning_continuity_id=CONTINUITY_ID,
    )
    server = task = None
    try:
        await _assert_prepared_state(store, manifest)
        hub = LiveEventHub()
        server, task = await _start_viewer(_observer_app(manifest["real_session_id"], store, world, hub), port)
        print("E-006 viewer preflight only; no authorization, inference, or cognitive cycle started.")
        print(f"Session: {manifest['real_session_id']}")
        print(f"WebSocket: ws://127.0.0.1:{port}/ws/sessions/{manifest['real_session_id']}")
        await task
    finally:
        if server is not None and not task.done():
            server.should_exit = True
            await asyncio.gather(task, return_exceptions=True)
        await store.suspend_prepared_session(EXPERIMENT_ID)
        await store.close()


async def prepare_e006(
    *, db_path: Path, manifest_path: Path,
    mock_session_id: str | None = None,
    real_session_id: str | None = None,
) -> dict[str, Any]:
    """Run the deterministic mock acquisition and prepare a blocked real session.

    No real-provider object, environment settings, or credentials are loaded here.
    """
    # model_construct bypasses both dotenv and environment sources; preparation must
    # never instantiate an NVIDIA adapter or read the operator's credential.
    offline_settings = Settings.model_construct()
    if db_path.exists() or manifest_path.exists():
        raise RuntimeError("E-006 database and manifest paths must both be new.")
    mock_sid, real_sid = mock_session_id or _new_session_id(), real_session_id or _new_session_id()
    if mock_sid == real_sid or any(len(sid) != 32 for sid in (mock_sid, real_sid)):
        raise ValueError("E-006 requires two distinct 32-character session identifiers.")

    # Create the real operation budget first because cognitive-cycle rows carry
    # experiment_id and SQLite v12 requires that FK even for offline phase A.
    real_world = create_e006_world(phase_b=True)
    fox = real_world._objects["fox-01"]
    fox.heading_degrees = 180.0
    initial_b = real_world.perceive()
    if any(obj.object_ref.object_id == "water-01" for obj in initial_b.visible_objects):
        fox.heading_degrees = 270.0
        initial_b = real_world.perceive()
    if any(obj.object_ref.object_id == "water-01" for obj in initial_b.visible_objects):
        raise MemoryStoreError("E-006 phase B must begin without water in current perception.")
    real = await SQLiteMemoryStore.open(
        db_path, agent_id=AGENT_ID, display_name=DISPLAY_NAME,
        session_id=real_sid, learning_continuity_id=CONTINUITY_ID,
    )
    real_prepared = False
    try:
        if await real.schema_version() != CURRENT_SCHEMA_VERSION:
            raise MemoryStoreError("E-006 requires the current SQLite memory schema.")
        motives, selected_goal = initial_motivation_snapshot(initial_b.biology, tick=initial_b.tick)
        if selected_goal["goal_type"] != "hydration":
            raise MemoryStoreError("E-006 initial RAP-009 priorities did not select hydration.")
        await real.activate_cognitive_goal(
            goal_id=selected_goal["goal_id"], goal_type=selected_goal["goal_type"],
            origin=selected_goal["origin"], objective=selected_goal["objective"],
            intensity=selected_goal["intensity"], priority=selected_goal["priority"],
            satisfaction=selected_goal["satisfaction"], tick=initial_b.tick,
            reason="initial E-006 RAP-009 motivation assessment", previous_status="candidate",
        )
        budget = await real.create_supervised_execution(
            EXPERIMENT_ID, max_cycles=MAX_CYCLES, max_calls=MAX_CALLS, mode="real",
        )
        real_prepared = True
    finally:
        if real_prepared:
            await real.suspend_prepared_session(EXPERIMENT_ID)
        else:
            await real.close()

    world = create_e006_world()
    mock = await SQLiteMemoryStore.open(
        db_path, agent_id=AGENT_ID, display_name=DISPLAY_NAME,
        session_id=mock_sid, learning_continuity_id=CONTINUITY_ID,
    )
    try:
        runtime = CognitiveOrchestrator(
            world, mock, ScriptedMockProvider(_scripted_outcomes("biology")[:2]),
            offline_settings, experiment_id=EXPERIMENT_ID,
        )
        mock_cycles = await runtime.run_limited(2)
        if [cycle.action_kind for cycle in mock_cycles] != ["approach", "drink"]:
            raise MemoryStoreError("E-006 mock phase failed the validated approach-then-drink acquisition.")
        if any(cycle.status != "completed" or cycle.result_status != "succeeded" for cycle in mock_cycles):
            raise MemoryStoreError("E-006 mock acquisition did not complete successfully.")
        if not any(item.get("type") == "semantic" for cycle in mock_cycles for item in cycle.learning_updates):
            raise MemoryStoreError("E-006 did not persist semantic learning from drinking.")
        if not any(item.get("type") == "procedural" for cycle in mock_cycles for item in cycle.learning_updates):
            raise MemoryStoreError("E-006 did not persist procedural approach evidence.")
        episodes = await mock.recent_experiences(10, session_id=mock_sid, experiment_id=EXPERIMENT_ID)
        if len(episodes) < 2:
            raise MemoryStoreError("E-006 mock episodes were not persisted.")
        await mock.close()
    except BaseException:
        await mock.close()
        raise

    real = await SQLiteMemoryStore.open(
        db_path, agent_id=AGENT_ID, display_name=DISPLAY_NAME,
        session_id=real_sid, learning_continuity_id=CONTINUITY_ID,
    )
    try:
        if await real.schema_version() != CURRENT_SCHEMA_VERSION:
            raise MemoryStoreError("E-006 requires the current SQLite memory schema.")
        if await real.list_cognitive_cycles(limit=1, session_id=real_sid):
            raise MemoryStoreError("E-006 real session must start without cognitive cycles.")
        # `cognitive_goals` is agent-global for historical compatibility. The mock
        # session may overwrite it, so restore the new real session's internal goal.
        await real.activate_cognitive_goal(
            goal_id=selected_goal["goal_id"], goal_type=selected_goal["goal_type"],
            origin=selected_goal["origin"], objective=selected_goal["objective"],
            intensity=selected_goal["intensity"], priority=selected_goal["priority"],
            satisfaction=selected_goal["satisfaction"], tick=initial_b.tick,
            reason="E-006 real session initialization after offline acquisition",
            previous_status="candidate",
        )
        spatial, metrics = await real.spatial_context(
            ENVIRONMENT_ID, current_tick=initial_b.tick,
            current_x=initial_b.fox_position.x, current_y=initial_b.fox_position.y,
            motivation="hydration", limit=5,
        )
        remembered_water = next((place for place in spatial["known_places"]
                                 if place["object_id"] == "water-01"), None)
        if remembered_water is None or remembered_water["availability_currently_known"]:
            raise MemoryStoreError("E-006 phase B must recover only stale/remembered water location.")
        selected_knowledge, _ = await real.relevant_learning_knowledge(
            topics=["hydration"], experiment_id=EXPERIMENT_ID,
        )
        semantic = [item for item in selected_knowledge if item["type"] == "semantic"]
        procedural = [item for item in selected_knowledge if item["type"] == "procedural"]
        if not semantic or not procedural:
            raise MemoryStoreError("E-006 must recover both semantic and procedural hydration knowledge.")
        budget = await real.call_budget_state(EXPERIMENT_ID)
        if (budget["execution_state"] != "prepared" or budget["authorization_state"] != "blocked"
                or budget["calls_reserved"] != 0 or budget["max_cycles"] != MAX_CYCLES
                or budget["max_calls"] != MAX_CALLS):
            raise MemoryStoreError("E-006 real phase must remain blocked with a zero-of-three budget.")
        manifest = {
            "schema_version": 1, "experiment_id": EXPERIMENT_ID,
            "agent_id": AGENT_ID, "environment_id": ENVIRONMENT_ID,
            "learning_continuity_id": CONTINUITY_ID,
            "database": str(db_path.resolve()), "schema_version_sqlite": CURRENT_SCHEMA_VERSION,
            "mock_session_id": mock_sid, "real_session_id": real_sid,
            "mock_actions": [cycle.action_kind for cycle in mock_cycles],
            "mock_cycle_ids": [str(cycle.cycle_id) for cycle in mock_cycles],
            "mock_episode_ids": [item.memory_id for item in episodes],
            "mock_learning_updates": [
                update for cycle in mock_cycles for update in cycle.learning_updates
            ],
            "mock_memory_counts": {"episodic": len(episodes), "semantic": len(semantic),
                                    "procedural": len(procedural), "spatial": metrics["selected"]},
            "phase_b_recovered_knowledge": selected_knowledge,
            "phase_b_initial_perception": initial_b.model_dump(mode="json"),
            "phase_b_initial_motivations": motives,
            "phase_b_initial_goal": await real.current_goal_record(),
            "phase_b_recovered_spatial_context": spatial,
            "phase_b_spatial_metrics": metrics,
            "budget": {"execution_state": budget["execution_state"],
                       "authorization_state": budget["authorization_state"],
                       "max_cycles": MAX_CYCLES, "max_calls": MAX_CALLS,
                       "calls_reserved": 0, "retries": 0},
            "inference": {"model": MODEL_ID, "endpoint": ENDPOINT,
                          "max_tokens": MAX_TOKENS, "timeout_seconds": TIMEOUT_SECONDS,
                          "stream": False, "retries": 0},
            "authorization": "interactive local terminal and personal operation-bound confirmation required",
        }
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        with manifest_path.open("x", encoding="utf-8", newline="\n") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        await real.suspend_prepared_session(EXPERIMENT_ID)
        return manifest
    finally:
        await real.close()


async def run_e006(settings: Settings, *, db_path: Path, manifest_path: Path) -> dict[str, Any]:
    manifest = _load_manifest(manifest_path, db_path)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise RuntimeError("E-006 requires an interactive local terminal; authorization was not requested.")
    provider = _validate_real_settings(settings)
    store = await SQLiteMemoryStore.open(
        db_path, agent_id=AGENT_ID, display_name=DISPLAY_NAME,
        session_id=manifest["real_session_id"], learning_continuity_id=CONTINUITY_ID,
    )
    execution = None
    server = server_task = collector = None
    queue = None
    hub = LiveEventHub()
    events: list[dict[str, Any]] = []
    try:
        await _assert_prepared_state(store, manifest)
        world = _phase_b_world(manifest)
        execution = SupervisedExecutionService(
            store, settings, experiment_id=EXPERIMENT_ID,
            max_cycles=MAX_CYCLES, max_calls=MAX_CALLS, mode="real",
            provider=provider, world=world, event_publisher=hub.publish,
            persist_provider_context=True,
        )
        budget = await execution.status()
        if (budget["authorization_state"] != "blocked" or budget["calls_reserved"] != 0
                or budget["execution_state"] != "prepared"):
            raise MemoryStoreError("E-006 is not in its original blocked state; it will not be reset.")
        scope = execution.authorization_scope()
        _check_scope(scope, manifest)
        server, server_task = await _start_viewer(
            _observer_app(manifest["real_session_id"], store, world, hub), PORT,
        )
        print(f"E-006 ready; operation {EXPERIMENT_ID}; session {store.session_id}")
        print(f"Model: {scope.model}; endpoint: {scope.base_url}; cycles/calls 3/3; "
              f"max_tokens {MAX_TOKENS}; timeout {TIMEOUT_SECONDS}s; stream false; retries 0")
        print("Phase B perception excludes water; the remembered location is only a candidate.")
        print(f"Godot WebSocket: ws://127.0.0.1:{PORT}/ws/sessions/{store.session_id}")
        print("Connect Godot and verify its initial snapshot before continuing.")
        await _wait_for_console_enter("After viewer connection, press Enter to review authorization: ")
        if hub.subscriber_count(store.session_id) < 1:
            raise RuntimeError("Godot is not connected; authorization was not requested.")
        approval = execution.request_local_authorization()
        if not approval.matches(scope):
            raise RuntimeError("E-006 personal confirmation did not match this operation scope.")
        if hub.subscriber_count(store.session_id) < 1:
            raise RuntimeError("Godot disconnected before authorization; no provider call was admitted.")
        authorized = await execution.authorize(approval)
        if authorized["calls_reserved"] != 0 or authorized["execution_state"] != "prepared":
            raise MemoryStoreError("E-006 budget changed before the first provider admission.")
        if hub.subscriber_count(store.session_id) < 1:
            raise RuntimeError("Godot disconnected before execution; no provider call was admitted.")
        queue = hub.subscribe(store.session_id)
        collector = asyncio.create_task(_collect_events(queue, events))
        hub.publish(store.session_id, "operation.started", {
            "operation_id": EXPERIMENT_ID, "max_cycles": MAX_CYCLES,
            "max_calls": MAX_CALLS, "mode": "real",
        })
        started = datetime.now(UTC)
        if hub.subscriber_count(store.session_id) < 1:
            raise RuntimeError("Godot disconnected before the first cycle; no provider call was admitted.")
        result = await execution.run()
        finished = datetime.now(UTC)
        hub.publish(store.session_id, "operation.completed", {
            "operation_id": EXPERIMENT_ID, "status": result.status,
            "stop_reason": result.stop_reason,
        })
        await asyncio.sleep(0)
        final_budget = await execution.status()
        report = _render_report(manifest, result.cycles, final_budget, events, started, finished,
                                result.status, result.stop_reason)
        REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
        REPORT_PATH.write_text(report, encoding="utf-8", newline="\n")
        return {"experiment_id": EXPERIMENT_ID, "session_id": store.session_id,
                "status": result.status, "stop_reason": result.stop_reason,
                "calls_reserved": final_budget["calls_reserved"], "cycles": len(result.cycles),
                "report": str(REPORT_PATH)}
    finally:
        if collector is not None:
            collector.cancel()
            await asyncio.gather(collector, return_exceptions=True)
        if queue is not None:
            hub.unsubscribe(store.session_id, queue)
        if server is not None and not server_task.done():
            server.should_exit = True
            await asyncio.gather(server_task, return_exceptions=True)
        if execution is not None:
            await execution.close()
        try:
            await store.suspend_prepared_session(EXPERIMENT_ID)
        except MemoryStoreError:
            pass
        await store.close()


def _phase_b_world(manifest: dict[str, Any]) -> SimulationWorld:
    world = create_e006_world(phase_b=True)
    initial = manifest["phase_b_initial_perception"]
    fox = world._objects["fox-01"]
    fox.position.x = initial["fox_position"]["x"]
    fox.position.y = initial["fox_position"]["y"]
    fox.heading_degrees = initial["fox_heading_degrees"]
    if any(obj.object_ref.object_id == "water-01" for obj in world.perceive().visible_objects):
        raise MemoryStoreError("E-006 phase B world no longer matches its water-hidden manifest.")
    return world


def _validate_real_settings(settings: Settings) -> NvidiaNimProvider:
    if settings.nvidia_model != MODEL_ID:
        raise MemoryStoreError("E-006 model differs from its fixed authorized scope.")
    try:
        endpoint = canonicalize_nvidia_endpoint(settings.nvidia_base_url)
    except ValueError:
        raise MemoryStoreError("E-006 endpoint is not the fixed NVIDIA HTTPS endpoint.") from None
    if endpoint != ENDPOINT or settings.nvidia_base_url != ENDPOINT:
        raise MemoryStoreError("E-006 endpoint differs from its fixed authorized scope.")
    if settings.nvidia_max_tokens != MAX_TOKENS or settings.nvidia_timeout_seconds != TIMEOUT_SECONDS:
        raise MemoryStoreError("E-006 inference limits differ from the prepared configuration.")
    if settings.cognition_max_cycles < MAX_CYCLES:
        raise MemoryStoreError("Configured cycle ceiling is below the fixed E-006 limit.")
    provider = NvidiaNimProvider(settings)
    provider.validate_configuration()
    if provider.model != MODEL_ID or provider.base_url != ENDPOINT:
        raise MemoryStoreError("E-006 provider does not match the fixed scope.")
    return provider


async def _assert_prepared_state(store: SQLiteMemoryStore, manifest: dict[str, Any]) -> None:
    budget = await store.call_budget_state(EXPERIMENT_ID)
    cycles = await store.list_cognitive_cycles(
        limit=1, session_id=manifest["real_session_id"], experiment_id=EXPERIMENT_ID,
    )
    if (budget.get("session_id") != manifest["real_session_id"]
            or budget.get("agent_id") != AGENT_ID
            or budget.get("execution_mode") != "real"
            or budget.get("max_cycles") != MAX_CYCLES
            or budget.get("max_calls") != MAX_CALLS
            or budget.get("execution_state") != "prepared"
            or budget.get("authorization_state") != "blocked"
            or budget.get("calls_reserved") != 0
            or budget.get("attempts") or cycles):
        raise MemoryStoreError("E-006 persisted operation is no longer fresh and blocked; it will not be reset.")
    world = _phase_b_world(manifest)
    perception = world.perceive()
    if perception.model_dump(mode="json") != manifest["phase_b_initial_perception"]:
        raise MemoryStoreError("E-006 phase B world differs from the fixed prepared state.")
    spatial, _ = await store.spatial_context(
        ENVIRONMENT_ID, current_tick=perception.tick,
        current_x=perception.fox_position.x, current_y=perception.fox_position.y,
        motivation="hydration", limit=5,
    )
    remembered_water = next((place for place in spatial["known_places"]
                             if place["object_id"] == "water-01"), None)
    if remembered_water is None or remembered_water["availability_currently_known"]:
        raise MemoryStoreError("E-006 water must remain a stale remembered place, not current perception.")
    knowledge, _ = await store.relevant_learning_knowledge(
        topics=["hydration"], experiment_id=EXPERIMENT_ID,
    )
    if not {item["type"] for item in knowledge} >= {"semantic", "procedural"}:
        raise MemoryStoreError("E-006 required mock-derived learning is no longer recoverable.")
    goal = await store.current_goal_record()
    if (not goal or goal.get("session_id") != manifest["real_session_id"]
            or goal.get("goal_type") != "hydration" or goal.get("origin") != "internal"):
        raise MemoryStoreError("E-006 phase B internal hydration goal differs from preparation.")


def _check_scope(scope, manifest: dict[str, Any]) -> None:
    expected = (EXPERIMENT_ID, manifest["real_session_id"], MAX_CYCLES, MAX_CALLS, MODEL_ID, ENDPOINT)
    actual = (scope.experiment_id, scope.session_id, scope.max_cycles, scope.max_calls,
              scope.model, scope.base_url)
    if actual != expected:
        raise MemoryStoreError("E-006 authorization scope differs from the fixed prepared manifest.")


async def _wait_for_console_enter(prompt: str) -> None:
    """Wait for operator input without stopping the local WebSocket event loop."""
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


async def _collect_events(queue: asyncio.Queue, destination: list[dict[str, Any]]) -> None:
    while True:
        event = await queue.get()
        if event is None:
            return
        destination.append(event.model_dump(mode="json"))


@contextmanager
def _exclusive_lock(path: Path = LOCK_PATH):
    """Prevent parallel preparation, preflight, or real runner processes."""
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
                raise RuntimeError("Another process already controls E-006.") from None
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
                raise RuntimeError("Another process already controls E-006.") from None
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _load_manifest(manifest_path: Path, db_path: Path) -> dict[str, Any]:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise RuntimeError("E-006 preparation manifest is missing or unreadable.") from None
    if (manifest.get("experiment_id") != EXPERIMENT_ID
            or manifest.get("agent_id") != AGENT_ID
            or manifest.get("environment_id") != ENVIRONMENT_ID
            or manifest.get("database") != str(db_path.resolve())
            or manifest.get("schema_version_sqlite") != CURRENT_SCHEMA_VERSION
            or manifest.get("learning_continuity_id") != CONTINUITY_ID
            or manifest.get("inference") != {"model": MODEL_ID, "endpoint": ENDPOINT,
                "max_tokens": MAX_TOKENS, "timeout_seconds": TIMEOUT_SECONDS,
                "stream": False, "retries": 0}
            or manifest.get("budget") != {"execution_state": "prepared", "authorization_state": "blocked",
                                          "max_cycles": 3, "max_calls": 3, "calls_reserved": 0, "retries": 0}):
        raise MemoryStoreError("E-006 manifest differs from the fixed experiment scope.")
    session_ids = (manifest.get("mock_session_id", ""), manifest.get("real_session_id", ""))
    if (session_ids[0] == session_ids[1]
            or any(len(item) != 32 or any(char not in "0123456789abcdef" for char in item.lower())
                   for item in session_ids)):
        raise MemoryStoreError("E-006 phases must use distinct sessions.")
    initial = manifest.get("phase_b_initial_perception", {})
    if (initial.get("environment_id") != ENVIRONMENT_ID
            or any(obj.get("object_ref", {}).get("object_id") == "water-01"
                   for obj in initial.get("visible_objects", []))
            or manifest.get("phase_b_initial_goal", {}).get("goal_type") != "hydration"):
        raise MemoryStoreError("E-006 phase B initial state or goal differs from the prepared scope.")
    expected_world = create_e006_world(phase_b=True)
    fox = expected_world._objects["fox-01"]
    fox.heading_degrees = 180.0
    expected_perception = expected_world.perceive()
    if any(obj.object_ref.object_id == "water-01" for obj in expected_perception.visible_objects):
        fox.heading_degrees = 270.0
        expected_perception = expected_world.perceive()
    if initial != expected_perception.model_dump(mode="json"):
        raise MemoryStoreError("E-006 phase B state differs from the fixed scenario; no scope may be changed.")
    expected_motives, expected_goal = initial_motivation_snapshot(
        expected_perception.biology, tick=expected_perception.tick,
    )
    if expected_goal["goal_type"] != "hydration" or manifest.get("phase_b_initial_motivations") != expected_motives:
        raise MemoryStoreError("E-006 deterministic RAP-009 motivation differs from the prepared manifest.")
    place = next((item for item in manifest.get("phase_b_recovered_spatial_context", {}).get("known_places", [])
                  if item.get("object_id") == "water-01"), None)
    if place is None or place.get("availability_currently_known") is not False:
        raise MemoryStoreError("E-006 manifest must label water only as a stale spatial memory.")
    try:
        with sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=1) as connection:
            budget = connection.execute(
                "SELECT session_id,max_cycles,max_calls,execution_mode,authorization_state,execution_state,calls_reserved "
                "FROM experiment_budgets WHERE experiment_id=? AND agent_id=?",
                (EXPERIMENT_ID, AGENT_ID),
            ).fetchone()
    except sqlite3.Error:
        raise MemoryStoreError("E-006 database is unreadable; it will not be recreated or migrated.") from None
    if budget != (session_ids[1], MAX_CYCLES, MAX_CALLS, "real", "blocked", "prepared", 0):
        raise MemoryStoreError("E-006 persistent scope differs; budget will not be reset.")
    return manifest


def _render_report(manifest: dict[str, Any], cycles, budget: dict[str, Any],
                   events: list[dict[str, Any]], started: datetime,
                   finished: datetime, status: str, stop_reason: str) -> str:
    attempts = budget.get("attempts", [])
    initial = manifest["phase_b_initial_perception"]
    final = cycles[-1].result_perception.model_dump(mode="json") if cycles and cycles[-1].result_perception else initial
    token_keys = ("prompt_tokens", "completion_tokens", "total_tokens")
    tokens = {key: sum(attempt.get(key) or 0 for attempt in attempts) for key in token_keys}
    latencies = [attempt["latency_ms"] for attempt in attempts if attempt.get("latency_ms") is not None]
    lines = [
        "# E-006 — Experimento de aprendizado e memória espacial", "",
        f"**Estado: {'EXPERIMENTO CONCLUÍDO' if status == 'completed' else 'EXPERIMENTO INTERROMPIDO'}.**", "",
        "## Hipótese e método", "",
        "A fase A adquiriu memória por ações roteirizadas exclusivamente com `ScriptedMockProvider`; a fase B é uma sessão nova, explicitamente vinculada à mesma identidade e ao mesmo ambiente. A fase real observa se o modelo utiliza essas memórias. O mock não demonstra aprendizado autônomo, e sem controle equivalente não se atribui causalidade à memória.", "",
        "## Identidade e configuração", "",
        f"- Operação: `{EXPERIMENT_ID}`; agente: `{AGENT_ID}`; ambiente: `{ENVIRONMENT_ID}`; continuidade: `{CONTINUITY_ID}`.",
        f"- Sessões mock/real: `{manifest['mock_session_id']}` / `{manifest['real_session_id']}`.",
        f"- Modelo/endpoint: `{MODEL_ID}` / `{ENDPOINT}`.",
        f"- Parâmetros: max_tokens {MAX_TOKENS}; timeout {TIMEOUT_SECONDS}s; stream=false; retries=0.",
        f"- Banco exclusivo: `{manifest['database']}`; schema v{CURRENT_SCHEMA_VERSION}.",
        f"- Período UTC: {started.isoformat()} — {finished.isoformat()}; encerramento `{status}` / `{stop_reason}`.",
        "- Nenhuma credencial é registrada neste relatório.", "",
        "## Fase A — Aquisição mock", "",
        f"- Ciclos: `{json.dumps(manifest['mock_cycle_ids'])}`; ações válidas: `{json.dumps(manifest['mock_actions'])}`.",
        f"- Contagens episódica/semântica/procedural/espacial: `{json.dumps(manifest['mock_memory_counts'])}`.",
        f"- Experiências e evidências provêm das ações validadas no ambiente; nenhuma linha de conhecimento foi inserida diretamente.", "",
        "## Fase B — Estado inicial", "",
        f"- Posição/tick: `{json.dumps(initial['fox_position'])}` / {initial['tick']}.",
        f"- Fisiologia: `{json.dumps(initial['biology'], ensure_ascii=False)}`.",
        f"- Motivações/objetivo: `{json.dumps(manifest['phase_b_initial_motivations'], ensure_ascii=False)}` / `{json.dumps(manifest['phase_b_initial_goal'], ensure_ascii=False)}`.",
        "- A água não aparece na percepção atual; sua localização aparece apenas como memória espacial, com disponibilidade desatualizada.",
        f"- Localizações lembradas e métricas: `{json.dumps(manifest['phase_b_recovered_spatial_context'], ensure_ascii=False)}` / `{json.dumps(manifest['phase_b_spatial_metrics'])}`.", "",
        "## Ciclos reais observados", "",
    ]
    for index, cycle in enumerate(cycles, 1):
        before = cycle.perception.model_dump(mode="json")
        after = cycle.result_perception.model_dump(mode="json") if cycle.result_perception else None
        lines.extend([
            f"### Ciclo {index}", "",
            f"- Tick/posição antes: {cycle.perception_tick} / `{json.dumps(before.get('fox_position'))}`.",
            f"- Fisiologia/motivação/objetivo: `{json.dumps(before.get('biology'))}` / `{json.dumps(cycle.motivation_snapshot, ensure_ascii=False)}` / `{json.dumps(cycle.active_goal, ensure_ascii=False)}`.",
            f"- Percepção: `{json.dumps(before.get('visible_objects'), ensure_ascii=False)}`.",
            f"- Memórias/conhecimento espacial/contexto (`{len(cycle.provider_context or '')}` chars): `{json.dumps(cycle.memory_summaries, ensure_ascii=False)}` / `{json.dumps(cycle.spatial_context, ensure_ascii=False)}`.",
            f"- Métricas de recuperação/compactação: `{json.dumps(cycle.context_metrics, ensure_ascii=False)}`.",
            "```json", cycle.provider_context or "contexto indisponível", "```",
            f"- Decisão: `{cycle.action_kind}`; parâmetros `{json.dumps(cycle.action_parameters, ensure_ascii=False)}`; justificativa declarada `{cycle.operational_rationale or 'indisponível'}`.",
            f"- Resultado: ciclo `{cycle.status}`, ação `{cycle.result_status or 'nenhuma'}`, erro `{cycle.result_error_code or 'nenhum'}`.",
            f"- Depois: posição `{json.dumps(after.get('fox_position')) if after else 'indisponível'}`; fisiologia `{json.dumps(after.get('biology')) if after else 'indisponível'}`; transição `{json.dumps(cycle.biological_transition, ensure_ascii=False)}`.",
            f"- Descobertas/memórias/aprendizado: `{json.dumps(cycle.discoveries, ensure_ascii=False)}` / `{json.dumps(cycle.memories_used, ensure_ascii=False)}` / `{json.dumps(cycle.learning_updates, ensure_ascii=False)}`.",
            f"- Finish reason `{cycle.finish_reason}`; tokens `{json.dumps(cycle.token_usage, ensure_ascii=False)}`; latência `{cycle.provider_latency_ms} ms`.", "",
        ])
    lines.extend([
        "## Métricas finais", "",
        f"- Chamadas autorizadas/reservadas/tentativas: {MAX_CALLS}/{budget.get('calls_reserved', 0)}/{len(attempts)}; ciclos concluídos: {sum(c.status == 'completed' for c in cycles)}.",
        f"- Tokens reportados prompt/completion/total: `{json.dumps(tokens)}`; indisponível quando provider não reportou usage.",
        f"- Latências individuais: `{json.dumps(latencies)}` ms; média: {sum(latencies)/len(latencies) if latencies else 'indisponível'} ms.",
        f"- Posição inicial/final: `{json.dumps(initial['fox_position'])}` / `{json.dumps(final['fox_position'])}`.",
        f"- Eventos WebSocket capturados: {len(events)}.", "",
        "## Comparação e limitações", "",
        "E-004 reportou 6.089 tokens e latência média aproximada de 4,274 s; E-005 reportou 11.665 tokens e aproximadamente 11,003 s. Cenários e contextos diferem, portanto comparações são descritivas e não causais. Justificativas são texto declarado, não acesso ao raciocínio interno. A fase mock foi roteirizada; este experimento não comprova aprendizado inteiramente autônomo, consciência ou sentimentos.", "",
        "## Eventos WebSocket", "", "| Sequência | Evento |", "|---:|---|",
    ])
    lines.extend(f"| {event.get('sequence')} | `{event.get('event_type')}` |" for event in events)
    lines.extend(["", "## Próxima etapa", "", "Recomenda-se avaliar recuperação seletiva em cenários controlados e medir contexto local antes de considerar novos experimentos reais.", ""])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare or personally authorize E-006.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--prepare", action="store_true")
    group.add_argument("--viewer-preflight", action="store_true")
    group.add_argument("--run", action="store_true")
    args = parser.parse_args()
    try:
        with _exclusive_lock():
            if args.prepare:
                result = asyncio.run(prepare_e006(db_path=DB_PATH, manifest_path=MANIFEST_PATH))
            elif args.viewer_preflight:
                asyncio.run(viewer_preflight())
                return
            else:
                result = asyncio.run(run_e006(Settings(), db_path=DB_PATH, manifest_path=MANIFEST_PATH))
            print(json.dumps(result, ensure_ascii=False, indent=2))
    except KeyboardInterrupt:
        print("E-006 stopped locally; no retry or additional call was attempted.")


if __name__ == "__main__":
    main()
