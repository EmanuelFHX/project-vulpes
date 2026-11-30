extends SceneTree

const SCENE := "res://scenes/SimulationWorld3D.tscn"
const SAMPLE_SECONDS := 5.0
const CAMERA_CONTROLLER_SCRIPT := preload("res://scripts/SimulationCameraController3D.gd")

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("RAP-WORLD-008 benchmark requer sessão gráfica")
		quit(1)
		return
	var old_vsync := DisplayServer.window_get_vsync_mode()
	var old_max_fps := Engine.max_fps
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.max_fps = 0
	var world := (load(SCENE) as PackedScene).instantiate() as SimulationWorld3D
	root.add_child(world)
	await process_frame
	world.set_demo_enabled(false)
	world.set_day_fraction(0.5)
	var movement := world.get_node("IntegratedPreview/MovementRoot") as FoxMovementController3D
	var modes := CAMERA_CONTROLLER_SCRIPT.MODES
	for mode in modes:
		world.set_camera_mode(mode)
		await _sample("idle", String(mode), movement)
	world.set_camera_mode(&"terceira_pessoa")
	var position: Vector2 = movement.get_diagnostics().posicao_local
	var moving := world.request_action(&"approach", position + Vector2(10.0, 0.0))
	if moving:
		await _sample("movimento_visual", "terceira_pessoa", movement)
		movement.stop_movement()
	else:
		print("RAP-WORLD-008 BENCH | moving=not_sampled reason=target_rejected")
	print("RAP-WORLD-008 BENCH META | renderer=%s resolution=%s vsync=%d max_fps=%d gpu=%s cpu=%s weather=clear_visual_time=12:00" % [ProjectSettings.get_setting("rendering/renderer/rendering_method"), DisplayServer.window_get_size(), DisplayServer.window_get_vsync_mode(), Engine.max_fps, RenderingServer.get_video_adapter_name(), OS.get_processor_name()])
	DisplayServer.window_set_vsync_mode(old_vsync)
	Engine.max_fps = old_max_fps
	quit()

func _sample(activity: String, mode: String, movement: FoxMovementController3D) -> void:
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
	print("RAP-WORLD-008 BENCH | activity=%s camera=%s fps=%.2f frame_mean_ms=%.2f frame_max_ms=%.2f draw_calls=%.1f primitives=%.0f fox_speed=%.3f" % [activity, mode, frames / elapsed, frame_sum / frames * 1000.0, frame_max * 1000.0, draw_calls / frames, primitives / frames, movement.get_diagnostics().velocidade_mps])
