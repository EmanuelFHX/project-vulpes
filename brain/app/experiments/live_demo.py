"""Bounded, fully offline live demonstration using supervised execution."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from app.cognition.controller import ExperimentJob, ExperimentSession, RuntimeBusy
from app.cognition.models import CycleRecord
from app.config import Settings
from app.live.events import LiveEventHub
from app.memory.sqlite_store import SQLiteMemoryStore
from app.providers.mock import ScriptedMockProvider
from app.schemas.contracts import ModelFinalResponse
from app.simulation.biology import BiologyConfig
from app.simulation.world import (
    SimulationWorld, create_biological_clearing, create_experimental_clearing,
    create_world_from_3d_manifest,
)
from app.simulation.world3d import World3DManifest
from app.simulation.ecosystem import load_world3d_scenario
from app.simulation.clock import SimulationClock
from app.experiments.supervised import SupervisedExecutionService


def _scripted_outcomes(scenario: str = "clearing") -> list[ModelFinalResponse]:
    """Fixed decisions for the demo; no callbacks, network, or real provider fallback."""
    decisions = ([
        ("Explorar recursos que a percepção apresenta", "approach", "A fonte está visível e pode ser alcançada."),
        ("Avaliar a condição após a interação", "drink", "A água está visível e dentro do alcance."),
        ("Continuar a exploração do ambiente", "approach", "Outro recurso está visível."),
    ] if scenario == "biology" else [
        ("Aproximar-se da pedra", "approach", "Ainda está fora do alcance de inspeção."),
        ("Inspecionar a pedra", "inspect", "A percepção atual indica que a inspeção está ao alcance."),
        ("Observar a descoberta de basalto", "observe", "A descoberta de basalto já consta na percepção e memória."),
    ])
    targets = ["water-01", "water-01", "food-01"] if scenario == "biology" else ["stone-01"] * 3
    return [
        ModelFinalResponse(final_response=json.dumps({
            "objective": objective,
            "action": {"kind": kind, "parameters": {"target": {"object_id": target}}},
            "operational_rationale": rationale,
            "hypothesis": None,
        }, separators=(",", ":")))
        for (objective, kind, rationale), target in zip(decisions, targets, strict=True)
    ]


def _scripted_world3d_outcomes(water_id: str) -> list[ModelFinalResponse]:
    """Short, explicitly scripted mock proving the imported scene reaches the world."""
    return [
        ModelFinalResponse(final_response=json.dumps({
            "objective": "mock: testar interação com recurso percebido",
            "action": {"kind": "approach", "parameters": {"target": {"object_id": water_id}}},
            "operational_rationale": "Decisão roteirizada da demonstração local.",
            "hypothesis": None,
        }, separators=(",", ":"))),
        ModelFinalResponse(final_response=json.dumps({
            "objective": "mock: registrar uma interação permitida",
            "action": {"kind": "drink", "parameters": {"target": {"object_id": water_id}}},
            "operational_rationale": "Decisão roteirizada da demonstração local.",
            "hypothesis": None,
        }, separators=(",", ":"))),
        ModelFinalResponse(final_response=json.dumps({
            "objective": "mock: observar o estado resultante",
            "action": {"kind": "observe", "parameters": {}},
            "operational_rationale": "Decisão roteirizada da demonstração local.",
            "hypothesis": None,
        }, separators=(",", ":"))),
    ]


class LiveDemoService:
    """Owns one temporary SQLite session, world, and supervised mock operation."""

    def __init__(
        self, settings: Settings, events: LiveEventHub, database_path: Path,
        world3d_manifest_path: Path | None = None,
    ) -> None:
        self.settings = settings
        self.events = events
        self.database_path = database_path
        self.world3d_manifest_path = world3d_manifest_path
        self._world3d_water_id: str | None = None
        self._functional_ecosystem = False
        self.memory: SQLiteMemoryStore | None = None
        self.world: SimulationWorld | None = None
        self.execution: SupervisedExecutionService | None = None
        self.provider: ScriptedMockProvider | None = None
        self._job: ExperimentJob | None = None
        self._job_task: asyncio.Task[None] | None = None
        self.scenario = "clearing"

    @property
    def session_id(self) -> str | None:
        return self.memory.session_id if self.memory is not None else None

    async def create_session(self, scenario: str = "clearing", start_time: str | None = None) -> ExperimentSession:
        if scenario not in {"clearing", "biology", "world3d"}:
            raise ValueError("Scenario must be clearing, biology, or world3d.")
        if scenario == "world3d" and self.world3d_manifest_path is None:
            raise ValueError("world3d scenario requires a manifest configured by the local CLI.")
        world3d_manifest: World3DManifest | None = None
        water_id: str | None = None
        ecosystem_enabled = False
        if scenario == "world3d":
            assert self.world3d_manifest_path is not None
            world3d_manifest, ecosystem = load_world3d_scenario(self.world3d_manifest_path)
            ecosystem_enabled = ecosystem is not None
            water = next((item for item in world3d_manifest.objects
                          if item.simulation_enabled and item.resource_type == "water"), None)
            if water is None:
                raise ValueError("The exported world needs a simulation-enabled water resource for the mock demo.")
            water_id = water.object_id
        if self._job_task is not None and not self._job_task.done():
            raise RuntimeBusy("The live demo is still running.")
        if self.execution is not None:
            await self.execution.close()
        if self.memory is not None:
            await self.memory.close()
        session_id = uuid4().hex
        self.memory = await SQLiteMemoryStore.open(
            self.database_path, agent_id="fox-live-demo", display_name="Raposa (demo)",
            session_id=session_id,
        )
        self.scenario = scenario
        self._world3d_water_id = water_id
        self._functional_ecosystem = ecosystem_enabled
        if world3d_manifest is not None:
            self.world = create_world_from_3d_manifest(world3d_manifest, biology=BiologyConfig())
        else:
            self.world = (create_biological_clearing() if scenario == "biology"
                          else create_experimental_clearing())
        initial_clock = SimulationClock.from_hhmm(
            session_id=session_id, environment_id=self.world.environment_id,
            **self.settings.simulation_clock_options(start_time),
        )
        await self.memory.initialize_simulation_clock(initial_clock)
        self.execution = None
        self.provider = None
        self._job = None
        self._job_task = None
        state = self.world.perceive()
        return ExperimentSession(
            agent_id=self.memory.agent_id, session_id=session_id, tick=state.tick,
            perception=state, current_goal=await self.memory.current_goal(),
        )

    async def session_state(self, session_id: str) -> ExperimentSession | None:
        if session_id != self.session_id or self.memory is None or self.world is None:
            return None
        state = self.world.perceive()
        return ExperimentSession(
            agent_id=self.memory.agent_id, session_id=session_id, tick=state.tick,
            perception=state, current_goal=await self.memory.current_goal(),
        )

    async def snapshot_payload(self, session_id: str) -> dict[str, Any] | None:
        if session_id != self.session_id or self.memory is None or self.world is None:
            return None
        orchestrator = self.execution.orchestrator if self.execution is not None else None
        if orchestrator is not None:
            # Freeze world mutation and cycle event publication while constructing the snapshot.
            async with orchestrator._execution_lock:
                return await self._snapshot_payload_locked(session_id)
        return await self._snapshot_payload_locked(session_id)

    async def _snapshot_payload_locked(self, session_id: str) -> dict[str, Any] | None:
        state = await self.session_state(session_id)
        if state is None or self.memory is None:
            return None
        cycles = await self.memory.list_cognitive_cycles(limit=1, session_id=session_id)
        last_cycle = cycles[0] if cycles else None
        operation_status = self._job.status if self._job is not None else "not_started"
        payload = {
            # ``status`` describes session availability for existing Godot clients.
            "status": "active",
            "simulation_time": await self.memory.simulation_clock_state(),
            "operation_status": operation_status,
            "scenario": self.scenario,
            "agent_id": state.agent_id,
            "fox_position": state.perception.fox_position.model_dump(mode="json"),
            "fox_heading_degrees": state.perception.fox_heading_degrees,
            "spatial": (await self.memory.spatial_context(
                self.world.environment_id, current_tick=state.perception.tick,
                current_x=state.perception.fox_position.x,
                current_y=state.perception.fox_position.y, limit=100,
                max_age_ticks=self.settings.cognition_spatial_stale_after_ticks,
            ))[0],
            "biology": state.perception.biology,
            "resources": state.perception.resources,
            "objects": [{
                "object_id": obj.object_ref.object_id, "appearance": obj.appearance,
                "distance_m": obj.distance_m, "bearing_degrees": obj.bearing_degrees,
                "apparent_properties": obj.apparent_properties,
                "apparent_state": obj.apparent_state,
                "discovered_properties": [p.model_dump(mode="json") for p in obj.discovered_properties],
            } for obj in state.perception.visible_objects],
            "current_goal": await self.memory.current_goal(),
            "active_goal": await self.memory.current_goal_record(),
            "goal_transitions": await self.memory.goal_transitions(limit=50),
            "motivations": (
                last_cycle.post_action_motivations
                if last_cycle and last_cycle.post_action_evaluated
                else (last_cycle.motivation_snapshot if last_cycle else [])
            ),
            "learning": {
                **await self.memory.learning_summary(
                    experiment_id=(self.execution.orchestrator.experiment_id
                                   if self.execution and self.execution.orchestrator else None), limit=10
                ),
                "recovered": last_cycle.learning_context if last_cycle else {},
                "context_metrics": last_cycle.context_metrics if last_cycle else {},
            },
            "behavior": await self.memory.behavior_profile(
                experiment_id=(self.execution.orchestrator.experiment_id
                               if self.execution and self.execution.orchestrator else None),
            ),
            "last_cycle_completed": ({
                "cycle_id": str(last_cycle.cycle_id), "status": last_cycle.status,
                "objective": last_cycle.objective, "action_kind": last_cycle.action_kind,
            } if last_cycle else None),
            "last_sequence": self.events.last_sequence(session_id),
        }
        if self._functional_ecosystem:
            # Operator/viewer inventory is not part of ExperimentSession/perception.
            payload["functional_entities"] = self.world.functional_entities_snapshot()
        return payload

    async def start_run(self, session_id: str, cycles: int = 3) -> ExperimentJob:
        if session_id != self.session_id or self.memory is None or self.world is None:
            raise KeyError("Live demo session not found.")
        if cycles < 1 or cycles > 3:
            raise ValueError("The live mock demo accepts 1 to 3 cycles.")
        if self._job is not None:
            raise RuntimeBusy("This session already has a bounded operation; create a new session.")
        outcomes = (_scripted_world3d_outcomes(self._world3d_water_id)
                    if self.scenario == "world3d" and self._world3d_water_id
                    else _scripted_outcomes(self.scenario))
        self.provider = ScriptedMockProvider(outcomes)
        self.execution = SupervisedExecutionService(
            self.memory, self.settings, experiment_id=f"live-{session_id}",
            max_cycles=cycles, max_calls=3, provider=self.provider, mode="mock",
            event_publisher=self.events.publish, world=self.world,
        )
        await self.execution.prepare()
        self._job = ExperimentJob(
            job_id=uuid4(), session_id=session_id, status="running", requested_cycles=cycles,
            started_at=datetime.now(UTC),
        )
        self.events.publish(session_id, "operation.started", {
            "operation_id": str(self._job.job_id), "max_cycles": cycles, "mode": "mock",
        })
        self._job_task = asyncio.create_task(self._run_job(), name=f"live-demo-{session_id}")
        return self._job.model_copy(deep=True)

    async def _run_job(self) -> None:
        assert self.execution is not None and self._job is not None
        try:
            result = await self.execution.run()
            self._job.results = result.cycles
            self._job.completed_cycles = len(result.cycles)
            self._job.status = "completed" if result.status == "completed" else result.status
        except asyncio.CancelledError:
            self._job.status = "stopped"
            raise
        except Exception as exc:  # Store only type; never expose provider detail or secrets.
            self._job.status = "failed"
            self._job.error = type(exc).__name__
        finally:
            self._job.completed_at = datetime.now(UTC)
            self.events.publish(self._job.session_id, "operation.completed", {
                "operation_id": str(self._job.job_id), "status": self._job.status,
                "completed_cycles": self._job.completed_cycles,
            })

    def job_state(self, session_id: str, job_id: UUID) -> ExperimentJob:
        if session_id != self.session_id or self._job is None or self._job.job_id != job_id:
            raise KeyError("Live demo run not found.")
        return self._job.model_copy(deep=True)

    def stop_run(self, session_id: str, job_id: UUID) -> ExperimentJob:
        job = self.job_state(session_id, job_id)
        if job.status == "running" and self.execution is not None:
            self.execution.stop()
            self._job.stop_requested = True
        return self._job.model_copy(deep=True)

    async def cycle_records(self, session_id: str) -> list[CycleRecord]:
        if session_id != self.session_id or self.memory is None:
            raise KeyError("Live demo session not found.")
        return await self.memory.list_cognitive_cycles(limit=500, session_id=session_id)

    async def budget_state(self, session_id: str) -> dict[str, Any]:
        if session_id != self.session_id or self.execution is None:
            raise KeyError("Live demo operation not found.")
        return await self.execution.status()

    async def close(self) -> None:
        if self.execution is not None:
            await self.execution.close()
        if self._job_task is not None:
            await self._job_task
        if self.memory is not None:
            await self.memory.close()
        self.memory = None
        self.world = None
