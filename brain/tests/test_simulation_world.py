import json
from pathlib import Path

from app.perception.sensor import SensorConfig
from app.schemas.contracts import ActionErrorCode, ActionStatus, EnvironmentEvent, ObjectReference, WorldPosition
from app.simulation.models import RealWorldObject
from app.simulation.biology_v2 import BiologyConfigV2
from app.simulation.world import (
    SimulationWorld, create_biological_clearing, create_experimental_clearing,
    create_world_from_3d_manifest,
)
from app.simulation.ecosystem import load_world3d_scenario


def _action(kind: str, parameters: dict | None = None) -> dict:
    action: dict = {"kind": kind}
    if parameters is not None:
        action["parameters"] = parameters
    return action


def _snapshot(world) -> str:
    return world.internal_snapshot().model_dump_json()


def test_default_clearing_has_unique_real_objects_and_required_fields() -> None:
    world = create_experimental_clearing()
    objects = world.internal_snapshot().objects
    ids = [obj.object_id for obj in objects]
    assert len(ids) == len(set(ids))
    assert {"fox-01", "stone-01", "tree-01", "bush-01", "structure-01"} <= set(ids)
    for obj in objects:
        assert obj.position is not None
        assert obj.appearance
        assert obj.physical_properties
        assert obj.hidden_properties
        assert obj.allowed_actions
        assert obj.state is not None
        assert isinstance(obj, RealWorldObject)


def test_observe_can_reorient_sensor_without_moving_the_fox():
    world = create_experimental_clearing(
        sensor=SensorConfig(fov_degrees=90), fox_heading_degrees=-90,
    )
    before = world.perceive()
    assert "stone-01" not in {item.object_ref.object_id for item in before.visible_objects}

    result = world.execute(_action("observe", {"heading_degrees": 0}))

    assert result.status == ActionStatus.SUCCEEDED
    assert result.state is not None
    assert result.state.fox_position == before.fox_position
    assert result.state.fox_heading_degrees == 0
    assert "stone-01" in {item.object_ref.object_id for item in result.state.visible_objects}
    assert result.events[0].data["heading_degrees"] == 0


def test_observe_turn_reveals_nearby_water_without_global_resource_knowledge():
    root = Path(__file__).resolve().parents[2]
    manifest, _ = load_world3d_scenario(root / "godot/data/ecosystem_initial_v1.json")
    manifest = manifest.model_copy(update={
        "environment_id": manifest.environment_id + "-physiology-v2",
    })
    world = create_world_from_3d_manifest(manifest, biology_v2=BiologyConfigV2())
    fox = world._objects["fox-01"]
    fox.position = WorldPosition(x=73.24264068711929, y=-25.24264068711928)
    fox.heading_degrees = -90
    assert "water-river-02" not in {item.object_ref.object_id
                                    for item in world.perceive().visible_objects}

    result = world.execute(_action("observe", {"heading_degrees": -45}))

    assert result.status == ActionStatus.SUCCEEDED
    assert result.state is not None
    assert "water-river-02" in {item.object_ref.object_id
                                 for item in result.state.visible_objects}


def test_world_checkpoint_restores_state_and_rejects_changed_entities() -> None:
    world = create_experimental_clearing()
    world.execute(_action("observe"))
    checkpoint = world.checkpoint_payload()

    restored = create_experimental_clearing()
    restored.restore_checkpoint(checkpoint)
    assert restored.perceive().tick == world.perceive().tick
    assert restored.perceive().fox_position == world.perceive().fox_position
    assert restored.checkpoint_payload()["event_sequence"] == checkpoint["event_sequence"]

    tampered = create_experimental_clearing().checkpoint_payload()
    tampered["objects"][1]["position"]["x"] += 1
    try:
        restored.restore_checkpoint(tampered)
    except ValueError as exc:
        assert "static entity data changed" in str(exc)
    else:
        raise AssertionError("changed entity coordinates must reject checkpoint restore")


def test_world_checkpoint_normalizes_unordered_allowed_actions() -> None:
    world = create_experimental_clearing()
    checkpoint = world.checkpoint_payload()
    for item in checkpoint["objects"]:
        item["allowed_actions"].reverse()
    world.restore_checkpoint(checkpoint)
    assert world.content_fingerprint() == create_experimental_clearing().content_fingerprint()


def test_world_checkpoint_rejects_boolean_version_and_counters() -> None:
    world = create_experimental_clearing()
    checkpoint = world.checkpoint_payload()
    for key in ("version", "tick", "event_sequence"):
        malformed = {**checkpoint, key: True}
        try:
            create_experimental_clearing().restore_checkpoint(malformed)
        except ValueError as exc:
            assert "version, identity, or counters" in str(exc)
        else:
            raise AssertionError(f"boolean {key} must not be accepted as an integer")


