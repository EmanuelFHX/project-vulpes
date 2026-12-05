"""Pure simulated time; ticks, wall time, presentation, and biology stay independent."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from enum import StrEnum
from types import MappingProxyType
from typing import Mapping

MICROSECONDS_PER_SECOND = 1_000_000
SECONDS_PER_DAY = 86_400
DEFAULT_DAY_LENGTH_US = SECONDS_PER_DAY * MICROSECONDS_PER_SECOND
DEFAULT_START_DAY = 1
DEFAULT_START_TIME_US = 6 * 60 * 60 * MICROSECONDS_PER_SECOND
HOURS_PER_DAY = 24


class SolarPeriod(StrEnum):
    MADRUGADA = "madrugada"
    AMANHECER = "amanhecer"
    MANHA = "manhã"
    TARDE = "tarde"
    ENTARDECER = "entardecer"
    NOITE = "noite"


@dataclass(frozen=True, slots=True)
class SolarPeriodBoundaries:
    """Five configurable transition hours, scaled to the configured day length."""

    madrugada_end_hour: int = 5
    amanhecer_end_hour: int = 7
    manha_end_hour: int = 12
    tarde_end_hour: int = 17
    entardecer_end_hour: int = 19

    def __post_init__(self) -> None:
        hours = (
            self.madrugada_end_hour,
            self.amanhecer_end_hour,
            self.manha_end_hour,
            self.tarde_end_hour,
            self.entardecer_end_hour,
        )
        if any(not _is_positive_int(hour) for hour in hours) or not (
            0 < hours[0] < hours[1] < hours[2] < hours[3] < hours[4] < HOURS_PER_DAY
        ):
            raise ValueError("solar boundaries must be increasing hours within a day")

    def to_dict(self) -> dict[str, int]:
        return {
            "madrugada_end_hour": self.madrugada_end_hour,
            "amanhecer_end_hour": self.amanhecer_end_hour,
            "manha_end_hour": self.manha_end_hour,
            "tarde_end_hour": self.tarde_end_hour,
            "entardecer_end_hour": self.entardecer_end_hour,
        }


@dataclass(frozen=True, slots=True)
class ActionDurationPolicy:
    """Base microseconds per action and microseconds per numeric parameter unit.

    Defaults: observe/drink 30 s; inspect/eat 120/60 s; approach 30 s plus
    1 s/m at the configurable logical rate of 1 m/s; wait 60 s per requested
    tick; rest 3600 s per requested tick.
    These are proposed clock policy values, not biological rates or tick units.
    """

    action_durations_us: Mapping[str, int] = field(default_factory=lambda: {
        "observe": 30 * MICROSECONDS_PER_SECOND,
        "inspect": 120 * MICROSECONDS_PER_SECOND,
        "approach": 0,
        "drink": 30 * MICROSECONDS_PER_SECOND,
        "eat": 60 * MICROSECONDS_PER_SECOND,
        "wait": 0,
        "rest": 0,
    })
    parameter_durations_us: Mapping[tuple[str, str], int] = field(default_factory=lambda: {
        ("approach", "distance_m"): MICROSECONDS_PER_SECOND,
        ("wait", "ticks"): 60 * MICROSECONDS_PER_SECOND,
        ("rest", "ticks"): 60 * 60 * MICROSECONDS_PER_SECOND,
    })

    def __post_init__(self) -> None:
        actions = dict(self.action_durations_us)
        parameters = dict(self.parameter_durations_us)
        if any(not isinstance(action, str) or not action or not _is_non_negative_int(value)
               for action, value in actions.items()):
            raise ValueError("action durations must use names and integer microseconds")
        if any(not isinstance(key, tuple) or len(key) != 2
               or not all(isinstance(part, str) and part for part in key)
               or not _is_non_negative_int(value)
               for key, value in parameters.items()):
            raise ValueError("parameter durations must use (action, parameter) and integer rates")
        object.__setattr__(self, "action_durations_us", MappingProxyType(actions))
        object.__setattr__(self, "parameter_durations_us", MappingProxyType(parameters))

    def duration_for(self, action: str, parameters: Mapping[str, object] | None = None) -> int:
        try:
            duration = self.action_durations_us[action]
        except KeyError as exc:
            raise ValueError(f"no duration configured for action: {action}") from exc
        resolved_parameters = dict(parameters or {})
        if action in {"wait", "rest"}:
            resolved_parameters.setdefault("ticks", 1)
        for name, value in resolved_parameters.items():
            rate = self.parameter_durations_us.get((action, name))
            if rate is None:
                continue
            try:
                amount = Decimal(str(value))
            except (InvalidOperation, ValueError) as exc:
                raise ValueError(f"{action}.{name} must be a non-negative number") from exc
            if not amount.is_finite() or amount < 0:
                raise ValueError(f"{action}.{name} must be a non-negative number")
            duration += int((amount * rate).to_integral_value(rounding=ROUND_HALF_UP))
        return duration

    def to_dict(self) -> dict[str, dict[str, int]]:
        parameter_rates: dict[str, dict[str, int]] = {}
        for (action, parameter), rate in self.parameter_durations_us.items():
            parameter_rates.setdefault(action, {})[parameter] = rate
        return {
            "action_durations_us": dict(self.action_durations_us),
            "parameter_durations_us": parameter_rates,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> ActionDurationPolicy:
        try:
            actions = data["action_durations_us"]
            raw_parameters = data["parameter_durations_us"]
            if not isinstance(actions, Mapping) or not isinstance(raw_parameters, Mapping):
                raise ValueError
            if any(not isinstance(action, str) or not isinstance(rates, Mapping)
                   for action, rates in raw_parameters.items()):
                raise ValueError("invalid parameter duration data")
            parameter_rates = {
                (action, parameter): rate
                for action, rates in raw_parameters.items()
                for parameter, rate in rates.items()
            }
            return cls(actions, parameter_rates)
        except (KeyError, TypeError) as exc:
            raise ValueError("invalid duration policy data") from exc


@dataclass(frozen=True, slots=True)
class SimulationClock:
    """Authoritative immutable clock state with JSON-safe persistence methods."""

    session_id: str
    environment_id: str
    temporal_contract_version: int = 1
    day_length_us: int = DEFAULT_DAY_LENGTH_US
    start_day: int = DEFAULT_START_DAY
    start_time_us: int = DEFAULT_START_TIME_US
    elapsed_us: int = 0
    solar_boundaries: SolarPeriodBoundaries = field(default_factory=SolarPeriodBoundaries)
    duration_policy: ActionDurationPolicy = field(default_factory=ActionDurationPolicy)

    def __post_init__(self) -> None:
        if any(not isinstance(value, str) or not value.strip()
               for value in (self.session_id, self.environment_id)):
            raise ValueError("session_id and environment_id are required")
        if not _is_positive_int(self.temporal_contract_version):
            raise ValueError("temporal_contract_version must be a positive integer")
        if not _is_positive_int(self.day_length_us):
            raise ValueError("day_length_us must be a positive integer")
        if not _is_positive_int(self.start_day):
            raise ValueError("start_day must be a positive integer")
        if not _is_non_negative_int(self.start_time_us) or self.start_time_us >= self.day_length_us:
            raise ValueError("start_time_us must be within the configured day")
        if not _is_non_negative_int(self.elapsed_us):
            raise ValueError("elapsed_us must be a non-negative integer")

    @property
    def day_number(self) -> int:
        return self.start_day + (self.start_time_us + self.elapsed_us) // self.day_length_us

    @property
    def time_of_day_us(self) -> int:
        return (self.start_time_us + self.elapsed_us) % self.day_length_us

    @property
    def day_fraction(self) -> float:
        return self.time_of_day_us / self.day_length_us

    @property
    def solar_period(self) -> SolarPeriod:
        time_scaled = self.time_of_day_us * HOURS_PER_DAY
        boundaries = self.solar_boundaries
        for period, hour in (
            (SolarPeriod.MADRUGADA, boundaries.madrugada_end_hour),
            (SolarPeriod.AMANHECER, boundaries.amanhecer_end_hour),
            (SolarPeriod.MANHA, boundaries.manha_end_hour),
            (SolarPeriod.TARDE, boundaries.tarde_end_hour),
            (SolarPeriod.ENTARDECER, boundaries.entardecer_end_hour),
        ):
            if time_scaled < hour * self.day_length_us:
                return period
        return SolarPeriod.NOITE

    def advance(self, duration_us: int) -> SimulationClock:
        if not _is_non_negative_int(duration_us):
            raise ValueError("duration_us must be a non-negative integer")
        return replace(self, elapsed_us=self.elapsed_us + duration_us)

    def advance_action(
        self, action: str, parameters: Mapping[str, object] | None = None
    ) -> SimulationClock:
        return self.advance(self.duration_policy.duration_for(action, parameters))

    @classmethod
    def from_hhmm(
        cls, *, session_id: str, environment_id: str, start_time: str = "06:00",
        **overrides: object,
    ) -> SimulationClock:
        return cls(
            session_id=session_id, environment_id=environment_id,
            start_time_us=parse_hhmm(start_time), **overrides,
        )

    def to_dict(self) -> dict[str, object]:
        """Return persisted fields only; derived solar values are rebuilt on read."""
        return {
            "session_id": self.session_id,
            "environment_id": self.environment_id,
            "temporal_contract_version": self.temporal_contract_version,
            "day_length_us": self.day_length_us,
            "start_day": self.start_day,
            "start_time_us": self.start_time_us,
            "elapsed_us": self.elapsed_us,
            "solar_boundaries": self.solar_boundaries.to_dict(),
            "duration_policy": self.duration_policy.to_dict(),
        }

    def snapshot(
        self, *, revision: int, last_action_id: str | None,
        last_cycle_id: str | None, last_action_duration_us: int,
    ) -> dict[str, object]:
        """Build the v1 transport view; all elapsed and solar values derive from integers."""
        if not _is_non_negative_int(revision) or not _is_non_negative_int(last_action_duration_us):
            raise ValueError("clock revision and last duration must be non-negative integers")
        return {
            "contract_id": "simulation_time",
            "contract_version": self.temporal_contract_version,
            "session_id": self.session_id,
            "environment_id": self.environment_id,
            "elapsed_simulation_microseconds": self.elapsed_us,
            "day_length_microseconds": self.day_length_us,
            "start_day": self.start_day,
            "start_time_microseconds": self.start_time_us,
            "day": self.day_number,
            "time_of_day_microseconds": self.time_of_day_us,
            "day_fraction": self.day_fraction,
            "solar_period": self.solar_period.value,
            "solar_boundaries": self.solar_boundaries.to_dict(),
            "revision": revision,
            "last_action_id": last_action_id,
            "last_cycle_id": last_cycle_id,
            "last_action_duration_microseconds": last_action_duration_us,
            "origin": "backend_action_commit",
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, object]) -> SimulationClock:
        try:
            boundaries = data.get("solar_boundaries", {})
            policy = data.get("duration_policy", ActionDurationPolicy().to_dict())
            if not isinstance(boundaries, Mapping) or not isinstance(policy, Mapping):
                raise ValueError
            return cls(
                session_id=data["session_id"],
                environment_id=data["environment_id"],
                temporal_contract_version=data.get("temporal_contract_version", 1),
                day_length_us=data.get("day_length_us", DEFAULT_DAY_LENGTH_US),
                start_day=data.get("start_day", DEFAULT_START_DAY),
                start_time_us=data.get("start_time_us", DEFAULT_START_TIME_US),
                elapsed_us=data.get("elapsed_us", 0),
                solar_boundaries=SolarPeriodBoundaries(**boundaries),
                duration_policy=ActionDurationPolicy.from_dict(policy),
            )
        except (KeyError, TypeError) as exc:
            raise ValueError("invalid simulation clock data") from exc


def parse_hhmm(value: str) -> int:
    if (not isinstance(value, str) or len(value) != 5 or value[2] != ":"
            or not value[:2].isdigit() or not value[3:].isdigit()):
        raise ValueError("start time must use HH:MM")
    hour, minute = int(value[:2]), int(value[3:])
    if hour > 23 or minute > 59:
        raise ValueError("start time must be a valid time of day")
    return (hour * 60 + minute) * 60 * MICROSECONDS_PER_SECOND


def _is_non_negative_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


__all__ = [
    "ActionDurationPolicy",
    "DEFAULT_DAY_LENGTH_US",
    "DEFAULT_START_DAY",
    "DEFAULT_START_TIME_US",
    "MICROSECONDS_PER_SECOND",
    "SimulationClock",
    "SolarPeriod",
    "SolarPeriodBoundaries",
    "parse_hhmm",
]
