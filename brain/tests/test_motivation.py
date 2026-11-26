import pytest

from app.cognition.motivation import (
    Evidence, ExternalObjective, Goal, GoalKind, Lifecycle, MotivationConfig,
    motivation_goals, satisfied, select_goal,
)
from app.simulation.biology import BiologyState


def test_initial_needs_are_inactive_but_exploration_is_available():
    goals = motivation_goals(BiologyState(hunger=20, thirst=25, energy=100))
    assert [goal.kind for goal in goals] == [GoalKind.EXPLORATION]


def test_activation_and_satisfaction_thresholds_are_configurable():
    cfg = MotivationConfig(hydration_activation=40, hydration_satisfaction=15)
    thirst = Goal("hydration", GoalKind.HYDRATION, 40, 10)
    assert GoalKind.HYDRATION not in {
        g.kind for g in motivation_goals(BiologyState(thirst=39), cfg)
    }
    assert GoalKind.HYDRATION in {
        g.kind for g in motivation_goals(BiologyState(thirst=40), cfg)
    }
    assert not satisfied(thirst, BiologyState(thirst=16), config=cfg)
    assert satisfied(thirst, BiologyState(thirst=15), config=cfg)


def test_partial_consumption_action_evidence_does_not_complete_need():
    drink = Goal("hydration", GoalKind.HYDRATION, 80, 10)
    eat = Goal("feeding", GoalKind.FEEDING, 80, 9)
    rest = Goal("rest", GoalKind.REST, 80, 8)
    evidence = Evidence(authorized_actions=frozenset({"drink", "eat", "rest"}))
    state = BiologyState(thirst=30, hunger=30, energy=70)
    assert not satisfied(drink, state, evidence)
    assert not satisfied(eat, state, evidence)
    assert not satisfied(rest, state, evidence)


def test_satisfaction_uses_resulting_physiology_or_discovery_evidence():
    drink = Goal("hydration", GoalKind.HYDRATION, 80, 10)
    explore = Goal("exploration", GoalKind.EXPLORATION, 20, 2)
    assert satisfied(drink, BiologyState(thirst=0))
    assert not satisfied(explore, BiologyState(), Evidence())
    assert satisfied(explore, BiologyState(), Evidence(discovery_ids=frozenset({"d1"})))


def test_health_urgency_modulates_need_priority_within_bounds():
    cfg = MotivationConfig(hydration_priority=60, health_urgency_weight=2)
    well = next(g for g in motivation_goals(BiologyState(thirst=50), cfg)
                if g.kind == GoalKind.HYDRATION)
    urgent = next(g for g in motivation_goals(
        BiologyState(thirst=50, health=0), cfg
    ) if g.kind == GoalKind.HYDRATION)
    assert urgent.priority > well.priority
    assert 0 <= urgent.priority <= 100


def test_intensity_and_priority_reject_out_of_bounds_values():
    with pytest.raises(ValueError):
        Goal("bad", GoalKind.REST, 101, 1)
    with pytest.raises(ValueError):
        Goal("bad", GoalKind.REST, 1, -1)
    with pytest.raises(ValueError):
        ExternalObjective("bad", 1, 101)


def test_ties_use_stable_kind_order():
    rest = Goal("r", GoalKind.REST, 50, 1)
    hydration = Goal("h", GoalKind.HYDRATION, 50, 1)
    assert select_goal([rest, hydration]) == hydration


def test_hysteresis_keeps_current_goal_until_margin_crossed():
    current = Goal("current", GoalKind.EXPLORATION, 50, 100, Lifecycle.ACTIVE)
    challenger = Goal("new", GoalKind.REST, 53, 100)
    assert select_goal([challenger], current, hysteresis=5) is current
    assert select_goal([challenger], current, hysteresis=2) == challenger


def test_duplicate_active_kind_preserves_identity_across_cycles():
    active = Goal("stable-id", GoalKind.HYDRATION, 40, 10, Lifecycle.ACTIVE)
    regenerated = Goal("new-id", GoalKind.HYDRATION, 45, 10)
    chosen = select_goal([regenerated], active)
    assert chosen is active


def test_critical_need_overrides_internal_and_external_objectives():
    active = Goal("exploring", GoalKind.EXPLORATION, 100, 100, Lifecycle.ACTIVE)
    critical_rest = Goal("rest", GoalKind.REST, 95, 1)
    assert select_goal([critical_rest], active) == critical_rest
    external = ExternalObjective("customer-objective", 10, 10)
    critical_thirst = Goal("thirst", GoalKind.HYDRATION, 75, 1)
    assert select_goal([critical_thirst], external) == critical_thirst


def test_external_objective_has_own_type_and_is_preserved():
    objective = ExternalObjective("objective-7", 50, 100)
    assert select_goal([], objective) is objective
    assert select_goal([Goal("explore", GoalKind.EXPLORATION, 20, 20)],
                       objective) is objective


def test_strong_internal_motivation_can_replace_lower_external_objective():
    objective = ExternalObjective("objective-7", 30, 50)
    hydration = Goal("hydration", GoalKind.HYDRATION, 80, 60)
    assert select_goal([hydration], objective, hysteresis=5) == hydration


def test_critically_low_energy_rest_overrides_stability():
    active = Goal("exploration", GoalKind.EXPLORATION, 100, 100, Lifecycle.ACTIVE)
    rest = Goal("rest", GoalKind.REST, 90, 1)
    assert select_goal([rest], active) == rest


def test_critical_health_can_override_stability():
    active = Goal("exploration", GoalKind.EXPLORATION, 100, 100, Lifecycle.ACTIVE)
    hydration = Goal("hydration", GoalKind.HYDRATION, 40, 1)
    state = BiologyState(health=20, thirst=40)
    assert select_goal([hydration], active, state=state) == hydration


def test_completed_active_goal_is_not_reactivated():
    completed = Goal("done", GoalKind.HYDRATION, 100, 100, Lifecycle.COMPLETED)
    candidate = Goal("exploration", GoalKind.EXPLORATION, 20, 1)
    assert select_goal([candidate], completed) is candidate