def _v2_world(config: BiologyConfigV2 | None = None) -> SimulationWorld:
    historical = create_biological_clearing()
    objects = historical.internal_snapshot().objects
    return SimulationWorld(
        objects, biology_v2=config or BiologyConfigV2(),
        environment_id=f"{historical.environment_id}-physiology-v2",
    )


def test_v1_checkpoint_and_execute_remain_unchanged() -> None:
    world = create_experimental_clearing()
    before = world.perceive().biology
    payload = world.checkpoint_payload()
    assert payload["version"] == 1
    assert "physiology_contract_version" not in payload
    assert "biology_v2_config" not in payload
    world.execute(_action("observe"))
    assert world.perceive().biology == before


def test_v2_execute_waits_for_authoritative_result_and_consumes_event_units() -> None:
    world = _v2_world()
    before = world.perceive().biology
    result = world.execute(_action("observe"))
    assert world.perceive().biology == before
    result.events.append(EnvironmentEvent(
        event_id="authoritative-consumption", tick=world.tick,
        kind="resource.consumed", object_ref=ObjectReference(object_id="bush-01"),
        data={"resource_type": "food", "units_consumed": 2.0},
    ))
    world.apply_authoritative_biology_result(
        result, kind="eat", action_id=str(result.action_id), sequence=1,
        duration_us=2_000_000, distance_m=0,
    )
    after = world.perceive().biology
    assert after["hunger"] < before["hunger"]
    assert result.biological_transition["contract_version"] == 2
    assert result.biological_transition["resource_units_consumed"] == 2.0
    assert result.events[-1].kind == "biology.changed"
    assert result.state.biology == after


def test_v3_authoritative_biology_transition_updates_continuous_posture():
    historical = create_biological_clearing()
    world = SimulationWorld(
        historical.internal_snapshot().objects,
        biology_v2=BiologyConfigV2(),
        environment_id=f"{historical.environment_id}-physiology-v2-continuous-life-v1",
        continuous_life=True,
    )
    result = world.execute(_action("observe"))
    world.apply_authoritative_biology_result(
        result, kind="observe", action_id=str(result.action_id), sequence=1,
        duration_us=1_000_000, distance_m=0,
    )
    assert result.biological_transition["contract_version"] == 2
    assert world.checkpoint_payload()["continuous_life"]["status"] == "NORMAL"


def test_v2_exposes_resource_actions_and_allows_authoritative_rest() -> None:
    world = _v2_world()
    options = world.available_actions()
    assert {item.kind for item in options} >= {"drink", "eat", "rest"}

    observe = world.execute(_action("observe"))
    world.apply_authoritative_biology_result(
        observe, kind="observe", action_id=str(observe.action_id), sequence=1,
        duration_us=1_000_000, distance_m=0,
    )
    rest = world.execute(_action("rest", {"ticks": 1}))
    assert rest.status == ActionStatus.SUCCEEDED
    before = world.perceive().biology["energy"]
    world.apply_authoritative_biology_result(
        rest, kind="rest", action_id=str(rest.action_id), sequence=2,
        duration_us=60_000_000, distance_m=0,
    )
    assert world.perceive().biology["energy"] > before


def test_v2_rejected_result_is_a_biology_and_time_noop() -> None:
    world = _v2_world()
    result = world.execute(_action("observe"))
    result.status = ActionStatus.REJECTED
    before = (world.perceive().biology, world.tick, len(world.event_log))
    world.apply_authoritative_biology_result(
        result, kind="observe", action_id=str(result.action_id), sequence=1,
        duration_us=5_000_000, distance_m=4,
    )
    assert (world.perceive().biology, world.tick, len(world.event_log)) == before


def test_v2_checkpoint_round_trip_and_rejects_other_physiology_model() -> None:
    world = _v2_world()
    result = world.execute(_action("observe"))
    world.apply_authoritative_biology_result(
        result, kind="observe", action_id=str(result.action_id), sequence=1,
        duration_us=1_000_000, distance_m=0,
    )
    checkpoint = world.checkpoint_payload()
    assert checkpoint["version"] == 2
    assert checkpoint["physiology_contract_version"] == 2
    restored = _v2_world()
    restored.restore_checkpoint(checkpoint)
    assert restored.checkpoint_payload()["biology"] == checkpoint["biology"]
    assert restored.tick == world.tick
    try:
        create_experimental_clearing().restore_checkpoint(checkpoint)
    except ValueError:
        pass
    else:
        raise AssertionError("v1 world must reject a v2 checkpoint")
    try:
        world.restore_checkpoint(create_experimental_clearing().checkpoint_payload())
    except ValueError:
        pass
    else:
        raise AssertionError("v2 world must reject a v1 checkpoint")


