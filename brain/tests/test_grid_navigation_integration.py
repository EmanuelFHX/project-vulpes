from app.perception.sensor import SensorConfig
from app.schemas.contracts import WorldPosition
from app.simulation.models import RealWorldObject, WorldBounds
from app.simulation.world import SimulationWorld, create_experimental_clearing
from app.simulation.world3d import World3DManifest


def test_approach_uses_safe_grid_detour_when_direct_step_hits_manifest_obstacle():
    manifest = World3DManifest.model_validate({
        "schema_version": 1,
        "environment_id": "approach-detour-fixture",
        "coordinate_system": "godot_xz_to_python_xy_v2",
        "bounds": {"min_x": -5, "max_x": 5, "min_z": -5, "max_z": 5},
        "height_grid": {
            "origin_x": -5, "origin_z": -5, "spacing_m": 1,
            "heights": [[0.0] * 11 for _ in range(11)],
            "walkable_mask": [[True] * 11 for _ in range(11)],
        },
        "max_slope_degrees": 89,
        "obstacles": [{"obstacle_id": "boulder", "x": 0, "z": 0, "radius_m": 0.65}],
    })
    source = create_experimental_clearing()
    fox, stone = source.internal_snapshot().objects[:2]
    fox = fox.model_copy(update={"position": WorldPosition(x=-2, y=0), "heading_degrees": 0})
    stone = stone.model_copy(update={
        "position": WorldPosition(x=2, y=0), "interaction_position": None,
        "collision_radius_m": 0.2, "blocks_movement": False,
    })
    world = SimulationWorld(
        [fox, stone], sensor=SensorConfig(max_distance_m=10, fov_degrees=360),
        bounds=WorldBounds(min_x=-5, max_x=5, min_y=-5, max_y=5),
        environment_id=manifest.environment_id, spatial_manifest=manifest,
    )

    result = world.execute({"kind": "approach", "parameters": {"target": {"object_id": "stone-01"}}})

    assert result.status.value == "succeeded"
    destination = result.state.fox_position
    assert -2.0 <= destination.x < 0
    assert abs(destination.y) >= 0.25
    assert world._path_is_clear(WorldPosition(x=-2, y=0), destination, stone)


def test_exploration_avoids_a_recently_observed_frontier():
    world = create_experimental_clearing(
        sensor=SensorConfig(max_distance_m=8, fov_degrees=360),
    )
    fox = world._objects["fox-01"]
    fox.position = WorldPosition(x=0, y=0)
    fox.heading_degrees = 0
    revisited = [WorldPosition(x=16, y=0)] * 3

    waypoint = world.exploration_waypoints(revisited)[0]

    assert waypoint != WorldPosition(x=3, y=0)
    assert 0 < ((waypoint.x ** 2 + waypoint.y ** 2) ** 0.5) <= world.navigation_step_m + 1e-6
    assert world._path_is_clear(fox.position, waypoint, None)


def test_remembered_approach_executes_astar_detour_instead_of_crossing_obstacle():
    manifest = World3DManifest.model_validate({
        "schema_version": 1, "environment_id": "remembered-detour-fixture",
        "coordinate_system": "godot_xz_to_python_xy_v2",
        "bounds": {"min_x": -5, "max_x": 5, "min_z": -5, "max_z": 5},
        "height_grid": {"origin_x": -5, "origin_z": -5, "spacing_m": 1,
                        "heights": [[0.0] * 11 for _ in range(11)],
                        "walkable_mask": [[True] * 11 for _ in range(11)]},
        "max_slope_degrees": 89,
        "obstacles": [{"obstacle_id": "boulder", "x": 0, "z": 0, "radius_m": 0.65}],
    })
    original = create_experimental_clearing().internal_snapshot().objects
    fox = original[0].model_copy(update={
        "position": WorldPosition(x=-1.5, y=0), "heading_degrees": 0,
    })
    stone = original[1].model_copy(update={
        "position": WorldPosition(x=3, y=0), "interaction_position": None,
        "collision_radius_m": 0, "blocks_movement": False,
    })
    world = SimulationWorld(
        [fox, stone], sensor=SensorConfig(max_distance_m=10, fov_degrees=360),
        bounds=WorldBounds(min_x=-5, max_x=5, min_y=-5, max_y=5),
        environment_id=manifest.environment_id, spatial_manifest=manifest,
    )
    remembered = WorldPosition(x=3, y=0)
    waypoint = world.remembered_approach_waypoint(fox.position, remembered)
    assert waypoint is not None
    assert not world._path_is_clear(fox.position, waypoint, None)

    result = world.execute({
        "kind": "approach",
        "parameters": {"position": waypoint.model_dump(), "memory_object_id": "stone-01"},
    }, known_destinations={"stone-01": remembered})

    assert result.status.value == "succeeded"
    assert result.state is not None
    assert result.state.fox_position != waypoint
    assert world._path_is_clear(fox.position, result.state.fox_position, None)


def test_exploration_diagonal_step_is_not_rejected_for_float_rounding():
    world = create_experimental_clearing()
    diagonal = next(point for point in world.exploration_waypoints()
                    if point.x != 0 and point.y != 0)

    result = world.execute({"kind": "approach", "parameters": {"position": diagonal.model_dump()}})

    assert result.status.value == "succeeded"


def test_exploration_only_offers_steps_inside_current_field_of_view():
    world = create_experimental_clearing(sensor=SensorConfig(max_distance_m=8, fov_degrees=120))
    fox = world._objects["fox-01"]
    fox.position = WorldPosition(x=0, y=0)
    fox.heading_degrees = 0

    waypoints = world.exploration_waypoints()

    assert waypoints
    assert all(world._is_visible(point, None) for point in waypoints)
    result = world.execute({
        "kind": "approach", "parameters": {"position": waypoints[0].model_dump()},
    })
    assert result.status.value == "succeeded"


def test_exploration_waypoints_disappear_when_physiology_forbids_exertion():
    world = create_experimental_clearing()
    fox = world._objects["fox-01"]
    fox.allowed_actions = frozenset({*fox.allowed_actions, "rest"})
    from app.simulation.biology_v2 import BiologyStateV2
    world._biology_v2 = BiologyStateV2(energy=0)

    assert not world.can_exert
    assert world.exploration_waypoints() == []
    assert any(option.kind == "rest" and option.available for option in world.available_actions())
