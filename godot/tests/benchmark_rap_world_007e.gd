extends SceneTree

const SCENE := "res://scenes/SimulationWorld3D.tscn"
const SAMPLE_SECONDS := 8.0

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("Benchmark gráfico exige execução standalone com janela; use capture_benchmark_rap_world_007e.gd para as três condições.")
		quit(1)
		return
	var old_vsync := DisplayServer.window_get_vsync_mode()
	var old_max_fps := Engine.max_fps
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.max_fps = 0
	var world := (load(SCENE) as PackedScene).instantiate()
	root.add_child(world)
	await process_frame
	var sim: Node = world
	sim.set_demo_enabled(false)
	sim.set_camera_mode(&"panorâmica")
	for _i in 120:
		await process_frame
	var frames := 0
	var elapsed := 0.0
	var frame_sum := 0.0
	var frame_max := 0.0
	var draw_calls := 0.0
	var primitives := 0.0
	var previous_usec := Time.get_ticks_usec()
	while elapsed < SAMPLE_SECONDS:
		await process_frame
		var now_usec := Time.get_ticks_usec()
		var dt := float(now_usec - previous_usec) / 1000000.0
		previous_usec = now_usec
		elapsed += dt
		frame_sum += dt
		frame_max = maxf(frame_max, dt)
		draw_calls += Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)
		primitives += Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)
		frames += 1
	print("RAP-WORLD-007E BENCH | mode=idle_panorama renderer=Compatibility res=%s vsync=%d fps=%.2f mean_ms=%.2f max_ms=%.2f draw_calls=%.1f primitives=%.0f" % [DisplayServer.window_get_size(), DisplayServer.window_get_vsync_mode(), frames / elapsed, frame_sum / frames * 1000.0, frame_max * 1000.0, draw_calls / frames, primitives / frames])
	DisplayServer.window_set_vsync_mode(old_vsync)
	Engine.max_fps = old_max_fps
	quit()