def test_world_rejects_both_physiology_models() -> None:
    objects = create_experimental_clearing().internal_snapshot().objects
    from app.simulation.biology import BiologyConfig
    try:
        SimulationWorld(objects, biology=BiologyConfig(), biology_v2=BiologyConfigV2())
    except ValueError as exc:
        assert "cannot be configured together" in str(exc)
    else:
        raise AssertionError("v1 and v2 must be mutually exclusive")


def test_perception_includes_objects_in_fov_and_excludes_building_behind_fox() -> None:
    state = create_experimental_clearing().perceive()
    visible_ids = {item.object_ref.object_id for item in state.visible_objects}
    assert {"stone-01", "tree-01", "bush-01"} <= visible_ids
    assert "structure-01" not in visible_ids


def test_perception_respects_maximum_distance() -> None:
    world = create_experimental_clearing(sensor=SensorConfig(max_distance_m=2.0))
    assert world.perceive().visible_objects == []


def test_sensor_heading_and_field_of_view_are_configurable() -> None:
    world = create_experimental_clearing(
        sensor=SensorConfig(fov_degrees=90), fox_heading_degrees=180
    )
    visible_ids = {item.object_ref.object_id for item in world.perceive().visible_objects}
    assert "structure-01" in visible_ids
    assert "stone-01" not in visible_ids


def test_visible_obstacle_occludes_objects_behind_it() -> None:
    world = create_experimental_clearing(
        object_positions={
            "tree-01": WorldPosition(x=2, y=0),
            "stone-01": WorldPosition(x=4, y=0),
        }
    )
    visible_ids = {item.object_ref.object_id for item in world.perceive().visible_objects}
    assert "tree-01" in visible_ids
    assert "stone-01" not in visible_ids


def test_observation_does_not_expose_hidden_names_or_properties() -> None:
    world = create_experimental_clearing()
    state_json = world.perceive().model_dump_json()
    assert "hidden_properties" not in state_json
    assert "physical_properties" not in state_json
    assert "true_name" not in state_json
    assert "basalto" not in state_json
    assert "pinheiro" not in state_json
    assert "structure-01" not in state_json


def test_observe_action_returns_current_perceptible_state() -> None:
    world = create_experimental_clearing()
    result = world.execute(_action("observe"))
    assert result.status == ActionStatus.SUCCEEDED
    assert result.state is not None
    assert result.state.tick == 1
    assert {item.object_ref.object_id for item in result.state.visible_objects} >= {
        "stone-01",
        "tree-01",
        "bush-01",
    }


def test_observe_action_cannot_target_an_object_outside_fov() -> None:
    world = create_experimental_clearing()
    before = _snapshot(world)
    result = world.execute(
        _action("observe", {"target": {"object_id": "structure-01"}})
    )
    assert result.status == ActionStatus.REJECTED
    assert result.error_code == ActionErrorCode.NOT_VISIBLE
    assert _snapshot(world) == before


def test_inspect_in_reach_reveals_only_environment_defined_first_stage() -> None:
    world = create_experimental_clearing(fox_position=WorldPosition(x=2, y=0))
    result = world.execute(
        _action("inspect", {"target": {"object_id": "stone-01"}})
    )
    assert result.status == ActionStatus.SUCCEEDED
    assert len(result.discoveries) == 1
    assert result.discoveries[0].property.property_key == "composition"
    assert result.discoveries[0].property.value == "basalto"
    assert len(world.discovery_log) == 1
    assert result.state is not None
    observed_stone = next(
        obj for obj in result.state.visible_objects if obj.object_ref.object_id == "stone-01"
    )
    assert [p.property_key for p in observed_stone.discovered_properties] == ["composition"]


def test_inspect_out_of_reach_is_rejected_without_mutating_world() -> None:
    world = create_experimental_clearing()
    before = _snapshot(world)
    result = world.execute(_action("inspect", {"target": {"object_id": "stone-01"}}))
    assert result.status == ActionStatus.REJECTED
    assert result.error_code == ActionErrorCode.OUT_OF_REACH
    assert _snapshot(world) == before


def test_invalid_inspect_target_is_rejected_without_mutating_world() -> None:
    world = create_experimental_clearing()
    before = _snapshot(world)
    result = world.execute(_action("inspect", {"target": {"object_id": "missing"}}))
    assert result.status == ActionStatus.REJECTED
    assert result.error_code == ActionErrorCode.OBJECT_NOT_FOUND
    assert _snapshot(world) == before


def test_approach_visible_object_updates_pose_and_returns_structured_state() -> None:
    world = create_experimental_clearing()
    result = world.execute(_action("approach", {"target": {"object_id": "tree-01"}}))
    assert result.status == ActionStatus.SUCCEEDED
    assert result.state is not None
    assert result.events[0].kind == "approach"
    assert world.tick == 1
    fox = next(obj for obj in world.internal_snapshot().objects if obj.object_id == "fox-01")
    assert fox.position != WorldPosition(x=0, y=0)
    assert result.state.fox_position == fox.position


