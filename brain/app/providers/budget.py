"""Persistent per-experiment provider-call budget; reserves before invoking any provider."""

import logging
from contextlib import nullcontext

from app.memory.sqlite_store import SQLiteMemoryStore
from app.providers.admission import _reserved_provider_call
from app.providers.base import AIProvider
from app.providers.nvidia_nim import NvidiaNimProvider
from app.schemas.contracts import ModelFinalResponse

logger = logging.getLogger(__name__)


class BudgetedAIProvider:
    """Single-provider wrapper that consumes a durable attempt before every call."""

    def __init__(
        self,
        provider: AIProvider,
        store: SQLiteMemoryStore,
        experiment_id: str,
        *,
        execution_owner: str | None = None,
    ) -> None:
        self._provider = provider
        self._store = store
        self.experiment_id = experiment_id
        self.execution_owner = execution_owner
        self.cycle_id: str | None = None
        self.last_ordinal: int | None = None
        self.last_latency_ms: float | None = None
        self.last_token_usage: dict[str, int | None] | None = None
        self.last_finish_reason: str | None = None
        self.last_validation_error_type: str | None = None
        self.last_validation_fields: list[str] = []
        self.last_response_length: int | None = None
        self.last_error_type: str | None = None
        self.used_fallback = False

    @property
    def provider_id(self) -> str:
        return str(getattr(self._provider, "provider_id", type(self._provider).__name__))

    def bind_cycle(self, cycle_id: str) -> None:
        self.cycle_id = cycle_id

    async def complete(self, prompt: str) -> ModelFinalResponse:
        # This is the single admission point; the reservation is permanent even on errors.
        ordinal = await self._store.reserve_call(
            self.experiment_id,
            cycle_id=self.cycle_id,
            model=self.model,
            base_url=self.base_url,
            require_supervised=type(self._provider) is NvidiaNimProvider,
            execution_owner=self.execution_owner,
        )
        self.last_ordinal = ordinal
        self.last_latency_ms = None
        self.last_token_usage = None
        self.last_finish_reason = None
        self.last_validation_error_type = None
        self.last_validation_fields = []
        self.last_response_length = None
        self.last_error_type = None
        self.used_fallback = False
        admission = nullcontext()
        if type(self._provider) is NvidiaNimProvider:
            admission = _reserved_provider_call(
                experiment_id=self.experiment_id,
                session_id=self._store.session_id,
                execution_owner=self.execution_owner or "",
                ordinal=ordinal,
                model=self.model or "",
                base_url=self.base_url or "",
            )
        try:
            with admission:
                response = await self._provider.complete(prompt)
        except BaseException:
            self._capture_diagnostics()
            await self._store.finish_call_attempt(
                self.experiment_id, ordinal, outcome="failed",
                latency_ms=self.last_latency_ms, usage=self.last_token_usage,
                finish_reason=self.last_finish_reason, validation_error_type=self.last_validation_error_type,
                validation_fields=self.last_validation_fields, response_length=self.last_response_length,
                error_type=self.last_error_type,
            )
            raise
        self._capture_diagnostics()
        self.used_fallback = bool(getattr(self._provider, "used_fallback", False))
        await self._store.finish_call_attempt(
            self.experiment_id, ordinal,
            outcome="invalid_response" if self.used_fallback else "succeeded",
            latency_ms=self.last_latency_ms, usage=self.last_token_usage,
            finish_reason=self.last_finish_reason, validation_error_type=self.last_validation_error_type,
            validation_fields=self.last_validation_fields, response_length=self.last_response_length,
            error_type=self.last_error_type,
        )
        return response

    async def mark_decision_invalid(self, *, error_type: str | None = None) -> None:
        if self.last_ordinal is not None:
            await self._store.mark_call_attempt_invalid(
                self.experiment_id, self.last_ordinal,
                error_type=error_type or self.last_validation_error_type,
                fields=self.last_validation_fields,
            )

    def _capture_diagnostics(self) -> None:
        for name in (
            "last_latency_ms", "last_token_usage", "last_finish_reason",
            "last_validation_error_type", "last_validation_fields", "last_response_length",
            "last_error_type",
        ):
            setattr(self, name, getattr(self._provider, name, None))

    @property
    def model(self) -> str | None:
        return getattr(
            self._provider,
            "model",
            getattr(getattr(self._provider, "_settings", None), "nvidia_model", None),
        )

    @property
    def base_url(self) -> str | None:
        return getattr(
            self._provider,
            "base_url",
            getattr(getattr(self._provider, "_settings", None), "nvidia_base_url", None),
        )
