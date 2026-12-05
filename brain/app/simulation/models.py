"""Modelos internos do mundo real, separados dos contratos perceptíveis."""

from typing import Any

from pydantic import Field

from app.schemas.contracts import ContractModel, Discovery, EnvironmentEvent, WorldPosition


class PropertyReveal(ContractModel):
    property_key: str = Field(min_length=1)
    value: str = Field(min_length=1)
    description: str = Field(min_length=1)


class RealWorldObject(ContractModel):
    """Registro interno autoritativo; nunca serializado como percepção do agente."""

    object_id: str
    true_name: str
    position: WorldPosition
    interaction_position: WorldPosition | None = None
    visual_reference: dict[str, Any] = Field(default_factory=dict)
    category: str | None = None
    accessibility: dict[str, Any] = Field(default_factory=dict)
    appearance: str
    apparent_properties: dict[str, str]
    apparent_state: dict[str, str]
    physical_properties: dict[str, Any]
    hidden_properties: dict[str, str]
    allowed_actions: frozenset[str]
    state: dict[str, Any]
    collision_radius_m: float = Field(ge=0)
    blocks_vision: bool = False
    blocks_movement: bool = False
    inspection_stages: list[list[PropertyReveal]] = Field(default_factory=list)
    inspection_level: int = Field(default=0, ge=0)
    heading_degrees: float = Field(default=0, ge=-180, le=180)


class WorldBounds(ContractModel):
    min_x: float = -10
    max_x: float = 10
    min_y: float = -10
    max_y: float = 10

    def contains(self, position: WorldPosition) -> bool:
        return (
            self.min_x <= position.x <= self.max_x
            and self.min_y <= position.y <= self.max_y
        )


class InternalWorldSnapshot(ContractModel):
    """Snapshot de depuração/teste. Não é um contrato enviado ao agente."""

    tick: int
    objects: list[RealWorldObject]
    discoveries: list[Discovery]
    events: list[EnvironmentEvent]
