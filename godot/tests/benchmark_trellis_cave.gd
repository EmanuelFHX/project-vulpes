extends SceneTree

const ORIGINAL := "res://scenes/natures/structures/caves/cave_entrance_trellis.tscn"
const OPTIMIZED := "res://scenes/natures/structures/caves/cave_entrance_trellis_optimized.tscn"
const SAMPLE_SECONDS := 10.0


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var optimized := OS.get_cmdline_user_args().has("optimized")
	var packed := load(OPTIMIZED if optimized else ORIGINAL) as PackedScene
	assert(packed != null, "TRELLIS cave variant loads")
	var world := Node3D.new()
	root.add_child(world)
	var environment := Environment.new()
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = Color(0.42, 0.58, 0.66)
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color(0.58, 0.6, 0.62)
	environment.ambient_light_energy = 0.8
	var world_environment := WorldEnvironment.new()
	world_environment.environment = environment
	world.add_child(world_environment)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-43.0, -28.0, 0.0)
	sun.light_energy = 1.2
	world.add_child(sun)
	var floor := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(40.0, 40.0)
	floor.mesh = plane
	var floor_material := StandardMaterial3D.new()
	floor_material.albedo_color = Color(0.39, 0.42, 0.38)
	floor_material.roughness = 1.0
	floor.material_override = floor_material
	floor.position.y = -0.02
	world.add_child(floor)
	var cave := packed.instantiate() as Node3D
	cave.scale = Vector3.ONE * 8.0
	cave.position.y = 2.595
	cave.rotation.y = PI
	world.add_child(cave)
	var camera := Camera3D.new()
	camera.fov = 52.0
	camera.position = Vector3(0.0, 4.6, 11.5)
	world.add_child(camera)
	camera.look_at(Vector3(0.0, 2.6, 0.0), Vector3.UP)
	camera.current = true
	for _frame in range(90):
		await process_frame
	var frame_ms: Array[float] = []
	var primitive_counts: Array[float] = []
	var start := Time.get_ticks_msec()
	while float(Time.get_ticks_msec() - start) < SAMPLE_SECONDS * 1000.0:
		var before := Time.get_ticks_usec()
		await process_frame
		frame_ms.append(float(Time.get_ticks_usec() - before) / 1000.0)
		primitive_counts.append(float(Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)))
	frame_ms.sort()
	var mean_frame := _mean(frame_ms)
	var fps := 1000.0 / mean_frame if mean_frame > 0.0 else 0.0
	print("TRELLIS CAVE BENCHMARK | variant=%s renderer=OpenGL Compatibility resolution=%dx%d gpu=%s frames=%d mean_fps=%.2f mean_frame_ms=%.2f p95_frame_ms=%.2f mean_primitives=%.0f" % [
		"optimized_40000" if optimized else "original_281885",
		DisplayServer.window_get_size().x,
		DisplayServer.window_get_size().y,
		RenderingServer.get_video_adapter_name(),
		frame_ms.size(),
		fps,
		mean_frame,
		frame_ms[mini(frame_ms.size() - 1, int(floor((frame_ms.size() - 1) * 0.95)))],
		_mean(primitive_counts),
	])
	quit(0)


func _mean(values: Array[float]) -> float:
	var sum := 0.0
	for value in values:
		sum += value
	return sum / float(values.size()) if not values.is_empty() else 0.0
