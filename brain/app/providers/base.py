"""Interface mínima para provedores de modelos de linguagem."""

from typing import Protocol

from app.schemas.contracts import ModelFinalResponse


class RealExecutionBlocked(RuntimeError):
    """A real provider call lacks an explicit, matching supervision grant."""


class AIProvider(Protocol):
    async def complete(self, prompt: str) -> ModelFinalResponse:
        """Solicita uma conclusão textual ao modelo configurado."""
        ...


class SupervisionRequiredProvider:
    """Fail-closed default for generic API runtimes; it has no unlock switch."""

    provider_id = "blocked.real.supervision-required"

    def assert_execution_allowed(self) -> None:
        raise RealExecutionBlocked(
            "Real execution is blocked by default; use the supervised execution service."
        )

    async def complete(self, prompt: str) -> ModelFinalResponse:
        self.assert_execution_allowed()
        raise AssertionError("unreachable")
