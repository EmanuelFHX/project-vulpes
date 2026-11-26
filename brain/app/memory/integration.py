"""Bridge assíncrona que grava somente resultados bem-sucedidos da RAP-003."""

import logging
from collections.abc import Mapping
from typing import Any

from app.memory.base import MemoryStore
from app.memory.sqlite_store import MemoryStoreError
from app.schemas.contracts import Action, ActionExecutionResult, ActionRequest, ActionStatus
from app.simulation.world import SimulationWorld

logger = logging.getLogger(__name__)


class MemoryCommitError(MemoryStoreError):
    """A ação física ocorreu, mas a persistência falhou; o resultado é retentável."""

    def __init__(self, action_result: ActionExecutionResult) -> None:
        super().__init__("Action completed but memory commit failed; retry persistence with this result.")
        self.action_result = action_result


class PersistentSimulation:
    """Executa ações RAP-003 e persiste sucessos sem incluir estado oculto do mundo."""

    def __init__(self, world: SimulationWorld, memory: MemoryStore) -> None:
        self._world = world
        self._memory = memory

    async def execute(
        self, action: ActionRequest | Action | Mapping[str, Any]
    ) -> ActionExecutionResult:
        result = self._world.execute(action)
        if result.status != ActionStatus.SUCCEEDED:
            return result
        try:
            await self._memory.record_action_result(result)
        except MemoryStoreError as exc:
            logger.error("Memory commit failed (type=%s).", type(exc).__name__)
            raise MemoryCommitError(result) from None
        return result
