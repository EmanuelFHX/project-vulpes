"""Contratos iniciais; estes modelos descrevem dados e não executam cognição."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Union
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator, model_validator


class ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Observation(ContractModel):
    id: UUID = Field(default_factory=uuid4)
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    source: str = Field(min_length=1, description="Origem da observação, por exemplo 'world'.")
    kind: str = Field(min_length=1, description="Categoria do estímulo observado.")
    subject_id: str | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class Action(ContractModel):
    id: UUID = Field(default_factory=uuid4)
    kind: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)
    issued_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class ActionStatus(StrEnum):
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REJECTED = "rejected"


class ActionResult(ContractModel):
    action_id: UUID
    status: ActionStatus
    completed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class ModelFinalResponse(ContractModel):
    """Formato validado para o conteúdo final, sem conteúdo de raciocínio."""

    final_response: str = Field(min_length=1, max_length=4096)

    @field_validator("final_response")
    @classmethod
    def final_response_must_contain_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("final_response must contain visible text")
        return value


class WorldPosition(ContractModel):
    """Posição 2D em metros; +X é leste e +Y é norte."""

    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    x: float
    y: float


class ObjectReference(ContractModel):
    object_id: str = Field(min_length=1, max_length=64)


class DiscoveredProperty(ContractModel):
    property_key: str
    value: str
    description: str


class Discovery(ContractModel):
    discovery_id: str
    object_ref: ObjectReference
    property: DiscoveredProperty
    tick: int = Field(ge=0)


class PerceivedObject(ContractModel):
    """Visão pública de um objeto. Não contém nome real nem propriedades ocultas."""

    object_ref: ObjectReference
    distance_m: float = Field(ge=0)
    bearing_degrees: float = Field(ge=-180, le=180)
    appearance: str
    apparent_properties: dict[str, str] = Field(default_factory=dict)
    apparent_state: dict[str, str] = Field(default_factory=dict)
    discovered_properties: list[DiscoveredProperty] = Field(default_factory=list)


class PerceptibleWorldState(ContractModel):
    tick: int = Field(ge=0)
    environment_id: str = Field(default="custom-world-v1", min_length=1, max_length=128)
    fox_position: WorldPosition
    fox_heading_degrees: float = Field(ge=-180, le=180)
    visible_objects: list[PerceivedObject]
    biology: dict[str, Any] | None = None
    resources: list[dict[str, Any]] = Field(default_factory=list)


class ObserveParameters(ContractModel):
    target: ObjectReference | None = None
    heading_degrees: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def target_or_scan_heading(self) -> "ObserveParameters":
        if self.target is not None and self.heading_degrees is not None:
            raise ValueError("observe cannot combine a target with a scan heading")
        return self


class InspectParameters(ContractModel):
    target: ObjectReference


class ApproachParameters(ContractModel):
    target: ObjectReference | None = None
    position: WorldPosition | None = None
    memory_object_id: str | None = Field(default=None, min_length=1, max_length=64)

    @model_validator(mode="after")
    def require_exactly_one_target(self) -> "ApproachParameters":
        if (self.target is None) == (self.position is None):
            raise ValueError("provide exactly one of target or position")
        return self


class WaitParameters(ContractModel):
    ticks: int = Field(default=1, ge=1, le=100)


class ResourceActionParameters(ContractModel):
    target: ObjectReference


class RestParameters(ContractModel):
    ticks: int = Field(default=1, ge=1, le=100)


class ObserveActionRequest(Action):
    kind: Literal["observe"]
    parameters: ObserveParameters = Field(default_factory=ObserveParameters)


class InspectActionRequest(Action):
    kind: Literal["inspect"]
    parameters: InspectParameters


class ApproachActionRequest(Action):
    kind: Literal["approach"]
    parameters: ApproachParameters


class WaitActionRequest(Action):
    kind: Literal["wait"]
    parameters: WaitParameters = Field(default_factory=WaitParameters)


class DrinkActionRequest(Action):
    kind: Literal["drink"]
    parameters: ResourceActionParameters


class EatActionRequest(Action):
    kind: Literal["eat"]
    parameters: ResourceActionParameters


class RestActionRequest(Action):
    kind: Literal["rest"]
    parameters: RestParameters = Field(default_factory=RestParameters)


ActionRequest = Annotated[
    Union[
        ObserveActionRequest,
        InspectActionRequest,
        ApproachActionRequest,
        WaitActionRequest,
        DrinkActionRequest,
        EatActionRequest,
        RestActionRequest,
    ],
    Field(discriminator="kind"),
]
ACTION_REQUEST_ADAPTER = TypeAdapter(ActionRequest)


class ActionErrorCode(StrEnum):
    ACTION_NOT_AVAILABLE = "action_not_available"
    UNKNOWN_ACTION = "unknown_action"
    INVALID_PARAMETERS = "invalid_parameters"
    OBJECT_NOT_FOUND = "object_not_found"
    NOT_VISIBLE = "not_visible"
    OUT_OF_REACH = "out_of_reach"
    ACTION_NOT_PERMITTED = "action_not_permitted"
    BLOCKED = "blocked"
    OUT_OF_BOUNDS = "out_of_bounds"


class ActionAvailability(ContractModel):
    """Read-only, perceptually scoped description of one candidate action."""

    kind: Literal["observe", "inspect", "approach", "wait", "drink", "eat", "rest"]
    target: ObjectReference | None = None
    position: WorldPosition | None = None
    memory_object_id: str | None = None
    available: bool
    distance_m: float | None = Field(default=None, ge=0)
    required_reach_m: float | None = Field(default=None, gt=0)
    preconditions: list[str] = Field(default_factory=list)
    reason_code: ActionErrorCode | None = None
    reason: str | None = None


class EnvironmentEvent(ContractModel):
    event_id: str
    tick: int = Field(ge=0)
    kind: str
    object_ref: ObjectReference | None = None
    data: dict[str, Any] = Field(default_factory=dict)


class ActionExecutionResult(ActionResult):
    error_code: ActionErrorCode | None = None
    state: PerceptibleWorldState | None = None
    discoveries: list[Discovery] = Field(default_factory=list)
    events: list[EnvironmentEvent] = Field(default_factory=list)
    biological_transition: dict[str, Any] | None = None


class ClientMessage(ContractModel):
    """Mensagem mínima de transporte para verificar conectividade WebSocket."""

    type: str = Field(pattern="^ping$")
    request_id: UUID = Field(default_factory=uuid4)


class ServerMessage(ContractModel):
    type: str = Field(pattern="^pong$")
    request_id: UUID
