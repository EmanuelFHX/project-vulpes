extends SceneTree

const WORLD_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const PANORAMA_CAMERA := Vector3(6.0, 58.0, 92.0)
const PANORAMA_TARGET := Vector3(15.0, 2.0, -18.0)
const SAMPLE_SECONDS := 20.0


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var world := (load(WORLD_SCENE) as PackedScene).instantiate() as Node3D
	root.add_child(world)
	var base := world.get_node("WorldGeography3D") as Node3D
	var atmosphere_panel := base.get_node_or_null("AtmospherePanel") as CanvasLayer
	if atmosphere_panel != null:
		atmosphere_panel.visible = false
	var camera: Camera3D
	var mode := "panorama"
	if OS.get_cmdline_user_args().has("fox"):
		mode = "fox-height"
		camera = base.get_node("Cameras/FoxEyeCamera") as Camera3D
		var terrain := base.get_node("Terrain/TerrainMesh")
		camera.global_position = _terrain_point(terrain, 0.0, 0.0, 1.65)
		camera.look_at(_terrain_point(terrain, 12.0, -25.0, 4.0), Vector3.UP)
	else:
		camera = base.get_node("Cameras/InspectionCamera") as Camera3D
		camera.global_position = PANORAMA_CAMERA
		camera.look_at(PANORAMA_TARGET, Vector3.UP)
	camera.near = 0.1
	camera.far = 700.0
	camera.make_current()
	for _frame in range(120):
		await process_frame
	var frames: Array[float] = []
	var started := Time.get_ticks_msec()
	while float(Time.get_ticks_msec() - started) < SAMPLE_SECONDS * 1000.0:
		var frame_started := Time.get_ticks_usec()
		await process_frame
		frames.append(float(Time.get_ticks_usec() - frame_started) / 1000.0)
	frames.sort()
	var total := 0.0
	for duration in frames:
		total += duration
	var mean_ms := total / maxf(float(frames.size()), 1.0)
	var p95_ms := frames[mini(frames.size() - 1, int(floor((frames.size() - 1) * 0.95)))]
	print("RAP-WORLD-006 BENCHMARK | mode=%s renderer=OpenGL Compatibility resolution=%dx%d gpu=%s frames=%d fps=%.2f mean_ms=%.2f p95_ms=%.2f" % [
		mode, DisplayServer.window_get_size().x, DisplayServer.window_get_size().y,
		RenderingServer.get_video_adapter_name(), frames.size(), 1000.0 / mean_ms, mean_ms, p95_ms
	])
	world.free()
	await process_frame
	await RenderingServer.frame_post_draw
	quit(0)


func _terrain_point(terrain: Node, x: float, z: float, height_offset: float) -> Vector3:
	var point := Vector3(x, 0.0, z)
	point.y = float(terrain.call("height_at", x, z)) + height_offset
	return terrain.to_global(point)
