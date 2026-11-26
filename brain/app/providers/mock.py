"""Data-only offline provider for deterministic supervised tests and demos."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from app.schemas.contracts import ModelFinalResponse


class ScriptedMockProvider:
    """Returns only scripted text/errors; accepts no callbacks or transports."""

    provider_id = "mock.scripted"

    def __init__(
        self,
        outcomes: Iterable[str | Exception | ModelFinalResponse],
        *,
        started: asyncio.Event | None = None,
        release: asyncio.Event | None = None,
        falsy: bool = False,
    ) -> None:
        self._outcomes: list[str | Exception | ModelFinalResponse] = list(outcomes)
        self.started = started
        self.release = release
        self.falsy = falsy
        self.calls = 0
        self.prompts: list[str] = []
        self.last_latency_ms: float | None = 0.0
        self.last_token_usage: dict[str, int | None] | None = None
        self.last_finish_reason: str | None = "mock"
        self.last_validation_error_type: str | None = None
        self.last_validation_fields: list[str] = []
        self.last_response_length: int | None = None
        self.last_error_type: str | None = None
        self.used_fallback = False

    def __bool__(self) -> bool:
        return not self.falsy

    async def complete(self, prompt: str) -> ModelFinalResponse:
        self.calls += 1
        self.prompts.append(prompt)
        if self.started is not None:
            self.started.set()
        if self.release is not None:
            await self.release.wait()
        if not self._outcomes:
            raise RuntimeError("Scripted mock has no remaining outcomes.")
        outcome = self._outcomes.pop(0)
        if isinstance(outcome, BaseException):
            self.last_error_type = type(outcome).__name__
            raise outcome
        if isinstance(outcome, ModelFinalResponse):
            self.last_response_length = len(outcome.final_response)
            return outcome
        if not isinstance(outcome, str):
            raise TypeError("Scripted mock outcomes must be text, errors, or model responses.")
        self.last_response_length = len(outcome)
        return ModelFinalResponse(final_response=outcome)
