extends Node3D

const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const OPTIMIZED_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const PINE_SCENE := "res://scenes/natures/library/trees/pinetree_1.tscn"
const BIRCH_SCENE := "res://scenes/natures/library/trees/birchtree_1.tscn"
const BUSH_SCENE := "res://scenes/natures/library/bushes/bush_1.tscn"
const OUTPUT_DIR := "res://../docs/assets/rap-world-006a"
const CAMERA_POSITION := Vector3(6.0, 58.0, 92.0)
const CAMERA_TARGET := Vector3(15.0, 2.0, -18.0)


func _ready() -> void:
	call_deferred("_run")


func _run() -> void:
	var output := ProjectSettings.globalize_path(OUTPUT_DIR)
	DirAccess.make_dir_recursive_absolute(output)
	var transform_report: Dictionary = await _audit_baked_transforms()
	print("RAP-WORLD-006A TRANSFORM AUDIT | ", JSON.stringify(transform_report))
	await _capture_library_stage(output)
	await _capture_world(AUTHOR_SCENE, "autoria", output, false)
	await _capture_world(OPTIMIZED_SCENE, "otimizada", output, true)
	print("RAP-WORLD-006A graphical diagnostic captures completed: ", output)
	get_tree().quit()


func _capture_library_stage(output: String) -> void:
	var stage := Node3D.new()
	stage.name = "LibraryModelsNeutralLight"
	add_child(stage)
	var environment := Environment.new()
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = Color(0.48, 0.68, 0.82)
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color(0.72, 0.72, 0.72)
	environment.ambient_light_energy = 0.8
	var world_environment := WorldEnvironment.new()
	world_environment.environment = environment
	stage.add_child(world_environment)
	var light := DirectionalLight3D.new()
	light.rotation_degrees.x = 54.0
	light.light_energy = 0.96
	light.shadow_enabled = true
	stage.add_child(light)
	var floor_mesh := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(28.0, 18.0)
	floor_mesh.mesh = plane
	var floor_material := StandardMaterial3D.new()
	floor_material.albedo_color = Color(0.30, 0.34, 0.25)
	floor_mesh.material_override = floor_material
	floor_mesh.position.y = -0.05
	stage.add_child(floor_mesh)
	var models := [PINE_SCENE, BIRCH_SCENE, BUSH_SCENE]
	for index in range(models.size()):
		var packed := load(models[index]) as PackedScene
		if packed == null:
			push_error("Diagnostic model unavailable: " + models[index])
			continue
		var model := packed.instantiate() as Node3D
		model.position = Vector3((index - 1) * 7.0, 0.0, 0.0)
		stage.add_child(model)
	var camera := Camera3D.new()
	camera.position = Vector3(-7.0, 4.0, 10.0)
	camera.fov = 48.0
	camera.look_at(Vector3(-7.0, 2.2, 0.0), Vector3.UP)
	camera.current = true
	stage.add_child(camera)
	await _settle()
	await _save_capture(output.path_join("A-modelos-originais-luz-neutra.png"))
	light.queue_free()
	var atmosphere_light := DirectionalLight3D.new()
	atmosphere_light.set_script(load("res://scripts/DayNightPreview3D.gd"))
	stage.add_child(atmosphere_light)
	await _settle()
	atmosphere_light.call("set_day_fraction", 0.5)
	await _settle()
	await _save_capture(output.path_join("B-modelos-originais-atmosfera-meio-dia.png"))
	stage.queue_free()
	await get_tree().process_frame


