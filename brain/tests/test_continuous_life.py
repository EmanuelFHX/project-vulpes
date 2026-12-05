from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from dataclasses import FrozenInstanceError

import pytest

from app.simulation.continuous_life import (
    ContinuousLifeConfig,
    ContinuousLifeState,
    LifeStatus,
    transition,
)


def physiology(**changes):
    return SimpleNamespace(**({"health": 100, "energy": 50, "hunger": 20, "thirst": 30} | changes))


def step(state, data, duration, sequence, id, config=None):
    return transition(state, data, duration, transition_id=id, sequence=sequence, config=config)


def test_health_zero_collapses_temporarily_then_artificially_stabilizes():
    config = ContinuousLifeConfig(recovery_duration_us=10, stabilized_health=5,
                                  stabilized_energy=7, stabilized_need_max=80)
    state = step(ContinuousLifeState(), physiology(health=0, energy=0, hunger=99), 3, 1, "fall", config)
    assert (state.status, state.collapse_start_elapsed_us, state.collapse_count) == (
        LifeStatus.COLLAPSED, 3, 1
    )
    recovering = step(state, physiology(health=0, energy=0, hunger=99), 4, 2, "recover-1", config)
    assert recovering.status is LifeStatus.RECOVERING
    resumed = step(recovering, physiology(health=0, energy=0, hunger=99), 6, 3, "recover-2", config)
    assert (resumed.status, resumed.health, resumed.energy, resumed.hunger) == (
        LifeStatus.DEBILITATED, 5, 7, 80
    )
    assert resumed.collapse_start_elapsed_us is None


def test_recovery_is_gradual_and_needs_are_stabilized_without_resource_consumption():
    config = ContinuousLifeConfig(recovery_duration_us=100, stabilized_need_max=80,
                                  stabilized_health=20, stabilized_energy=10)
    collapsed = step(ContinuousLifeState(), physiology(health=0, energy=0, hunger=100, thirst=100),
                     0, 1, "collapse", config)
    halfway = step(collapsed, physiology(health=0, energy=0, hunger=100, thirst=100),
                    50, 2, "recovery-half", config)
    assert halfway.status is LifeStatus.RECOVERING
    assert (halfway.health, halfway.energy, halfway.hunger, halfway.thirst) == (10, 5, 90, 90)
    done = step(halfway, physiology(health=10, energy=5, hunger=90, thirst=90),
                50, 3, "recovery-done", config)
    assert done.status is LifeStatus.DEBILITATED
    assert (done.health, done.energy, done.hunger, done.thirst) == (20, 10, 80, 80)


def test_recovery_does_not_increase_noncritical_hunger_or_thirst():
    config = ContinuousLifeConfig(recovery_duration_us=10, stabilized_need_max=80)
    collapsed = step(ContinuousLifeState(), physiology(health=0, hunger=20, thirst=25),
                     0, 1, "collapse-low-needs", config)
    recovered = step(collapsed, physiology(health=0, hunger=20, thirst=25),
                     10, 2, "recover-low-needs", config)
    assert (recovered.hunger, recovered.thirst) == (20, 25)


def test_recovery_origin_is_immutable_and_round_trips():
    collapsed = step(ContinuousLifeState(), physiology(health=0), 0, 1, "collapse-origin")
    with pytest.raises(FrozenInstanceError):
        collapsed.recovery_origin.hunger = 100
    assert ContinuousLifeState.from_dict(collapsed.to_dict()) == collapsed


@pytest.mark.parametrize("health", [-1, 101])
def test_continuous_life_rejects_out_of_range_health(health):
    with pytest.raises(ValueError):
        step(ContinuousLifeState(), physiology(health=health), 1, 1, "bad-health")


def test_authoritative_duration_only_and_idempotent_sequence_id():
    state = ContinuousLifeState()
    next_state = step(state, physiology(), 5, 1, "tick-1")
    assert next_state.elapsed_us == 5
    assert step(next_state, physiology(health=0), 5, 1, "tick-1") is next_state
    with pytest.raises(ValueError, match="reused"):
        step(next_state, physiology(), 5, 1, "different")
    with pytest.raises(ValueError, match="conflicting"):
        step(next_state, physiology(), 6, 1, "tick-1")
    with pytest.raises(ValueError, match="transition_id was reused"):
        step(next_state, physiology(), 5, 2, "tick-1")
    later = step(next_state, physiology(), 5, 2, "tick-2")
    assert step(later, physiology(), 5, 3, "tick-1") is later
    with pytest.raises(ValueError, match="gap"):
        step(next_state, physiology(), 0, 3, "gap")


def test_state_is_immutable_versioned_and_round_trips():
    state = ContinuousLifeState()
    assert ContinuousLifeState.from_dict(state.to_dict()) == state
    with pytest.raises(FrozenInstanceError):
        state.health = 2
    with pytest.raises(ValueError, match="version"):
        ContinuousLifeState(contract_version=2)


@pytest.mark.parametrize("duration", [-1, True, 1.2])
def test_duration_must_be_nonnegative_integer(duration):
    with pytest.raises(ValueError):
        step(ContinuousLifeState(), physiology(), duration, 1, "invalid")


def test_threshold_classification_and_config_validation():
    cfg = ContinuousLifeConfig(exhausted_energy_threshold=15)
    assert step(ContinuousLifeState(), physiology(energy=10), 0, 1, "tired", cfg).status is LifeStatus.EXHAUSTED
    assert step(ContinuousLifeState(), physiology(health=30), 0, 1, "weak", cfg).status is LifeStatus.DEBILITATED
    with pytest.raises(ValueError):
        ContinuousLifeConfig(recovery_duration_us=1.5)
