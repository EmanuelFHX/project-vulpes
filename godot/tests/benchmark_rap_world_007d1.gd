extends SceneTree

const SCENES := {
	"antes_otimizada": "res://../backups/rap-world-007d1-before/WorldGeography3DDecoratedOptimized.tscn",
	"consolidada_otimizada": "res://scenes/WorldGeography3DDecoratedOptimized.tscn",
}
const CAMERA := Vector3(6, 58, 92)
const TARGET := Vector3(15, 2, -18)
const WARMUP_FRAMES := 120
const SAMPLE_SECONDS := 8.0

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var vsync := DisplayServer.window_get_vsync_mode()
	var max_fps := Engine.max_fps
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	Engine.max_fps = 0
	var results: Array[Dictionary] = []
	for label in SCENES:
		var packed := load(SCENES[label]) as PackedScene
		assert(packed != null, "Benchmark scene loads: " + label)
		var world := packed.instantiate() as Node3D
		root.add_child(world)
		await process_frame
		var base := world.get_node("WorldGeography3D")
		var camera := base.get_node("Cameras/InspectionCamera") as Camera3D
		camera.near = 0.1
		camera.far = 700.0
		camera.global_position = CAMERA
		camera.look_at(TARGET, Vector3.UP)
		camera.make_current()
		var sun := base.get_node("Environment/DirectionalLight3D") as DirectionalLight3D
		for _frame in WARMUP_FRAMES: await process_frame
		var frames := 0
		var frame_us := PackedInt64Array()
		var draws := 0.0
		var primitives := 0.0
		var start := Time.get_ticks_usec()
		while float(Time.get_ticks_usec() - start) < SAMPLE_SECONDS * 1000000.0:
			var before := Time.get_ticks_usec()
			await process_frame
			frame_us.append(Time.get_ticks_usec() - before)
			draws += Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME)
			primitives += Performance.get_monitor(Performance.RENDER_TOTAL_PRIMITIVES_IN_FRAME)
			frames += 1
		frame_us.sort()
		var total_ms := float(Time.get_ticks_usec() - start) / 1000.0
		var result := {
			"variant": label, "duration_s": total_ms / 1000.0, "frames": frames,
			"fps_mean": frames * 1000.0 / total_ms, "frame_ms_mean": total_ms / frames,
			"frame_ms_p95": float(frame_us[mini(frame_us.size() - 1, int(floor((frame_us.size() - 1) * 0.95)))]) / 1000.0,
			"draw_calls_mean": draws / frames, "primitives_mean": primitives / frames,
			"multimesh_batches": world.find_children("*", "MultiMeshInstance3D", true, false).size(),
			"managed_meshes": _managed_meshes(world),
			"directional_shadows": sun.shadow_enabled, "shadow_bias": sun.shadow_bias,
			"normal_bias": sun.shadow_normal_bias, "atmosphere_day_fraction": sun.get("day_fraction"),
		}
		results.append(result)
		print("007D.1 BENCHMARK " + JSON.stringify(result))
		world.free()
		await process_frame
	var output_dir := ProjectSettings.globalize_path("res://../docs/assets/rap-world-007d1")
	DirAccess.make_dir_recursive_absolute(output_dir)
	var file := FileAccess.open(output_dir.path_join("benchmark.json"), FileAccess.WRITE)
	file.store_string(JSON.stringify({
		"godot": Engine.get_version_info(), "renderer": ProjectSettings.get_setting("rendering/renderer/rendering_method"),
		"resolution": root.get_viewport().get_visible_rect().size, "gpu": RenderingServer.get_video_adapter_name(),
		"cpu": "AMD Ryzen 5 5500", "vsync": "disabled", "max_fps": 0, "warmup_frames": WARMUP_FRAMES,
		"camera_position": CAMERA, "camera_target": TARGET, "duration_target_s": SAMPLE_SECONDS,
		"vegetation_shadows": "scene defaults, directional light enabled", "results": results,
	}, "  "))
	file.close()
	DisplayServer.window_set_vsync_mode(vsync)
	Engine.max_fps = max_fps
	quit()

func _managed_meshes(world: Node) -> int:
	var count := 0
	for node in world.find_children("*", "MultiMeshInstance3D", true, false):
		var instance := node as MultiMeshInstance3D
		if instance.multimesh != null:
			count += instance.multimesh.instance_count
	return count
