"""Persistent, bounded, offline runtime for the ecosystem_initial_v1 world."""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Any, Callable

from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.offline_policy import OfflinePolicyProvider
from app.providers.persistent_real_operation import PersistentRealNimProvider
from app.simulation.biology import BiologyConfig
from app.simulation.biology_v2 import BiologyConfigV2
from app.simulation.continuous_life import LifeStatus
from app.simulation.clock import SimulationClock
from app.simulation.ecosystem import load_world3d_scenario
from app.simulation.world import SimulationWorld, create_world_from_3d_manifest

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SCENARIO = ROOT / "godot" / "data" / "ecosystem_initial_v1.json"
AGENT_ID = "fox-persistent-world3d-v1"
PHYSIOLOGY_V2_ENVIRONMENT_SUFFIX = "-physiology-v2"
CONTINUOUS_LIFE_V1_ENVIRONMENT_SUFFIX = "-physiology-v2-continuous-life-v1"
MAX_CYCLES_PER_RUN = 10_000
MAX_CONSECUTIVE_FAILURES = 5
DEFAULT_MAX_TOTAL_CYCLES = 100_000
DEFAULT_MAX_TOTAL_INFERENCES = 10_000


class PersistentWorld3DRuntime:
    """Owns one durable session; construction is only through create/resume."""

    def __init__(self, memory: SQLiteMemoryStore, world: SimulationWorld,
                 provider: OfflinePolicyProvider | PersistentRealNimProvider, settings: Settings,
                 event_publisher: Callable[[str, str, dict[str, object]], object] | None = None) -> None:
        if type(provider) not in {OfflinePolicyProvider, PersistentRealNimProvider}:
            raise TypeError("persistent world runtime accepts only offline or authorized persistent NIM providers")
        self.memory = memory
        self.world = world
        self.provider = provider
        self.event_publisher = event_publisher
        self.orchestrator = CognitiveOrchestrator(
            world, memory, provider, settings, execute_fallback_on_error=False,
            event_publisher=event_publisher,
            inference_reserver=memory.reserve_persistent_inference,
        )
        self.status = "paused"
        self._stop = asyncio.Event()
        self._closed = False
        self._runner_task: asyncio.Task[Any] | None = None
        self._real_operation_id: str | None = None

    @property
    def session_id(self) -> str:
        return self.memory.session_id

    @classmethod
    async def create(cls, database_path: str | Path, *, scenario_path: str | Path = DEFAULT_SCENARIO,
                     settings: Settings | None = None,
                     physiology_contract_version: int = 3,
                     max_total_cycles: int = DEFAULT_MAX_TOTAL_CYCLES,
                     max_total_inferences: int = DEFAULT_MAX_TOTAL_INFERENCES,
                     event_publisher: Callable[[str, str, dict[str, object]], object] | None = None) -> "PersistentWorld3DRuntime":
        if type(physiology_contract_version) is not int or physiology_contract_version not in {1, 2, 3}:
            raise ValueError("physiology_contract_version must be 1, 2, or 3")
        return await cls._open(database_path, scenario_path, None, settings or Settings(_env_file=None),
                               event_publisher, max_total_cycles, physiology_contract_version,
                               max_total_inferences)

    @classmethod
    async def resume(cls, database_path: str | Path, session_id: str, *,
                     scenario_path: str | Path = DEFAULT_SCENARIO,
                     settings: Settings | None = None,
                     event_publisher: Callable[[str, str, dict[str, object]], object] | None = None) -> "PersistentWorld3DRuntime":
        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("resume requires an explicit session_id")
        return await cls._open(database_path, scenario_path, session_id, settings or Settings(_env_file=None),
                               event_publisher, None, None, None)

    @classmethod
    async def _open(cls, database_path: str | Path, scenario_path: str | Path,
                    session_id: str | None, settings: Settings,
                    event_publisher: Callable[[str, str, dict[str, object]], object] | None,
                    max_total_cycles: int | None,
                    physiology_contract_version: int | None,
                    max_total_inferences: int | None) -> "PersistentWorld3DRuntime":
        path = Path(database_path)
        if str(database_path) == ":memory:" or not path.is_absolute():
            raise ValueError("a persistent absolute SQLite database path is required")
        manifest, _ = load_world3d_scenario(scenario_path)
        memory: SQLiteMemoryStore | None = None
        try:
            memory = await SQLiteMemoryStore.open(
                path, agent_id=AGENT_ID, display_name="Raposa (existência offline 3D)",
                session_id=session_id, resume_session=session_id is not None,
            )
            if session_id is not None:
                checkpoint = None
                for version, environment_id in (
                    (3, manifest.environment_id + CONTINUOUS_LIFE_V1_ENVIRONMENT_SUFFIX),
                    (1, manifest.environment_id),
                    (2, manifest.environment_id + PHYSIOLOGY_V2_ENVIRONMENT_SUFFIX),
                ):
                    try:
                        candidate = await memory.load_world_checkpoint(environment_id)
                    except MemoryStoreError:
                        continue
                    if candidate is not None:
                        checkpoint = candidate
                        break
                if checkpoint is None:
                    raise MemoryStoreError("no durable checkpoint matches a supported physiology environment")
                checkpoint_version = checkpoint["payload"].get("version")
                if type(checkpoint_version) is not int or checkpoint_version not in {1, 2, 3}:
                    raise MemoryStoreError("durable world checkpoint has an unsupported version")
                physiology_contract_version = checkpoint_version
            if physiology_contract_version == 2:
                manifest = manifest.model_copy(update={
                    "environment_id": manifest.environment_id + PHYSIOLOGY_V2_ENVIRONMENT_SUFFIX,
                })
            elif physiology_contract_version == 3:
                manifest = manifest.model_copy(update={
                    "environment_id": manifest.environment_id + CONTINUOUS_LIFE_V1_ENVIRONMENT_SUFFIX,
                })
            world = create_world_from_3d_manifest(
                manifest,
                biology=(BiologyConfig() if physiology_contract_version == 1 else None),
                biology_v2=(BiologyConfigV2() if physiology_contract_version in {2, 3} else None),
                continuous_life=physiology_contract_version == 3,
            )
            if session_id is None:
                if max_total_cycles is None:
                    raise ValueError("new persistent existence requires a total cycle budget")
                initial_clock = SimulationClock.from_hhmm(
                    session_id=memory.session_id,
                    environment_id=world.environment_id,
                    **settings.simulation_clock_options(),
                )
                if max_total_inferences is None:
                    raise ValueError("new persistent existence requires an inference budget")
                await memory.initialize_persistent_existence(
                    world, initial_clock, max_total_cycles, max_total_inferences,
                )
            else:
                unresolved = await memory.unresolved_cognitive_cycles()
                if unresolved:
                    raise MemoryStoreError(
                        "Existence has an unresolved cognitive cycle; automatic replay is blocked."
                    )
                await memory.interrupt_persistent_real_operations()
            runtime = cls(memory, world, OfflinePolicyProvider(), settings, event_publisher)
            await runtime.orchestrator._ensure_simulation_clock()
            checkpoint = await memory.load_world_checkpoint(world.environment_id, world.content_fingerprint())
            if checkpoint is None:
                raise MemoryStoreError("durable world checkpoint is missing")
            if session_id is not None:
                await memory.persistent_cycle_budget()
            # The orchestrator validated/restored the payload and initialized the persisted clock.
            return runtime
        except BaseException:
            if memory is not None:
                await memory.close()
            raise

    async def snapshot(self) -> dict[str, Any]:
        if self._closed:
            raise RuntimeError("runtime is closed")
        hub = getattr(self.event_publisher, "__self__", None)
        # Use an event boundary before reading state so later events remain queued after the snapshot.
        sequence = hub.last_sequence(self.session_id) if callable(getattr(hub, "last_sequence", None)) else 0
        state = self.world.perceive()
        checkpoint = await self.memory.load_world_checkpoint(self.world.environment_id, self.world.content_fingerprint())
        clock = await self.memory.simulation_clock_state()
        cycle_budget = await self.memory.persistent_cycle_budget()
        inference_budget = await self.memory.persistent_inference_budget()
        spatial, _ = await self.memory.spatial_context(
            self.world.environment_id,
            current_tick=state.tick,
            current_x=state.fox_position.x,
            current_y=state.fox_position.y,
            limit=100,
        )
        cycles = await self.memory.list_cognitive_cycles(limit=1, session_id=self.session_id)
        last = cycles[0] if cycles else None
        active_goal = await self.memory.current_goal_record()
        transitions = await self.memory.goal_transitions(limit=50)
        motivations = (last.post_action_motivations if last and last.post_action_evaluated
                       else last.motivation_snapshot if last else [])
        real_operation = None
        if self._real_operation_id is not None:
            stored = await self.memory.persistent_real_operation(self._real_operation_id)
            real_operation = {key: stored[key] for key in (
                "operation_id", "provider", "model", "status", "max_calls", "calls_reserved",
                "max_tokens", "max_output_tokens", "tokens_reserved", "tokens_reported", "max_real_seconds",
                "active_real_seconds", "max_simulation_us", "max_actions", "actions_reserved",
            )}
        return {
            "session_id": self.session_id, "status": "active" if not self._closed else "closed",
            "operation_status": self.status, "agent_id": self.memory.agent_id, "tick": state.tick,
            "fox_position": state.fox_position.model_dump(mode="json"),
            "fox_heading_degrees": state.fox_heading_degrees,
            "fox_posture": self.world.fox_posture,
            "spatial": spatial,
            "objects": [{"object_id": obj.object_ref.object_id, "appearance": obj.appearance,
                         "distance_m": obj.distance_m, "bearing_degrees": obj.bearing_degrees,
                         "apparent_properties": obj.apparent_properties,
                         "apparent_state": obj.apparent_state,
                         "discovered_properties": [prop.model_dump(mode="json") for prop in obj.discovered_properties]}
                        for obj in state.visible_objects],
            "biology": state.biology, "resources": state.resources,
            "life_status": (self.world.life_status.value if self.world.life_status else None),
            "simulation_time": clock, "current_goal": await self.memory.current_goal(),
            "active_goal": active_goal, "goal_transitions": transitions,
            "motivations": motivations,
            "learning": await self.memory.learning_summary(limit=10),
            "behavior": await self.memory.behavior_profile(),
            "last_cycle_completed": ({"cycle_id": str(last.cycle_id), "status": last.status,
                                       "objective": last.objective, "action_kind": last.action_kind,
                                        "declared_intention": last.declared_intention,
                                        "declared_intention_source": last.declared_intention_source,
                                        "simulation_time": last.simulation_time,
                                       "result_status": last.result_status,
                                       "result_error_code": last.result_error_code}
                                      if last else None),
            "last_sequence": sequence,
            "functional_entities": self.world.functional_entities_snapshot(),
            "strategic_plan": await self.memory.current_strategic_plan(),
            "checkpoint_revision": checkpoint["revision"] if checkpoint else None,
            "execution_budget": cycle_budget,
            "inference_budget": {
                "max_inferences": inference_budget["max_inferences"],
                "inferences_reserved": inference_budget["reservations"],
            },
            "real_operation": real_operation,
        }

    def install_real_provider(self, provider: PersistentRealNimProvider, operation: dict[str, Any]) -> None:
        if self.status == "running" or type(provider) is not PersistentRealNimProvider:
            raise RuntimeError("Real provider can only be attached to a paused persistent existence.")
        if operation["session_id"] != self.session_id or operation["environment_id"] != self.world.environment_id:
            raise RuntimeError("Real operation does not match the active existence.")
        if operation["status"] not in {"authorized", "paused"}:
            raise RuntimeError("Real operation is not authorized for this process.")
        self._real_operation_id = operation["operation_id"]
        self.provider = provider
        self.orchestrator.provider = provider

        async def admit_action(kind: str, parameters: dict[str, object]) -> bool:
            current = self.orchestrator._simulation_clock
            if current is None:
                return False
            if kind == "approach":
                action_parameters: dict[str, object] = {"distance_m": self.world.navigation_step_m}
            else:
                action_parameters = parameters
            duration = current.duration_policy.duration_for(kind, action_parameters)
            return current.elapsed_us - operation["simulation_start_us"] + duration <= operation[
                "max_simulation_us"
            ]

        self.orchestrator.action_admission = admit_action

    def detach_real_provider(self) -> None:
        if self.status == "running":
            raise RuntimeError("Cannot detach the real provider while a cycle is running.")
        self.provider = OfflinePolicyProvider()
        self.orchestrator.provider = self.provider
        self.orchestrator.action_admission = None

    async def run(self, *, cycles: int, timeout_seconds: float,
                  real_operation_id: str | None = None) -> dict[str, Any]:
        if self._closed:
            raise RuntimeError("runtime is closed")
        if isinstance(cycles, bool) or type(cycles) is not int or not 1 <= cycles <= MAX_CYCLES_PER_RUN:
            raise ValueError(f"cycles must be an integer between 1 and {MAX_CYCLES_PER_RUN}")
        if (isinstance(timeout_seconds, bool) or not isinstance(timeout_seconds, (int, float))
                or not 0 < timeout_seconds <= 3600):
            raise ValueError("timeout_seconds must be greater than zero and at most one hour")
        if self.status == "running":
            raise RuntimeError("runtime is already running")
        self.status = "running"
        self._runner_task = asyncio.current_task()
        self._stop.clear()
        deadline = time.monotonic() + timeout_seconds
        completed = 0
        last_cycle: dict[str, Any] | None = None
        reason = "cycles"
        try:
            recent = (
                await self.memory.list_persistent_real_operation_cycles(
                    real_operation_id, limit=MAX_CONSECUTIVE_FAILURES,
                ) if real_operation_id is not None else
                await self.memory.list_cognitive_cycles(
                    limit=MAX_CONSECUTIVE_FAILURES, session_id=self.session_id,
                )
            )
            failures = 0
            for prior in recent:
                if prior.status == "completed" and prior.result_status == "succeeded":
                    break
                if prior.status in {"completed", "rejected", "provider_error", "invalid_response", "interrupted"}:
                    failures += 1
                else:
                    break
            if failures >= MAX_CONSECUTIVE_FAILURES:
                self.status = "paused"
                return {"session_id": self.session_id, "status": self.status,
                        "stop_reason": "failure_limit", "cycles_completed": 0,
                        "last_cycle_completed": None, "snapshot": await self.snapshot()}
            for _ in range(cycles):
                if self._stop.is_set():
                    reason = "paused"
                    break
                if self.world.life_status in {LifeStatus.COLLAPSED, LifeStatus.RECOVERING}:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        reason = "timeout"
                        break
                    clock_before = await self.memory.simulation_clock_record()
                    if clock_before is None:
                        raise MemoryStoreError("Continuous existence has no authoritative clock.")
                    clock = self.orchestrator._simulation_clock
                    if clock is None:
                        raise MemoryStoreError("Continuous existence clock is not initialized.")
                    interval_us = min(1_800_000_000,
                                      self.world._continuous_life_config.recovery_duration_us -
                                      self.world._continuous_life.recovery_elapsed_us)
                    if interval_us <= 0:
                        raise MemoryStoreError("Continuous recovery has invalid remaining duration.")
                    before_payload = self.world.checkpoint_payload()
                    before_clock = clock
                    before_revision = int(clock_before["revision"])
                    if real_operation_id is not None:
                        operation = await self.memory.persistent_real_operation(real_operation_id)
                        simulation_used = clock.elapsed_us - int(operation["simulation_start_us"])
                        if (await self.memory.persistent_real_operation_remaining_seconds(real_operation_id) <= 0
                                or simulation_used + interval_us > int(operation["max_simulation_us"])):
                            reason = ("real_time_limit" if await self.memory.persistent_real_operation_remaining_seconds(
                                real_operation_id
                            ) <= 0 else "simulation_time_limit")
                            break
                    if not await self.memory.reserve_persistent_cycle():
                        reason = "budget_exhausted"
                        break
                    transition_id = f"recovery:{self.session_id}:{before_revision + 1}"
                    try:
                        clock_after = clock.advance(interval_us)
                        recovery = self.world.advance_continuous_recovery(interval_us, transition_id)
                        current_checkpoint = await self.memory.load_world_checkpoint(
                            self.world.environment_id, self.world.content_fingerprint()
                        )
                        if current_checkpoint is None:
                            raise MemoryStoreError("Continuous existence checkpoint is missing.")
                        checkpoint_revision = int(current_checkpoint["revision"]) + 1
                        await self.memory.commit_existence_lifecycle_transition(
                            transition_id=transition_id,
                            kind=("recovered" if self.world.life_status not in {
                                LifeStatus.COLLAPSED, LifeStatus.RECOVERING
                            } else "recovery_progress"),
                            tick=self.world.tick, duration_us=interval_us,
                            clock_after=clock_after.to_dict(), expected_revision=before_revision,
                            elapsed_before_us=clock.elapsed_us,
                            world_checkpoint=self.world.checkpoint_payload(),
                            world_checkpoint_revision=checkpoint_revision,
                            world_content_hash=self.world.content_fingerprint(), payload=recovery,
                        )
                        self.orchestrator._simulation_clock = clock_after
                    except BaseException:
                        self.world.restore_checkpoint(before_payload)
                        self.orchestrator._simulation_clock = before_clock
                        raise
                    self._publish_recovery_event(recovery, interval_us)
                    completed += 1
                    continue
                biology = self.world.perceive().biology
                if isinstance(biology, dict) and biology.get("incapacitated") is True:
                    reason = "incapacitated"
                    break
                inference_budget = await self.memory.persistent_inference_budget()
                active_plan = await self.memory.current_strategic_plan()
                if (inference_budget["reservations"] >= inference_budget["max_inferences"]
                        and not (active_plan and active_plan["status"] == "active")):
                    reason = "inference_budget_exhausted"
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    reason = "timeout"
                    break
                if real_operation_id is not None:
                    if await self.memory.persistent_real_operation_remaining_seconds(real_operation_id) <= 0:
                        reason = "real_time_limit"
                        break
                    if not await self.memory.reserve_persistent_real_action(real_operation_id):
                        reason = "action_budget_exhausted"
                        break
                if not await self.memory.reserve_persistent_cycle():
                    reason = "budget_exhausted"
                    break
                try:
                    record = await asyncio.wait_for(self.orchestrator.run_manual(), timeout=remaining)
                except TimeoutError:
                    self.status = "failed"
                    raise
                last_cycle = {
                    "cycle_id": str(record.cycle_id), "status": record.status,
                    "objective": record.objective, "action_kind": record.action_kind,
                    "declared_intention": getattr(record, "declared_intention", None),
                    "declared_intention_source": getattr(record, "declared_intention_source", None),
                    "simulation_time": getattr(record, "simulation_time", None),
                    "result_status": record.result_status,
                    "result_error_code": record.result_error_code,
                }
                if real_operation_id is not None and getattr(self.provider, "last_limit_reason", None):
                    reason = "real_provider_budget_exhausted"
                    break
                if record.status == "budget_exhausted":
                    reason = ("simulation_time_limit" if record.result_error_code == "simulation_time_limit"
                              else "inference_budget_exhausted")
                    break
                completed += 1
                if record.status == "completed" and record.result_status == "succeeded":
                    failures = 0
                else:
                    failures += 1
                    if failures >= MAX_CONSECUTIVE_FAILURES:
                        reason = "failure_limit"
                        break
            if reason == "cycles" and time.monotonic() >= deadline:
                reason = "timeout"
            if self.status != "failed":
                self.status = "paused"
            return {"session_id": self.session_id, "status": self.status,
                    "stop_reason": reason, "cycles_completed": completed,
                    "last_cycle_completed": last_cycle,
                    "snapshot": await self.snapshot()}
        except BaseException:
            self.status = "failed"
            raise
        finally:
            self._runner_task = None

    def _publish_recovery_event(self, recovery: dict[str, Any], duration_us: int) -> None:
        if self.event_publisher is not None:
            self.event_publisher(self.session_id, "life.recovery.updated", {
                **recovery, "duration_us": duration_us,
                "biology": self.world.perceive().biology,
                "tick": self.world.tick,
            })

    async def pause(self) -> None:
        if self.status == "running":
            self._stop.set()

    async def cancel_plan(self) -> dict[str, Any]:
        if self._closed:
            raise RuntimeError("runtime is closed")
        if self.status == "running":
            await self.pause()
            runner = self._runner_task
            if runner is not None and runner is not asyncio.current_task():
                await asyncio.gather(runner, return_exceptions=True)
        return await self.memory.cancel_strategic_plan(tick=self.world.perceive().tick)

    async def close(self) -> None:
        if self._closed:
            return
        await self.pause()
        runner = self._runner_task
        if runner is not None and runner is not asyncio.current_task():
            await asyncio.gather(runner, return_exceptions=True)
        self.status = "closed"
        self._closed = True
        if self._real_operation_id is not None:
            try:
                current = await self.memory.persistent_real_operation(self._real_operation_id)
                if current["status"] in {"prepared", "authorized", "running", "paused"}:
                    await self.memory.set_persistent_real_operation_status(
                        self._real_operation_id, "interrupted",
                    )
            except MemoryStoreError:
                pass
        await self.memory.close()
