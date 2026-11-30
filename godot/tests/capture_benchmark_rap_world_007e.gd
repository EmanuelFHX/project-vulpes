extends SceneTree

const SCENE := "res://scenes/SimulationWorld3D.tscn"
const OUTPUT := "res://../docs/assets/rap-world-007e"
const SAMPLE_SECONDS := 5.0

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("Capturas gráficas exigem execução standalone com janela.")
		quit(1)
		return
	var output_path := ProjectSettings.globalize_path(OUTPUT)
	DirAccess.make_dir_recursive_absolute(output_path)
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.max_fps = 0
	var world := (load(SCENE) as PackedScene).instantiate()
	root.add_child(world)
	for _frame in 60:
		await process_frame
	await create_timer(1.2).timeout
	await RenderingServer.frame_post_draw
	root.get_viewport().get_texture().get_image().save_png(output_path.path_join("hud-diagnostico-sem-sobreposicao.png"))
	var f8 := InputEventKey.new()
	f8.keycode = KEY_F8
	f8.pressed = true
	world._input(f8)
	for _frame in 2:
		await process_frame
	await RenderingServer.frame_post_draw
	root.get_viewport().get_texture().get_image().save_png(output_path.path_join("hud-rotas-sem-sobreposicao.png"))
	world._input(f8)
	await process_frame
	world.set_demo_enabled(false)
	world.get_node("SimulationDiagnostics").hide()
	var movement: FoxMovementController3D = world.get_node("IntegratedPreview/MovementRoot")
	var camera: Camera3D = world.get_node("IntegratedPreview/PreviewCamera")
	for time in [{"name": "meio-dia", "value": 0.5}, {"name": "entardecer", "value": 0.75}, {"name": "noite", "value": 0.875}]:
		world.set_day_fraction(time.value)
		world.set_camera_mode(&"panorâmica")
		for _frame in 90:
			await process_frame
			await RenderingServer.frame_post_draw
		var image := root.get_viewport().get_texture().get_image()
		image.save_png(output_path.path_join("panoramica_%s.png" % time.name))
	world.set_day_fraction(0.5)
	world.set_camera_mode(&"acompanhamento")
	for _frame in 90:
		await process_frame
		await RenderingServer.frame_post_draw
	root.get_viewport().get_texture().get_image().save_png(output_path.path_join("raposa_meio-dia.png"))
	for mode in ["parada_panorama", "parada_acompanhamento", "caminhando_acompanhamento"]:
		world.set_camera_mode(&"panorâmica" if mode.ends_with("panorama") else &"acompanhamento")
		if mode.begins_with("caminhando"):
			var position: Vector2 = movement.get_diagnostics().posicao_local
			world.set_visual_speed(0.23)
			world.set_target(Vector3(position.x + 3.0, 0.0, position.y))
		for _frame in 120:
			await process_frame
		var frames := 0
		var frame_ms_sum := 0.0
		var frame_ms_max := 0.0
		var draws := 0.0
		var primitives := 0.0
		var start_usec := Time.get_ticks_usec()
		var previous_usec := start_usec
		while float(Time.get_ticks_usec() - start_usec) < SAMPLE_SECONDS * 1000000.0:
			await process_frame
			var now := Time.get_ticks_usec()
			var frame_ms := float(now - previous_usec) / 1000.0
			previous_usec = now
			frame_ms_sum += frame_ms
			frame_ms_max = maxf(frame_ms_max, frame_ms)
			draws += Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)
			primitives += Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)
			frames += 1
		print("RAP-WORLD-007E BENCH | mode=%s fps=%.2f mean_ms=%.2f max_ms=%.2f draw_calls=%.1f primitives=%.0f resolution=%s vsync=off renderer=Compatibility gpu=%s" % [mode, frames * 1000.0 / frame_ms_sum, frame_ms_sum / frames, frame_ms_max, draws / frames, primitives / frames, root.get_viewport().get_visible_rect().size, RenderingServer.get_video_adapter_name()])
		if mode == "caminhando_acompanhamento":
			world.stop_movement()
			await process_frame
			await RenderingServer.frame_post_draw
			root.get_viewport().get_texture().get_image().save_png(output_path.path_join("raposa_caminhando.png"))
		else:
			await RenderingServer.frame_post_draw
			root.get_viewport().get_texture().get_image().save_png(output_path.path_join("%s.png" % mode))
	print("RAP-WORLD-007E CAPTURES=" + output_path)
	quit()
