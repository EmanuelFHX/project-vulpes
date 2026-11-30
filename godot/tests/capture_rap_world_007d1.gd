extends SceneTree

const PREVIEW := "res://scenes/WorldScalePreview3D.tscn"
const BASELINE := "res://../backups/rap-world-007d1-before/WorldGeography3DDecoratedOptimized.tscn"
const CURRENT := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const OUT := "res://../docs/assets/rap-world-007d1/captures"
const LOCATIONS := {
	"clareira": Vector2(0, 0), "floresta": Vector2(-48, 0), "coniferas": Vector2(-72, 12),
	"sopé_montanhas": Vector2(-34, 56), "caverna": Vector2(-80, -68),
	"rio": Vector2(61, 0), "lago": Vector2(40, 94),
}
const CAMERA_NAMES := ["orbital", "terceira_pessoa", "nivel_raposa", "lateral", "panoramica"]
const LOCATION_CAMERAS := [0, 1, 2, 3, 4, 4, 4]

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	var output := ProjectSettings.globalize_path(OUT)
	DirAccess.make_dir_recursive_absolute(output)
	for variant in ["antes", "consolidada"]:
		var packed := load(BASELINE if variant == "antes" else CURRENT) as PackedScene
		assert(packed != null, "A cena otimizada precisa abrir: " + variant)
		var preview := (load(PREVIEW) as PackedScene).instantiate() as Node3D
		var preview_script: Script = preview.get_script()
		preview.set_script(null)
		var old_world := preview.get_node("World")
		preview.remove_child(old_world)
		old_world.free()
		var movement_root := preview.get_node("MovementRoot")
		movement_root.owner = null
		preview.remove_child(movement_root)
		var world := packed.instantiate() as Node3D
		world.name = "World"
		preview.add_child(world)
		preview.move_child(world, 0)
		root.add_child(preview)
		await process_frame
		preview.add_child(movement_root)
		await process_frame
		preview.set_script(preview_script)
		preview.call("_ready")
		preview.set_process(false)
		for layer in preview.find_children("*", "CanvasLayer", true, false):
			layer.hide()
		var movement := preview.get_node("MovementRoot") as FoxMovementController3D
		var camera := preview.get_node("PreviewCamera") as Camera3D
		var terrain := preview.get_node("World/WorldGeography3D/Terrain/TerrainMesh") as Node3D
		var accepted: Array[String] = []
		for index in LOCATIONS.size():
			var key: String = LOCATIONS.keys()[index]
			var point: Vector2 = LOCATIONS[key]
			if not movement.set_position_immediate(Vector3(point.x, 0, point.y)):
				push_warning("Local rejeitado pelo sampler: " + key)
				continue
			accepted.append(key)
			var mode: int = LOCATION_CAMERAS[index]
			_set_camera(camera, movement, mode)
			for _frame in 30: await process_frame
			await _save(root, output.path_join("%s_%s_parada.png" % [variant, key]))
			if key == "clareira":
				movement.set_visual_speed(0.23)
				var local := terrain.to_local(movement.global_position)
				if movement.set_authorized_target(local + Vector3(4, 0, 0)):
					for _frame in 60:
						_set_camera(camera, movement, mode)
						await process_frame
					await _save(root, output.path_join("%s_clareira_caminhando.png" % variant))
				movement.stop_movement()
		for mode in CAMERA_NAMES.size():
			movement.set_position_immediate(Vector3.ZERO)
			_set_camera(camera, movement, mode)
			for _frame in 30: await process_frame
			await _save(root, output.path_join("%s_clareira_%s.png" % [variant, CAMERA_NAMES[mode]]))
		if variant == "consolidada":
			_set_camera(camera, movement, 2)
			for _frame in 30: await process_frame
			await _save(root, output.path_join("consolidada_clareira_grama_sombras_on.png"))
			var shadow_batches := 0
			for node in world.find_children("*", "MultiMeshInstance3D", true, false):
				var batch := node as MultiMeshInstance3D
				var asset := String(batch.get_meta("asset_path", ""))
				if asset.contains("/grass/") or asset.contains("/flowers/"):
					batch.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					shadow_batches += 1
			for _frame in 30: await process_frame
			await _save(root, output.path_join("consolidada_clareira_grama_sombras_off.png"))
			print("SHADOW_DIAGNOSTIC | groundcover_batches=%d; only this preview had their shadows disabled" % shadow_batches)
		print("007D.1 CAPTURE %s accepted=%s" % [variant, str(accepted)])
		preview.queue_free()
		await process_frame
		await process_frame
	print("CAPTURE_DIR=" + output)
	quit()

func _set_camera(camera: Camera3D, movement: Node3D, mode: int) -> void:
	var focus := movement.global_position + Vector3.UP * 0.35
	var offset: Vector3
	match mode:
		1: offset = Vector3(0, 1.55, 3.7)
		2: offset = Vector3(0, 0.45, 2.4)
		3: offset = Vector3(3.8, 1.05, 0)
		4: offset = Vector3(24, 18, 24)
		_: offset = Vector3(3.1, 2.8, 3.1)
	camera.global_position = movement.global_position + offset
	camera.look_at(focus, Vector3.UP)
	camera.make_current()

func _save(viewport: Viewport, path: String) -> void:
	var image := viewport.get_texture().get_image()
	assert(image.save_png(path) == OK, "Captura deve ser gravada: " + path)
