"""Local experiment/session lifecycle and bounded background-run control."""

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import Field

from app.cognition.models import CycleRecord
from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.memory.sqlite_store import SQLiteMemoryStore
from app.providers.base import AIProvider, SupervisionRequiredProvider
from app.schemas.contracts import ContractModel, PerceptibleWorldState
from app.simulation.world import create_experimental_clearing

logger = logging.getLogger(__name__)


class RuntimeBusy(RuntimeError):
    """A session cannot be switched while its world is being mutated."""


class ExperimentJob(ContractModel):
    job_id: UUID
    session_id: str
    status: str
    requested_cycles: int
    completed_cycles: int = 0
    started_at: datetime
    completed_at: datetime | None = None
    stop_requested: bool = False
    results: list[CycleRecord] = Field(default_factory=list)
    error: str | None = None


class ExperimentSession(ContractModel):
    agent_id: str
    session_id: str
    tick: int
    perception: PerceptibleWorldState
    current_goal: str | None = None


class ExperimentController:
    def __init__(
        self, settings: Settings, memory: SQLiteMemoryStore, *,
        event_publisher: Callable[[str, str, dict[str, object]], object] | None = None,
        provider: AIProvider | None = None,
    ) -> None:
        self.settings = settings
        self._provider: AIProvider = (
            provider if provider is not None else SupervisionRequiredProvider()
        )
        self._event_publisher = event_publisher
        self.runtime = CognitiveOrchestrator(
            create_experimental_clearing(), memory, self._provider, settings,
            event_publisher=event_publisher,
        )
        self._job: ExperimentJob | None = None
        self._job_task: asyncio.Task[None] | None = None
        self._stop_event: asyncio.Event | None = None

    @classmethod
    async def open(
        cls, settings: Settings, *,
        event_publisher: Callable[[str, str, dict[str, object]], object] | None = None,
    ) -> "ExperimentController":
        memory = await SQLiteMemoryStore.open(
            settings.memory_db_path,
            learning_continuity_id=settings.cognition_learning_continuity_id,
        )
        await memory.recover_interrupted_cycles()
        controller = cls(settings, memory, event_publisher=event_publisher)
        await controller.runtime._ensure_simulation_clock()
        return controller

    async def start_session(self) -> ExperimentSession:
        if self._job_task is not None and not self._job_task.done():
            raise RuntimeBusy("Stop the active bounded run before starting a new session.")
        if self.runtime.is_running:
            raise RuntimeBusy("A cognitive cycle is currently executing.")
        old_memory = self.runtime.memory
        new_memory = await SQLiteMemoryStore.open(
            old_memory.database_path, agent_id=old_memory.agent_id,
            learning_continuity_id=self.settings.cognition_learning_continuity_id,
        )
        await new_memory.recover_interrupted_cycles()
        await old_memory.close()
        self.runtime = CognitiveOrchestrator(
            create_experimental_clearing(), new_memory, self._provider, self.settings,
            event_publisher=self._event_publisher,
        )
        await self.runtime._ensure_simulation_clock()
        return await self.session_state()

    async def resume_session(self, session_id: str) -> ExperimentSession:
        if self._job_task is not None and not self._job_task.done():
            raise RuntimeBusy("Stop the active bounded run before resuming a session.")
        if self.runtime.is_running:
            raise RuntimeBusy("A cognitive cycle is currently executing.")
        if not session_id or len(session_id) > 128:
            raise ValueError("session_id must contain 1 to 128 characters")
        old_memory = self.runtime.memory
        memory = await SQLiteMemoryStore.open(
            old_memory.database_path, agent_id=old_memory.agent_id,
            session_id=session_id, learning_continuity_id=self.settings.cognition_learning_continuity_id,
            resume_session=True,
        )
        try:
            await memory.recover_interrupted_cycles()
            runtime = CognitiveOrchestrator(
                create_experimental_clearing(), memory, self._provider, self.settings,
                event_publisher=self._event_publisher,
            )
            await runtime._ensure_simulation_clock()
        except Exception:
            await memory.close()
            raise
        self.runtime = runtime
        await old_memory.close()
        return await self.session_state()

    async def session_state(self) -> ExperimentSession:
        state = self.runtime.world.perceive()
        return ExperimentSession(
            agent_id=self.runtime.memory.agent_id,
            session_id=self.runtime.memory.session_id,
            tick=state.tick,
            perception=state,
            current_goal=await self.runtime.memory.current_goal(),
        )

    def _ensure_execution_allowed(self) -> None:
        assert_allowed = getattr(self.runtime.provider, "assert_execution_allowed", None)
        if assert_allowed is not None:
            assert_allowed()

    async def run_manual(self, idempotency_key: str | None = None) -> CycleRecord:
        self._ensure_execution_allowed()
        if self._job_task is not None and not self._job_task.done():
            raise RuntimeBusy("A bounded run is active.")
        if self.runtime.is_running:
            raise RuntimeBusy("Another cycle is active for this world.")
        return await self.runtime.run_manual(idempotency_key)

    async def run_limited(self, cycles: int | None = None) -> list[CycleRecord]:
        self._ensure_execution_allowed()
        if self._job_task is not None and not self._job_task.done():
            raise RuntimeBusy("A bounded run is active.")
        return await self.runtime.run_limited(cycles)

    def start_limited_run(self, cycles: int | None = None) -> ExperimentJob:
        self._ensure_execution_allowed()
        count = cycles if cycles is not None else self.settings.cognition_max_cycles
        if count < 1 or count > self.settings.cognition_max_cycles:
            raise ValueError("cycles must be between 1 and COGNITION_MAX_CYCLES")
        if self._job_task is not None and not self._job_task.done():
            raise RuntimeBusy("A bounded run is already active.")
        if self.runtime.is_running:
            raise RuntimeBusy("A cognitive cycle is currently executing.")
        now = datetime.now(UTC)
        self._job = ExperimentJob(
            job_id=uuid4(), session_id=self.runtime.memory.session_id, status="queued",
            requested_cycles=count, started_at=now,
        )
        self._stop_event = asyncio.Event()
        self._job_task = asyncio.create_task(self._run_job(), name=f"raposa-run-{self._job.job_id}")
        return self._job.model_copy(deep=True)

    async def _run_job(self) -> None:
        assert self._job is not None and self._stop_event is not None
        self._job.status = "running"
        try:
            records = await self.runtime.run_limited(
                self._job.requested_cycles, stop_event=self._stop_event
            )
            self._job.results = records
            self._job.completed_cycles = len(records)
            self._job.status = "stopped" if self._stop_event.is_set() else "completed"
        except Exception as exc:
            self._job.status = "failed"
            self._job.error = type(exc).__name__
            logger.error("Experiment run failed (type=%s).", type(exc).__name__)
        finally:
            self._job.completed_at = datetime.now(UTC)

    def stop_run(self, job_id: UUID) -> ExperimentJob:
        if self._job is None or self._job.job_id != job_id:
            raise KeyError("Run not found.")
        if self._job_task is not None and not self._job_task.done():
            assert self._stop_event is not None
            self._stop_event.set()
            self._job.stop_requested = True
        return self._job.model_copy(deep=True)

    def job_state(self, job_id: UUID) -> ExperimentJob:
        if self._job is None or self._job.job_id != job_id:
            raise KeyError("Run not found.")
        return self._job.model_copy(deep=True)

    async def close(self) -> None:
        if self._stop_event is not None and self._job_task is not None and not self._job_task.done():
            self._stop_event.set()
            await self._job_task
        await self.runtime.memory.close()
