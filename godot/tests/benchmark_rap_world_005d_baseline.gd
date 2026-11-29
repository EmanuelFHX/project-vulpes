extends SceneTree

const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const OPTIMIZED_SCENE := "res://../backups/RAP-WORLD-005D-approved-integration/WorldGeography3DDecoratedOptimized.tscn"
const PANORAMA_CAMERA := Vector3(6.0, 58.0, 92.0)
const PANORAMA_TARGET := Vector3(15.0, 2.0, -18.0)
const SAMPLE_SECONDS := 20.0

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var args := OS.get_cmdline_user_args()
	var optimized := args.has("optimized")
	var scene_path := OPTIMIZED_SCENE if optimized else AUTHOR_SCENE
	var packed := load(scene_path) as PackedScene
	assert(packed != null, "Benchmark scene loads: " + scene_path)
	var world := packed.instantiate() as Node3D
	root.add_child(world)
	await process_frame
	await process_frame
	var base := world.get_node("WorldGeography3D")
	var camera := base.get_node("Cameras/InspectionCamera") as Camera3D
	camera.near = 0.1
	camera.far = 700.0
	camera.global_position = PANORAMA_CAMERA
	camera.look_at(PANORAMA_TARGET, Vector3.UP)
	camera.make_current()
	for _frame in range(120):
		await process_frame
	var frame_ms: Array[float] = []
	var draw_calls: Array[float] = []
	var primitives: Array[float] = []
	var sample_start := Time.get_ticks_msec()
	while float(Time.get_ticks_msec() - sample_start) < SAMPLE_SECONDS * 1000.0:
		var before := Time.get_ticks_usec()
		await process_frame
		frame_ms.append(float(Time.get_ticks_usec() - before) / 1000.0)
		draw_calls.append(float(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)))
		primitives.append(float(Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)))
	frame_ms.sort()
	draw_calls.sort()
	var mean_frame := _mean(frame_ms)
	var fps := 1000.0 / mean_frame if mean_frame > 0.0 else 0.0
	var p95_frame := frame_ms[mini(frame_ms.size() - 1, int(floor((frame_ms.size() - 1) * 0.95)))]
	var avg_draw := _mean(draw_calls)
	var avg_primitives := _mean(primitives)
	var nodes := _count_nodes(world)
	var meshes := world.find_children("*", "MeshInstance3D", true, false).size()
	var multimesh_batches := world.find_children("*", "MultiMeshInstance3D", true, false).size()
	var managed := _count_managed(world)
	var shadow_casters := 0
	for geometry in world.find_children("*", "GeometryInstance3D", true, false):
		if geometry.cast_shadow != GeometryInstance3D.SHADOW_CASTING_SETTING_OFF:
			shadow_casters += 1
	var sun := base.get_node("Environment/DirectionalLight3D") as DirectionalLight3D
	print("RAP-WORLD-004D BENCHMARK | mode=%s renderer=OpenGL Compatibility resolution=%dx%d hardware=%s frames=%d mean_fps=%.2f mean_frame_ms=%.2f p95_frame_ms=%.2f mean_draw_calls=%.1f mean_primitives=%.1f nodes=%d mesh_nodes=%d multimesh_batches=%d managed_roots=%d shadow_casters=%d directional_shadows=%s static_mib=%.1f objects=%d" % [
		"optimized" if optimized else "authored", DisplayServer.window_get_size().x, DisplayServer.window_get_size().y,
		RenderingServer.get_video_adapter_name(), frame_ms.size(), fps, mean_frame, p95_frame, avg_draw, avg_primitives, nodes, meshes, multimesh_batches, managed, shadow_casters, str(sun.shadow_enabled),
		float(Performance.get_monitor(Performance.MEMORY_STATIC)) / 1048576.0, int(Performance.get_monitor(Performance.OBJECT_COUNT))
	])
	var output_name := "rap-world-005d-trellis-baseline.png" if optimized else "rap-world-004d-before.png"
	var output_dir := ProjectSettings.globalize_path("res://../docs/assets")
	DirAccess.make_dir_recursive_absolute(output_dir)
	await process_frame
	var image := root.get_texture().get_image()
	assert(image.save_png(output_dir.path_join(output_name)) == OK, "Benchmark screenshot saved")
	print("RAP-WORLD-004D SCREENSHOT | %s" % output_name)
	world.free()
	quit()

func _mean(values: Array[float]) -> float:
	var sum := 0.0
	for value in values:
		sum += value
	return sum / float(values.size()) if not values.is_empty() else 0.0

func _count_nodes(node: Node) -> int:
	var count := 1
	for child in node.get_children():
		count += _count_nodes(child)
	return count

func _count_managed(root_node: Node) -> int:
	var count := 0
	for node in root_node.find_children("*", "Node3D", true, false):
		if node.get_meta("vegetation_painter_managed", false):
			count += 1
	return count
