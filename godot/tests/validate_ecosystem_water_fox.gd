extends SceneTree

const WORLD_SCENE := preload("res://scenes/SimulationWorld3D.tscn")
const MANIFEST := "res://data/ecosystem_initial_v1.json"
const WATER_IDS := ["water-river-01", "water-river-02", "water-lake-01"]
const CAPTURE_PREFIX := "res://screenshots/rap-world-009e2-agua-raposa-"
const VIEWS := ["lateral", "altura-raposa", "superior", "terceira-pessoa"]

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	DisplayServer.window_set_size(Vector2i(1600, 900))
	await process_frame
	var manifest: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(MANIFEST))
	assert(not manifest.is_empty(), "Manifesto do ecossistema indisponível")
	var world := WORLD_SCENE.instantiate() as Node3D
	root.add_child(world)
	for _frame in 60:
		await process_frame
	var terrain := world.find_child("TerrainMesh", true, false) as Node3D
	var water := world.find_child("WaterPreview3D", true, false)
	var fox := world.call("get_fox_visual") as Node3D
	var movement := world.get_node_or_null("IntegratedPreview/MovementRoot")
	assert(terrain != null and terrain.has_method("height_at"), "Sampler de terreno ausente")
	assert(water != null and fox != null and movement != null, "APIs de água/raposa ausentes")
	assert(world.has_method("set_authorized_position"), "API pública de posicionamento ausente")
	world.call("set_camera_mode", &"livre")
	world.call("set_interface_mode", &"imersivo")
	var records: Array = []
	for id in WATER_IDS:
		var matches: Array = manifest.objects.filter(func(item): return item.get("object_id") == id)
		assert(matches.size() == 1, "Anchor hídrico ausente ou duplicado: " + id)
		var anchor: Dictionary = matches[0]
		var point: Dictionary = anchor.interaction_position
		var local_position := Vector3(float(point.x), 0.0, float(point.z))
		assert(bool(world.call("set_authorized_position", local_position)), "Raposa rejeitou anchor: " + id)
		var source: Dictionary = anchor.position
		var toward_source := Vector2(float(source.x) - local_position.x, float(source.z) - local_position.z).normalized()
		movement.call("set_direction", toward_source)
		for _frame in 4:
			await process_frame
		var terrain_y := float(terrain.call("height_at", local_position.x, local_position.z))
		var surface_y := _surface_height(id, anchor, terrain, water)
		var fox_y := fox.global_position.y
		var body_y: Variant = _body_height(fox)
		var head_position: Variant = _head_position(fox)
		var physics := _nearby_physics(world, terrain, fox.global_position)
		var anchor_in_lake := bool(terrain.call("lake_contains_point", local_position.x, local_position.z))
		var source_in_lake := bool(terrain.call("lake_contains_point", float(source.x), float(source.z)))
		var source_in_river := _river_contains(terrain, float(source.x), float(source.z))
		var source_ground_y := float(terrain.call("height_at", float(source.x), float(source.z)))
		var walkable := bool(terrain.call("is_walkable_at", local_position.x, local_position.z, movement.max_slope_degrees))
		var slope_degrees := _slope_degrees(terrain, local_position.x, local_position.z)
		var sampler_slope := _sampler_slope_degrees(terrain, local_position.x, local_position.z)
		var camera := world.get_node("IntegratedPreview/PreviewCamera") as Camera3D
		var toward := Vector3(toward_source.x, 0.0, toward_source.y)
		var across := Vector3(-toward.z, 0.0, toward.x)
		var focus := fox.global_position.lerp(Vector3(float(source.x), surface_y, float(source.z)), 0.42)
		var shot_data: Array[Dictionary] = [
			{"name": "lateral", "offset": across * 3.5, "clearance": 1.25, "target": focus},
			{"name": "altura-raposa", "offset": -toward * 3.8, "clearance": 1.05, "target": focus},
			{"name": "superior", "offset": across * 0.2, "clearance": 8.0, "target": focus},
			{"name": "terceira-pessoa", "offset": -toward * 3.0 + across * 1.5, "clearance": 2.0, "target": fox.global_position + Vector3.UP * 0.45},
		]
		for shot in shot_data:
			var camera_xz: Vector3 = focus + shot.offset
			var camera_ground := float(terrain.call("height_at", camera_xz.x, camera_xz.z))
			camera.global_position = Vector3(camera_xz.x, camera_ground + float(shot.clearance), camera_xz.z)
			camera.look_at(shot.target, Vector3.FORWARD if shot.name == "superior" else Vector3.UP)
			for _frame in 2:
				await process_frame
			var capture_path := ProjectSettings.globalize_path(CAPTURE_PREFIX + id + "-" + shot.name + ".png")
			assert(get_root().get_texture().get_image().save_png(capture_path) == OK, "Falha ao salvar captura: " + capture_path)
			print("CAPTURE ", capture_path)
		records.append({
			"anchor": id,
			"interaction_position_godot": local_position,
			"source_position_godot": Vector3(float(source.x), float(source.y), float(source.z)),
			"source_ground_y_m": source_ground_y,
			"source_water_depth_from_terrain_m": surface_y - source_ground_y,
			"terrain_y_m": terrain_y,
			"water_surface_y_m": surface_y,
			"surface_minus_terrain_m": surface_y - terrain_y,
			"interaction_anchor_inside_lake_water": anchor_in_lake,
			"source_inside_lake_water": source_in_lake,
			"source_inside_river_surface_strip": source_in_river,
			"terrain_walkable_at_fox_slope_limit": walkable,
			"terrain_slope_fine_sample_degrees": slope_degrees,
			"terrain_slope_contract_sample_degrees": sampler_slope,
			"river_center_x_at_source": float(terrain.call("river_center_x", float(source.z))),
			"river_half_width_at_source": float(terrain.call("river_half_width_at", float(source.z))),
			"source_to_anchor_horizontal_m": Vector2(float(source.x) - local_position.x, float(source.z) - local_position.z).length(),
			"alternative_interaction_candidates": _nearby_candidates(terrain, point, source, movement.max_slope_degrees),
			"fox_heading_toward_source": toward_source,
			"fox_visual_origin_y_m": fox_y,
			"body_y_m": body_y,
			"head_bone_position_godot": head_position,
			"head_to_source_3d_m": (head_position as Vector3).distance_to(Vector3(float(source.x), surface_y, float(source.z))) if head_position is Vector3 else null,
			"physics_obstacles_near_fox": physics,
		})
		print(JSON.stringify(records[-1]))
	world.queue_free()
	await process_frame
	print("RAP-WORLD-009E.2 mock hídrico concluído; alturas são do sampler e da superfície gerada, não prova de física/navegação.")
	quit(0)

