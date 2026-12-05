"""Refine the 009E.1 proposal against the existing v2 map and authored inventory."""

from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "brain"))
from app.schemas.contracts import WorldPosition
from app.simulation.world3d import Point3, load_world3d_manifest

MANIFEST = ROOT / "godot/data/world3d_vulpes_v2.json"
CANDIDATE = ROOT / "godot/data/ecosystem_initial_v1_candidate.json"
VALIDATION = ROOT / "godot/data/ecosystem_initial_v1a_validation.json"
CONNECTIVITY = ROOT / "godot/data/ecosystem_initial_v1a_connectivity.json"
BAKE_VALIDATION = ROOT / "godot/data/ecosystem_initial_v1a_bake_validation.json"
ASSET_INSPECTION = ROOT / "godot/data/rap_world_009e1a_asset_inspection.json"
GODOT_VALIDATION = ROOT / "godot/data/ecosystem_initial_v1a_godot_validation.json"
INVENTORY = ROOT / "docs/assets/rap-world-007d1/inventory-after.json"
FOX_RADIUS_M = 0.35


def asset_summary(asset: dict) -> dict:
	return {
		"asset_id": asset["asset_id"], "unscaled_bounds_m": asset["asset_bounds_m"],
		"triangles": sum(part["triangle_count"] for part in asset["mesh_parts"]),
		"materials": sorted({surface["material"] for part in asset["mesh_parts"] for surface in part["surfaces"]}),
		"scene": asset["scene"],
	}


