"""Interface para futura coordenação cognitiva."""

from typing import Protocol

from app.schemas.contracts import Action, ActionResult, Observation


class CognitiveSystem(Protocol):
    async def process(self, observation: Observation) -> Action:
        """Interpreta uma observação e propõe uma ação."""
        ...

    async def learn(self, action: Action, result: ActionResult) -> None:
        """Registra o resultado de uma ação para uso futuro."""
        ...
