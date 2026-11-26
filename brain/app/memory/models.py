"""Contratos tipados para memórias persistidas."""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import Field

from app.schemas.contracts import ContractModel, Discovery


class MemoryType(StrEnum):
    EPISODIC = "episodic"
    SEMANTIC = "semantic"
    SPATIAL = "spatial"
    HYPOTHESIS = "hypothesis"


class BeliefStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"


class MemoryRecord(ContractModel):
    memory_id: str
    agent_id: str
    session_id: str
    memory_type: MemoryType
    content: str
    object_id: str | None = None
    evidence_event_id: str | None = None
    evidence_discovery_id: str | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    is_confirmed: bool = False
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class StoredDiscovery(ContractModel):
    discovery: Discovery
    agent_id: str
    session_id: str
    source_event_id: str
    discovered_at: datetime


class HypothesisRecord(ContractModel):
    memory_id: str
    agent_id: str
    session_id: str
    statement: str
    object_id: str | None = None
    confidence: float = Field(ge=0, le=1)
    status: BeliefStatus = BeliefStatus.PENDING
    evidence_event_id: str | None = None
    created_at: datetime
    updated_at: datetime


class KnownLocationRecord(ContractModel):
    agent_id: str
    object_id: str
    estimated_x: float
    estimated_y: float
    uncertainty_m: float = Field(ge=0)
    session_id: str
    evidence_event_id: str
    observed_at: datetime


class SpatialPlaceRecord(ContractModel):
    """Latest location evidence derived only from an agent's perception."""

    agent_id: str
    environment_id: str
    object_id: str
    object_kind: str
    estimated_x: float
    estimated_y: float
    uncertainty_m: float = Field(ge=0)
    first_observed_tick: int = Field(ge=0)
    last_observed_tick: int = Field(ge=0)
    observation_count: int = Field(ge=1)
    known_state: dict[str, Any] = Field(default_factory=dict)
    availability: bool | None = None
    session_id: str
    evidence_event_id: str
    stale: bool = False
    age_ticks: int | None = Field(default=None, ge=0)
    observed_at: datetime
