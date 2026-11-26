"""Supervised execution built on the existing orchestrator and persistent call budget."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Any
from uuid import uuid4

from app.cognition.models import CycleRecord
from app.cognition.orchestrator import CognitiveOrchestrator
from app.config import Settings
from app.memory.sqlite_store import MemoryStoreError, SQLiteMemoryStore
from app.providers.base import RealExecutionBlocked
from app.providers.budget import BudgetedAIProvider
from app.providers.mock import ScriptedMockProvider
from app.providers.nvidia_nim import NvidiaNimProvider
from app.providers.endpoints import canonicalize_nvidia_endpoint
from app.schemas.contracts import ContractModel
from app.security.local_authorization import AuthorizationScope, LocalOperatorApproval
from app.simulation.world import SimulationWorld, create_experimental_clearing

logger = logging.getLogger(__name__)


class SupervisedResult(ContractModel):
    status: str
    stop_reason: str
    cycles: list[CycleRecord]
    budget: dict[str, Any]


class SupervisedExecutionService:
    """Prepares one bounded operation; real inference is denied until authorized."""

    def __init__(
        self,
        store: SQLiteMemoryStore,
        settings: Settings,
        *,
        experiment_id: str,
        max_cycles: int,
        max_calls: int,
        provider: NvidiaNimProvider | ScriptedMockProvider | None = None,
        mode: str = "real",
        event_publisher: Callable[[str, str, dict[str, object]], object] | None = None,
        world: SimulationWorld | None = None,
        persist_provider_context: bool = False,
        context_guidance: str | None = None,
    ) -> None:
        if mode not in {"real", "mock"}:
            raise ValueError("mode must be 'real' or 'mock'")
        if mode == "mock" and type(provider) is not ScriptedMockProvider:
            raise RealExecutionBlocked(
                "Mock mode accepts only the project's data-only ScriptedMockProvider."
            )
        if mode == "real" and provider is not None and type(provider) is not NvidiaNimProvider:
            raise RealExecutionBlocked(
                "Real mode accepts only the direct NVIDIA adapter behind supervised admission."
            )
        if type(provider) is NvidiaNimProvider and provider._settings is not settings:
            raise RealExecutionBlocked("The provider must use this operation's exact Settings instance.")
        if type(max_cycles) is not int or not 1 <= max_cycles <= settings.cognition_max_cycles:
            raise ValueError("max_cycles must be an integer within the configured cycle ceiling")
        if type(max_calls) is not int or not 1 <= max_calls <= 3:
            raise ValueError("max_calls must be an integer between 1 and 3")
        self.store = store
        self.settings = settings
        self.experiment_id = experiment_id
        self.max_cycles = max_cycles
        self.max_calls = max_calls
        self.provider = provider if provider is not None else NvidiaNimProvider(settings)
        self.mode = mode
        self.event_publisher = event_publisher
        self.world = world
        self.persist_provider_context = persist_provider_context
        self.context_guidance = context_guidance
        self.orchestrator: CognitiveOrchestrator | None = None
        self._run_lock = asyncio.Lock()
        self._result: SupervisedResult | None = None
        self._stop_event = asyncio.Event()
        self._execution_owner = uuid4().hex
        self._started = False
        self._terminal_committed = False

    def stop(self) -> None:
        """Requests a stop before the next cognitive cycle."""
        self._stop_event.set()

    async def close(self) -> None:
        """Stops scheduling cycles and waits for the current cycle boundary."""
        self.stop()
        async with self._run_lock:
            pass

    async def prepare(self) -> dict[str, Any]:
        if not self.experiment_id.strip() or len(self.experiment_id) > 64:
            raise ValueError("experiment_id must contain 1 to 64 non-blank characters")
        await self.store.create_supervised_execution(
            self.experiment_id,
            max_cycles=self.max_cycles,
            max_calls=self.max_calls,
            mode=self.mode,
        )
        return await self.status()

    def authorization_scope(self) -> AuthorizationScope:
        if self.mode != "real" or type(self.provider) is not NvidiaNimProvider:
            raise RealExecutionBlocked("Only a real supervised operation has an authorization scope.")
        if self.provider.model != self.settings.nvidia_model:
            raise RealExecutionBlocked("The provider model differs from the configured model.")
        try:
            configured_endpoint = canonicalize_nvidia_endpoint(self.settings.nvidia_base_url)
        except ValueError:
            raise RealExecutionBlocked("The configured endpoint is not trusted.") from None
        if self.provider.base_url != configured_endpoint:
            raise RealExecutionBlocked("The provider endpoint differs from the configured endpoint.")
        return AuthorizationScope(
            experiment_id=self.experiment_id,
            session_id=self.store.session_id,
            max_cycles=self.max_cycles,
            max_calls=self.max_calls,
            model=self.provider.model,
            base_url=self.provider.base_url,
        )

    def request_local_authorization(self) -> LocalOperatorApproval:
        """Requests explicit operation-bound human consent in the local terminal."""
        return LocalOperatorApproval.request(self.authorization_scope())

    async def authorize(self, approval: LocalOperatorApproval) -> dict[str, Any]:
        scope = self.authorization_scope()
        if type(approval) is not LocalOperatorApproval or not approval.matches(scope):
            raise RealExecutionBlocked("A matching, unused local terminal approval is required.")
        self.provider.validate_configuration()
        state = await self.store.authorize_supervised_execution(
            scope=scope,
            approval=approval,
        )
        approval.consume(scope)
        return state

    async def status(self) -> dict[str, Any]:
        state = await self.store.call_budget_state(self.experiment_id)
        state.setdefault(
            "authorization_state", "blocked" if self.mode == "real" else "not_required"
        )
        state.setdefault("execution_mode", self.mode)
        state.setdefault("max_cycles", self.max_cycles)
        return state

    async def run(self) -> SupervisedResult:
        async with self._run_lock:
            if self._result is not None:
                return self._result.model_copy(deep=True)
            state = await self.status()
            if (
                state["session_id"] != self.store.session_id
                or state["execution_mode"] != self.mode
                or state["max_cycles"] != self.max_cycles
                or state["max_calls"] != self.max_calls
            ):
                raise MemoryStoreError(
                    "Supervised execution budget belongs to another session or scope."
                )
            if state["execution_state"] == "running":
                raise MemoryStoreError(
                    "A persisted running execution requires manual recovery and is never resumed."
                )
            if state["execution_state"] in {"completed", "stopped", "aborted"}:
                self._result = await self._terminal_result(state)
            else:
                self._result = await self._execute(state)
            return self._result.model_copy(deep=True)

    async def _execute(self, state: dict[str, Any]) -> SupervisedResult:
        guarded = BudgetedAIProvider(
            self.provider,
            self.store,
            self.experiment_id,
            execution_owner=self._execution_owner,
        )
        if self.mode == "real":
            scope_matches = (
                state["authorization_state"] == "authorized"
                and state["session_id"] == self.store.session_id
                and state["max_cycles"] == self.max_cycles
                and state["max_calls"] == self.max_calls
                and state["authorized_model"] == self.provider.model
                and state["authorized_base_url"].rstrip("/")
                == self.provider.base_url
                and guarded.model == self.provider.model
                and guarded.base_url == self.provider.base_url
                and self.settings.nvidia_model == self.provider.model
                and canonicalize_nvidia_endpoint(self.settings.nvidia_base_url)
                == self.provider.base_url
            )
            if not scope_matches:
                raise RealExecutionBlocked(
                    "Real execution requires an explicit authorization for this exact operation."
                )
        cycles = []
        stop_reason = "cycle_limit"
        terminal_state = "completed"
        try:
            await self.store.start_supervised_execution(
                self.experiment_id, execution_owner=self._execution_owner
            )
            self._started = True
            brain = CognitiveOrchestrator(
                self.world or create_experimental_clearing(),
                self.store,
                guarded,
                self.settings,
                experiment_id=self.experiment_id,
                execute_fallback_on_error=False,
                event_publisher=self.event_publisher,
                persist_provider_context=self.persist_provider_context,
                context_guidance=self.context_guidance,
            )
            self.orchestrator = brain
            for cycle_index in range(self.max_cycles):
                if self._stop_event.is_set():
                    terminal_state = "stopped"
                    stop_reason = "operator_stop"
                    break
                if (await self.status())["remaining"] <= 0:
                    stop_reason = "call_budget_exhausted"
                    break
                cycle = await brain.run_manual(f"{self.experiment_id}:cycle:{cycle_index + 1}")
                cycles.append(cycle)
                persisted = await self.store.cognitive_cycle(str(cycle.cycle_id))
                if (
                    persisted is None
                    or persisted.model_dump(mode="json") != cycle.model_dump(mode="json")
                ):
                    terminal_state = "aborted"
                    stop_reason = "cycle_integrity_error"
                    break
                if cycle.status == "provider_error":
                    terminal_state = "aborted"
                    stop_reason = "provider_error"
                    break
                if cycle.status == "invalid_response":
                    terminal_state = "aborted"
                    stop_reason = "invalid_model_response"
                    break
                if cycle.status == "rejected" or cycle.result_status == "rejected":
                    terminal_state = "stopped"
                    stop_reason = "action_rejected"
                    break
            await self.store.finish_supervised_execution(
                self.experiment_id,
                execution_owner=self._execution_owner,
                execution_state=terminal_state,
                stop_reason=stop_reason,
            )
            self._terminal_committed = True
            budget = await self.status()
        except asyncio.CancelledError:
            await self._cleanup("cancelled")
            raise
        except Exception:
            await self._cleanup("execution_error")
            raise
        return SupervisedResult(
            status=terminal_state,
            stop_reason=stop_reason,
            cycles=cycles,
            budget=budget,
        )

    async def _cleanup(self, stop_reason: str) -> None:
        if self._terminal_committed:
            return
        try:
            state = await self.store.call_budget_state(self.experiment_id)
            if state["execution_owner"] != self._execution_owner:
                return
            if state["execution_state"] in {"completed", "stopped", "aborted"}:
                self._terminal_committed = True
                return
            if not self._started:
                if state["execution_state"] != "running":
                    return
                self._started = True
            await self.store.finish_supervised_execution(
                self.experiment_id,
                execution_owner=self._execution_owner,
                execution_state="aborted",
                stop_reason=stop_reason,
            )
        except Exception as cleanup_error:  # noqa: BLE001 - the original error is re-raised above.
            # Log every secondary failure without replacing the active exception.
            logger.warning(
                "Supervised cleanup failed without replacing the original error (type=%s).",
                type(cleanup_error).__name__,
            )

    async def _terminal_result(self, state: dict[str, Any]) -> SupervisedResult:
        cycles = await self.store.list_cognitive_cycles(
            limit=500,
            session_id=self.store.session_id,
            experiment_id=self.experiment_id,
        )
        cycles.reverse()
        return SupervisedResult(
            status=state["execution_state"],
            stop_reason=state["stop_reason"],
            cycles=cycles,
            budget=state,
        )