func _surface_height(id: String, anchor: Dictionary, terrain: Node, water: Node) -> float:
	if id == "water-lake-01":
		return float(water.get("lake_level_m")) + float(water.get("lake_surface_offset_m"))
	var z := float(anchor.position.z)
	return float(water.call("_river_level_with_lake_transition", z)) + float(water.get("river_surface_offset_m"))

func _slope_degrees(terrain: Node, x: float, z: float) -> float:
	var step := 0.25
	var dx := (float(terrain.call("height_at", x + step, z)) - float(terrain.call("height_at", x - step, z))) / (2.0 * step)
	var dz := (float(terrain.call("height_at", x, z + step)) - float(terrain.call("height_at", x, z - step))) / (2.0 * step)
	return rad_to_deg(atan(sqrt(dx * dx + dz * dz)))

func _sampler_slope_degrees(terrain: Node, x: float, z: float) -> float:
	var dx := (float(terrain.call("height_at", x + 1.0, z)) - float(terrain.call("height_at", x - 1.0, z)) ) * 0.5
	var dz := (float(terrain.call("height_at", x, z + 1.0)) - float(terrain.call("height_at", x, z - 1.0)) ) * 0.5
	return rad_to_deg(atan(sqrt(dx * dx + dz * dz)))

func _river_contains(terrain: Node, x: float, z: float) -> bool:
	return z >= -125.0 and z <= 125.0 and not bool(terrain.call("lake_contains_point", x, z)) \
		and absf(x - float(terrain.call("river_center_x", z))) <= float(terrain.call("river_half_width_at", z)) + 0.01

