from dataclasses import FrozenInstanceError
import json

import pytest

from app.simulation.clock import (
    ActionDurationPolicy,
    DEFAULT_DAY_LENGTH_US,
    MICROSECONDS_PER_SECOND,
    SimulationClock,
    SolarPeriod,
    SolarPeriodBoundaries,
)


def _clock(**overrides) -> SimulationClock:
    values = {"session_id": "session-1", "environment_id": "forest-1"}
    values.update(overrides)
    return SimulationClock(**values)


def test_default_clock_starts_at_day_one_six_am() -> None:
    clock = _clock()
    assert clock.temporal_contract_version == 1
    assert clock.day_length_us == DEFAULT_DAY_LENGTH_US
    assert clock.day_number == 1
    assert clock.time_of_day_us == 6 * 60 * 60 * MICROSECONDS_PER_SECOND
    assert clock.day_fraction == pytest.approx(0.25)
    assert clock.solar_period is SolarPeriod.AMANHECER


def test_day_and_time_wrap_after_configured_day_length() -> None:
    clock = _clock(day_length_us=1_000, start_time_us=0, elapsed_us=2_500)
    assert clock.day_number == 3
    assert clock.time_of_day_us == 500
    assert clock.day_fraction == 0.5


@pytest.mark.parametrize(
    ("hour", "expected"),
    [(0, SolarPeriod.MADRUGADA), (5, SolarPeriod.AMANHECER),
     (7, SolarPeriod.MANHA), (12, SolarPeriod.TARDE),
     (17, SolarPeriod.ENTARDECER), (19, SolarPeriod.NOITE)],
)
def test_solar_period_boundaries(hour: int, expected: SolarPeriod) -> None:
    clock = _clock(start_time_us=hour * 60 * 60 * MICROSECONDS_PER_SECOND)
    assert clock.solar_period is expected


def test_solar_period_boundaries_are_configurable_and_scale_with_day_length() -> None:
    clock = _clock(
        start_time_us=3 * 60 * 60 * MICROSECONDS_PER_SECOND,
        solar_boundaries=SolarPeriodBoundaries(2, 4, 10, 18, 21),
    )
    assert clock.solar_period is SolarPeriod.AMANHECER
    compressed_day = _clock(
        day_length_us=12 * 60 * 60 * MICROSECONDS_PER_SECOND,
        start_time_us=3 * 60 * 60 * MICROSECONDS_PER_SECOND,
    )
    assert compressed_day.solar_period is SolarPeriod.AMANHECER


@pytest.mark.parametrize(
    "overrides",
    [
        {"session_id": ""}, {"environment_id": " "},
        {"temporal_contract_version": 0}, {"temporal_contract_version": True},
        {"day_length_us": 0}, {"day_length_us": True}, {"start_day": 0},
        {"start_time_us": DEFAULT_DAY_LENGTH_US}, {"elapsed_us": -1},
    ],
)
def test_invalid_clock_contract_is_rejected(overrides: dict) -> None:
    with pytest.raises(ValueError):
        _clock(**overrides)


def test_invalid_solar_boundaries_are_rejected() -> None:
    with pytest.raises(ValueError):
        SolarPeriodBoundaries(5, 4, 12, 17, 19)


def test_default_action_durations_are_explicit_and_do_not_define_tick_length() -> None:
    clock = _clock()
    policy = clock.duration_policy
    assert policy.duration_for("observe") == 30 * MICROSECONDS_PER_SECOND
    assert policy.duration_for("inspect") == 120 * MICROSECONDS_PER_SECOND
    assert policy.duration_for("approach") == 0
    assert policy.duration_for("approach", {"distance_m": 1.5}) == 1_500_000
    assert policy.duration_for("drink") == 30 * MICROSECONDS_PER_SECOND
    assert policy.duration_for("eat") == 60 * MICROSECONDS_PER_SECOND
    assert policy.duration_for("wait") == 60 * MICROSECONDS_PER_SECOND
    assert policy.duration_for("wait", {"ticks": 3}) == 180 * MICROSECONDS_PER_SECOND
    assert policy.duration_for("rest") == 3_600 * MICROSECONDS_PER_SECOND
    assert policy.duration_for("rest", {"ticks": 2}) == 7_200 * MICROSECONDS_PER_SECOND


def test_approach_distance_rate_is_configurable_with_integer_microsecond_result() -> None:
    policy = ActionDurationPolicy(
        action_durations_us={"approach": 5},
        parameter_durations_us={("approach", "distance_m"): 3},
    )
    assert policy.duration_for("approach", {"distance_m": 1.5}) == 10


def test_policy_can_override_action_and_parameter_durations() -> None:
    policy = ActionDurationPolicy(
        action_durations_us={"wait": 7},
        parameter_durations_us={("wait", "ticks"): 11},
    )
    assert policy.duration_for("wait", {"ticks": 3}) == 40
    assert policy.duration_for("wait") == 18
    with pytest.raises(ValueError):
        policy.duration_for("unknown")
    with pytest.raises(ValueError):
        policy.duration_for("wait", {"ticks": -1})


def test_state_round_trips_through_json_safe_serialization() -> None:
    original = _clock(
        elapsed_us=123_456,
        solar_boundaries=SolarPeriodBoundaries(3, 5, 11, 16, 20),
    )
    restored = SimulationClock.from_dict(json.loads(json.dumps(original.to_dict())))
    assert restored == original
    assert restored.to_dict()["temporal_contract_version"] == 1
    assert "temporal_contract_id" not in restored.to_dict()
    assert restored.duration_policy.duration_for("approach", {"distance_m": 2}) == (
        2 * MICROSECONDS_PER_SECOND
    )


def test_invalid_persisted_clock_data_is_rejected() -> None:
    with pytest.raises(ValueError):
        SimulationClock.from_dict({"session_id": "session"})
    data = _clock().to_dict()
    data["temporal_contract_version"] = "v1"
    with pytest.raises(ValueError):
        SimulationClock.from_dict(data)


def test_clock_advance_is_fixed_point_composable_and_immutable() -> None:
    start = _clock()
    one_step = start.advance(123_456).advance(654_321)
    two_steps = start.advance(777_777)
    assert one_step == two_steps
    assert start.elapsed_us == 0
    with pytest.raises(FrozenInstanceError):
        start.elapsed_us = 1


def test_action_advance_uses_duration_policy_and_integer_microseconds() -> None:
    start = _clock()
    advanced = start.advance_action("approach", {"distance_m": 1.25})
    assert advanced.elapsed_us == 1_250_000
    assert start.elapsed_us == 0


def test_advance_rejects_non_integer_and_negative_durations() -> None:
    for duration in (-1, 1.5, True):
        with pytest.raises(ValueError):
            _clock().advance(duration)
