"""Experimental, pure time-based physiology contract (v2); not runtime-integrated."""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, replace
from typing import Literal

MICROSECONDS_PER_SECOND = 1_000_000
ActionKind = Literal["approach", "drink", "eat", "inspect", "observe", "rest", "wait"]
_ACTIONS = frozenset({"approach", "drink", "eat", "inspect", "observe", "rest", "wait"})


def _finite_non_negative(value: float, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and non-negative")


@dataclass(frozen=True, slots=True)
class BiologyConfigV2:
    """Configurable experimental rates; defaults are not biologically validated."""

    hunger_per_second: float = 0.0003
    thirst_per_second: float = 0.0004
    energy_loss_per_second: float = 0.0001
    movement_energy_per_meter: float = 2.0
    observation_energy_cost: float = 1.0
    inspection_energy_cost: float = 2.0
    rest_energy_per_second: float = 0.0015
    food_hunger_reduction_per_unit: float = 20.0
    water_thirst_reduction_per_unit: float = 25.0
    critical_threshold: float = 90.0
    critical_duration_us: int = 10_800_000_000
    health_loss_per_critical_duration: float = 2.0

    def __post_init__(self) -> None:
        for name in ("hunger_per_second", "thirst_per_second", "energy_loss_per_second",
                     "movement_energy_per_meter", "observation_energy_cost",
                     "inspection_energy_cost", "rest_energy_per_second",
                     "food_hunger_reduction_per_unit", "water_thirst_reduction_per_unit",
                     "health_loss_per_critical_duration"):
            _finite_non_negative(getattr(self, name), name)
        if isinstance(self.critical_threshold, bool) or not isinstance(self.critical_threshold, (int, float)) or not math.isfinite(self.critical_threshold) or not 0 <= self.critical_threshold <= 100:
            raise ValueError("critical_threshold must be finite and within 0..100")
        if isinstance(self.critical_duration_us, bool) or not isinstance(self.critical_duration_us, int) or self.critical_duration_us <= 0:
            raise ValueError("critical_duration_us must be a positive integer")


@dataclass(frozen=True, slots=True)
class BiologyStateV2:
    """V2 percentages and continuous critical exposure, measured in microseconds."""

    health: float = 100.0
    energy: float = 100.0
    hunger: float = 20.0
    thirst: float = 25.0
    critical_duration_us: int = 0
    last_action_id: str | None = None
    transition_sequence: int = 0
    contract_version: int = 2

    def __post_init__(self) -> None:
        for name in ("health", "energy", "hunger", "thirst"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or not 0 <= value <= 100:
                raise ValueError(f"{name} must be finite and within 0..100")
        if isinstance(self.critical_duration_us, bool) or not isinstance(self.critical_duration_us, int) or self.critical_duration_us < 0:
            raise ValueError("critical_duration_us must be a non-negative integer")
        if self.last_action_id is not None and (not isinstance(self.last_action_id, str) or not self.last_action_id):
            raise ValueError("last_action_id must be a non-empty string or None")
        if isinstance(self.transition_sequence, bool) or not isinstance(self.transition_sequence, int) or self.transition_sequence < 0:
            raise ValueError("transition_sequence must be a non-negative integer")
        if type(self.contract_version) is not int or self.contract_version != 2:
            raise ValueError("unsupported physiology contract version")

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def model_dump(self, *, mode: str = "python") -> dict[str, object]:
        return self.to_dict()

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> BiologyStateV2:
        return cls(**data)


@dataclass(frozen=True, slots=True)
class BiologyActionV2:
    """Validated action outcome. Non-executed/rejected actions are no-ops."""

    action_id: str
    kind: ActionKind
    sequence: int = 1
    executed: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.action_id, str) or not self.action_id:
            raise ValueError("action_id must be a non-empty string")
        if self.kind not in _ACTIONS:
            raise ValueError(f"unsupported action kind: {self.kind}")
        if isinstance(self.sequence, bool) or not isinstance(self.sequence, int) or self.sequence < 1:
            raise ValueError("sequence must be a positive integer")
        if not isinstance(self.executed, bool):
            raise ValueError("executed must be boolean")


@dataclass(frozen=True, slots=True)
class BiologyTransitionV2:
    contract_version: Literal[2]
    state_before: BiologyStateV2
    state_after: BiologyStateV2
    action_id: str
    sequence: int
    duration_us: int
    resource_units_consumed: float
    delta: dict[str, float]
    action_delta: dict[str, float]
    metabolic_delta: dict[str, float]

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    def model_dump(self, *, mode: str = "python") -> dict[str, object]:
        return self.to_dict()

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> BiologyTransitionV2:
        if type(data.get("contract_version")) is not int or data["contract_version"] != 2:
            raise ValueError("unsupported physiology transition version")
        state_before = BiologyStateV2.from_dict(data["state_before"])
        state_after = BiologyStateV2.from_dict(data["state_after"])
        delta = data["delta"]
        action_delta = data["action_delta"]
        metabolic_delta = data["metabolic_delta"]
        fields = ("health", "energy", "hunger", "thirst")
        if any(not isinstance(value, dict) or set(value) != set(fields)
               for value in (delta, action_delta, metabolic_delta)):
            raise ValueError("physiology transition deltas are invalid")
        for values in (delta, action_delta, metabolic_delta):
            for value in values.values():
                if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                    raise ValueError("physiology transition deltas must be finite numbers")
        action_id = data["action_id"]
        sequence = data["sequence"]
        duration_us = data["duration_us"]
        consumed = data["resource_units_consumed"]
        if not isinstance(action_id, str) or not action_id:
            raise ValueError("physiology transition action id is invalid")
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence < 1:
            raise ValueError("physiology transition sequence is invalid")
        if isinstance(duration_us, bool) or not isinstance(duration_us, int) or duration_us < 0:
            raise ValueError("physiology transition duration is invalid")
        _finite_non_negative(consumed, "resource_units_consumed")
        return cls(2, state_before, state_after, action_id, sequence, duration_us,
                   consumed, delta, action_delta, metabolic_delta)


def apply_action_v2(
    state: BiologyStateV2,
    action: BiologyActionV2,
    duration_us: int,
    distance_m: float = 0.0,
    units_consumed: float = 0.0,
    config: BiologyConfigV2 | None = None,
) -> BiologyTransitionV2:
    """Apply one validated outcome and simulated interval as an immutable transition."""
    if isinstance(duration_us, bool) or not isinstance(duration_us, int) or duration_us < 0:
        raise ValueError("duration_us must be a non-negative integer")
    _finite_non_negative(distance_m, "distance_m")
    _finite_non_negative(units_consumed, "units_consumed")
    cfg = config or BiologyConfigV2()
    if not action.executed:
        return _transition(state, state, action, duration_us, 0.0, {}, {})
    if action.sequence <= state.transition_sequence:
        return _transition(state, state, action, duration_us, 0.0, {}, {})
    if action.sequence != state.transition_sequence + 1:
        raise ValueError("action sequence has a gap")

    seconds = duration_us / MICROSECONDS_PER_SECOND
    metabolic_delta = {
        "hunger": cfg.hunger_per_second * seconds,
        "thirst": cfg.thirst_per_second * seconds,
        "energy": -cfg.energy_loss_per_second * seconds,
        "health": 0.0,
    }
    action_delta = {"health": 0.0, "energy": 0.0, "hunger": 0.0, "thirst": 0.0}
    hunger = state.hunger + metabolic_delta["hunger"]
    thirst = state.thirst + metabolic_delta["thirst"]
    energy = state.energy + metabolic_delta["energy"]
    if action.kind == "approach":
        action_delta["energy"] -= cfg.movement_energy_per_meter * distance_m
    elif action.kind == "rest":
        action_delta["energy"] += cfg.rest_energy_per_second * seconds
    elif action.kind == "observe":
        action_delta["energy"] -= cfg.observation_energy_cost
    elif action.kind == "inspect":
        action_delta["energy"] -= cfg.inspection_energy_cost
    elif action.kind == "eat":
        action_delta["hunger"] -= cfg.food_hunger_reduction_per_unit * units_consumed
    elif action.kind == "drink":
        action_delta["thirst"] -= cfg.water_thirst_reduction_per_unit * units_consumed
    hunger += action_delta["hunger"]
    thirst += action_delta["thirst"]
    energy += action_delta["energy"]

    critical_duration = _critical_exposure_us(state, duration_us, cfg)
    damage_events = ((state.critical_duration_us + critical_duration) // cfg.critical_duration_us
                     if critical_duration else 0)
    previous_events = (state.critical_duration_us // cfg.critical_duration_us
                       if critical_duration and state.critical_duration_us else 0)
    metabolic_delta["health"] = -(damage_events - previous_events) * cfg.health_loss_per_critical_duration
    health = state.health + metabolic_delta["health"]
    remains_critical = hunger >= cfg.critical_threshold or thirst >= cfg.critical_threshold
    elapsed_critical = state.critical_duration_us + critical_duration if remains_critical else 0
    after = replace(
        state,
        health=_clamp(health), energy=_clamp(energy), hunger=_clamp(hunger), thirst=_clamp(thirst),
        critical_duration_us=elapsed_critical, last_action_id=action.action_id,
        transition_sequence=action.sequence,
    )
    consumed = units_consumed if action.kind in {"eat", "drink"} else 0.0
    return _transition(state, after, action, duration_us, consumed,
                       action_delta, metabolic_delta)


def _transition(
    before: BiologyStateV2, after: BiologyStateV2, action: BiologyActionV2,
    duration_us: int, consumed: float, action_delta: dict[str, float],
    metabolic_delta: dict[str, float],
) -> BiologyTransitionV2:
    names = ("health", "energy", "hunger", "thirst")
    delta = {name: getattr(after, name) - getattr(before, name) for name in names}
    zeros = dict.fromkeys(names, 0.0)
    return BiologyTransitionV2(
        contract_version=2, state_before=before, state_after=after,
        action_id=action.action_id, sequence=action.sequence, duration_us=duration_us,
        resource_units_consumed=consumed, delta=delta,
        action_delta=action_delta or zeros.copy(),
        metabolic_delta=metabolic_delta or zeros.copy(),
    )


def _critical_exposure_us(
    state: BiologyStateV2, duration_us: int, config: BiologyConfigV2,
) -> int:
    """Count time above the need threshold before end-of-action consumption."""
    if state.hunger >= config.critical_threshold or state.thirst >= config.critical_threshold:
        return duration_us
    duration_seconds = duration_us / MICROSECONDS_PER_SECOND
    crossing_times = [
        math.ceil((config.critical_threshold - value) / rate * MICROSECONDS_PER_SECOND)
        for value, rate in ((state.hunger, config.hunger_per_second),
                            (state.thirst, config.thirst_per_second))
        if rate > 0 and (config.critical_threshold - value) / rate < duration_seconds
    ]
    first_crossing = min(crossing_times, default=duration_us)
    return max(0, duration_us - first_crossing)


def _clamp(value: float) -> float:
    return min(100.0, max(0.0, value))


__all__ = ["BiologyActionV2", "BiologyConfigV2", "BiologyStateV2",
           "BiologyTransitionV2", "apply_action_v2"]