func _capture_world(scene_path: String, label: String, output: String, capture_cycle: bool) -> void:
	var packed := load(scene_path) as PackedScene
	if packed == null:
		push_error("Diagnostic world unavailable: " + scene_path)
		return
	var world := packed.instantiate() as Node3D
	add_child(world)
	await _settle()
	var base := world.get_node_or_null("WorldGeography3D") as Node3D
	if base == null:
		push_error("WorldGeography3D root missing in " + scene_path)
		world.queue_free()
		return
	var camera := Camera3D.new()
	camera.name = "RAPWorld006ADiagnosticCamera"
	world.add_child(camera)
	camera.near = 0.1
	camera.far = 700.0
	camera.fov = 60.0
	camera.global_position = CAMERA_POSITION
	camera.look_at(CAMERA_TARGET, Vector3.UP)
	camera.make_current()
	var light := base.get_node("Environment/DirectionalLight3D") as DirectionalLight3D
	var atmosphere := base.get_node_or_null("AtmospherePanel") as CanvasLayer
	if atmosphere != null:
		atmosphere.visible = false
	light.call("set_day_fraction", 0.5)
	var pine_position := _nearest_pine_position(world, CAMERA_TARGET, capture_cycle)
	print("RAP-WORLD-006A PINE TARGET | ", label, " | ", pine_position)
	camera.global_position = pine_position + Vector3(0.0, 4.0, 12.0)
	camera.look_at(pine_position + Vector3(0.0, 2.5, 0.0), Vector3.UP)
	await _settle()
	await _save_capture(output.path_join("%s-conifera-meio-dia.png" % label))
	camera.global_position = pine_position + Vector3(0.0, 1.7, 9.0)
	camera.look_at(pine_position + Vector3(0.0, 1.5, 0.0), Vector3.UP)
	await _settle()
	await _save_capture(output.path_join("%s-floresta-nivel-raposa.png" % label))
	if capture_cycle:
		for candidate in world.find_children("*", "MultiMeshInstance3D", true, false):
			var batch := candidate as MultiMeshInstance3D
			if String(batch.get_meta("asset_path", "")) == PINE_SCENE:
				batch.lod_bias = 100.0
		await _settle()
		await _save_capture(output.path_join("%s-conifera-lod-detalhe-maximo.png" % label))
	camera.global_position = CAMERA_POSITION
	camera.look_at(CAMERA_TARGET, Vector3.UP)
	if capture_cycle:
		var phases := [
			{"name": "amanhecer", "fraction": 0.25},
			{"name": "meio-dia", "fraction": 0.5},
			{"name": "entardecer", "fraction": 0.75},
			{"name": "noite", "fraction": 0.875},
		]
		for phase in phases:
			light.call("set_day_fraction", phase.fraction)
			await _settle()
			await _save_capture(output.path_join("%s-%s.png" % [label, phase.name]))
		var environment := (base.get_node("Environment/WorldEnvironment") as WorldEnvironment).environment
		environment.background_mode = Environment.BG_COLOR
		environment.background_color = Color(0.48, 0.68, 0.82)
		environment.sky = null
		environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
		environment.ambient_light_color = Color(0.48, 0.56, 0.45)
		environment.ambient_light_energy = 1.06
		environment.fog_enabled = false
		light.rotation.y = 0.0
		light.rotation_degrees.x = 90.0
		light.light_energy = 0.96
		light.light_color = Color.WHITE
		await _settle()
		await _save_capture(output.path_join("E-ambiente-anterior-meio-dia.png"))
	else:
		light.call("set_day_fraction", 0.5)
		await _settle()
		await _save_capture(output.path_join("%s-meio-dia.png" % label))
	for visual_target in [
		{"name": "betula", "asset": BIRCH_SCENE},
		{"name": "arbusto", "asset": BUSH_SCENE},
	]:
		var target_position := _nearest_asset_position(world, CAMERA_TARGET, String(visual_target.asset), capture_cycle)
		camera.global_position = target_position + Vector3(0.0, 2.0, 8.0)
		camera.look_at(target_position + Vector3(0.0, 1.4, 0.0), Vector3.UP)
		await _settle()
		await _save_capture(output.path_join("%s-%s-meio-dia.png" % [label, String(visual_target.name)]))
	world.queue_free()
	await get_tree().process_frame


func _nearest_pine_position(world: Node3D, target: Vector3, optimized: bool) -> Vector3:
	var best_position := target
	var best_distance := INF
	if optimized:
		for candidate in world.find_children("*", "MultiMeshInstance3D", true, false):
			var batch := candidate as MultiMeshInstance3D
			if String(batch.get_meta("asset_path", "")) != PINE_SCENE or batch.multimesh == null:
				continue
			for index in batch.multimesh.instance_count:
				var position := batch.global_transform * batch.multimesh.get_instance_transform(index).origin
				var distance := Vector2(position.x - target.x, position.z - target.z).length_squared()
				if distance < best_distance:
					best_distance = distance
					best_position = position
	else:
		for candidate in world.find_children("*", "Node3D", true, false):
			if not candidate.get_meta("vegetation_painter_managed", false):
				continue
			if String(candidate.get_meta("vegetation_asset_path", "")) != PINE_SCENE:
				continue
			var position := (candidate as Node3D).global_position
			var distance := Vector2(position.x - target.x, position.z - target.z).length_squared()
			if distance < best_distance:
				best_distance = distance
				best_position = position
	return best_position


