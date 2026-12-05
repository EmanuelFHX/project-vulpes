import json

from app.experiments.rap_world_009f_mock_app import _prompt_audit, scripted_world3d_outcomes


def test_009f_profiles_are_finite_and_use_existing_actions(monkeypatch):
    expected = {
        "water": ["approach", "drink", "observe"],
        "water-river-02": ["approach", "drink", "observe"],
        "water-lake-01": ["approach", "drink", "observe"],
        "food": ["eat", "observe", "wait"],
        "food-exhaust": ["eat"] * 6,
        "water-exhaust": ["drink"] * 9,
        "inspect": ["inspect", "observe", "wait"],
        "inspect-rejected": ["inspect", "observe", "wait"],
        "wait-rest": ["approach", "wait", "rest"],
        "structure-inspect": ["observe", "inspect", "observe"],
    }
    for profile, action_kinds in expected.items():
        monkeypatch.setenv("RAPOSA_009F_ACTION_PROFILE", profile)
        outcomes = scripted_world3d_outcomes("ignored-by-these-profiles")
        assert len(outcomes) == len(action_kinds) <= 9
        assert [json.loads(item.final_response)["action"]["kind"]
                for item in outcomes] == action_kinds


def test_009f_profile_rejects_unknown_values(monkeypatch):
    monkeypatch.setenv("RAPOSA_009F_ACTION_PROFILE", "unbounded")
    try:
        scripted_world3d_outcomes("water-river-01")
    except ValueError as error:
        assert "Unknown" in str(error)
    else:
        raise AssertionError("unknown mock profile was accepted")


def test_009f_prompt_audit_detects_only_ids_in_cognitive_context():
    prompt = 'instruction\nCONTEXTO:\n{"perception":{"visible_objects":[{"object_ref":{"object_id":"rock-01"}}]}}'
    audit = _prompt_audit(prompt, 0, {"rock-01", "rock-02"})
    assert audit["parsed"] is True
    assert audit["entity_ids_referenced_in_context"] == ["rock-01"]
    assert audit["operator_entity_ids_present_in_prompt"] == ["rock-01"]
    assert audit["unperceived_operator_ids_in_prompt"] == []
    assert audit["functional_inventory_key_present"] is False
