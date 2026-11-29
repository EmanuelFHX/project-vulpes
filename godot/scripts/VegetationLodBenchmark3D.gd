extends Node3D

const OPTIMIZED_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const OUTPUT_DIR := "res://../docs/assets/rap-world-006a1"
const CAMERA_POSITION := Vector3(6.0, 58.0, 92.0)
const CAMERA_TARGET := Vector3(15.0, 2.0, -18.0)
const WARMUP_FRAMES := 60
const MEASURE_FRAMES := 240


func _ready() -> void:
	call_deferred("_run_benchmark")


func _run_benchmark() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUTPUT_DIR))
	var variants: Array[Dictionary] = []
	for lod_bias in [1.0, 100.0]:
		var world := _load_world()
		if world == null:
			push_error("Failed to load optimized world for benchmark")
			get_tree().quit(1)
			return
		add_child(world)
		await get_tree().process_frame
		var environment_root := world.get_node_or_null("WorldGeography3D") as Node3D
		if environment_root == null:
			push_error("WorldGeography3D root missing from optimized world")
			get_tree().quit(1)
			return
		var light := environment_root.get_node_or_null("Environment/DirectionalLight3D") as DirectionalLight3D
		if light != null:
			light.call("set_day_fraction", 0.5)
		var panel := environment_root.get_node_or_null("AtmospherePanel") as CanvasLayer
		if panel != null:
			panel.visible = false
		var camera := Camera3D.new()
		camera.name = "VegetationLodBenchmarkCamera"
		camera.near = 0.1
		camera.far = 700.0
		camera.fov = 60.0
		world.add_child(camera)
		camera.global_position = CAMERA_POSITION
		camera.look_at(CAMERA_TARGET, Vector3.UP)
		camera.make_current()
		var population := _set_tree_batch_lod_bias(world, lod_bias)
		for _frame in range(WARMUP_FRAMES):
			await get_tree().process_frame
		await RenderingServer.frame_post_draw
		var variant_name := "default_lod_bias_1" if lod_bias == 1.0 else "tree_lod_bias_100"
		var capture_path := ProjectSettings.globalize_path(OUTPUT_DIR.path_join("benchmark-%s.png" % variant_name))
		get_viewport().get_texture().get_image().save_png(capture_path)
		variants.append(await _measure_variant(variant_name, population))
		world.queue_free()
		await get_tree().process_frame
	var output := {
		"renderer": ProjectSettings.get_setting("rendering/renderer/rendering_method"),
		"viewport_size": get_viewport().get_visible_rect().size,
		"warmup_frames": WARMUP_FRAMES,
		"measure_frames": MEASURE_FRAMES,
		"variants": variants,
	}
	var report_path := ProjectSettings.globalize_path(OUTPUT_DIR.path_join("benchmark-lod.json"))
	var file := FileAccess.open(report_path, FileAccess.WRITE)
	if file != null:
		file.store_string(JSON.stringify(output, "\t"))
	print("VEGETATION LOD BENCHMARK | ", JSON.stringify(output))
	get_tree().quit()


func _load_world() -> Node3D:
	var packed := ResourceLoader.load(OPTIMIZED_SCENE, "PackedScene", ResourceLoader.CACHE_MODE_REPLACE) as PackedScene
	return packed.instantiate() as Node3D if packed != null else null


func _set_tree_batch_lod_bias(world: Node3D, lod_bias: float) -> Dictionary:
	var batch_count := 0
	var instance_count := 0
	var generated := world.get_node_or_null("VegetationMultiMeshBatches")
	if generated == null:
		return {"batch_count": 0, "instance_count": 0}
	for child in generated.get_children():
		if not child is MultiMeshInstance3D:
			continue
		var batch := child as MultiMeshInstance3D
		var asset := String(batch.get_meta("asset_path", ""))
		if not asset.contains("/trees/") and not asset.contains("/bushes/"):
			continue
		batch.lod_bias = lod_bias
		batch_count += 1
		instance_count += batch.multimesh.instance_count if batch.multimesh != null else 0
	return {"batch_count": batch_count, "instance_count": instance_count}


func _measure_variant(variant_name: String, population: Dictionary) -> Dictionary:
	var frame_times: Array[float] = []
	var fps_samples: Array[float] = []
	var draw_call_samples: Array[float] = []
	var start_usec := Time.get_ticks_usec()
	var previous_usec := start_usec
	for _frame in range(MEASURE_FRAMES):
		await get_tree().process_frame
		var current_usec := Time.get_ticks_usec()
		frame_times.append(float(current_usec - previous_usec) / 1000000.0)
		previous_usec = current_usec
		fps_samples.append(float(Performance.get_monitor(Performance.TIME_FPS)))
		draw_call_samples.append(float(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)))
	var elapsed_seconds := float(Time.get_ticks_usec() - start_usec) / 1000000.0
	var sorted_frame_times := frame_times.duplicate()
	sorted_frame_times.sort()
	var p95_index := clampi(int(ceil(float(sorted_frame_times.size()) * 0.95)) - 1, 0, sorted_frame_times.size() - 1)
	return {
		"variant": variant_name,
		"tree_batch_population": population,
		"elapsed_seconds": elapsed_seconds,
		"average_fps": float(MEASURE_FRAMES) / elapsed_seconds,
		"minimum_instantaneous_fps": _minimum(fps_samples),
		"median_frame_ms": sorted_frame_times[int(sorted_frame_times.size() / 2)] * 1000.0,
		"p95_frame_ms": sorted_frame_times[p95_index] * 1000.0,
		"average_draw_calls": _average(draw_call_samples),
		"maximum_draw_calls": _maximum(draw_call_samples),
	}


func _average(values: Array[float]) -> float:
	if values.is_empty():
		return 0.0
	var total := 0.0
	for value in values:
		total += value
	return total / float(values.size())


func _minimum(values: Array[float]) -> float:
	if values.is_empty():
		return 0.0
	var result := INF
	for value in values:
		result = minf(result, value)
	return result


func _maximum(values: Array[float]) -> float:
	if values.is_empty():
		return 0.0
	var result := -INF
	for value in values:
		result = maxf(result, value)
	return result