func _nearest_asset_position(world: Node3D, target: Vector3, asset_path: String, optimized: bool) -> Vector3:
	var best_position := target
	var best_distance := INF
	if optimized:
		for candidate in world.find_children("*", "MultiMeshInstance3D", true, false):
			var batch := candidate as MultiMeshInstance3D
			if String(batch.get_meta("asset_path", "")) != asset_path or batch.multimesh == null:
				continue
			for index in batch.multimesh.instance_count:
				var position := batch.global_transform * batch.multimesh.get_instance_transform(index).origin
				var distance := Vector2(position.x - target.x, position.z - target.z).length_squared()
				if distance < best_distance:
					best_distance = distance
					best_position = position
	else:
		for candidate in world.find_children("*", "Node3D", true, false):
			if not candidate.get_meta("vegetation_painter_managed", false):
				continue
			var candidate_asset := String(candidate.get_meta("vegetation_asset_path", ""))
			if candidate_asset.is_empty():
				candidate_asset = String(candidate.scene_file_path)
			if candidate_asset != asset_path:
				continue
			var position := (candidate as Node3D).global_position
			var distance := Vector2(position.x - target.x, position.z - target.z).length_squared()
			if distance < best_distance:
				best_distance = distance
				best_position = position
	return best_position


func _audit_baked_transforms() -> Dictionary:
	var authored := (load(AUTHOR_SCENE) as PackedScene).instantiate() as Node3D
	var optimized := (load(OPTIMIZED_SCENE) as PackedScene).instantiate() as Node3D
	get_tree().root.add_child(authored)
	get_tree().root.add_child(optimized)
	await get_tree().process_frame
	var expected: Dictionary = {}
	for candidate in authored.find_children("*", "Node3D", true, false):
		if not candidate.get_meta("vegetation_painter_managed", false):
			continue
		var parent := candidate.get_parent()
		if parent != null and parent.get_meta("vegetation_painter_managed", false):
			continue
		var asset := String(candidate.get_meta("vegetation_asset_path", ""))
		if asset.is_empty():
			asset = String(candidate.scene_file_path)
		var meshes: Array[MeshInstance3D] = []
		_collect_meshes(candidate, meshes)
		for mesh_node in meshes:
			var key := asset + "|" + str(candidate.get_path_to(mesh_node))
			if not expected.has(key):
				expected[key] = []
			expected[key].append(authored.global_transform.affine_inverse() * mesh_node.global_transform)
	var actual: Dictionary = {}
	var generated := optimized.get_node_or_null("VegetationMultiMeshBatches")
	if generated != null:
		for batch in generated.get_children():
			if not batch is MultiMeshInstance3D or batch.multimesh == null:
				continue
			var key := String(batch.get_meta("asset_path", "")) + "|" + String(batch.get_meta("mesh_path", ""))
			if not actual.has(key):
				actual[key] = []
			for index in batch.multimesh.instance_count:
				actual[key].append(batch.multimesh.get_instance_transform(index))
	var expected_count := 0
	var actual_count := 0
	var matched_count := 0
	var mismatched_keys: Array[String] = []
	for key in expected:
		var wanted: Array = expected[key]
		var found: Array = actual.get(key, [])
		expected_count += wanted.size()
		actual_count += found.size()
		var used: Dictionary = {}
		var key_matches := 0
		for wanted_transform in wanted:
			for index in found.size():
				if used.has(index):
					continue
				if _transforms_equal(wanted_transform, found[index]):
					used[index] = true
					matched_count += 1
					key_matches += 1
					break
		if key_matches != wanted.size() or found.size() != wanted.size():
			mismatched_keys.append("%s wanted=%d found=%d matched=%d" % [key, wanted.size(), found.size(), key_matches])
	authored.free()
	optimized.free()
	return {
		"expected_mesh_instances": expected_count,
		"optimized_mesh_instances": actual_count,
		"matched_transforms": matched_count,
		"mismatched_keys": mismatched_keys,
		"all_transforms_match": expected_count == actual_count and expected_count == matched_count,
	}


func _collect_meshes(node: Node, result: Array[MeshInstance3D]) -> void:
	if node is MeshInstance3D and node.mesh != null:
		result.append(node as MeshInstance3D)
	for child in node.get_children():
		_collect_meshes(child, result)


func _transforms_equal(a: Transform3D, b: Transform3D) -> bool:
	return a.origin.distance_to(b.origin) < 0.0001 \
		and a.basis.x.distance_to(b.basis.x) < 0.0001 \
		and a.basis.y.distance_to(b.basis.y) < 0.0001 \
		and a.basis.z.distance_to(b.basis.z) < 0.0001


func _settle() -> void:
	for _frame in range(8):
		await get_tree().process_frame
	await RenderingServer.frame_post_draw


func _save_capture(path: String) -> void:
	var image := get_viewport().get_texture().get_image()
	var result := image.save_png(path)
	if result != OK:
		push_error("Failed to save diagnostic capture %s (%d)" % [path, result])
	else:
		print("RAP-WORLD-006A CAPTURE | ", path)
