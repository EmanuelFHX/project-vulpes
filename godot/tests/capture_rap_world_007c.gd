extends SceneTree

const PREVIEWS := {
	"bench": "res://scenes/FoxMovementPreview3D.tscn",
	"world": "res://scenes/FoxWorldMovementPreview3D.tscn",
}
const OUTPUT := "res://../docs/assets/rap-world-007c"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var output_path := ProjectSettings.globalize_path(OUTPUT)
	DirAccess.make_dir_recursive_absolute(output_path)
	var report := {
		"date": "2026-11-30",
		"resolution": DisplayServer.window_get_size(),
		"renderer": ProjectSettings.get_setting("rendering/renderer/rendering_method"),
		"gpu": RenderingServer.get_video_adapter_name(),
		"cpu": OS.get_processor_name(),
		"warmup_s": 2,
		"sample_duration_s": 5,
		"camera": "Bancada: câmera fixa próxima ao ponto inicial; world: PreviewCamera acompanha o pivô, offset (1.0,0.9,1.2).",
		"scenes": {},
	}
	for key in PREVIEWS:
		var packed := load(PREVIEWS[key]) as PackedScene
		var preview := packed.instantiate()
		root.add_child(preview)
		await create_timer(2.0).timeout
		var movement_path := "MovementYaw" if key == "bench" else "MovementRoot"
		var movement := preview.get_node(movement_path) as FoxMovementController3D
		if key == "world":
			var names := ["clareira", "floresta", "colinas", "rio", "lago"]
			for index in range(names.size()):
				preview.call("_select_route", index)
				assert(bool(preview.call("_position_route_start")), "Início de rota precisa ser caminhável: " + names[index])
				await create_timer(1.0).timeout
				await _capture(output_path.path_join("world-rota-" + names[index] + ".png"))
			preview.call("_select_route", 0)
			assert(bool(preview.call("_position_route_start")), "Clareira precisa ser caminhável")
			await create_timer(1.0).timeout
		await _capture(output_path.path_join(key + "-parada.png"))
		var idle := await _measure(5.0)
		movement.set_visual_speed(movement.walk_speed_mps)
		var target := Vector3(7.0, 0.0, 0.0) if key == "bench" else Vector3(10.0, 0.0, 0.0)
		var accepted := movement.set_authorized_target(target)
		assert(accepted, "Percurso curto de captura precisa ser caminhável: " + key)
		await create_timer(1.5).timeout
		await _capture(output_path.path_join(key + "-caminhando.png"))
		var moving := await _measure(5.0)
		report.scenes[key] = {"idle": idle, "moving": moving, "target_accepted": accepted}
		preview.queue_free()
		await process_frame
	var file := FileAccess.open(output_path.path_join("benchmark.json"), FileAccess.WRITE)
	file.store_string(JSON.stringify(report, "  "))
	file.close()
	print("CAPTURE_DIR=" + output_path)
	print(JSON.stringify(report, "  "))
	quit()

func _capture(path: String) -> void:
	for _i in range(3):
		await process_frame
	var image := root.get_texture().get_image()
	assert(image.save_png(path) == OK, "Falha ao salvar captura " + path)

func _measure(duration: float) -> Dictionary:
	var frames := 0
	var started := Time.get_ticks_usec()
	while float(Time.get_ticks_usec() - started) / 1000000.0 < duration:
		await process_frame
		frames += 1
	var elapsed := float(Time.get_ticks_usec() - started) / 1000000.0
	return {"frames": frames, "elapsed_s": elapsed, "fps": float(frames) / elapsed}
