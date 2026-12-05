import pytest
from pathlib import Path

from app.schemas.contracts import WorldPosition
from app.simulation.biology_v2 import BiologyConfigV2
from app.simulation.world import create_world_from_3d_manifest
from app.simulation.world3d import Point3, World3DManifest, load_world3d_manifest


def _manifest(coordinate_system="godot_xz_to_python_xy_v2", environment_id="custom-fixture"):
    return World3DManifest.model_validate({
        "schema_version": 1,
        "environment_id": environment_id,
        "coordinate_system": coordinate_system,
        "bounds": {"min_x": -2, "max_x": 3, "min_z": -1, "max_z": 2},
        "height_grid": {
            "origin_x": -2, "origin_z": -1, "spacing_m": 1,
            "heights": [[row * 10 + col for col in range(6)] for row in range(4)],
            "walkable_mask": [[True] * 6 for _ in range(4)],
        },
        "max_step_height_m": 10,
        "max_slope_degrees": 89,
        "walkable_regions": [[
            {"x": -1, "y": 0, "z": -0.5}, {"x": 2, "y": 0, "z": -0.5},
            {"x": 2, "y": 0, "z": 1.5}, {"x": -1, "y": 0, "z": 1.5},
        ]],
        "obstacles": [{"obstacle_id": "rock", "x": 1, "z": 1.5, "radius_m": 0.4}],
        "objects": [{"object_id": "water", "kind": "water", "position": {"x": 2, "y": 7, "z": 1}}],
        "fox_spawn_markers": [{"x": 0, "y": 12, "z": 0}],
    })


def test_v2_converts_cardinal_quadrants_and_round_trips() -> None:
    manifest = _manifest()
    for x, y in ((0, 4), (4, 0), (0, -4), (-4, 0), (3, 2), (-3, 2), (-3, -2), (3, -2)):
        godot = Point3(x=x, y=9, z=-y)
        converted = manifest.python_position(godot)
        assert converted == WorldPosition(x=x, y=y)
        assert manifest._python_y(manifest._godot_z(converted.y)) == converted.y
        assert godot.y == 9


def test_v2_keeps_native_grid_order_and_converts_height_mask_and_bounds() -> None:
    manifest = _manifest()
    assert manifest.height_grid.heights[2][2] == 22
    assert manifest.height_at(0, -1) == 22  # Python y=-1 is native Godot z=+1.
    assert manifest.contains_walkable(0, -1)
    manifest.height_grid.walkable_mask[2][2] = False
    assert not manifest.contains_walkable(0, -1)
    world = create_world_from_3d_manifest(_manifest())
    assert (world._bounds.min_y, world._bounds.max_y) == (-2, 1)
    assert world.internal_snapshot().objects[0].position == WorldPosition(x=0, y=0)
    assert world.internal_snapshot().objects[1].position == WorldPosition(x=2, y=-1)


def test_v2_converts_spawn_regions_obstacles_and_segments() -> None:
    manifest = _manifest()
    assert manifest.python_position(manifest.fox_spawn_markers[0]) == WorldPosition(x=0, y=0)
    assert manifest.contains_walkable(0, -1)
    assert not manifest.contains_walkable(0, 1.5)
    assert not manifest.segment_is_walkable(
        WorldPosition(x=0, y=-1.5), WorldPosition(x=2, y=-1.5), 0
    )  # Native obstacle (1, 1.5) is at Python (1, -1.5).
    assert manifest.segment_is_walkable(
        WorldPosition(x=-1, y=0), WorldPosition(x=0, y=0), 0
    )


def test_v1_preserves_identity_mapping_and_bounds() -> None:
    manifest = _manifest("godot_xz_to_python_xy_v1", "legacy-fixture")
    assert manifest.python_position(Point3(x=4, y=8, z=-3)) == WorldPosition(x=4, y=-3)
    assert manifest.height_at(0, 2) == 32
    world = create_world_from_3d_manifest(manifest)
    assert (world._bounds.min_y, world._bounds.max_y) == (-1, 2)


def test_manifest_factory_accepts_optional_v2_physiology() -> None:
    world = create_world_from_3d_manifest(_manifest(), biology_v2=BiologyConfigV2())
    assert world.perceive().biology["version"] == 2
    assert world.perceive().biology["levels"] == {
        "health": 100, "energy": 100, "hunger": 20, "thirst": 25,
    }


def test_unknown_convention_and_mismatched_official_ids_are_rejected() -> None:
    with pytest.raises(ValueError, match="coordinate_system"):
        _manifest("godot_xz_to_python_xy_v3")
    with pytest.raises(ValueError, match="environment_id"):
        _manifest("godot_xz_to_python_xy_v1", "rap-world-001-geography-v2")
    assert _manifest(environment_id="custom-fixture").environment_id == "custom-fixture"


def test_official_v2_manifest_preserves_native_grid_and_reflects_queries_once() -> None:
    root = Path(__file__).resolve().parents[2]
    v1 = load_world3d_manifest(root / "godot/data/world3d_vulpes.json")
    v2 = load_world3d_manifest(root / "godot/data/world3d_vulpes_v2.json")
    assert v1.coordinate_system == "godot_xz_to_python_xy_v1"
    assert v1.environment_id == "rap-world-001-geography-v1"
    assert v2.coordinate_system == "godot_xz_to_python_xy_v2"
    assert v2.environment_id == "rap-world-001-geography-v2"
    assert v1.python_position(Point3(x=13, y=4, z=-21)).y == -21
    world = create_world_from_3d_manifest(v2)
    assert world.environment_id == v2.environment_id
    assert (world._bounds.min_x, world._bounds.max_x, world._bounds.min_y, world._bounds.max_y) == (-125, 125, -125, 125)
    assert world.internal_snapshot().objects[0].position == WorldPosition(x=0, y=0)
    for old_row, new_row in zip(v1.height_grid.heights, v2.height_grid.heights, strict=True):
        assert all(abs(old - new) < 1e-12 for old, new in zip(old_row, new_row, strict=True))
    assert v1.height_grid.walkable_mask == v2.height_grid.walkable_mask
    for row in range(251):
        godot_z = v1.height_grid.origin_z + row * v1.height_grid.spacing_m
        python_y = -godot_z
        for col in range(251):
            x = v1.height_grid.origin_x + col * v1.height_grid.spacing_m
            assert v2.height_at(x, python_y) == v2.height_grid.heights[row][col]
            if not v2.height_grid.walkable_mask[row][col]:
                assert not v2.contains_walkable(x, python_y)
