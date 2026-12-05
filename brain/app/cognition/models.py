"""Contratos de decisão e observabilidade do ciclo cognitivo."""

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import Field

from app.schemas.contracts import ContractModel, PerceptibleWorldState


class ProposedAction(ContractModel):
    kind: str = Field(min_length=1, max_length=32)
    parameters: dict[str, Any] = Field(default_factory=dict)


class ProposedHypothesis(ContractModel):
    statement: str = Field(min_length=1, max_length=300)
    confidence: float = Field(ge=0, le=1)
    object_id: str | None = Field(default=None, max_length=64)


class ProposedPlanStep(ContractModel):
    action: ProposedAction
    preconditions: list[str] = Field(default_factory=list, max_length=32)
    completion_criteria: list[str] = Field(default_factory=list, max_length=32)
    interruption_criteria: list[str] = Field(default_factory=list, max_length=32)


class CognitiveDecision(ContractModel):
    """JSON de saída do modelo; todos os campos são validados localmente."""

    objective: str = Field(min_length=1, max_length=300)
    declared_intention: str | None = Field(default=None, min_length=1, max_length=240)
    action: ProposedAction
    operational_rationale: str = Field(min_length=1, max_length=500)
    hypothesis: ProposedHypothesis | None = None
    plan: list[ProposedPlanStep] | None = Field(default=None, min_length=1, max_length=8)


class CycleRecord(ContractModel):
    cycle_id: UUID = Field(default_factory=uuid4)
    experiment_id: str | None = None
    provider_id: str | None = None
    action_id: UUID | None = None
    agent_id: str
    session_id: str
    started_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    status: Literal[
        "started", "execution_started", "completed", "provider_error", "invalid_response",
        "rejected", "persistence_error", "interrupted", "budget_exhausted",
    ]
    objective: str | None = None
    declared_intention: str | None = Field(default=None, max_length=240)
    declared_intention_source: Literal["provider", "active_plan"] | None = None
    sanitized_final_response_excerpt: str | None = Field(default=None, max_length=256)
    strategic_plan_id: str | None = None
    strategic_plan_step: int | None = None
    strategic_plan_status: str | None = None
    action_kind: str | None = None
    action_parameters: dict[str, Any] = Field(default_factory=dict)
    action_available_at_decision: bool | None = None
    action_availability: list[dict[str, Any]] = Field(default_factory=list)
    rejected_action_history: list[dict[str, Any]] = Field(default_factory=list)
    operational_rationale: str | None = None
    result_status: str | None = None
    result_error: str | None = None
    result_error_code: str | None = None
    replanning_required: bool = False
    discoveries: list[dict[str, Any]] = Field(default_factory=list)
    hypothesis_id: str | None = None
    provider_latency_ms: float | None = None
    token_usage: dict[str, int | None] | None = None
    finish_reason: str | None = None
    validation_error_type: str | None = None
    validation_fields: list[str] = Field(default_factory=list)
    response_length: int | None = None
    reasoning_content_present: bool | None = None
    provider_error_type: str | None = None
    memories_used: list[str] = Field(default_factory=list)
    memory_summaries: list[str] = Field(default_factory=list)
    memory_context: list[dict[str, str | None]] = Field(default_factory=list)
    provider_context: str | None = None
    perception_tick: int
    perception: PerceptibleWorldState
    result_perception: PerceptibleWorldState | None = None
    biological_transition: dict[str, Any] | None = None
    simulation_time: dict[str, Any] | None = None
    active_goal: dict[str, Any] | None = None
    motivation_snapshot: list[dict[str, Any]] = Field(default_factory=list)
    post_action_goal: dict[str, Any] | None = None
    post_action_motivations: list[dict[str, Any]] = Field(default_factory=list)
    post_action_evaluated: bool = False
    goal_transitions: list[dict[str, Any]] = Field(default_factory=list)
    learning_context: dict[str, Any] = Field(default_factory=dict)
    spatial_context: dict[str, Any] = Field(default_factory=dict)
    learning_updates: list[dict[str, Any]] = Field(default_factory=list)
    learning_classification: str | None = None
    behavior_profile: dict[str, int] = Field(default_factory=dict)
    behavior_updates: list[dict[str, Any]] = Field(default_factory=list)
    context_metrics: dict[str, int] = Field(default_factory=dict)
    hypothesis_statement: str | None = None
