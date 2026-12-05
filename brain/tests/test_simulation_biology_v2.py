import math

import pytest

from app.simulation.biology_v2 import (
    BiologyActionV2, BiologyConfigV2, BiologyStateV2, apply_action_v2,
)


def test_time_based_metabolism_movement_rest_and_consumption() -> None:
    cfg = BiologyConfigV2(hunger_per_second=1, thirst_per_second=2,
                          energy_loss_per_second=1, movement_energy_per_meter=3,
                          rest_energy_per_second=4, food_hunger_reduction_per_unit=5,
                          water_thirst_reduction_per_unit=6)
    state = BiologyStateV2(energy=50, hunger=20, thirst=30)
    walked = apply_action_v2(state, BiologyActionV2("a1", "approach"), 2_000_000, 2, config=cfg).state_after
    assert (walked.energy, walked.hunger, walked.thirst) == (42, 22, 34)
    rested = apply_action_v2(state, BiologyActionV2("a2", "rest"), 2_000_000, config=cfg).state_after
    assert rested.energy == 56
    eaten = apply_action_v2(state, BiologyActionV2("a3", "eat"), 1_000_000, units_consumed=2, config=cfg).state_after
    assert eaten.hunger == 11
    drunk = apply_action_v2(state, BiologyActionV2("a4", "drink"), 1_000_000, units_consumed=2, config=cfg).state_after
    assert drunk.thirst == 20
    assert state == BiologyStateV2(energy=50, hunger=20, thirst=30)


def test_critical_exposure_uses_elapsed_time_and_resets_when_relieved() -> None:
    cfg = BiologyConfigV2(hunger_per_second=0, thirst_per_second=0,
                          critical_threshold=90, critical_duration_us=3_000_000,
                          health_loss_per_critical_duration=7)
    state = BiologyStateV2(hunger=90, health=100)
    first = apply_action_v2(state, BiologyActionV2("1", "wait"), 2_000_000, config=cfg).state_after
    assert (first.health, first.critical_duration_us) == (100, 2_000_000)
    second = apply_action_v2(first, BiologyActionV2("2", "wait", sequence=2), 1_000_000, config=cfg).state_after
    assert (second.health, second.critical_duration_us) == (93, 3_000_000)
    relieved = apply_action_v2(second, BiologyActionV2("3", "eat", sequence=3), 1_000_000, units_consumed=1, config=cfg).state_after
    assert relieved.critical_duration_us == 0


def test_noop_and_duplicate_action_preserve_entire_state() -> None:
    state = BiologyStateV2(energy=40, last_action_id="same", transition_sequence=1)
    rejected = apply_action_v2(state, BiologyActionV2("reject", "approach", executed=False), 5_000_000, 10)
    duplicate = apply_action_v2(state, BiologyActionV2("same", "rest", sequence=1), 5_000_000)
    assert rejected.state_after is state and duplicate.state_after is state


def test_sequence_rejects_old_replayed_and_gapped_transitions() -> None:
    first = apply_action_v2(
        BiologyStateV2(), BiologyActionV2("a1", "wait", sequence=1), 1_000_000,
    ).state_after
    state = apply_action_v2(
        first, BiologyActionV2("a2", "wait", sequence=2), 1_000_000,
    ).state_after
    replay = apply_action_v2(state, BiologyActionV2("a1", "wait", sequence=1), 1_000_000)
    assert replay.state_after is state
    with pytest.raises(ValueError, match="sequence"):
        apply_action_v2(state, BiologyActionV2("a3", "wait", sequence=4), 1_000_000)


def test_critical_time_starts_when_threshold_is_crossed_and_counts_before_consumption() -> None:
    cfg = BiologyConfigV2(
        hunger_per_second=1, thirst_per_second=0, energy_loss_per_second=0,
        critical_threshold=90, critical_duration_us=2_000_000,
        health_loss_per_critical_duration=5, food_hunger_reduction_per_unit=100,
    )
    state = BiologyStateV2(hunger=89, health=100)
    result = apply_action_v2(
        state, BiologyActionV2("eat-at-end", "eat", sequence=1), 3_000_000,
        units_consumed=1, config=cfg,
    )
    assert result.state_after.health == 95
    assert result.state_after.hunger == 0
    assert result.state_after.critical_duration_us == 0


@pytest.mark.parametrize("value", [math.inf, -math.inf, math.nan, -1])
def test_inputs_reject_non_finite_or_negative_values(value: float) -> None:
    with pytest.raises(ValueError):
        apply_action_v2(BiologyStateV2(), BiologyActionV2("a", "wait"), 1, distance_m=value)
    with pytest.raises(ValueError):
        BiologyConfigV2(hunger_per_second=value)


def test_bounds_and_invalid_durations() -> None:
    cfg = BiologyConfigV2(hunger_per_second=1000, energy_loss_per_second=1000)
    after = apply_action_v2(BiologyStateV2(energy=1), BiologyActionV2("x", "wait"), 1_000_000, config=cfg).state_after
    assert (after.hunger, after.energy) == (100, 0)
    for duration in (-1, 1.5, True):
        with pytest.raises(ValueError):
            apply_action_v2(BiologyStateV2(), BiologyActionV2("bad", "wait"), duration)
