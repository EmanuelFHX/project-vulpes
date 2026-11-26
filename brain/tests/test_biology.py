import math

import pytest
from pydantic import ValidationError

from app.simulation.biology import (
    BiologyConfig, BiologyState, PhysiologyLevel, approach, apply_action, drink,
    eat, initial_biology, inspect, metabolize_tick, observe, rest,
    BiologicalPerception, BiologicalState, BiologicalTransition,
    advance_time, apply_action_effect, biological_perception, initial_state,
)


def test_initial_values_and_bounds() -> None:
    state = initial_biology()
    assert (state.health, state.energy, state.hunger, state.thirst) == (100, 100, 20, 25)
    for field in ("health", "energy", "hunger", "thirst"):
        for value in (-1, 101, math.inf, -math.inf, math.nan):
            with pytest.raises(ValidationError):
                BiologyState(**{field: value})


def test_config_rejects_non_finite_and_initial_out_of_range() -> None:
    with pytest.raises(ValidationError):
        BiologyConfig(thirst_per_tick=math.inf)
    with pytest.raises(ValidationError):
        BiologyConfig(initial_health=101)
    with pytest.raises(ValidationError):
        BiologyConfig(moderate_level_threshold=60, elevated_level_threshold=50)
    configurable = BiologyConfig(critical_level_threshold=80)
    assert BiologyState(hunger=79).level("hunger", configurable) == PhysiologyLevel.ELEVATED


def test_descriptive_bands() -> None:
    state = BiologyState(health=90, energy=60, hunger=60, thirst=90)
    assert state.level("health") == PhysiologyLevel.NORMAL
    assert state.level("energy") == PhysiologyLevel.MODERATE
    assert state.level("hunger") == PhysiologyLevel.ELEVATED
    assert state.level("thirst") == PhysiologyLevel.CRITICAL


def test_metabolism_and_delayed_health_loss() -> None:
    cfg = BiologyConfig(initial_health=10, initial_energy=10, initial_hunger=98,
                        initial_thirst=98, hunger_per_tick=1, thirst_per_tick=1,
                        energy_loss_per_tick=2, critical_ticks_before_health_loss=2,
                        health_loss_per_critical_tick=4)
    first = metabolize_tick(initial_biology(cfg), cfg)
    assert (first.hunger, first.thirst, first.energy, first.health) == (99, 99, 8, 10)
    second = metabolize_tick(first, cfg)
    assert (second.hunger, second.thirst, second.energy, second.health) == (100, 100, 6, 6)


def test_action_costs_and_consumption_units() -> None:
    state = initial_biology()
    assert approach(state, 3).energy == 94
    assert observe(state).energy == 99
    assert inspect(state).energy == 98
    assert drink(state, 0.5).thirst == 12.5
    assert eat(state, 0.25).hunger == 15


def test_rest_only_recovers_energy_and_rejected_action_is_noop() -> None:
    state = BiologyState(energy=40, hunger=80, thirst=70)
    rested = rest(state, 2)
    assert (rested.energy, rested.hunger, rested.thirst) == (56, 80, 70)
    assert apply_action(state, "inspect", accepted=False) is state


def test_zero_health_is_terminal_and_costs_do_not_change_state() -> None:
    state = BiologyState(health=0, energy=50)
    assert state.incapacitated
    assert approach(state, 2) is state
    assert metabolize_tick(state) is state


def test_integration_api_transition_and_perception() -> None:
    state = initial_state()
    assert isinstance(state, BiologicalState)
    perception = biological_perception(state)
    assert isinstance(perception, BiologicalPerception)
    transition = apply_action_effect(state, "drink", consumed_units=1, elapsed_ticks=0)
    assert isinstance(transition, BiologicalTransition)
    assert transition.state_before == state
    assert transition.state_after.thirst == 0
    assert transition.delta["thirst"] == -25
    assert transition.resource_units_consumed == 1
    assert transition.ticks_advanced == 0


def test_advance_time_reports_ticks_and_does_not_mutate_input() -> None:
    state = initial_state()
    transition = advance_time(state, 2)
    assert transition.ticks_advanced == 2
    assert transition.state_after.hunger == 22
    assert transition.state_after.energy == 99
    assert state.hunger == 20
    assert transition.delta["hunger"] == 2
