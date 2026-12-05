"""Validate proposal points against the existing v2 backend geography only."""

from __future__ import annotations

import json
import math
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "brain"))

from app.schemas.contracts import WorldPosition  # noqa: E402
from app.simulation.world import create_world_from_3d_manifest  # noqa: E402
from app.simulation.world3d import Point3, load_world3d_manifest  # noqa: E402

MANIFEST = ROOT / "godot/data/world3d_vulpes_v2.json"
CANDIDATE = ROOT / "godot/data/ecosystem_initial_v1_candidate.json"
OUTPUT = ROOT / "godot/data/ecosystem_initial_v1_validation.json"
EXPECTED_ENVIRONMENT = "rap-world-001-geography-v2"
FOX_RADIUS_M = 0.35


def coord(manifest, row: int, col: int) -> WorldPosition:
	grid = manifest.height_grid
	x = grid.origin_x + col * grid.spacing_m
	z = grid.origin_z + row * grid.spacing_m
	return manifest.python_position(Point3(x=x, y=0.0, z=z))


def neighbors(manifest, row: int, col: int):
	grid = manifest.height_grid
	rows, cols = len(grid.walkable_mask), len(grid.walkable_mask[0])
	for dr in (-1, 0, 1):
		for dc in (-1, 0, 1):
			if dr == 0 and dc == 0:
				continue
			nr, nc = row + dr, col + dc
			if not (0 <= nr < rows and 0 <= nc < cols and grid.walkable_mask[nr][nc]):
				continue
			if dr and dc and (not grid.walkable_mask[row][nc] or not grid.walkable_mask[nr][col]):
				continue
			start, end = coord(manifest, row, col), coord(manifest, nr, nc)
			if manifest.segment_is_walkable(start, end, FOX_RADIUS_M):
				yield nr, nc


def walkable_cells_from_spawn(manifest) -> set[tuple[int, int]]:
	grid = manifest.height_grid
	spawn = manifest.python_position(manifest.fox_spawn_markers[0])
	if not manifest.contains_walkable(spawn.x, spawn.y):
		raise AssertionError("manifest spawn is not walkable")
	col = round((spawn.x - grid.origin_x) / grid.spacing_m)
	z_spawn = manifest._godot_z(spawn.y)
	row = round((z_spawn - grid.origin_z) / grid.spacing_m)
	start = coord(manifest, row, col)
	if not manifest.segment_is_walkable(spawn, start, FOX_RADIUS_M):
		raise AssertionError("spawn cannot connect to nearest walkable grid cell")
	seen = {(row, col)}
	queue = deque([(row, col)])
	while queue:
		current = queue.popleft()
		for nxt in neighbors(manifest, *current):
			if nxt not in seen:
				seen.add(nxt)
				queue.append(nxt)
	return seen


def target_reachable(manifest, reachable, point_xy: list[float]) -> bool:
	grid = manifest.height_grid
	x, y = point_xy
	if not manifest.contains_walkable(x, y):
		return False
	row = round((manifest._godot_z(y) - grid.origin_z) / grid.spacing_m)
	col = round((x - grid.origin_x) / grid.spacing_m)
	for dr in (-1, 0, 1):
		for dc in (-1, 0, 1):
			cell_index = (row + dr, col + dc)
			if cell_index not in reachable:
				continue
			cell = coord(manifest, *cell_index)
			if math.hypot(cell.x - x, cell.y - y) <= grid.spacing_m * 0.8 and manifest.segment_is_walkable(
				cell, WorldPosition(x=x, y=y), FOX_RADIUS_M
			):
				return True
	return False


