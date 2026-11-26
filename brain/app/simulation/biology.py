"""Deterministic physiology rules for a simulated agent.

All rates are per simulation tick. Functions are pure: callers replace their
state with the returned model only after an action has been accepted.
"""

from __future__ import annotations

import math
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _BiologyModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PhysiologyLevel(StrEnum):
    """Human readable bands shared by health, energy, hunger, and thirst."""

    NORMAL = "normal"
    MODERATE = "moderado"
    ELEVATED = "elevado"
    CRITICAL = "crítico"


class BiologyConfig(_BiologyModel):
    """Central defaults and tunable deterministic rates/costs.

    Hunger and thirst increase by 1 and 1.25 points per tick; energy falls by
    0.5. Needs at 90+ count as critical, and after three consecutive critical
    ticks health falls by 2 per tick. Movement costs 2 energy per meter;
    observing/inspecting cost 1/2. Food restores 20 hunger and water restores
    25 thirst per consumed unit. Rest restores 8 energy per tick.
    """

    initial_health: float = Field(default=100, ge=0, le=100)
    initial_energy: float = Field(default=100, ge=0, le=100)
    initial_hunger: float = Field(default=20, ge=0, le=100)
    initial_thirst: float = Field(default=25, ge=0, le=100)
    hunger_per_tick: float = Field(default=1, ge=0)
    thirst_per_tick: float = Field(default=1.25, ge=0)
    energy_loss_per_tick: float = Field(default=0.5, ge=0)
    critical_threshold: float = Field(default=90, ge=0, le=100)
    moderate_level_threshold: float = Field(default=25, gt=0, lt=100)
    elevated_level_threshold: float = Field(default=50, gt=0, lt=100)
    critical_level_threshold: float = Field(default=75, gt=0, le=100)
    critical_ticks_before_health_loss: int = Field(default=3, ge=1)
    health_loss_per_critical_tick: float = Field(default=2, ge=0)
    approach_energy_per_meter: float = Field(default=2, ge=0)
    observe_energy_cost: float = Field(default=1, ge=0)
    inspect_energy_cost: float = Field(default=2, ge=0)
    food_hunger_reduction_per_unit: float = Field(default=20, ge=0)
    water_thirst_reduction_per_unit: float = Field(default=25, ge=0)
    resource_units_per_action: float = Field(default=1, gt=0)
    rest_energy_per_tick: float = Field(default=8, ge=0)

    @field_validator("initial_health", "initial_energy", "initial_hunger", "initial_thirst",
                     "hunger_per_tick", "thirst_per_tick", "energy_loss_per_tick",
                     "critical_threshold", "health_loss_per_critical_tick",
                     "moderate_level_threshold", "elevated_level_threshold",
                     "critical_level_threshold",
                     "approach_energy_per_meter", "observe_energy_cost", "inspect_energy_cost",
                     "food_hunger_reduction_per_unit", "water_thirst_reduction_per_unit",
                     "rest_energy_per_tick", "resource_units_per_action")
    @classmethod
    def finite_values(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("value must be finite")
        return value

    @model_validator(mode="after")
    def ordered_level_thresholds(self) -> "BiologyConfig":
        if not self.moderate_level_threshold < self.elevated_level_threshold < self.critical_level_threshold:
            raise ValueError("severity thresholds must be strictly increasing")
        return self


class BiologyState(_BiologyModel):
    """Current physiology; all tracked quantities are percentages in 0..100."""

    health: float = Field(default=100, ge=0, le=100)
    energy: float = Field(default=100, ge=0, le=100)
    hunger: float = Field(default=20, ge=0, le=100)
    thirst: float = Field(default=25, ge=0, le=100)
    critical_need_ticks: int = Field(default=0, ge=0)

    @field_validator("health", "energy", "hunger", "thirst")
    @classmethod
    def finite_values(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("value must be finite")
        return value

    @property
    def incapacitated(self) -> bool:
        """Whether health has reached zero (a terminal physiology state)."""
        return self.health == 0

    def level(self, measure: str, config: BiologyConfig | None = None) -> PhysiologyLevel:
        """Classify a measure using configurable severity bands."""
        value = getattr(self, measure)
        if measure not in {"health", "energy", "hunger", "thirst"}:
            raise ValueError(f"unknown physiology measure: {measure}")
        if measure in {"health", "energy"}:
            value = 100 - value
        cfg = config or BiologyConfig()
        if value < cfg.moderate_level_threshold:
            return PhysiologyLevel.NORMAL
        if value < cfg.elevated_level_threshold:
            return PhysiologyLevel.MODERATE
        if value < cfg.critical_level_threshold:
            return PhysiologyLevel.ELEVATED
        return PhysiologyLevel.CRITICAL


BiologicalState = BiologyState


class BiologicalPerception(_BiologyModel):
    """Read-only descriptive projection suitable for perception/decision code."""

    health: PhysiologyLevel
    energy: PhysiologyLevel
    hunger: PhysiologyLevel
    thirst: PhysiologyLevel
    incapacitated: bool


class BiologicalTransition(_BiologyModel):
    """Auditable before/after record for one action or elapsed-time update."""

    state_before: BiologicalState
    state_after: BiologicalState
    delta: dict[str, float]
    action_delta: dict[str, float] = Field(default_factory=dict)
    metabolic_delta: dict[str, float] = Field(default_factory=dict)
    resource_units_consumed: float = Field(ge=0)
    ticks_advanced: int = Field(ge=0)


def biological_perception(state: BiologyState, config: BiologyConfig | None = None) -> BiologicalPerception:
    """Create severity bands without exposing or mutating physiology state."""
    return BiologicalPerception(
        health=state.level("health", config), energy=state.level("energy", config),
        hunger=state.level("hunger", config), thirst=state.level("thirst", config),
        incapacitated=state.incapacitated,
    )


def initial_biology(config: BiologyConfig | None = None) -> BiologyState:
    """Build initial state from the central config or its standard defaults."""
    cfg = config or BiologyConfig()
    return BiologyState(health=cfg.initial_health, energy=cfg.initial_energy,
                        hunger=cfg.initial_hunger, thirst=cfg.initial_thirst)


def initial_state(config: BiologyConfig | None = None) -> BiologicalState:
    """Integration entry point for creating configured physiology state."""
    return initial_biology(config)


def metabolize_tick(state: BiologyState, config: BiologyConfig | None = None) -> BiologyState:
    """Advance needs by one tick and penalize health after sustained critical need."""
    cfg = config or BiologyConfig()
    if state.incapacitated:
        return state
    hunger = min(100, state.hunger + cfg.hunger_per_tick)
    thirst = min(100, state.thirst + cfg.thirst_per_tick)
    critical = hunger >= cfg.critical_threshold or thirst >= cfg.critical_threshold
    ticks = state.critical_need_ticks + 1 if critical else 0
    health = state.health
    if ticks >= cfg.critical_ticks_before_health_loss:
        health = max(0, health - cfg.health_loss_per_critical_tick)
    return state.model_copy(update={"hunger": hunger, "thirst": thirst,
                                    "energy": max(0, state.energy - cfg.energy_loss_per_tick),
                                    "health": health, "critical_need_ticks": ticks})


def advance_time(state: BiologicalState, ticks: int,
                 config: BiologyConfig | None = None) -> BiologicalTransition:
    """Advance an integer number of simulation ticks and report the full delta."""
    if isinstance(ticks, bool) or not isinstance(ticks, int) or ticks < 0:
        raise ValueError("ticks must be a non-negative integer")
    after = state
    for _ in range(ticks):
        after = metabolize_tick(after, config)
    return _transition(state, state, after, ticks=ticks)


def approach(state: BiologyState, distance_m: float, config: BiologyConfig | None = None) -> BiologyState:
    """Return state after distance-scaled movement cost; invalid distances reject."""
    if not math.isfinite(distance_m) or distance_m < 0:
        raise ValueError("distance_m must be finite and non-negative")
    cfg = config or BiologyConfig()
    return _spend(state, distance_m * cfg.approach_energy_per_meter)


def observe(state: BiologyState, config: BiologyConfig | None = None) -> BiologyState:
    """Apply configured observation energy cost."""
    return _spend(state, (config or BiologyConfig()).observe_energy_cost)


def inspect(state: BiologyState, config: BiologyConfig | None = None) -> BiologyState:
    """Apply configured inspection energy cost."""
    return _spend(state, (config or BiologyConfig()).inspect_energy_cost)


def drink(state: BiologyState, units_consumed: float, config: BiologyConfig | None = None) -> BiologyState:
    """Reduce thirst by the number of water units actually consumed."""
    _validate_units(units_consumed)
    cfg = config or BiologyConfig()
    return state.model_copy(update={"thirst": max(0, state.thirst - units_consumed * cfg.water_thirst_reduction_per_unit)})


def eat(state: BiologyState, units_consumed: float, config: BiologyConfig | None = None) -> BiologyState:
    """Reduce hunger by the number of food units actually consumed."""
    _validate_units(units_consumed)
    cfg = config or BiologyConfig()
    return state.model_copy(update={"hunger": max(0, state.hunger - units_consumed * cfg.food_hunger_reduction_per_unit)})


def rest(state: BiologyState, ticks: float = 1, config: BiologyConfig | None = None) -> BiologyState:
    """Recover energy for explicit rest ticks without changing hunger or thirst."""
    _validate_units(ticks)
    cfg = config or BiologyConfig()
    if state.incapacitated:
        return state
    return state.model_copy(update={"energy": min(100, state.energy + ticks * cfg.rest_energy_per_tick)})


def apply_action(state: BiologyState, kind: str, *, accepted: bool = True,
                 distance_m: float = 0, units_consumed: float = 0,
                 config: BiologyConfig | None = None) -> BiologyState:
    """Dispatch a successful action; rejected/cancelled actions preserve state."""
    if not accepted or state.incapacitated:
        return state
    actions = {"approach": lambda: approach(state, distance_m, config),
               "observe": lambda: observe(state, config),
               "inspect": lambda: inspect(state, config),
               "wait": lambda: state,
               "drink": lambda: drink(state, units_consumed, config),
               "eat": lambda: eat(state, units_consumed, config),
               "rest": lambda: rest(state, units_consumed or 1, config)}
    try:
        operation = actions[kind]
    except KeyError as exc:
        raise ValueError(f"unsupported biology action: {kind}") from exc
    return operation()


def apply_action_effect(state: BiologicalState, action_kind: str,
                        config: BiologyConfig | None = None,
                        distance_m: float = 0.0, consumed_units: float = 0.0,
                        elapsed_ticks: int = 1) -> BiologicalTransition:
    """Apply a successful domain action and return its auditable transition.

    Elapsed ticks are advanced after action effect. Callers should invoke this
    only once the world has accepted the action; rejected/cancelled actions
    should retain their input state and not call this function.
    """
    if isinstance(elapsed_ticks, bool) or not isinstance(elapsed_ticks, int) or elapsed_ticks < 0:
        raise ValueError("elapsed_ticks must be a non-negative integer")
    after_action = apply_action(state, action_kind, distance_m=distance_m,
                                units_consumed=consumed_units, config=config)
    after = after_action
    for _ in range(elapsed_ticks):
        after = metabolize_tick(after, config)
    consumed = consumed_units if action_kind in {"drink", "eat"} else 0.0
    return _transition(state, after_action, after, resource_units_consumed=consumed,
                       ticks=elapsed_ticks)


def _transition(before: BiologicalState, after_action: BiologicalState, after: BiologicalState,
                resource_units_consumed: float = 0.0,
                ticks: int = 0) -> BiologicalTransition:
    measures = ("health", "energy", "hunger", "thirst")
    return BiologicalTransition(
        state_before=before, state_after=after,
        delta={name: getattr(after, name) - getattr(before, name)
               for name in measures},
        action_delta={name: getattr(after_action, name) - getattr(before, name)
                      for name in measures},
        metabolic_delta={name: getattr(after, name) - getattr(after_action, name)
                         for name in measures},
        resource_units_consumed=resource_units_consumed,
        ticks_advanced=ticks,
    )


def _spend(state: BiologyState, cost: float) -> BiologyState:
    if not math.isfinite(cost) or cost < 0:
        raise ValueError("cost must be finite and non-negative")
    if state.incapacitated:
        return state
    return state.model_copy(update={"energy": max(0, state.energy - cost)})


def _validate_units(units: float) -> None:
    if not math.isfinite(units) or units < 0:
        raise ValueError("units must be finite and non-negative")


__all__ = ["BiologyConfig", "BiologyState", "BiologicalState",
           "BiologicalPerception", "BiologicalTransition", "PhysiologyLevel",
           "biological_perception", "initial_state", "advance_time", "apply_action_effect",
           "initial_biology",
           "metabolize_tick", "approach", "observe", "inspect", "drink", "eat",
           "rest", "apply_action"]
