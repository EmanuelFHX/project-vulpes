from app.planning.grid_navigation import find_grid_route
from app.schemas.contracts import WorldPosition
from app.simulation.world3d import World3DManifest


def _manifest(mask=None, heights=None, *, max_step=10, obstacles=None):
    heights = heights or [[0.0] * 5 for _ in range(4)]
    return World3DManifest.model_validate({
        "schema_version": 1,
        "environment_id": "grid-route-fixture",
        "coordinate_system": "godot_xz_to_python_xy_v2",
        "bounds": {"min_x": -2, "max_x": 2, "min_z": -1, "max_z": 2},
        "height_grid": {
            "origin_x": -2, "origin_z": -1, "spacing_m": 1,
            "heights": heights,
            "walkable_mask": mask if mask is not None else [[True] * 5 for _ in range(4)],
        },
        "max_step_height_m": max_step,
        "max_slope_degrees": 89,
        "obstacles": obstacles or [],
    })


def test_route_uses_python_xy_grid_and_preserves_endpoints_and_manifest():
    manifest = _manifest(obstacles=[{"obstacle_id": "rock", "x": 0, "z": 0, "radius_m": 0.65}])
    original = manifest.model_dump()
    start, goal = WorldPosition(x=-1.6, y=0.7), WorldPosition(x=1.4, y=-0.6)
    route = find_grid_route(manifest, start, goal)
    assert route is not None
    assert route[0] == start and route[-1] == goal
    assert all(manifest.segment_is_walkable(a, b, 0.25) for a, b in zip(route, route[1:]))
    assert any(point.x == round(point.x) and point.y == round(point.y) for point in route[1:-1])
    assert manifest.model_dump() == original


def test_route_goes_around_barrier_and_returns_none_for_disconnected_component():
    mask = [[True] * 5 for _ in range(4)]
    for row in range(4):
        mask[row][2] = False
    manifest = _manifest(mask)
    # Open a single passage at the far edge for the barrier route.
    manifest.height_grid.walkable_mask[0][2] = True
    route = find_grid_route(manifest, WorldPosition(x=-1, y=0), WorldPosition(x=1, y=0), 0)
    assert route is not None
    assert any(point.y > 0.5 for point in route)
    manifest.height_grid.walkable_mask[0][2] = False
    assert find_grid_route(manifest, WorldPosition(x=-1, y=0), WorldPosition(x=1, y=0), 0) is None


def test_diagonal_cannot_cut_corner_between_blocked_cardinal_samples():
    mask = [[True] * 5 for _ in range(4)]
    mask[1][3] = False
    mask[0][2] = False
    manifest = _manifest(mask)
    # The blocked samples touch diagonally; a direct edge would pass between them.
    start, goal = WorldPosition(x=0, y=0), WorldPosition(x=1, y=1)
    route = find_grid_route(manifest, start, goal, 0)
    assert route is not None
    assert all(not (abs(b.x - a.x) == 1 and abs(b.y - a.y) == 1)
               or all(manifest.segment_is_walkable(a, side, 0) and manifest.segment_is_walkable(side, b, 0)
                      for side in (WorldPosition(x=b.x, y=a.y), WorldPosition(x=a.x, y=b.y)))
               for a, b in zip(route, route[1:]))


def test_height_step_limits_and_obstacles_are_respected():
    heights = [[0.0] * 5 for _ in range(4)]
    for row in heights:
        row[2] = 2
    manifest = _manifest(heights=heights, max_step=0.4)
    assert find_grid_route(manifest, WorldPosition(x=-1, y=0), WorldPosition(x=1, y=0), 0) is None
    obstacle = {"obstacle_id": "block", "x": 0, "z": 1, "radius_m": 0.7}
    around = _manifest(obstacles=[obstacle])
    assert find_grid_route(around, WorldPosition(x=-1, y=0), WorldPosition(x=1, y=0), 0) is not None


def test_invalid_endpoints_out_of_bounds_and_round_trip():
    manifest = _manifest()
    start, goal = WorldPosition(x=-1, y=0), WorldPosition(x=1, y=0)
    route = find_grid_route(manifest, start, goal, 0)
    assert route is not None
    reverse = find_grid_route(manifest, goal, start, 0)
    assert reverse == list(reversed(route))
    assert find_grid_route(manifest, WorldPosition(x=3, y=0), goal, 0) is None
    manifest.height_grid.walkable_mask[1][1] = False
    assert find_grid_route(manifest, start, goal, 0) is None