def main() -> None:
	manifest = load_world3d_manifest(MANIFEST)
	assert manifest.environment_id == EXPECTED_ENVIRONMENT
	assert manifest.coordinate_system == "godot_xz_to_python_xy_v2"
	assert not manifest.objects, "The geography v2 manifest unexpectedly contains permanent objects"
	assert not manifest.obstacles, "The geography v2 manifest unexpectedly contains obstacles"
	# Construct an in-memory simulation world through its normal manifest loader; no session/database is created.
	world = create_world_from_3d_manifest(manifest)
	assert world.environment_id == EXPECTED_ENVIRONMENT
	candidate = json.loads(CANDIDATE.read_text(encoding="utf-8"))
	assert candidate["status"] == "proposal_only_not_for_backend"
	assert candidate["geography"]["coordinate_convention"] == manifest.coordinate_system
	entities = candidate["entities"]
	assert len(entities) == 20 and len({entity["id"] for entity in entities}) == 20
	reachable = walkable_cells_from_spawn(manifest)
	results = []
	for entity in entities:
		point = entity["interaction_position_python_xy"]
		if point is None:
			results.append({"id": entity["id"], "status": "not_testable_no_position", "reachable_from_spawn": None})
			continue
		walkable = manifest.contains_walkable(*point)
		reaches = entity["interaction_distance_m"] <= candidate["interaction_reach_m_reference"] + 1e-5
		reachable_from_spawn = target_reachable(manifest, reachable, point)
		height = manifest.height_at(*point)
		results.append({
			"id": entity["id"], "status": "spatial_candidate", "backend_mask_walkable": walkable,
			"height_from_manifest_m": height, "godot_sampler_walkable": entity["walkable_by_godot_sampler"],
			"within_action_reach": reaches, "reachable_from_spawn_by_validated_grid_segments": reachable_from_spawn,
			"path_method": "8-neighbor walkable-cell BFS; each edge checked by World3DManifest.segment_is_walkable; diagonal corner cutting blocked",
		})
	for item in results:
		if item["status"] == "spatial_candidate":
			print(item["id"], "mask=", item["backend_mask_walkable"], "reachable=", item["reachable_from_spawn_by_validated_grid_segments"], "reach=", item["within_action_reach"])
	survey_path = ROOT / "godot/data/rap_world_009e1_river_shore_survey.json"
	survey = json.loads(survey_path.read_text(encoding="utf-8"))
	accessible_river_points = []
	for sample in survey["samples"]:
		interaction = sample["interaction_xyz"]
		interaction_xy = [interaction[0], -interaction[2]]
		if manifest.contains_walkable(*interaction_xy) and target_reachable(manifest, reachable, interaction_xy):
			source = sample["source_xyz"]
			accessible_river_points.append({"source_godot_xyz": source, "interaction_godot_xyz": interaction,
				"python_xy": [source[0], -source[2]], "interaction_python_xy": interaction_xy,
				"z_section_m": source[2], "distance_from_spawn_m": math.hypot(source[0], source[2])})
	accessible_river_points.sort(key=lambda item: item["distance_from_spawn_m"])
	separated_pair = next((
		[first, second]
		for first in accessible_river_points
		for second in accessible_river_points
		if second["z_section_m"] - first["z_section_m"] >= 40.0
	), None)
	assert separated_pair is not None, "No two accessible river sections separated by >=40 m in survey"
	print("Accessible river alternatives:", json.dumps(separated_pair, ensure_ascii=False))
	assert all(item["within_action_reach"] for item in results if item["id"].startswith("water-") and item["backend_mask_walkable"])
	OUTPUT.write_text(json.dumps({
		"environment_id": manifest.environment_id, "coordinate_system": manifest.coordinate_system,
		"manifest_objects": len(manifest.objects), "manifest_obstacles": len(manifest.obstacles),
		"mask_shape": [len(manifest.height_grid.walkable_mask), len(manifest.height_grid.walkable_mask[0])],
		"reachable_cells_from_spawn": len(reachable), "fox_radius_m": FOX_RADIUS_M,
		"results": results, "accessible_river_alternatives": separated_pair,
	}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
	print(f"009E.1 backend geography mock: located={sum(r['status'] == 'spatial_candidate' for r in results)} reachable={sum(r.get('reachable_from_spawn_by_validated_grid_segments') is True for r in results)} unresolved={sum(r['status'] == 'not_testable_no_position' for r in results)}")


if __name__ == "__main__":
	main()
