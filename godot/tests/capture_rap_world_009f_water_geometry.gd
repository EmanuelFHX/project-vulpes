extends SceneTree

const WORLD_SCENE := preload("res://scenes/SimulationWorld3D.tscn")
const MANIFEST := "res://data/ecosystem_initial_v1.json"
const OUTPUT := "res://screenshots/rap-world-009f-supplement"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUTPUT))
	var manifest: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(MANIFEST))
	var world := WORLD_SCENE.instantiate() as Node3D
	root.add_child(world)
	for _frame in 60:
		await process_frame
	var terrain: Node = world.find_child("TerrainMesh", true, false)
	var water: Node = world.find_child("WaterPreview3D", true, false)
	var fox: Node3D = world.call("get_fox_visual")
	var movement: Node = world.get_node("IntegratedPreview/MovementRoot")
	var animation: Node = world.get_node("IntegratedPreview/MovementRoot/AnimationController")
	var skeleton: Skeleton3D
	var skeletons := fox.find_children("*", "Skeleton3D", true, false)
	if not skeletons.is_empty():
		skeleton = skeletons[0] as Skeleton3D
	assert(terrain != null and water != null and animation != null and skeleton != null)
	var bone_names: Array[String] = []
	for index in skeleton.get_bone_count():
		bone_names.append(skeleton.get_bone_name(index))
	print("009F fox bones: ", JSON.stringify(bone_names))
	world.call("set_camera_mode", &"livre")
	world.call("set_interface_mode", &"imersivo")
	var results: Array[Dictionary] = []
	for source in manifest.objects:
		if source.get("category") != "water":
			continue
		var id := str(source.object_id)
		var p: Dictionary = source.interaction_position
		var anchor := Vector3(float(p.x), 0.0, float(p.z))
		assert(bool(world.call("set_authorized_position", anchor)))
		var d: Vector2 = Vector2(float(source.position.x) - anchor.x, float(source.position.z) - anchor.z).normalized()
		movement.call("set_direction", d)
		var camera := world.get_node("IntegratedPreview/PreviewCamera") as Camera3D
		var surface_y := _surface_y(id, source, water)
		var pose_records: Dictionary = {}
		for pose in [&"Idle", &"Idle_2_HeadLow"]:
			assert(bool(animation.call("play_visual_animation", pose, true, 1.0)))
			for _frame in 90:
				await process_frame
			var head := _bone_world(skeleton, "Head")
			var jaw: Variant = _bone_world_first(skeleton, ["Jaw", "LowerJaw", "Muzzle", "Nose", "Snout", "Mouth"])
			pose_records[str(pose)] = {
				"head_world": head,
				"nearest_muzzle_named_bone": jaw,
				"head_to_surface_vertical_m": head.y - surface_y,
				"muzzle_to_surface_vertical_m": (jaw.y - surface_y) if jaw is Vector3 else null,
			}
			var forward := Vector3(d.x, 0.0, d.y)
			var side := Vector3(-forward.z, 0.0, forward.x)
			camera.global_position = fox.global_position + side * 3.0 + Vector3.UP * 1.25
			camera.look_at(fox.global_position.lerp(Vector3(float(source.position.x), surface_y, float(source.position.z)), 0.7), Vector3.UP)
			for _wait in 3:
				await process_frame
			var path := ProjectSettings.globalize_path("%s/%s-%s.png" % [OUTPUT, id, str(pose)])
			assert(root.get_texture().get_image().save_png(path) == OK)
			print("009F geometry capture: ", path)
		results.append({
			"id": id,
			"interaction_anchor": anchor,
			"source_position": source.position,
			"terrain_y": float(terrain.call("height_at", anchor.x, anchor.z)),
			"water_surface_y": surface_y,
			"source_to_anchor_horizontal_m": Vector2(float(source.position.x) - anchor.x, float(source.position.z) - anchor.z).length(),
			"walkable_at_anchor": bool(terrain.call("is_walkable_at", anchor.x, anchor.z, movement.get("max_slope_degrees"))),
			"poses": pose_records,
		})
	var evidence := {
		"method": "Godot 4.4 rendered scene; sampled terrain/water mesh properties; original fox skeleton; existing Idle and Idle_2_HeadLow clips; no physics inference",
		"bones": bone_names,
		"results": results,
	}
	var file := FileAccess.open(ProjectSettings.globalize_path("%s/geometry.json" % OUTPUT), FileAccess.WRITE)
	file.store_string(JSON.stringify(evidence, "  "))
	file.close()
	print(JSON.stringify(evidence))
	quit(0)

func _surface_y(id: String, source: Dictionary, water: Node) -> float:
	if id == "water-lake-01":
		return float(water.get("lake_level_m")) + float(water.get("lake_surface_offset_m"))
	return float(water.call("_river_level_with_lake_transition", float(source.position.z))) + float(water.get("river_surface_offset_m"))

func _bone_world(skeleton: Skeleton3D, bone_name: String) -> Vector3:
	var index := skeleton.find_bone(bone_name)
	assert(index >= 0, "Bone not found: " + bone_name)
	return (skeleton.global_transform * skeleton.get_bone_global_pose(index)).origin

func _bone_world_first(skeleton: Skeleton3D, names: Array[String]) -> Variant:
	for bone_name in names:
		var index := skeleton.find_bone(bone_name)
		if index >= 0:
			return (skeleton.global_transform * skeleton.get_bone_global_pose(index)).origin
	return null