def main() -> None:
	manifest = load_world3d_manifest(MANIFEST)
	assert manifest.environment_id == "rap-world-001-geography-v2"
	assert manifest.coordinate_system == "godot_xz_to_python_xy_v2"
	proposal = json.loads(CANDIDATE.read_text(encoding="utf-8"))
	assert proposal["status"] == "proposal_only_not_for_backend"
	entities = {item["id"]: item for item in proposal["entities"]}
	assert len(entities) == 20
	assets = {item["scene"]: item for item in json.loads(ASSET_INSPECTION.read_text(encoding="utf-8"))}
	roots = json.loads(INVENTORY.read_text(encoding="utf-8"))["roots"]
	by_name = {item["name"]: item for item in roots}
	assert len(by_name) == len(roots) == 10009
	grid = manifest.height_grid
	mask = grid.walkable_mask
	rows, cols = len(mask), len(mask[0])

	def point(row: int, col: int) -> WorldPosition:
		return manifest.python_position(Point3(x=grid.origin_x + col * grid.spacing_m, y=0.0, z=grid.origin_z + row * grid.spacing_m))

	def neighbors(row: int, col: int):
		for dr in (-1, 0, 1):
			for dc in (-1, 0, 1):
				if dr == dc == 0:
					continue
				nr, nc = row + dr, col + dc
				if not (0 <= nr < rows and 0 <= nc < cols and mask[nr][nc]):
					continue
				if dr and dc and (not mask[row][nc] or not mask[nr][col]):
					continue
				if manifest.segment_is_walkable(point(row, col), point(nr, nc), FOX_RADIUS_M):
					yield nr, nc

	def connected_components():
		labels: dict[tuple[int, int], int] = {}
		components: list[list[tuple[int, int]]] = []
		for row in range(rows):
			for col in range(cols):
				if not mask[row][col] or (row, col) in labels:
					continue
				component_id = len(components)
				cells: list[tuple[int, int]] = []
				queue = deque([(row, col)])
				labels[(row, col)] = component_id
				while queue:
					current = queue.popleft()
					cells.append(current)
					for nxt in neighbors(*current):
						if nxt not in labels:
							labels[nxt] = component_id
							queue.append(nxt)
				components.append(cells)
		components.sort(key=len, reverse=True)
		labels = {cell: index for index, cells in enumerate(components) for cell in cells}
		return components, labels

	components, component_labels = connected_components()
	spawn = manifest.python_position(manifest.fox_spawn_markers[0])
	spawn_cell = (round((manifest._godot_z(spawn.y) - grid.origin_z) / grid.spacing_m), round((spawn.x - grid.origin_x) / grid.spacing_m))
	spawn_component = component_labels[spawn_cell]

	def reachable(x: float, y_python: float) -> bool:
		if not manifest.contains_walkable(x, y_python):
			return False
		row = round((manifest._godot_z(y_python) - grid.origin_z) / grid.spacing_m)
		col = round((x - grid.origin_x) / grid.spacing_m)
		for dr in (-1, 0, 1):
			for dc in (-1, 0, 1):
				cell = (row + dr, col + dc)
				if component_labels.get(cell) != spawn_component:
					continue
				start = point(*cell)
				if math.hypot(start.x - x, start.y - y_python) <= grid.spacing_m * 0.8 and manifest.segment_is_walkable(start, WorldPosition(x=x, y=y_python), FOX_RADIUS_M):
					return True
		return False

	def interaction_for(x: float, z: float, maximum_distance: float = 1.35) -> tuple[float, float, float, float]:
		choices = []
		for index in range(24):
			angle = math.tau * index / 24
			xi, zi = x + math.cos(angle) * maximum_distance, z + math.sin(angle) * maximum_distance
			yi = manifest.height_at(xi, -zi)
			if yi is not None and reachable(xi, -zi):
				choices.append((xi, yi, zi, math.hypot(xi - x, zi - z)))
		assert choices, f"No walkable interaction point near {x:.2f},{z:.2f}"
		return choices[0]

	def authored_reference(name: str) -> dict:
		item = by_name[name]
		payload = {key: item[key] for key in ("asset", "parent", "position", "scale", "rotation_basis")}
		fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
		return {
			"kind": "vegetation_painter_authored_root",
			"source_scene": "res://scenes/WorldGeography3DDecorated.tscn",
			"parent_path": item["parent"],
			"node_name": name,
			"asset_path": item["asset"],
			"authored_transform": {key: item[key] for key in ("position", "scale", "rotation_basis")},
			"transform_fingerprint_sha256": fingerprint,
			"optimized_bake_match": "pending_godot_buffer_validation",
		}

	def set_authored_entity(entity_id: str, root_name: str, kind: str, reach_m: float = 1.5) -> None:
		item = by_name[root_name]
		assert item["category"] in {"trees", "rocks", "logs"}
		x, y, z = item["position"]
		xi, yi, zi, distance = interaction_for(x, z, min(reach_m, 1.35))
		entity = entities[entity_id]
		entity.update({
			"asset_reference": item["asset"], "logical_type_candidate": kind,
			"godot_position_xyz": [x, y, z], "python_position_xy": [x, -z],
			"altitude_m": y, "sector": sector(x, z),
			"distance_from_spawn_m": math.hypot(x - spawn.x, -z - spawn.y),
			"interaction_position_godot_xyz": [xi, yi, zi],
			"interaction_position_python_xy": [xi, -zi],
			"interaction_distance_m": distance,
			"walkable_by_godot_sampler": manifest.contains_walkable(xi, -zi),
			"within_backend_interaction_reach": distance <= 1.5,
			"visual_reference": authored_reference(root_name),
			"authoring_position_clearance_note": "Inventário de raízes; não certifica colisão física.",
			"selection_status": "spatial_candidate_requires_engineering_approval",
		})

	def sector(x: float, z: float) -> str:
		return f"{'ABCDE'[max(0, min(4, int((x + 125) // 50)))]}{max(1, min(5, int((z + 125) // 50) + 1))}"

	berry_specs = {
		"food-berries-01": (16.0, -2.0, "res://scenes/natures/library/bushes/bushberries_1.tscn", "periferia da clareira"),
		"food-berries-02": (19.0, -44.0, "res://scenes/natures/library/bushes/bushberries_2.tscn", "interior da floresta"),
		"food-berries-03": (-32.0, -67.0, "res://scenes/natures/library/bushes/bushberries_1.tscn", "sopé montanhoso"),
		"food-berries-04": (52.0, -100.0, "res://scenes/natures/library/bushes/bushberries_2.tscn", "região distante do spawn"),
	}
	vegetation = [item for item in roots if item["category"] in {"trees", "bushes", "logs", "rocks"}]
	for entity_id, (x, z, asset, region) in berry_specs.items():
		height = manifest.height_at(x, -z)
		assert height is not None and manifest.contains_walkable(x, -z) and reachable(x, -z)
		nearest, neighbor = min((math.hypot(x - item["position"][0], z - item["position"][2]), item) for item in vegetation)
		assert nearest >= 2.5, f"{entity_id} intersects managed root {neighbor['name']}"
		xi, yi, zi, distance = interaction_for(x, z)
		entity = entities[entity_id]
		entity.update({
			"asset_reference": asset, "logical_type_candidate": "food",
			"godot_position_xyz": [x, height, z], "python_position_xy": [x, -z],
			"altitude_m": height, "sector": sector(x, z),
			"distance_from_spawn_m": math.hypot(x - spawn.x, z + spawn.y),
			"interaction_position_godot_xyz": [xi, yi, zi],
			"interaction_position_python_xy": [xi, -zi],
			"interaction_distance_m": distance,
			"walkable_by_godot_sampler": True,
			"within_backend_interaction_reach": distance <= 1.5,
			"quantity_candidate": 5.0, "quantity_unit_candidate": "unidade experimental provisória",
			"candidate_scale": 1.0, "candidate_scale_range": [0.8, 1.25],
			"planning_only_instance": True,
			"planning_region": region,
			"asset_inspection": asset_summary(assets[asset]),
			"nearest_authored_root_clearance_m": nearest,
			"nearest_authored_root_name": neighbor["name"],
			"depletion_visual_note": "Mesh tem superfícies separadas Green/Berry; uma futura variação pode ocultar a superfície de frutos, mas requer material/mesh-state aprovado.",
			"visual_reference": {"kind": "planning_preview_instance", "asset_path": asset, "candidate_id": entity_id},
			"selection_status": "spatial_candidate_requires_engineering_approval",
		})

	for entity_id, root_name, kind in [
		("rock-01", "rock_1_467001", "rock"), ("rock-02", "rock_1_529026", "rock"),
		("fallen-log-01", "woodlog_699025", "fallen_log"), ("fallen-log-02", "woodlog_674012", "fallen_log"),
		("tree-01", "pinetree_1_08128", "tree"), ("tree-02", "birchtree_1_83001", "tree"),
	]:
		set_authored_entity(entity_id, root_name, kind)
		asset_path = entities[entity_id]["asset_reference"]
		if asset_path in assets:
			entities[entity_id]["asset_inspection"] = asset_summary(assets[asset_path])
		entities[entity_id].pop("parent_structure_id", None)
		entities[entity_id]["limitations"] = ["Referência a raiz decorativa independente; sem propriedade lógica investigável atribuída."]
		entities[entity_id]["properties_candidate"] = []
		entities[entity_id]["property_note"] = "Nenhuma propriedade nova proposta; estado e revelações permanecem sob contratos existentes."

	for entity in entities.values():
		if entity["id"].startswith("water-"):
			x, _, z = entity["godot_position_xyz"]
			ix, _, iz = entity["interaction_position_godot_xyz"]
			entity["interaction_position_godot_xyz"][1] = manifest.height_at(ix, -iz)
			entity["interaction_position_python_xy"] = [ix, -iz]
			entity["vertical_delta_water_to_interaction_m"] = entity["altitude_m"] - entity["interaction_position_godot_xyz"][1]
			entity["fox_root_height_at_interaction_m"] = entity["interaction_position_godot_xyz"][1]
			water_check = next(item for item in json.loads(GODOT_VALIDATION.read_text(encoding="utf-8"))["water_checks"] if item["id"] == entity["id"])
			entity["surface_y_m"] = water_check["surface_y_m"]
			entity["interaction_ground_y_m"] = water_check["interaction_ground_y_m"]
			entity["vertical_delta_water_to_interaction_m"] = water_check["vertical_delta_surface_to_ground_m"]
			entity["visual_reference"]["interaction_validation"] = "Superfície e terreno medidos na bancada Godot; validação visual, sem física/consumo."
		elif entity["id"].startswith("food-berries-"):
			entity["limitations"] = ["Instância temporária existe apenas na bancada; não foi adicionada ao bake nem à cena de autoria.", "Quantidade de 5 unidades é provisória e não está cadastrada no backend."]
		entity["local_walkable"] = bool(entity.get("walkable_by_godot_sampler"))
		entity["reachable_from_spawn_by_validated_grid_segments"] = reachable(entity["interaction_position_python_xy"][0], entity["interaction_position_python_xy"][1]) if entity.get("interaction_position_python_xy") else None
	if BAKE_VALIDATION.exists():
		bake = json.loads(BAKE_VALIDATION.read_text(encoding="utf-8"))
		assert bake["world_scene"] == "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
		matches = {item["id"]: item for item in bake["results"]}
		for entity in entities.values():
			reference = entity.get("visual_reference", {})
			if reference.get("kind") == "vegetation_painter_authored_root":
				match = matches[entity["id"]]
				assert match["match"] and match["position_error_m"] <= 0.002
				reference["optimized_bake_match"] = match

	assert len({item["id"] for item in entities.values()}) == 20
	assert all(entities[f"food-berries-0{i}"]["local_walkable"] for i in range(1, 5))
	assert all(entities[f"food-berries-0{i}"]["reachable_from_spawn_by_validated_grid_segments"] for i in range(1, 5))
	proposal["proposal_revision"] = "ecosystem-initial-v1-spatial-refinement-1a"
	proposal["geography"]["environment_id"] = manifest.environment_id
	proposal["geography"]["coordinate_convention"] = manifest.coordinate_system
	proposal["entities"] = list(entities.values())
	proposal["content_note"] = "Proposta experimental apenas; não carregar no backend. Posições alimentares são instâncias temporárias da bancada, quantidades são provisórias."
	CANDIDATE.write_text(json.dumps(proposal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

	component_records = []
	for component_id, cells in enumerate(components):
		coordinates = [point(row, col) for row, col in cells]
		component_records.append({
			"component_id": component_id, "cell_count": len(cells), "is_spawn_component": component_id == spawn_component,
			"bounds_python_xy": [min(p.x for p in coordinates), max(p.x for p in coordinates), min(p.y for p in coordinates), max(p.y for p in coordinates)],
			"cells_row_col": [list(cell) for cell in cells],
		})
	CONNECTIVITY.write_text(json.dumps({
		"environment_id": manifest.environment_id, "coordinate_system": manifest.coordinate_system,
		"method": "8-neighbor BFS; diagonal corner cutting blocked; each segment validated at fox radius 0.35m against walkability, height steps, and slope",
		"grid_shape": [rows, cols], "walkable_cells": len(component_labels), "spawn_component_id": spawn_component,
		"components": component_records,
	}, separators=(",", ":")) + "\n", encoding="utf-8")

	results = []
	for entity in entities.values():
		p = entity.get("interaction_position_python_xy")
		if p is None:
			results.append({"id": entity["id"], "localized": False, "status": "inacessível_sem_referência"})
			continue
		x, y = p
		row = round((manifest._godot_z(y) - grid.origin_z) / grid.spacing_m)
		col = round((x - grid.origin_x) / grid.spacing_m)
		local_component = component_labels.get((row, col))
		results.append({
			"id": entity["id"], "localized": entity.get("godot_position_xyz") is not None,
			"local_walkable": manifest.contains_walkable(x, y),
			"backend_mask_walkable": manifest.contains_walkable(x, y),
			"connected_to_spawn": entity["reachable_from_spawn_by_validated_grid_segments"],
			"reachable_from_spawn_by_validated_grid_segments": entity["reachable_from_spawn_by_validated_grid_segments"],
			"component_id": local_component,
			"interaction_distance_m": entity.get("interaction_distance_m"),
			"within_interaction_reach": entity.get("within_backend_interaction_reach"),
			"terrain_height_at_interaction_m": manifest.height_at(x, y),
			"authored_reference": entity.get("visual_reference", {}).get("node_name"),
			"physical_collision_verified": False,
		})
	VALIDATION.write_text(json.dumps({
		"environment_id": manifest.environment_id, "coordinate_system": manifest.coordinate_system,
		"fox_radius_m": FOX_RADIUS_M, "spawn_python_xy": [spawn.x, spawn.y],
		"spawn_component_id": spawn_component, "component_sizes": [len(cells) for cells in components],
		"results": results,
	}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
	assert len(results) == 20 and len(components) > 1
	print(f"009E.1A geographic proposal: {len(results)} entities, components={len(components)}, reachable_food=4/4, shelter02_component={next(r['component_id'] for r in results if r['id']=='rock-shelter-02')}")


if __name__ == "__main__":
	main()
