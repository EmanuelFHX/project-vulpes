@tool
extends Node3D
class_name World3DAuthoring

@export var environment_id: String = "rap-013-demo-v1"
@export var world_bounds_xz := Vector4(-20, -20, 20, 20) # min_x, min_z, max_x, max_z
@export_range(0.5, 10.0, 0.5) var export_sample_spacing_m: float = 2.0
@export_range(0.0, 2.0, 0.05) var max_step_height_m: float = 0.45
@export_range(1.0, 89.0, 1.0) var max_slope_degrees: float = 38.0
@export_file("*.json") var manifest_path: String = "res://data/world3d_demo.json"
@export_tool_button("Exportar cenário funcional para Python") var export_button: Callable = export_manifest

func export_manifest() -> void:
	var space := get_world_3d().direct_space_state if get_world_3d() != null else null
	if space == null:
		push_error("Não há espaço de física ativo; abra a cena 3D e execute a prévia antes da exportação.")
		return
	if world_bounds_xz.x >= world_bounds_xz.z or world_bounds_xz.y >= world_bounds_xz.w:
		push_error("Os limites X/Z do cenário são inválidos.")
		return
	var grid: Array = []
	var walkable_mask: Array = []
	var x_count := int(ceil((world_bounds_xz.z - world_bounds_xz.x) / export_sample_spacing_m)) + 1
	var z_count := int(ceil((world_bounds_xz.w - world_bounds_xz.y) / export_sample_spacing_m)) + 1
	if x_count * z_count > 4000000:
		push_error("A amostragem excede o limite de 4 milhões de pontos.")
		return
	for zi in range(z_count):
		var row: Array = []
		var nav_row: Array = []
		for xi in range(x_count):
			var x := world_bounds_xz.x + xi * export_sample_spacing_m
			var z := world_bounds_xz.y + zi * export_sample_spacing_m
			var sample: Dictionary = _terrain_sample(space, x, z)
			if sample.is_empty():
				push_error("Amostra sem colisão de terreno em (%s, %s). Verifique a camada de colisão 3 do terreno." % [x, z])
				return
			row.append(sample["height"])
			nav_row.append(sample["walkable"])
		grid.append(row)
		walkable_mask.append(nav_row)
	var regions: Array = []
	for region_node in get_tree().get_nodes_in_group("raposa_walkable_regions"):
		var region := region_node as WalkableRegion3D
		if region == null:
			continue
		var vertices: Array = []
		for vertex in region.vertices_xz:
			var world_point: Vector3 = region.to_global(Vector3(vertex.x, 0, vertex.y))
			vertices.append({"x": world_point.x, "y": 0.0, "z": world_point.z})
		if vertices.size() >= 3:
			regions.append(vertices)
	var obstacles: Array = []
	for obstacle_node in get_tree().get_nodes_in_group("raposa_navigation_obstacles"):
		var obstacle := obstacle_node as SimulationObstacle3D
		if obstacle == null:
			continue
		obstacles.append({"obstacle_id": obstacle.obstacle_id,
			"x": obstacle.global_position.x, "z": obstacle.global_position.z,
			"radius_m": obstacle.navigation_radius_m,
			"blocks_vision": obstacle.blocks_vision})
	var objects: Array = []
	for item_node in get_tree().get_nodes_in_group("raposa_simulation_objects"):
		var item := item_node as SimulationObject3D
		if item == null:
			continue
		objects.append({
			"object_id": item.object_id, "kind": item.semantic_kind,
			"position": _point_record(item.global_position), "appearance": item.appearance,
			"simulation_enabled": item.simulation_enabled,
			"usable_actions": Array(item.usable_actions),
			"collision_radius_m": item.collision_radius_m,
			"blocks_movement": item.blocks_movement, "blocks_vision": item.blocks_vision,
			"resource_type": null if item.resource_type == "none" else item.resource_type,
			"quantity": item.resource_quantity if item.resource_type != "none" else null,
		})
	var spawn_markers: Array = []
	for marker in get_tree().get_nodes_in_group("raposa_fox_spawn"):
		var spawn: Vector3 = marker.global_position
		spawn_markers.append({"x": spawn.x, "y": _grid_height(grid, spawn.x, spawn.z), "z": spawn.z})
	var document := {
		"schema_version": 1, "environment_id": environment_id,
		"coordinate_system": "godot_xz_to_python_xy_v1",
		"bounds": {"min_x": world_bounds_xz.x, "min_z": world_bounds_xz.y,
			"max_x": world_bounds_xz.z, "max_z": world_bounds_xz.w},
		"height_grid": {"origin_x": world_bounds_xz.x, "origin_z": world_bounds_xz.y,
			"spacing_m": export_sample_spacing_m, "heights": grid,
			"walkable_mask": walkable_mask},
		"max_step_height_m": max_step_height_m, "max_slope_degrees": max_slope_degrees,
		"walkable_regions": regions, "obstacles": obstacles,
		"objects": objects, "fox_spawn_markers": spawn_markers,
	}
	var absolute_path := ProjectSettings.globalize_path(manifest_path)
	var directory := absolute_path.get_base_dir()
	var mkdir_error := DirAccess.make_dir_recursive_absolute(directory)
	if mkdir_error != OK and mkdir_error != ERR_ALREADY_EXISTS:
		push_error("Não foi possível criar o diretório do manifesto: %s" % error_string(mkdir_error))
		return
	var file := FileAccess.open(absolute_path, FileAccess.WRITE)
	if file == null:
		push_error("Não foi possível gravar o manifesto: %s" % error_string(FileAccess.get_open_error()))
		return
	file.store_string(JSON.stringify(document, "\t"))
	file.close()
	print("Manifesto funcional exportado: ", absolute_path)

func _terrain_sample(space: PhysicsDirectSpaceState3D, x: float, z: float) -> Dictionary:
	var terrain := get_node_or_null("Terrain/Terrain3D")
	if terrain != null and terrain.has_method("get_data"):
		var data: Object = terrain.call("get_data")
		if data != null and data.has_method("has_regionp") and data.call("has_regionp", Vector3(x, 0, z)):
			var point := Vector3(x, 0, z)
			var height := float(data.call("get_height", point))
			if not is_finite(height):
				return {}
			var hole := bool(data.call("get_control_hole", point))
			var navigation := bool(data.call("get_control_navigation", point))
			return {"height": height, "walkable": not hole and navigation}
	var query := PhysicsRayQueryParameters3D.create(Vector3(x, 1000, z), Vector3(x, -1000, z), 4)
	query.collide_with_areas = false
	var hit := space.intersect_ray(query)
	if hit.is_empty():
		return {}
	return {"height": float(hit.position.y), "walkable": true}

func _point_record(point: Vector3) -> Dictionary:
	return {"x": point.x, "y": point.y, "z": point.z}

func _grid_height(grid: Array, x: float, z: float) -> float:
	var col := clampf((x - world_bounds_xz.x) / export_sample_spacing_m, 0.0, grid[0].size() - 1.0)
	var row := clampf((z - world_bounds_xz.y) / export_sample_spacing_m, 0.0, grid.size() - 1.0)
	var x0 := int(floor(col))
	var z0 := int(floor(row))
	var x1 := mini(x0 + 1, grid[0].size() - 1)
	var z1 := mini(z0 + 1, grid.size() - 1)
	var tx := col - x0
	var tz := row - z0
	var a := lerpf(float(grid[z0][x0]), float(grid[z0][x1]), tx)
	var b := lerpf(float(grid[z1][x0]), float(grid[z1][x1]), tx)
	return lerpf(a, b, tz)
