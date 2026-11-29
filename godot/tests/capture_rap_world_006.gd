extends SceneTree

const WORLD_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const PANORAMA_CAMERA := Vector3(6.0, 58.0, 92.0)
const PANORAMA_TARGET := Vector3(15.0, 2.0, -18.0)
const OUTPUT_DIR := "res://../docs/assets/rap-world-006"

var _world: Node3D
var _base: Node3D
var _camera: Camera3D
var _light: DirectionalLight3D


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var authored_mode := OS.get_cmdline_user_args().has("authored")
	var packed := load(AUTHOR_SCENE if authored_mode else WORLD_SCENE) as PackedScene
	assert(packed != null, "Could not load optimized world scene")
	_world = packed.instantiate() as Node3D
	root.add_child(_world)
	_base = _world.get_node("WorldGeography3D") as Node3D
	_camera = _base.get_node("Cameras/InspectionCamera") as Camera3D
	_light = _base.get_node("Environment/DirectionalLight3D") as DirectionalLight3D
	var atmosphere_panel := _base.get_node_or_null("AtmospherePanel") as CanvasLayer
	if atmosphere_panel != null:
		atmosphere_panel.visible = false
	_camera.near = 0.1
	_camera.far = 700.0
	await _settle()
	var batch_count := 0
	var foliage_instances := 0
	var batch_shadows: Dictionary = {"groundcover_on": 0, "groundcover_off": 0, "other_on": 0, "other_off": 0}
	for batch in _world.find_children("*", "MultiMeshInstance3D", true, false):
		batch_count += 1
		var multimesh_batch := batch as MultiMeshInstance3D
		foliage_instances += multimesh_batch.multimesh.instance_count if multimesh_batch.multimesh != null else 0
		var asset_path := String(multimesh_batch.get_meta("asset_path", ""))
		var groundcover := asset_path.contains("/grass/") or asset_path.contains("/flowers/")
		var shadow_key := "groundcover_" if groundcover else "other_"
		shadow_key += "on" if multimesh_batch.cast_shadow != GeometryInstance3D.SHADOW_CASTING_SETTING_OFF else "off"
		batch_shadows[shadow_key] = int(batch_shadows[shadow_key]) + 1
	print("MULTIMESH PRESERVATION | batches=%d instances=%d shadow_categories=%s" % [batch_count, foliage_instances, str(batch_shadows)])
	print("SHADOW SETTINGS | enabled=%s bias=%.4f normal_bias=%.3f distance=%.1f angular=%.2f opacity=%.2f" % [_light.shadow_enabled, _light.shadow_bias, _light.shadow_normal_bias, _light.directional_shadow_max_distance, _light.light_angular_distance, _light.shadow_opacity])
	var vegetation_root := _world.find_child("VegetationMultiMeshBatches", true, false)
	if vegetation_root != null:
		print("MULTIMESH REPRESENTED ROOTS | %d (10,008 painter plants + the pre-existing manual tree)" % int(vegetation_root.get_meta("instance_count", -1)))
	if not authored_mode:
		var represented_roots := int(vegetation_root.get_meta("instance_count", -1)) if vegetation_root != null else -1
		print("PRESERVATION CHECKS | batches_112=%s painter_10008_plus_manual_1=%s" % [str(batch_count == 112), str(represented_roots == 10009)])
	else:
		var painted_roots := 0
		for candidate in _world.find_children("*", "Node3D", true, false):
			if candidate.get_meta("vegetation_painter_managed", false):
				var parent := candidate.get_parent()
				if parent == null or not parent.get_meta("vegetation_painter_managed", false):
					painted_roots += 1
		print("AUTHORED VEGETATION ROOTS | %d" % painted_roots)
		print("PRESERVATION CHECK | authored_roots_10008=%s" % str(painted_roots == 10008))
	if not authored_mode:
		print("PRESERVATION CHECKS | trellis_loaded=%s terrain_shadow_off=%s" % [str(_world.get_node_or_null("NaturalStructuresRAP005/Cave01/UserCaveAsset/Model") != null), str((_base.get_node("Terrain/TerrainMesh") as MeshInstance3D).cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF)])
	var output := ProjectSettings.globalize_path(OUTPUT_DIR)
	DirAccess.make_dir_recursive_absolute(output)
	if OS.get_cmdline_user_args().has("before"):
		_restore_reference_atmosphere()
		await _capture("before-panorama.png", PANORAMA_CAMERA, PANORAMA_TARGET)
		var terrain := _base.get_node("Terrain/TerrainMesh")
		var fox_position := _terrain_point(terrain, 0.0, 0.0, 1.65)
		var fox_target := _terrain_point(terrain, 12.0, -25.0, 4.0)
		await _capture("before-fox-spawn.png", fox_position, fox_target)
		var river_x := float(terrain.call("river_center_x", 48.0))
		await _capture("before-rio.png", _terrain_point(terrain, river_x - 15.0, 63.0, 3.5), Vector3(river_x, float(terrain.call("river_level", 48.0)) + 0.025, 48.0))
		var cave := _world.get_node_or_null("NaturalStructuresRAP005/Cave01") as Node3D
		if cave != null:
			await _capture("before-cave-day.png", cave.to_global(Vector3(0.0, 3.0, 11.0)), cave.to_global(Vector3(0.0, 2.0, 0.0)))
	else:
		var samples := [
			{"label": "amanhecer", "fraction": 0.25},
			{"label": "meio-dia", "fraction": 0.5},
			{"label": "entardecer", "fraction": 0.75},
			{"label": "noite", "fraction": 0.875},
		]
		if authored_mode:
			samples = [{"label": "autoria-meio-dia", "fraction": 0.5}]
		for sample in samples:
			_light.call("set_day_fraction", sample.fraction)
			var active_sky := (_base.get_node("Environment/WorldEnvironment") as WorldEnvironment).environment.sky.sky_material as ShaderMaterial
			print("ATMOSPHERE PHASE | %s f=%.3f energy=%.3f fog=%.5f sky_top=%s horizon=%s" % [sample.label, _light.day_fraction, _light.light_energy, (_base.get_node("Environment/WorldEnvironment") as WorldEnvironment).environment.fog_density, str(active_sky.get_shader_parameter("sky_top_color")), str(active_sky.get_shader_parameter("horizon_color"))])
			await _settle()
			await _capture("%s-panorama.png" % sample.label, PANORAMA_CAMERA, PANORAMA_TARGET)
			var terrain := _base.get_node("Terrain/TerrainMesh")
			var fox_position := _terrain_point(terrain, 0.0, 0.0, 1.65)
			var fox_target := _terrain_point(terrain, 12.0, -25.0, 4.0)
			await _capture("%s-altura-raposa.png" % sample.label, fox_position, fox_target)
			var forest_camera := _terrain_point(terrain, 34.0, 72.0, 1.65)
			var forest_target := _terrain_point(terrain, 45.0, 42.0, 3.0)
			await _capture("%s-interior-floresta.png" % sample.label, forest_camera, forest_target)
			var river_center_x := float(terrain.call("river_center_x", 48.0))
			var riverside_camera := _terrain_point(terrain, river_center_x - 15.0, 63.0, 3.5)
			var riverside_target := Vector3(river_center_x, float(terrain.call("river_level", 48.0)) + 0.025, 48.0)
			await _capture("%s-rio-lago.png" % sample.label, riverside_camera, riverside_target)
			if sample.label == "meio-dia":
				var cave := _world.get_node_or_null("NaturalStructuresRAP005/Cave01") as Node3D
				if cave != null:
					await _capture("caverna-diurna.png", cave.to_global(Vector3(0.0, 3.0, 11.0)), cave.to_global(Vector3(0.0, 2.0, 0.0)))
				await _capture("lago-diurno.png", Vector3(110.0, 7.0, 112.0), Vector3(78.0, 0.45, 88.0))
	_light.call("set_day_fraction", 0.5)
	if atmosphere_panel != null and not authored_mode:
		atmosphere_panel.visible = true
		atmosphere_panel.call("_toggle_details")
		await _capture("painel-atmosferico.png", PANORAMA_CAMERA, PANORAMA_TARGET)
	print("RAP-WORLD-006 CAPTURES | completed")
	_world.queue_free()
	await process_frame
	await RenderingServer.frame_post_draw
	quit(0)


