"""Persistent authorization and hard budgets for one supervised NIM operation."""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any

from app.memory.sqlite_store import SQLiteMemoryStore
from app.memory.sqlite_store import PersistentRealBudgetExceeded
from app.providers.admission import _reserved_provider_call
from app.providers.base import AIProvider, RealExecutionBlocked
from app.providers.nvidia_nim import NvidiaNimProvider, ProviderRequestError
from app.schemas.contracts import ModelFinalResponse


@dataclass(frozen=True)
class PersistentRealOperationScope:
    operation_id: str
    session_id: str
    agent_id: str
    environment_id: str
    provider: str
    model: str
    endpoint: str
    max_calls: int
    max_tokens: int
    max_output_tokens: int
    max_real_seconds: int
    max_simulation_us: int
    max_actions: int
    max_consecutive_failures: int = 5
    max_concurrent_operations: int = 1
    request_timeout_seconds: float = 60.0

    @property
    def experiment_id(self) -> str:
        return self.operation_id

    @property
    def max_cycles(self) -> int:
        return self.max_actions

    def digest(self) -> str:
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True, separators=(",", ":")).encode()).hexdigest()

    def as_record(self) -> dict[str, Any]:
        data = asdict(self)
        data["scope_json"] = json.dumps(data, sort_keys=True, separators=(",", ":"))
        data["scope_hash"] = hashlib.sha256(data["scope_json"].encode()).hexdigest()
        data.pop("request_timeout_seconds")
        return data


class PersistentRealNimProvider:
    """The real provider is reachable only after its operation's durable reservation."""

    def __init__(self, provider: NvidiaNimProvider, store: SQLiteMemoryStore,
                 operation_id: str, *, max_tokens: int, max_output_tokens: int) -> None:
        if type(provider) is not NvidiaNimProvider or max_output_tokens < 1:
            raise RealExecutionBlocked("Persistent real operation requires the configured NVIDIA provider.")
        self._provider = provider
        self._store = store
        self.operation_id = operation_id
        self.max_tokens = max_tokens
        self.max_output_tokens = max_output_tokens
        self.cycle_id: str | None = None
        self.last_limit_reason: str | None = None

    @property
    def provider_id(self) -> str:
        return "nvidia-nim-persistent-operation"

    @property
    def model(self) -> str:
        return self._provider.model

    @property
    def base_url(self) -> str:
        return self._provider.base_url

    def bind_cycle(self, cycle_id: str) -> None:
        self.cycle_id = cycle_id
        self.last_limit_reason = None
        for name, value in {
            "last_latency_ms": None, "last_token_usage": None, "last_finish_reason": None,
            "last_validation_error_type": None, "last_validation_fields": [],
            "last_response_length": None, "last_reasoning_content_present": None,
            "last_sanitized_final_response_excerpt": None, "last_error_stage": None,
            "last_error_type": None, "used_fallback": False,
        }.items():
            setattr(self._provider, name, value)

    def __getattr__(self, name: str) -> Any:
        if name.startswith("last_") or name == "used_fallback":
            return getattr(self._provider, name, None)
        raise AttributeError(name)

    async def complete(self, prompt: str) -> ModelFinalResponse:
        if not self.cycle_id:
            raise RealExecutionBlocked("Persistent inference is missing a cognitive cycle identity.")
        # UTF-8 bytes bound input tokens; reserve a small protocol/system allowance and all output.
        token_reservation = len(prompt.encode("utf-8")) + 64 + self.max_output_tokens
        try:
            ordinal, remaining = await self._store.reserve_persistent_real_call(
                self.operation_id, cycle_id=self.cycle_id, token_reservation=token_reservation,
            )
        except PersistentRealBudgetExceeded as exc:
            self.last_limit_reason = exc.limit
            raise RealExecutionBlocked("Persistent real operation budget exhausted before provider transport.") from None
        self.last_limit_reason = None
        request_deadline = asyncio.timeout(min(remaining, self._provider.request_timeout_seconds + 0.25))
        try:
            with _reserved_provider_call(
                experiment_id=self.operation_id, session_id=self._store.session_id,
                execution_owner=self.operation_id, ordinal=ordinal,
                model=self.model, base_url=self.base_url,
            ):
                # A short grace lets the HTTP client classify its timeout before the hard wall.
                async with request_deadline:
                    response = await self._provider.complete(prompt)
        except Exception as exc:
            deadline_expired = request_deadline.expired()
            await self._store.finish_persistent_real_call(
                self.operation_id, ordinal, outcome="failed", reported_tokens=None,
            )
            # SDKs may translate cancellation at the hard deadline into APIConnectionError.
            if deadline_expired:
                self._provider.last_error_type = "RequestDeadlineExceeded"
                self._provider.last_error_stage = "overall_request"
                raise ProviderRequestError("O prazo total da requisição ao NVIDIA NIM foi excedido.") from None
            raise exc
        except BaseException:
            await self._store.finish_persistent_real_call(
                self.operation_id, ordinal, outcome="failed", reported_tokens=None,
            )
            raise
        usage = self._provider.last_token_usage or {}
        limit_reason = await self._store.finish_persistent_real_call(
            self.operation_id, ordinal,
            outcome="invalid_response" if self._provider.used_fallback else "succeeded",
            reported_tokens=usage.get("total_tokens"),
        )
        if limit_reason:
            self.last_limit_reason = limit_reason
            raise RealExecutionBlocked(
                "Persistent real operation closed before its response could be applied."
            )
        return response

    async def mark_decision_invalid(
        self, *, error_type: str | None = None, fields: list[str] | None = None,
    ) -> None:
        del error_type, fields  # Safe diagnostics live in the cognitive cycle, not the provider ledger.
        if self.cycle_id is not None:
            await self._store.mark_persistent_real_call_invalid(self.operation_id, self.cycle_id)
