extends SceneTree

const WORLD_SCENE := "res://scenes/WorldScalePreview3D.tscn"
const GALLERY_SCENE := "res://scenes/WorldScaleGallery3D.tscn"
const OUT_DIR := "res://../docs/assets/rap-world-007d"
const CAMERA_NAMES := ["Orbital", "Terceira pessoa", "Nível da raposa", "Lateral", "Aérea"]

var _measurements: Array[Dictionary] = []

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var original_vsync_mode := DisplayServer.window_get_vsync_mode()
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	var output_dir := ProjectSettings.globalize_path(OUT_DIR)
	DirAccess.make_dir_recursive_absolute(output_dir)
	var preview := (load(WORLD_SCENE) as PackedScene).instantiate() as Node3D
	root.add_child(preview)
	await create_timer(2.0).timeout
	var controller: Node3D = preview
	for location_index in range(5):
		controller.call("_set_proposal", false)
		controller.call("_select_location", location_index)
		controller.call("_set_camera_mode", [0, 1, 3, 4, 2][location_index])
		await _settle(24)
		await _capture(output_dir, "mundo-%d-atual.png" % location_index)
		controller.call("_set_proposal", true)
		await _settle(24)
		await _capture(output_dir, "mundo-%d-proposta.png" % location_index)
	controller.call("_select_location", 0)
	controller.call("_set_proposal", false)
	await _settle(20)
	await _capture(output_dir, "mundo-clareira-parada-atual.png")
	controller.call("_walk_forward")
	await create_timer(1.2).timeout
	await _capture(output_dir, "mundo-clareira-caminhando-atual.png")
	var movement := controller.get("_movement") as FoxMovementController3D
	movement.stop_movement()
	controller.call("_select_location", 0)
	controller.call("_set_proposal", true)
	await _settle(20)
	controller.call("_walk_forward")
	await create_timer(1.2).timeout
	await _capture(output_dir, "mundo-clareira-caminhando-proposta.png")
	movement.stop_movement()
	controller.call("_set_proposal", false)
	controller.call("_select_location", 0)
	for mode in range(5):
		controller.call("_set_camera_mode", mode)
		movement.stop_movement()
		await _measure("mundo", "escala_atual", "parado", CAMERA_NAMES[mode], 1.5, 4.0)
	for proposal in [false, true]:
		controller.call("_set_proposal", proposal)
		controller.call("_select_location", 0)
		controller.call("_set_camera_mode", 1)
		movement.stop_movement()
		await _measure("mundo", "proposta" if proposal else "escala_atual", "parado", "terceira_pessoa", 2.0, 5.0)
		movement.set_visual_speed(0.71)
		var terrain := controller.get_node("World/WorldGeography3D/Terrain/TerrainMesh") as Node3D
		var local := terrain.to_local(movement.global_position)
		movement.set_authorized_target(local + Vector3(10.0, 0.0, 0.0))
		await _measure("mundo", "proposta" if proposal else "escala_atual", "movimento", "terceira_pessoa", 2.0, 5.0)
		movement.stop_movement()
	controller.queue_free()
	await process_frame
	var gallery := (load(GALLERY_SCENE) as PackedScene).instantiate()
	root.add_child(gallery)
	await create_timer(2.0).timeout
	await _capture(output_dir, "galeria-escala-comparacao.png")
	gallery.call("_focus_group", 2)
	await _settle(30)
	await _capture(output_dir, "galeria-escala-arvores-arbustos.png")
	gallery.call("_focus_group", 1)
	await _settle(30)
	await _capture(output_dir, "galeria-escala-gramas-raposa.png")
	await _measure("galeria", "atual_e_proposta", "parado", "visao_geral", 2.0, 5.0)
	var report := {
		"date": "2026-11-30", "godot": Engine.get_version_info(),
		"renderer": ProjectSettings.get_setting("rendering/renderer/rendering_method"),
		"resolution": root.get_viewport().get_visible_rect().size,
		"cpu": "AMD Ryzen 5 5500", "gpu": "AMD Radeon RX 580 2048SP",
		"warmup_s_by_group": {"world_cameras": 1.5, "world_idle_moving": 2.0, "gallery": 2.0},
		"sample_duration_s_by_group": {"world_cameras": 4.0, "world_idle_moving": 5.0, "gallery": 5.0},
		"vsync_or_frame_cap": "VSync temporarily disabled by this capture script for uncapped measurement, then restored before exit; project settings unchanged.",
		"measurements": _measurements,
		"notes": "A mesma máquina, resolução e renderer foram usados para escala atual/proposta. A medição da galeria inclui os pares atual+proposta de assets e duas raposas animadas. As escalas experimentais afetam somente buffers MultiMesh nesta cena.",
	}
	var file := FileAccess.open(output_dir.path_join("benchmark.json"), FileAccess.WRITE)
	file.store_string(JSON.stringify(report, "  "))
	file.close()
	print("CAPTURES=%s" % output_dir)
	print(JSON.stringify(report, "  "))
	DisplayServer.window_set_vsync_mode(original_vsync_mode)
	quit()

func _measure(scene_name: String, variant: String, state: String, camera_name: String, warmup_s: float, duration_s: float) -> void:
	await create_timer(warmup_s).timeout
	var frame_start := Engine.get_process_frames()
	var tick_start := Time.get_ticks_usec()
	await create_timer(duration_s).timeout
	var elapsed := float(Time.get_ticks_usec() - tick_start) / 1000000.0
	var frames := Engine.get_process_frames() - frame_start
	_measurements.append({"scene": scene_name, "variant": variant, "state": state, "camera": camera_name, "warmup_s": warmup_s, "duration_s": elapsed, "frames": frames, "fps": float(frames) / maxf(elapsed, 0.001), "ms_per_frame": 1000.0 * elapsed / maxf(float(frames), 1.0)})

func _capture(output_dir: String, filename: String) -> void:
	var image := root.get_viewport().get_texture().get_image()
	image.save_png(output_dir.path_join(filename))

func _settle(frames: int) -> void:
	for _index in range(frames):
		await process_frame
