from __future__ import annotations

import pytest

from app.behavior.profile import (
    BEHAVIOR_CONFIG,
    TRAITS,
    BehaviorEvidence,
    BehaviorProfile,
    apply_evidence,
    neutral_profile,
)


def evidence(identity: str, trait="curiosity", direction=1, *, eligible=True):
    return BehaviorEvidence(
        experience_id=identity, trait=trait, direction=direction,
        rationale="authoritative outcome", tick=1, eligible=eligible,
    )


def test_new_profile_starts_neutral_with_all_traits():
    profile = neutral_profile()
    assert set(profile.values) == set(TRAITS)
    assert profile.compact() == {trait: 50 for trait in TRAITS}
    assert profile.evidence_counts == {}


def test_one_common_experience_does_not_change_profile_and_second_changes_gradually():
    profile = neutral_profile()
    assert apply_evidence(profile, evidence("cycle-1")) is None
    change = apply_evidence(profile, evidence("cycle-2"))
    assert change == {
        "trait": "curiosity", "before": 50.0, "after": 51.0,
        "experience_id": "cycle-2", "tick": 1,
        "rationale": "authoritative outcome", "evidence_count": 2,
    }
    assert profile.values["curiosity"] == 51


def test_ineligible_technical_or_invalid_experience_has_no_effect():
    profile = neutral_profile()
    assert apply_evidence(profile, evidence("provider-error", eligible=False)) is None
    assert profile.compact() == {trait: 50 for trait in TRAITS}
    assert profile.evidence_counts == {}


def test_contradictory_independent_evidence_can_gradually_revise_trait():
    profile = neutral_profile()
    apply_evidence(profile, evidence("positive-1"))
    apply_evidence(profile, evidence("positive-2"))
    apply_evidence(profile, evidence("counter-1", direction=-1))
    revision = apply_evidence(profile, evidence("counter-2", direction=-1))
    assert revision is not None and revision["before"] == 51 and revision["after"] == 50


def test_repeated_support_is_saturated_at_configured_bounds():
    config = type(BEHAVIOR_CONFIG)(
        initial_value=99, minimum=0, maximum=100, evidence_per_step=1,
        max_change_per_experience=5,
    )
    profile = neutral_profile(config)
    profile.values["curiosity"] = 99
    assert apply_evidence(profile, evidence("high-1"), config=config) is not None
    assert profile.values["curiosity"] == 100
    assert apply_evidence(profile, evidence("high-2"), config=config) is None


def test_long_reinforcement_cannot_drive_a_trait_far_from_neutral():
    profile = neutral_profile()
    for index in range(1000):
        apply_evidence(profile, evidence(f"repeat-{index}"))
    assert profile.values["curiosity"] == 65


def test_invalid_values_are_rejected():
    profile = neutral_profile()
    profile.values["caution"] = 101
    with pytest.raises(ValueError):
        profile.validate()


def test_compact_context_profile_is_small_and_json_compatible():
    import json

    profile = neutral_profile()
    compact = profile.compact()
    assert len(json.dumps(compact, separators=(",", ":"))) < 160
    assert json.loads(json.dumps(compact)) == compact