func _settle() -> void:
	for _frame in range(5):
		await process_frame
	await RenderingServer.frame_post_draw


func _capture(filename: String, camera_position: Vector3, target: Vector3) -> void:
	_camera.global_position = camera_position
	_camera.look_at(target, Vector3.UP)
	_camera.make_current()
	await _settle()
	var image := root.get_texture().get_image()
	var path := ProjectSettings.globalize_path(OUTPUT_DIR.path_join(filename))
	assert(image.save_png(path) == OK, "Could not save " + filename)
	print("RAP-WORLD-006 CAPTURE | %s | %dx%d" % [filename, image.get_width(), image.get_height()])


func _terrain_point(terrain: Node, x: float, z: float, height_offset: float) -> Vector3:
	var local_point := Vector3(x, 0.0, z)
	local_point.y = float(terrain.call("height_at", x, z)) + height_offset
	return terrain.to_global(local_point)


func _restore_reference_atmosphere() -> void:
	_light.shadow_opacity = 1.0
	_light.light_angular_distance = 0.0
	var environment := (_base.get_node("Environment/WorldEnvironment") as WorldEnvironment).environment
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = Color(0.48, 0.68, 0.82, 1.0)
	environment.sky = null
	environment.ambient_light_source = 2
	environment.ambient_light_color = Color(0.48, 0.56, 0.45, 1.0)
	environment.ambient_light_energy = 1.06
	environment.fog_enabled = false
	var fraction := 0.43
	var solar_altitude := sin((fraction - 0.25) * TAU)
	var daylight := maxf(0.12, solar_altitude)
	_light.rotation_degrees.x = rad_to_deg(asin(clampf(solar_altitude, -1.0, 1.0)))
	_light.light_energy = lerpf(0.10, 0.96, daylight)
	_light.light_color = Color(1.0, lerpf(0.78, 0.98, daylight), lerpf(0.60, 0.91, daylight))
	var water := _base.get_node_or_null("Water/WaterPreview3D")
	if water != null and water.has_method("set_atmosphere_look"):
		water.call("set_atmosphere_look", Color.WHITE, 1.0)
