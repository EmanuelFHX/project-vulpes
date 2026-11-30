extends SceneTree

const PREVIEW := preload("res://scenes/FoxAnimationControllerPreview3D.tscn")
const CLIPS := [
	"Attack", "Death", "Eating", "Gallop", "Gallop_Jump", "Idle", "Idle_2",
	"Idle_2_HeadLow", "Idle_HitReact_Left", "Idle_HitReact_Right", "Jump_ToIdle", "Walk",
]

func _initialize() -> void:
	_run.call_deferred()

func _run() -> void:
	var output_dir := ProjectSettings.globalize_path("res://../docs/assets/rap-world-007b")
	DirAccess.make_dir_recursive_absolute(output_dir)
	var preview := PREVIEW.instantiate()
	root.add_child(preview)
	await process_frame
	var controller := preview as FoxAnimationController3D
	controller._select_animation(&"Gallop")
	await create_timer(0.09).timeout
	await RenderingServer.frame_post_draw
	var blend_path := output_dir.path_join("transition-Idle-to-Gallop.png")
	assert(root.get_texture().get_image().save_png(blend_path) == OK)
	print("CAPTURE ", blend_path)
	for clip in CLIPS:
		controller._select_animation(&"Idle")
		await create_timer(0.22).timeout
		controller._select_animation(clip)
		var animation := controller._player.get_animation(clip)
		await create_timer(0.18 + animation.length * 0.48).timeout
		await RenderingServer.frame_post_draw
		var path := output_dir.path_join("preview-%s.png" % clip)
		var error := root.get_texture().get_image().save_png(path)
		assert(error == OK, "Could not save %s: %s" % [path, error_string(error)])
		print("CAPTURE ", path)

	controller._select_animation(&"Idle")
	await create_timer(2.0).timeout
	var sample_start := Time.get_ticks_usec()
	var frame_start := Engine.get_frames_drawn()
	await create_timer(5.0).timeout
	var elapsed := float(Time.get_ticks_usec() - sample_start) / 1_000_000.0
	var frames := Engine.get_frames_drawn() - frame_start
	var result := {
		"godot_version": Engine.get_version_info().string,
		"renderer": RenderingServer.get_video_adapter_name(),
		"resolution": DisplayServer.window_get_size(),
		"warmup_seconds": 2.0,
		"measurement_seconds": elapsed,
		"frames": frames,
		"average_fps": float(frames) / elapsed,
		"processor": OS.get_processor_name(),
	}
	var benchmark_path := output_dir.path_join("benchmark.json")
	var file := FileAccess.open(benchmark_path, FileAccess.WRITE)
	assert(file != null)
	file.store_string(JSON.stringify(result, "\t"))
	print("BENCHMARK ", JSON.stringify(result))
	quit()
