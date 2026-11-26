"""Interface assíncrona para persistência e recuperação de memórias."""

from typing import Protocol

from app.schemas.contracts import ActionExecutionResult
from app.memory.models import (
    HypothesisRecord,
    KnownLocationRecord,
    MemoryRecord,
    StoredDiscovery,
)


class MemoryStore(Protocol):
    async def record_action_result(self, result: ActionExecutionResult) -> int:
        """Persiste eventos e descobertas de um resultado bem-sucedido."""
        ...

    async def add_hypothesis(
        self,
        statement: str,
        confidence: float,
        *,
        object_id: str | None = None,
        evidence_event_id: str | None = None,
    ) -> HypothesisRecord:
        """Armazena uma hipótese com status pendente, sem promovê-la a fato."""
        ...

    async def recent_experiences(self, limit: int = 20) -> list[MemoryRecord]:
        ...

    async def discoveries_for_object(
        self, object_id: str, limit: int = 50
    ) -> list[StoredDiscovery]:
        ...

    async def confirmed_knowledge(
        self, limit: int = 100, *, object_id: str | None = None
    ) -> list[MemoryRecord]:
        ...

    async def learning_summary(self, *, experiment_id: str | None = None,
                               limit: int = 10) -> dict:
        """Return bounded, session-scoped learned knowledge for read-only views."""
        ...

    async def pending_hypotheses(self, limit: int = 50) -> list[HypothesisRecord]:
        ...

    async def known_locations(self, limit: int = 100) -> list[KnownLocationRecord]:
        ...
