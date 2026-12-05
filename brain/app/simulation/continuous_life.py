"""Pure versioned continuous-life state machine.

Emergency stabilization is an artificial continuity mechanism, not biological
recovery; it consumes no resources and requires caller-authoritative simulated time.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, replace
from enum import StrEnum
from typing import Any

_IDEMPOTENCY_WINDOW = 256


class LifeStatus(StrEnum):
    NORMAL = "NORMAL"
    DEBILITATED = "DEBILITATED"
    EXHAUSTED = "EXHAUSTED"
    COLLAPSED = "COLLAPSED"
    RECOVERING = "RECOVERING"


def _number(value: Any, name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{name} must be finite")


def _integer(value: Any, name: str, *, minimum: int = 0) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ValueError(f"{name} must be an integer >= {minimum}")


@dataclass(frozen=True, slots=True)
class RecoveryOrigin:
    health: float
    energy: float
    hunger: float
    thirst: float

    @classmethod
    def from_values(cls, values: dict[str, float]) -> RecoveryOrigin:
        return cls(**{key: values[key] for key in ("health", "energy", "hunger", "thirst")})


@dataclass(frozen=True, slots=True)
class ContinuousLifeConfig:
    """Thresholds for artificial emergency stabilization and status classification."""

    recovery_duration_us: int = 14_400_000_000
    debilitated_health_threshold: float = 40.0
    exhausted_energy_threshold: float = 10.0
    critical_need_threshold: float = 90.0
    stabilized_health: float = 10.0
    stabilized_energy: float = 10.0
    stabilized_need_max: float = 89.0

    def __post_init__(self) -> None:
        _integer(self.recovery_duration_us, "recovery_duration_us", minimum=1)
        for key in ("debilitated_health_threshold", "exhausted_energy_threshold",
                    "critical_need_threshold", "stabilized_health", "stabilized_energy",
                    "stabilized_need_max"):
            value = getattr(self, key)
            _number(value, key)
            if not 0 <= value <= 100:
                raise ValueError(f"{key} must be within 0..100")
        if self.stabilized_need_max >= self.critical_need_threshold:
            raise ValueError("stabilized_need_max must be below critical_need_threshold")


@dataclass(frozen=True, slots=True)
class ContinuousLifeState:
    """Immutable persistence contract; physiology percentages are bounded 0..100."""

    status: LifeStatus = LifeStatus.NORMAL
    health: float = 100.0
    energy: float = 100.0
    hunger: float = 20.0
    thirst: float = 25.0
    elapsed_us: int = 0
    collapse_start_elapsed_us: int | None = None
    recovery_elapsed_us: int = 0
    previous_status: LifeStatus | None = None
    collapse_count: int = 0
    recovery_origin: RecoveryOrigin | None = None
    transition_sequence: int = 0
    last_transition_id: str | None = None
    last_transition_duration_us: int | None = None
    processed_transition_ids: tuple[str, ...] = ()
    contract_version: int = 1

    def __post_init__(self) -> None:
        if isinstance(self.recovery_origin, dict):
            object.__setattr__(self, "recovery_origin", RecoveryOrigin(**self.recovery_origin))
        for key in ("health", "energy", "hunger", "thirst"):
            value = getattr(self, key)
            _number(value, key)
            if not 0 <= value <= 100:
                raise ValueError(f"{key} must be within 0..100")
        if not isinstance(self.status, LifeStatus) or (self.previous_status is not None and not isinstance(self.previous_status, LifeStatus)):
            raise ValueError("invalid life status")
        for key in ("elapsed_us", "recovery_elapsed_us", "collapse_count", "transition_sequence"):
            _integer(getattr(self, key), key)
        if self.last_transition_duration_us is not None:
            _integer(self.last_transition_duration_us, "last_transition_duration_us")
        if self.collapse_start_elapsed_us is not None:
            _integer(self.collapse_start_elapsed_us, "collapse_start_elapsed_us")
            if self.collapse_start_elapsed_us > self.elapsed_us:
                raise ValueError("collapse start cannot be after elapsed time")
        if self.last_transition_id is not None and (not isinstance(self.last_transition_id, str) or not self.last_transition_id):
            raise ValueError("last_transition_id must be a non-empty string or None")
        if (not isinstance(self.processed_transition_ids, tuple)
                or any(not isinstance(item, str) or not item for item in self.processed_transition_ids)
                or len(set(self.processed_transition_ids)) != len(self.processed_transition_ids)
                or (self.processed_transition_ids
                    and self.processed_transition_ids[-1] != self.last_transition_id)):
            raise ValueError("processed transition IDs are invalid")
        if type(self.contract_version) is not int or self.contract_version != 1:
            raise ValueError("unsupported continuous-life contract version")
        if self.status in (LifeStatus.COLLAPSED, LifeStatus.RECOVERING) and self.collapse_start_elapsed_us is None:
            raise ValueError("collapsed/recovering state requires collapse start")
        if self.status in (LifeStatus.COLLAPSED, LifeStatus.RECOVERING):
            if not isinstance(self.recovery_origin, RecoveryOrigin):
                raise ValueError("collapsed/recovering state requires recovery origin")
            for key, value in asdict(self.recovery_origin).items():
                _number(value, f"recovery_origin.{key}")
                if not 0 <= value <= 100:
                    raise ValueError("recovery origin values must be within 0..100")

    def to_dict(self) -> dict[str, object]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> ContinuousLifeState:
        values = dict(data)
        if isinstance(values.get("recovery_origin"), dict):
            values["recovery_origin"] = RecoveryOrigin(**values["recovery_origin"])
        values["processed_transition_ids"] = tuple(values.get(
            "processed_transition_ids", (values["last_transition_id"],)
            if values.get("last_transition_id") else ()
        ))
        for key in ("status", "previous_status"):
            if values.get(key) is not None:
                values[key] = LifeStatus(values[key])
        return cls(**values)


def transition(
    state: ContinuousLifeState,
    physiology: object,
    duration_us: int,
    *,
    transition_id: str,
    sequence: int,
    config: ContinuousLifeConfig | None = None,
) -> ContinuousLifeState:
    """Apply one authoritative simulated interval; duplicate IDs/sequences are no-ops."""
    _integer(duration_us, "duration_us")
    _integer(sequence, "sequence", minimum=1)
    if not isinstance(transition_id, str) or not transition_id:
        raise ValueError("transition_id must be a non-empty string")
    if transition_id in state.processed_transition_ids:
        if transition_id != state.last_transition_id:
            return state
        if (sequence == state.transition_sequence
                and duration_us == state.last_transition_duration_us):
            return state
        raise ValueError("transition_id was reused with conflicting transition data")
    if sequence <= state.transition_sequence:
        raise ValueError("transition sequence is stale or was reused with conflicting data")
    if sequence != state.transition_sequence + 1:
        raise ValueError("transition sequence has a gap")
    cfg = config or ContinuousLifeConfig()
    values = {name: getattr(physiology, name) for name in ("health", "energy", "hunger", "thirst")}
    for name, value in values.items():
        _number(value, name)
        if not 0 <= value <= 100:
            raise ValueError(f"{name} must be within 0..100")
    now = state.elapsed_us + duration_us
    # shortcut: retain 256 IDs, rely on sequence validation to reject older replays.
    processed_ids = (state.processed_transition_ids + (transition_id,))[-_IDEMPOTENCY_WINDOW:]
    common = dict(values, elapsed_us=now, transition_sequence=sequence,
                  last_transition_id=transition_id, last_transition_duration_us=duration_us,
                  processed_transition_ids=processed_ids)
    if state.status in (LifeStatus.COLLAPSED, LifeStatus.RECOVERING):
        elapsed_recovery = state.recovery_elapsed_us + duration_us
        origin = state.recovery_origin or RecoveryOrigin.from_values(values)
        fraction = min(1.0, elapsed_recovery / cfg.recovery_duration_us)
        # Artificial stabilization gradually restores only the minimum needed to resume.
        health = min(100.0, max(values["health"], cfg.stabilized_health * fraction))
        energy = min(100.0, max(values["energy"], cfg.stabilized_energy * fraction))
        hunger = min(values["hunger"], max(cfg.stabilized_need_max, origin.hunger -
                     max(0.0, origin.hunger - cfg.stabilized_need_max) * fraction))
        thirst = min(values["thirst"], max(cfg.stabilized_need_max, origin.thirst -
                     max(0.0, origin.thirst - cfg.stabilized_need_max) * fraction))
        stabilized = elapsed_recovery >= cfg.recovery_duration_us
        return ContinuousLifeState(
            **(common | {"health": health, "energy": energy, "hunger": hunger, "thirst": thirst,
                         "status": _classify(health, energy, {"hunger": hunger, "thirst": thirst}, cfg)
                         if stabilized else LifeStatus.RECOVERING,
                         "collapse_start_elapsed_us": None if stabilized else state.collapse_start_elapsed_us,
                         "recovery_elapsed_us": 0 if stabilized else elapsed_recovery,
                         "previous_status": state.previous_status,
                         "collapse_count": state.collapse_count,
                         "recovery_origin": None if stabilized else origin})
        )
    if values["health"] <= 0:
        return ContinuousLifeState(
            **(common | {"health": 0.0, "status": LifeStatus.COLLAPSED,
                         "collapse_start_elapsed_us": now, "recovery_elapsed_us": 0,
                         "previous_status": state.status,
                         "collapse_count": state.collapse_count + 1,
                         "recovery_origin": RecoveryOrigin.from_values(values)})
        )
    return ContinuousLifeState(**(common | {"status": _classify(values["health"], values["energy"], values, cfg),
                                      "collapse_start_elapsed_us": None, "recovery_elapsed_us": 0,
                                      "previous_status": state.status,
                                      "collapse_count": state.collapse_count,
                                      "recovery_origin": None}))


def _classify(health: float, energy: float, needs: dict[str, float], cfg: ContinuousLifeConfig) -> LifeStatus:
    if health <= cfg.debilitated_health_threshold or any(
        needs[key] >= cfg.critical_need_threshold for key in ("hunger", "thirst")
    ):
        return LifeStatus.DEBILITATED
    if energy <= cfg.exhausted_energy_threshold:
        return LifeStatus.EXHAUSTED
    return LifeStatus.NORMAL


__all__ = ["ContinuousLifeConfig", "ContinuousLifeState", "LifeStatus", "transition"]
