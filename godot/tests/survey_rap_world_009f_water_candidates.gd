extends SceneTree

const WORLD_SCENE := preload("res://scenes/SimulationWorld3D.tscn")
const OUTPUT := "res://data/rap-world-009f-supplement/water-candidates.json"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var world := WORLD_SCENE.instantiate() as Node3D
	root.add_child(world)
	for _frame in 60:
		await process_frame
	var terrain: Node = world.find_child("TerrainMesh", true, false)
	var water: Node = world.find_child("WaterPreview3D", true, false)
	var movement: Node = world.get_node("IntegratedPreview/MovementRoot")
	var fox: Node3D = world.call("get_fox_visual")
	var animation: Node = world.get_node("IntegratedPreview/MovementRoot/AnimationController")
	var skeleton: Skeleton3D = fox.find_children("*", "Skeleton3D", true, false)[0]
	var lake_center: Vector2 = terrain.get("LAKE_CENTER")
	var surface_y := 0.45
	var candidates: Array[Dictionary] = []
	for index in 360:
		var angle := TAU * float(index) / 360.0
		var edge: Vector2 = terrain.call("lake_edge_point", angle)
		var outward := (edge - lake_center).normalized()
		var anchor := edge + outward * 1.5
		var ground_y := float(terrain.call("height_at", anchor.x, anchor.y))
		var walkable := bool(terrain.call("is_walkable_at", anchor.x, anchor.y, movement.get("max_slope_degrees")))
		if walkable:
			candidates.append({
				"angle_rad": angle,
				"source_xyz": Vector3(edge.x, surface_y, edge.y),
				"interaction_xyz": Vector3(anchor.x, ground_y, anchor.y),
				"horizontal_distance_m": Vector2(edge.x - anchor.x, edge.y - anchor.y).length(),
				"terrain_to_water_vertical_m": surface_y - ground_y,
				"walkable": walkable,
			})
	candidates.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		return absf(float(a.terrain_to_water_vertical_m)) < absf(float(b.terrain_to_water_vertical_m)))
	var selected := [
		{"id": "water-river-01", "source": Vector3(65.8562622070, 0.3380143642, -15.0), "existing_anchor": Vector2(64.3562622070, -15.0)},
		{"id": "water-river-02", "source": Vector3(78.9848937988, 0.4021167457, 25.0), "existing_anchor": Vector2(77.4848937988, 25.0)},
		{"id": "water-lake-01", "source": Vector3(48.8802871704, 0.45, 95.0057754517), "existing_anchor": Vector2(47.4448776245, 95.4412002563)},
		{"id": "lake-bank-best-sample", "source": Vector3(49.0239, 0.45, 95.91301), "existing_anchor": Vector2(47.57689, 96.30817)},
	]
	var pose_data: Array[Dictionary] = []
	for candidate in selected:
		var source: Vector3 = candidate.source
		var original_anchor: Vector2 = candidate.existing_anchor
		var approach_direction := (original_anchor - Vector2(source.x, source.z)).normalized()
		var anchor := Vector2.ZERO
		var anchor_distance := 1.5
		for step in 15:
			var distance := float(step + 1) * 0.1
			var test_anchor := Vector2(source.x, source.z) + approach_direction * distance
			if bool(terrain.call("is_walkable_at", test_anchor.x, test_anchor.y, movement.get("max_slope_degrees"))):
				anchor = test_anchor
				anchor_distance = distance
				break
		if anchor == Vector2.ZERO:
			anchor = original_anchor
		var direction := (Vector2(source.x, source.z) - anchor).normalized()
		var position_accepted := bool(world.call("set_authorized_position", Vector3(anchor.x, 0.0, anchor.y)))
		if not position_accepted:
			pose_data.append({"id": candidate.id, "candidate_anchor": anchor, "anchor_distance_m": anchor_distance, "walkable": bool(terrain.call("is_walkable_at", anchor.x, anchor.y, movement.get("max_slope_degrees"))), "set_position_accepted": false})
			continue
		movement.call("set_direction", direction)
		assert(bool(animation.call("play_visual_animation", &"Idle_2_HeadLow", true, 1.0)))
		for _frame in 90:
			await process_frame
		var water_surface_y := float(water.get("lake_level_m")) + float(water.get("lake_surface_offset_m")) if str(candidate.id).begins_with("lake-") else float(water.call("_river_level_with_lake_transition", source.z)) + float(water.get("river_surface_offset_m"))
		var head_index := skeleton.find_bone("Head")
		var head := (skeleton.global_transform * skeleton.get_bone_global_pose(head_index)).origin
		var forward := Vector3(direction.x, 0.0, direction.y)
		var side := Vector3(-forward.z, 0.0, forward.x)
		var camera := world.get_node("IntegratedPreview/PreviewCamera") as Camera3D
		camera.global_position = fox.global_position + side * 3.0 + Vector3.UP * 1.25
		camera.look_at(fox.global_position.lerp(Vector3(source.x, water_surface_y, source.z), 0.7), Vector3.UP)
		for _wait in 3:
			await process_frame
		var screenshot_path := ProjectSettings.globalize_path("res://screenshots/rap-world-009f-supplement/%s.png" % candidate.id)
		assert(root.get_texture().get_image().save_png(screenshot_path) == OK)
		pose_data.append({
			"id": candidate.id,
			"source_xyz": source,
			"existing_anchor_xz": original_anchor,
			"interaction_xyz": Vector3(anchor.x, float(terrain.call("height_at", anchor.x, anchor.y)), anchor.y),
			"anchor_distance_m": anchor_distance,
			"existing_anchor_shift_m": anchor.distance_to(original_anchor),
			"surface_y": water_surface_y,
			"head_world": head,
			"head_surface_delta_m": head.y - water_surface_y,
			"walkable": bool(terrain.call("is_walkable_at", anchor.x, anchor.y, movement.get("max_slope_degrees"))),
			"set_position_accepted": position_accepted,
			"screenshot": screenshot_path,
		})
	var file := FileAccess.open(ProjectSettings.globalize_path(OUTPUT), FileAccess.WRITE)
	assert(file != null)
	file.store_string(JSON.stringify({"method": "360 lake edge samples; search toward each source for nearest locally walkable anchor at 0.1 m steps, using terrain sampler; rendered poses only where viewer accepts position; existing fox/head-low clip; Head bone is only a proxy, no muzzle bone exists, no physical certification", "lake_candidates": candidates.slice(0, 12), "anchor_alternatives": pose_data}, "  "))
	file.close()
	print("009F water alternatives survey: ", JSON.stringify({"lake": candidates.slice(0, 3), "river": pose_data}))
	quit(0)
