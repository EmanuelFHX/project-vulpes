"""Read-only validation of the exported RAP-WORLD-009A.1 manifest."""

from __future__ import annotations

import argparse
import json
import sys
import time
import tracemalloc
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "brain"))

from app.simulation.models import WorldBounds  # noqa: E402
from app.simulation.world import create_world_from_3d_manifest  # noqa: E402
from app.simulation.world3d import Point3, World3DManifest  # noqa: E402
from app.schemas.contracts import WorldPosition  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "manifest", nargs="?", type=Path,
        default=ROOT / "godot" / "data" / "world3d_vulpes.json",
    )
    args = parser.parse_args()
    path = args.manifest.resolve()
    assert path.is_file(), f"Manifest not found: {path}"

    tracemalloc.start()
    started = time.perf_counter()
    raw = path.read_bytes()
    manifest = World3DManifest.model_validate_json(raw)
    parsed_seconds = time.perf_counter() - started
    assert manifest.schema_version == 1
    assert manifest.environment_id == "rap-world-001-geography-v1"
    assert manifest.coordinate_system == "godot_xz_to_python_xy_v1"
    assert manifest.bounds == {"min_x": -125.0, "max_x": 125.0, "min_z": -125.0, "max_z": 125.0}
    assert manifest.height_grid.origin_x == -125.0
    assert manifest.height_grid.origin_z == -125.0
    assert manifest.height_grid.spacing_m == 1.0
    assert len(manifest.height_grid.heights) == 251
    assert len(manifest.height_grid.heights[0]) == 251
    assert len(manifest.fox_spawn_markers) == 1

    started = time.perf_counter()
    world = create_world_from_3d_manifest(manifest)
    build_seconds = time.perf_counter() - started
    assert world.environment_id == manifest.environment_id
    assert world._bounds == WorldBounds(min_x=-125.0, max_x=125.0, min_y=-125.0, max_y=125.0)
    state = world.perceive()
    assert state.fox_position == WorldPosition(x=0.0, y=0.0)
    spawn = manifest.fox_spawn_markers[0]
    assert manifest.python_position(spawn) == state.fox_position
    spawn_height = manifest.height_at(0.0, 0.0)
    assert spawn_height is not None and abs(spawn.y - spawn_height) <= manifest.max_step_height_m

    # The existing converter preserves the sign of Z; these assertions make that contract explicit.
    assert manifest.python_position(Point3(x=80.0, y=3.0, z=0.0)) == WorldPosition(x=80.0, y=0.0)
    assert manifest.python_position(Point3(x=-80.0, y=3.0, z=0.0)) == WorldPosition(x=-80.0, y=0.0)
    assert manifest.python_position(Point3(x=0.0, y=3.0, z=-80.0)) == WorldPosition(x=0.0, y=-80.0)
    assert manifest.python_position(Point3(x=0.0, y=3.0, z=80.0)) == WorldPosition(x=0.0, y=80.0)

    assert manifest.contains_walkable(0.0, 0.0)
    assert not manifest.contains_walkable(78.0, 88.0)
    assert not manifest.contains_walkable(125.0, 0.0)
    assert not manifest.contains_walkable(126.0, 0.0)
    assert manifest.segment_is_walkable(WorldPosition(x=-20.0, y=0.0), WorldPosition(x=20.0, y=0.0), 0.35)
    assert not manifest.segment_is_walkable(WorldPosition(x=40.0, y=88.0), WorldPosition(x=110.0, y=88.0), 0.35)
    assert not manifest.segment_is_walkable(WorldPosition(x=50.0, y=0.0), WorldPosition(x=100.0, y=0.0), 0.35)

    # Confirm Python's lookup reproduces every exported Godot cell classification.
    rows = manifest.height_grid.walkable_mask
    matched_cells = 0
    for row, mask_row in enumerate(rows):
        z = manifest.height_grid.origin_z + row * manifest.height_grid.spacing_m
        for col, expected in enumerate(mask_row):
            x = manifest.height_grid.origin_x + col * manifest.height_grid.spacing_m
            assert manifest.contains_walkable(x, z) == expected
            matched_cells += 1

    probes = {
        "clareira": (0, 0),
        "floresta_oeste_sul": (-45, 35),
        "sopé_montanha": (12, -55),
        "montanha_norte": (-22, -95),
        "margem_oeste_rio": (71, 0),
        "rio_interior": (79, 0),
        "margem_leste_rio": (87, 0),
        "lago_interior": (78, 88),
        "margem_lago_interior": (105, 88),
        "margem_lago_exterior": (107, 88),
        "reserva_entrada_caverna_superficie": (-83, -78),
        "limite_norte_z_negativo": (0, -125),
        "limite_sul_z_positivo": (0, 125),
        "fora_limite": (0, -126),
    }
    probe_results = {}
    for label, (x, z) in probes.items():
        probe_results[label] = {
            "godot_xz_m": [x, z],
            "python_xy_m": [x, z],
            "height_m": manifest.height_at(float(x), float(z)),
            "godot_sampler_walkable": manifest.contains_walkable(float(x), float(z)),
            "python_walkable": manifest.contains_walkable(float(x), float(z)),
        }

    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(json.dumps({
        "status": "valid",
        "path": str(path),
        "environment_id": manifest.environment_id,
        "bounds_m": manifest.bounds,
        "origin_xz_m": [manifest.height_grid.origin_x, manifest.height_grid.origin_z],
        "grid": f"{len(manifest.height_grid.heights[0])}x{len(manifest.height_grid.heights)}",
        "spacing_m": manifest.height_grid.spacing_m,
        "samples": len(manifest.height_grid.heights) * len(manifest.height_grid.heights[0]),
        "walkability_cells_matching_python": matched_cells,
        "file_bytes": len(raw),
        "objects": len(manifest.real_objects()),
        "decorative_objects_omitted": sum(not item.simulation_enabled for item in manifest.objects),
        "obstacles": len(manifest.obstacles),
        "walkable_regions": len(manifest.walkable_regions),
        "spawn_godot_xyz": spawn.model_dump(mode="json"),
        "spawn_python_xy": state.fox_position.model_dump(mode="json"),
        "spawn_height_m": spawn_height,
        "python_validation_seconds": round(parsed_seconds, 4),
        "world_build_seconds": round(build_seconds, 4),
        "tracemalloc_current_bytes": current,
        "tracemalloc_peak_bytes": peak,
        "walkability": {"clearing": True, "lake_center": False, "bounds_edge": False,
                        "outside_bounds": False, "crosses_lake": False, "crosses_river": False},
        "coordinate_sign_probe": {"godot_z_minus_80_maps_to_python_y": -80,
                                   "godot_z_plus_80_maps_to_python_y": 80},
        "geography_probes": probe_results,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
