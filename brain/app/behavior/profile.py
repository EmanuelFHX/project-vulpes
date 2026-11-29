"""Deterministic, bounded adaptation of computational behavior tendencies.

These values are engineering parameters, not validated psychological traits.
Only callers that have verified a durable authoritative experience should
construct eligible evidence for this module.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


Trait = Literal["curiosity", "caution", "persistence", "familiarity", "flexibility"]
Direction = Literal[-1, 1]


@dataclass(frozen=True, slots=True)
class BehaviorConfig:
    initial_value: float = 50.0
    minimum: float = 0.0
    maximum: float = 100.0
    evidence_per_step: int = 2
    max_change_per_experience: float = 1.0
    max_total_deviation: float = 15.0

    def validate(self) -> None:
        if (not self.minimum <= self.initial_value <= self.maximum
                or self.minimum >= self.maximum or self.evidence_per_step < 1
                or self.max_change_per_experience <= 0 or self.max_total_deviation < 0):
            raise ValueError("Invalid behavior adaptation configuration.")


BEHAVIOR_CONFIG = BehaviorConfig()
TRAITS: tuple[Trait, ...] = (
    "curiosity", "caution", "persistence", "familiarity", "flexibility",
)


@dataclass(frozen=True, slots=True)
class BehaviorEvidence:
    """A compact, deterministic signal derived from a committed experience."""

    experience_id: str
    trait: Trait
    direction: Direction
    rationale: str
    tick: int
    eligible: bool = True


@dataclass(slots=True)
class BehaviorProfile:
    values: dict[Trait, float] = field(default_factory=lambda: {
        trait: BEHAVIOR_CONFIG.initial_value for trait in TRAITS
    })
    evidence_counts: dict[str, int] = field(default_factory=dict)

    def validate(self, config: BehaviorConfig = BEHAVIOR_CONFIG) -> None:
        if set(self.values) != set(TRAITS):
            raise ValueError("Behavior profile must contain exactly the configured traits.")
        for trait, value in self.values.items():
            if not isinstance(value, (int, float)) or not config.minimum <= value <= config.maximum:
                raise ValueError(f"Invalid value for behavior trait {trait}.")
        if any(not isinstance(count, int) or count < 0 for count in self.evidence_counts.values()):
            raise ValueError("Behavior evidence counts must be non-negative integers.")

    def compact(self) -> dict[str, int]:
        """A stable, small representation for cognitive context and snapshots."""
        self.validate()
        return {trait: round(self.values[trait]) for trait in TRAITS}


def neutral_profile(config: BehaviorConfig = BEHAVIOR_CONFIG) -> BehaviorProfile:
    config.validate()
    profile = BehaviorProfile(values={trait: config.initial_value for trait in TRAITS})
    profile.validate(config)
    return profile


def apply_evidence(
    profile: BehaviorProfile,
    evidence: BehaviorEvidence,
    *,
    config: BehaviorConfig = BEHAVIOR_CONFIG,
) -> dict[str, object] | None:
    """Accumulate independent evidence and make at most a one-point change.

    The profile is mutated only after two eligible experiences agree. The
    caller owns durable idempotency for experience_id; evidence_counts are
    also persisted to retain the threshold across sessions.
    """
    profile.validate(config)
    config.validate()
    if evidence.trait not in TRAITS or evidence.direction not in (-1, 1):
        raise ValueError("Behavior evidence contains an unknown trait or direction.")
    if not evidence.eligible:
        return None
    if not evidence.experience_id.strip() or evidence.tick < 0 or not evidence.rationale.strip():
        raise ValueError("Eligible behavior evidence requires provenance and rationale.")
    key = f"{evidence.trait}:{evidence.direction:+d}"
    count = profile.evidence_counts.get(key, 0) + 1
    profile.evidence_counts[key] = count
    if count % config.evidence_per_step:
        return None

    before = profile.values[evidence.trait]
    delta = evidence.direction * config.max_change_per_experience
    lower = max(config.minimum, config.initial_value - config.max_total_deviation)
    upper = min(config.maximum, config.initial_value + config.max_total_deviation)
    after = min(upper, max(lower, before + delta))
    if after == before:
        return None
    profile.values[evidence.trait] = after
    return {
        "trait": evidence.trait,
        "before": before,
        "after": after,
        "experience_id": evidence.experience_id,
        "tick": evidence.tick,
        "rationale": evidence.rationale,
        "evidence_count": count,
    }
