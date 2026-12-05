"""Validated persistence contracts for strategic plans V1."""

from typing import Any, Literal

from pydantic import Field, model_validator

from app.schemas.contracts import ContractModel


PlanAction = Literal["observe", "inspect", "approach", "wait", "drink", "eat", "rest"]
PlanStatus = Literal["active", "completed", "failed", "cancelled", "interrupted"]
PLAN_ACTION_AVAILABLE = "action_available"
PLAN_ACTION_SUCCEEDED = "action_succeeded"
PLAN_TARGET_UNAVAILABLE = "target_unavailable"
PLAN_NEW_DISCOVERY = "new_discovery"
PLAN_CRITICAL_GOAL_CHANGED = "critical_goal_changed"


class StrategicPlanStep(ContractModel):
    index: int = Field(ge=0, le=7)
    action: PlanAction
    parameters: dict[str, Any] = Field(default_factory=dict)
    preconditions: list[str] = Field(default_factory=list, max_length=32)
    completion_criteria: list[str] = Field(default_factory=list, max_length=32)
    interruption_criteria: list[str] = Field(default_factory=list, max_length=32)


class StrategicPlanHistoryEntry(ContractModel):
    tick: int = Field(ge=0)
    event: Literal["created", "advanced", "completed", "failed", "cancelled", "interrupted", "replaced", "updated"]
    index: int = Field(ge=0, le=8)
    details: str | None = Field(default=None, max_length=300)


class StrategicPlan(ContractModel):
    plan_id: str = Field(min_length=1, max_length=128)
    objective: str = Field(min_length=1, max_length=500)
    declared_intention: str | None = Field(default=None, max_length=240)
    status: PlanStatus = "active"
    index: int = Field(default=0, ge=0, le=8)
    max_actions: int = Field(ge=1, le=8)
    actions_executed: int = Field(default=0, ge=0, le=8)
    actions: list[StrategicPlanStep] = Field(min_length=1, max_length=8)
    preconditions: list[str] = Field(default_factory=list, max_length=32)
    completion_criteria: list[str] = Field(default_factory=list, max_length=32)
    interruption_criteria: list[str] = Field(default_factory=list, max_length=32)
    provenance: dict[str, Any] = Field(default_factory=dict)
    created_tick: int = Field(ge=0)
    updated_tick: int = Field(ge=0)
    history: list[StrategicPlanHistoryEntry] = Field(default_factory=list, max_length=100)
    revision: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_progress(self) -> "StrategicPlan":
        if len(self.actions) > self.max_actions:
            raise ValueError("plan steps cannot exceed max_actions")
        if self.actions_executed > self.max_actions or self.index > len(self.actions):
            raise ValueError("plan progress exceeds its action or step limit")
        if [step.index for step in self.actions] != list(range(len(self.actions))):
            raise ValueError("plan step indexes must be contiguous and start at zero")
        if self.updated_tick < self.created_tick:
            raise ValueError("updated_tick cannot precede created_tick")
        if self.status == "completed" and self.index != len(self.actions):
            raise ValueError("completed plans must point past their final step")
        return self