func _nearby_candidates(terrain: Node, current: Dictionary, source: Dictionary, max_slope: float) -> Array[Dictionary]:
	var candidates: Array[Dictionary] = []
	for ix in range(-6, 7):
		for iz in range(-6, 7):
			var x := float(source.x) + float(ix) * 0.25
			var z := float(source.z) + float(iz) * 0.25
			if Vector2(x - float(source.x), z - float(source.z)).length() > 1.5:
				continue
			if bool(terrain.call("lake_contains_point", x, z)) or _river_contains(terrain, x, z):
				continue
			if not bool(terrain.call("is_walkable_at", x, z, max_slope)):
				continue
			var slope := _sampler_slope_degrees(terrain, x, z)
			if slope > max_slope:
				continue
			candidates.append({
				"x": x,
				"z": z,
				"y": float(terrain.call("height_at", x, z)),
				"distance_to_source_m": Vector2(x - float(source.x), z - float(source.z)).length(),
				"distance_to_current_anchor_m": Vector2(x - float(current.x), z - float(current.z)).length(),
				"slope_degrees": slope,
			})
	candidates.sort_custom(func(a: Dictionary, b: Dictionary): return a.distance_to_current_anchor_m < b.distance_to_current_anchor_m)
	return candidates.slice(0, 5)

func _body_height(fox: Node3D) -> Variant:
	var body := fox.find_child("Body", true, false) as Node3D
	if body != null:
		return body.global_position.y
	for node in fox.find_children("*", "Skeleton3D", true, false):
		var skeleton := node as Skeleton3D
		var bone := skeleton.find_bone("Body")
		if bone >= 0:
			return (skeleton.global_transform * skeleton.get_bone_global_pose(bone)).origin.y
	return null

func _head_position(fox: Node3D) -> Variant:
	for node in fox.find_children("*", "Skeleton3D", true, false):
		var skeleton := node as Skeleton3D
		var bone := skeleton.find_bone("Head")
		if bone >= 0:
			return skeleton.global_transform * skeleton.get_bone_global_pose(bone).origin
	return null

func _nearby_physics(world: Node3D, terrain: Node3D, position: Vector3) -> Dictionary:
	var space := world.get_world_3d().direct_space_state
	var excluded: Array[RID] = []
	var available := 0
	for node in world.find_children("*", "CollisionObject3D", true, false):
		var collider := node as CollisionObject3D
		if terrain == collider or terrain.is_ancestor_of(collider) or collider.is_in_group("terrain_collision") or collider.name in ["TerrainCollision", "TerrainPreview"]:
			excluded.append(collider.get_rid())
		else:
			available += 1
	if available == 0:
		return {"status": "no non-terrain collision objects in scene", "count": 0}
	var sphere := SphereShape3D.new()
	sphere.radius = 0.65
	var query := PhysicsShapeQueryParameters3D.new()
	query.shape = sphere
	query.transform = Transform3D(Basis.IDENTITY, position + Vector3.UP * 0.35)
	query.exclude = excluded
	var names: Array[String] = []
	for hit in space.intersect_shape(query, 32):
		var collider := hit.get("collider") as CollisionObject3D
		if collider != null:
			names.append(str(collider.name))
	return {"status": "queried", "count": names.size(), "colliders": names}