def test_approach_through_obstacle_is_blocked_and_atomic() -> None:
    world = create_experimental_clearing(
        object_positions={"tree-01": WorldPosition(x=6, y=0)}
    )
    before = _snapshot(world)
    result = world.execute(_action("approach", {"target": {"object_id": "tree-01"}}))
    assert result.status == ActionStatus.REJECTED
    assert result.error_code == ActionErrorCode.BLOCKED
    assert _snapshot(world) == before


def test_unknown_action_is_rejected_without_mutating_world() -> None:
    world = create_experimental_clearing()
    before = _snapshot(world)
    result = world.execute(_action("fly", {"speed": 10}))
    assert result.status == ActionStatus.REJECTED
    assert result.error_code == ActionErrorCode.UNKNOWN_ACTION
    assert _snapshot(world) == before


def test_invalid_action_parameters_are_rejected_without_mutating_world() -> None:
    world = create_experimental_clearing()
    before = _snapshot(world)
    result = world.execute(_action("wait", {"ticks": 0}))
    assert result.status == ActionStatus.REJECTED
    assert result.error_code == ActionErrorCode.INVALID_PARAMETERS
    assert _snapshot(world) == before


def test_successful_inspections_reveal_properties_progressively() -> None:
    world = create_experimental_clearing(fox_position=WorldPosition(x=2, y=0))
    first = world.execute(_action("inspect", {"target": {"object_id": "stone-01"}}))
    second = world.execute(_action("inspect", {"target": {"object_id": "stone-01"}}))
    assert [item.property.property_key for item in first.discoveries] == ["composition"]
    assert [item.property.property_key for item in second.discoveries] == ["mass"]
    assert len(world.discovery_log) == 2
    state = world.perceive()
    stone = next(obj for obj in state.visible_objects if obj.object_ref.object_id == "stone-01")
    assert {item.property_key for item in stone.discovered_properties} == {"composition", "mass"}


def test_wait_advances_time_and_records_environment_event() -> None:
    world = create_experimental_clearing()
    result = world.execute(_action("wait", {"ticks": 3}))
    assert result.status == ActionStatus.SUCCEEDED
    assert world.tick == 3
    assert result.events[0].kind == "wait"
    assert result.events[0].tick == 3
    assert result.events[0].data["ticks"] == 3


def test_perception_matches_real_apparent_facts_without_leaking_truth() -> None:
    world = create_experimental_clearing()
    real_objects = {obj.object_id: obj for obj in world.internal_snapshot().objects}
    state = world.perceive()
    perceptible_json = json.loads(state.model_dump_json())
    for perceived in state.visible_objects:
        real = real_objects[perceived.object_ref.object_id]
        assert perceived.appearance == real.appearance
        assert perceived.apparent_properties == real.apparent_properties
        assert perceived.apparent_state == real.apparent_state
        assert perceived.object_ref.object_id != real.true_name
        assert "hidden_properties" not in perceptible_json["visible_objects"][0]
    assert all(obj.object_ref.object_id != "structure-01" for obj in state.visible_objects)


def test_available_actions_are_perceptual_read_only_and_explain_reach() -> None:
    world = create_experimental_clearing()
    before = _snapshot(world)
    options = world.available_actions()
    after = _snapshot(world)
    by_key = {(item.kind, item.target.object_id if item.target else None): item for item in options}

    assert by_key[("inspect", "stone-01")].available is False
    assert by_key[("inspect", "stone-01")].reason_code == ActionErrorCode.OUT_OF_REACH
    assert by_key[("inspect", "stone-01")].distance_m == 3
    assert by_key[("inspect", "stone-01")].required_reach_m == 1.5
    assert by_key[("approach", "stone-01")].available is True
    assert by_key[("wait", None)].available is True
    assert ("inspect", "structure-01") not in by_key
    assert before == after

    serialized = json.dumps([item.model_dump(mode="json") for item in options])
    assert "basalto" not in serialized
    assert "pinheiro" not in serialized
    assert "hidden_properties" not in serialized
    assert "physical_properties" not in serialized


def test_approach_availability_matches_executor_blockage_without_mutation() -> None:
    world = create_experimental_clearing(
        object_positions={"tree-01": WorldPosition(x=6, y=0)}
    )
    before = _snapshot(world)
    option = next(
        item for item in world.available_actions()
        if item.kind == "approach" and item.target and item.target.object_id == "tree-01"
    )
    assert option.available is False
    assert option.reason_code == ActionErrorCode.BLOCKED
    assert _snapshot(world) == before
