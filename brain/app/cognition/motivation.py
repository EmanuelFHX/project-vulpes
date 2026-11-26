"""Pure motivation scoring and goal selection; this module never picks actions."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

from app.simulation.biology import BiologyState


class GoalKind(StrEnum):
    HYDRATION = "hydration"
    FEEDING = "feeding"
    REST = "rest"
    EXPLORATION = "exploration"


class Lifecycle(StrEnum):
    CANDIDATE = "candidate"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    COMPLETED = "completed"
    ABANDONED = "abandoned"


def _check_percent(name: str, value: float) -> None:
    if isinstance(value, bool) or not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError(f"{name} must be finite and within 0..100")


@dataclass(frozen=True)
class Goal:
    """Internal motivation candidate, describing a need rather than an action."""

    id: str
    kind: GoalKind
    intensity: float
    priority: float
    lifecycle: Lifecycle = Lifecycle.CANDIDATE

    def __post_init__(self) -> None:
        _check_percent("intensity", self.intensity)
        _check_percent("priority", self.priority)

    @property
    def score(self) -> float:
        return self.intensity * self.priority / 100.0


@dataclass(frozen=True)
class ExternalObjective:
    """Caller-owned objective, represented separately from internal needs."""

    id: str
    intensity: float
    priority: float
    lifecycle: Lifecycle = Lifecycle.ACTIVE

    def __post_init__(self) -> None:
        _check_percent("intensity", self.intensity)
        _check_percent("priority", self.priority)

    @property
    def score(self) -> float:
        return self.intensity * self.priority / 100.0


@dataclass(frozen=True)
class MotivationConfig:
    hydration_activation: float = 30.0
    feeding_activation: float = 30.0
    rest_activation: float = 30.0
    hydration_satisfaction: float = 20.0
    feeding_satisfaction: float = 20.0
    rest_satisfaction: float = 80.0
    hydration_priority: float = 60.0
    feeding_priority: float = 55.0
    rest_priority: float = 50.0
    exploration_priority: float = 20.0
    exploration_intensity: float = 20.0
    health_urgency_weight: float = 1.0
    critical_threshold: float = 75.0
    critical_rest_threshold: float = 75.0  # energy deficit
    critical_health_threshold: float = 25.0
    hysteresis: float = 5.0

    def __post_init__(self) -> None:
        for name in self.__dataclass_fields__:
            _check_percent(name, getattr(self, name))


@dataclass(frozen=True)
class Evidence:
    """Explicit evidence supplied by the caller, never read from the world."""

    authorized_actions: frozenset[str] = frozenset()
    discovery_ids: frozenset[str] = frozenset()


def _health_adjusted_priority(base: float, health: float, weight: float) -> float:
    urgency = (100.0 - health) / 100.0
    return min(100.0, base * (1.0 + weight * urgency))


def motivation_goals(
    state: BiologyState,
    config: MotivationConfig = MotivationConfig(),
    evidence: Evidence = Evidence(),
) -> tuple[Goal, ...]:
    """Build active need candidates and generic exploration from public inputs."""
    needs = (
        (GoalKind.HYDRATION, state.thirst, config.hydration_activation,
         config.hydration_priority),
        (GoalKind.FEEDING, state.hunger, config.feeding_activation,
         config.feeding_priority),
        (GoalKind.REST, 100.0 - state.energy, config.rest_activation,
         config.rest_priority),
    )
    result: list[Goal] = []
    for kind, level, activation, base_priority in needs:
        if level >= activation:
            priority = _health_adjusted_priority(
                base_priority, state.health, config.health_urgency_weight
            )
            result.append(Goal(kind.value, kind, level, priority))
    if not evidence.discovery_ids:
        result.append(Goal(GoalKind.EXPLORATION.value, GoalKind.EXPLORATION,
                           config.exploration_intensity,
                           config.exploration_priority))
    return tuple(result)


def satisfied(
    goal: Goal,
    state: BiologyState,
    evidence: Evidence = Evidence(),
    config: MotivationConfig = MotivationConfig(),
) -> bool:
    """Check post-effect physiology or explicit discovery evidence.

    Action evidence deliberately does not satisfy a physiological goal: the
    resulting BiologyState must reach its configured satisfaction threshold.
    """
    if goal.kind == GoalKind.HYDRATION:
        return state.thirst <= config.hydration_satisfaction
    if goal.kind == GoalKind.FEEDING:
        return state.hunger <= config.feeding_satisfaction
    if goal.kind == GoalKind.REST:
        return state.energy >= config.rest_satisfaction
    if goal.kind == GoalKind.EXPLORATION:
        return bool(evidence.discovery_ids)
    return False


SelectedGoal = Goal | ExternalObjective


def select_goal(
    goals: tuple[Goal, ...] | list[Goal],
    active_goal: SelectedGoal | None = None,
    *,
    hysteresis: float = 5.0,
    critical_threshold: float = 75.0,
    critical_rest_threshold: float = 75.0,
    critical_health_threshold: float = 25.0,
    state: BiologyState | None = None,
) -> SelectedGoal | None:
    """Select a stable goal; critically urgent needs may supersede objectives.

    Same-kind candidates collapse to one entry. If the active goal has that
    kind, its identity and state are retained rather than replaced by a newly
    generated candidate. Critical need priority may use ``state.health`` when
    available; omit state if urgency is already encoded in candidate priority.
    """
    for name, value in (("hysteresis", hysteresis),
                        ("critical_threshold", critical_threshold),
                        ("critical_rest_threshold", critical_rest_threshold),
                        ("critical_health_threshold", critical_health_threshold)):
        _check_percent(name, value)

    eligible = [g for g in goals if g.lifecycle in {Lifecycle.CANDIDATE, Lifecycle.ACTIVE}]
    if active_goal is not None and active_goal.lifecycle in {Lifecycle.CANDIDATE, Lifecycle.ACTIVE}:
        eligible.append(active_goal)

    # Preserve active identity and collapse regenerated goals of its kind.
    if (isinstance(active_goal, Goal)
            and active_goal.lifecycle in {Lifecycle.CANDIDATE, Lifecycle.ACTIVE}):
        eligible = [g for g in eligible if not isinstance(g, Goal) or g.kind != active_goal.kind]
        eligible.append(active_goal)
    # Collapse any remaining duplicate kinds deterministically, preferring active.
    by_kind: dict[GoalKind, Goal] = {}
    for goal in eligible:
        if not isinstance(goal, Goal):
            continue
        previous = by_kind.get(goal.kind)
        if previous is None or (goal.lifecycle == Lifecycle.ACTIVE and previous.lifecycle != Lifecycle.ACTIVE):
            by_kind[goal.kind] = goal
    external = [g for g in eligible if isinstance(g, ExternalObjective)]
    candidates: list[SelectedGoal] = [*by_kind.values(), *external]
    if not candidates:
        return None

    critical_needs: list[Goal] = []
    for goal in by_kind.values():
        critical = (
            goal.kind in {GoalKind.HYDRATION, GoalKind.FEEDING}
            and goal.intensity >= critical_threshold
        ) or (
            goal.kind == GoalKind.REST and goal.intensity >= critical_rest_threshold
        ) or (
            state is not None and state.health <= critical_health_threshold
            and goal.kind in {GoalKind.HYDRATION, GoalKind.FEEDING, GoalKind.REST}
        )
        if critical:
            critical_needs.append(goal)
    if critical_needs:
        order = {kind: idx for idx, kind in enumerate(GoalKind)}
        return min(critical_needs, key=lambda g: (-g.score, order[g.kind], g.id))

    def tie_key(goal: SelectedGoal) -> tuple[float, int, str]:
        tie_order = list(GoalKind).index(goal.kind) if isinstance(goal, Goal) else len(GoalKind)
        return (-goal.score, tie_order, goal.id)

    winner = min(candidates, key=tie_key)
    if active_goal is not None and active_goal in candidates:
        if isinstance(active_goal, Goal):
            same_kind = by_kind.get(active_goal.kind)
            if same_kind is not None:
                active_goal = same_kind
        if winner is active_goal or winner == active_goal:
            return active_goal
        return winner if winner.score > active_goal.score + hysteresis else active_goal
    return winner


__all__ = ["Evidence", "ExternalObjective", "Goal", "GoalKind", "Lifecycle",
           "MotivationConfig", "motivation_goals", "satisfied", "select_goal"]
