extends SceneTree

const BENCH := preload("res://scenes/WaterContactDiagnostic3D.tscn")
const OUTPUT := "res://screenshots/rap-world-009f-water-diagnosis"
const SOURCES := ["water-river-01", "water-river-02", "water-lake-01"]
const POSES: Array[StringName] = [&"Idle", &"Idle_2", &"Idle_2_HeadLow", &"Eating"]

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	DisplayServer.window_set_size(Vector2i(1600, 900))
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUTPUT))
	var bench: Node = BENCH.instantiate()
	root.add_child(bench)
	for _frame in 60:
		await process_frame
	var fox: Node3D = bench.get("fox")
	var fox_mesh := fox.find_child("Fox", true, false) as MeshInstance3D
	var animation_player := fox.find_child("AnimationPlayer", true, false) as AnimationPlayer
	var bone_estimate := bench.find_child("BoneAttachmentNoseEstimate", true, false) as Marker3D
	assert(fox_mesh != null and animation_player != null and bone_estimate != null)
	var report: Dictionary = {
		"method": "Godot 4.4 Compatibility runtime; actual water ArrayMesh triangles; terrain sampler; MouthContactPoint calibrated from skinned Black nose surface; no production changes",
		"environment_id": "rap-world-001-geography-v2-ecosystem-v1",
		"coordinate_system": "godot_xz_to_python_xy_v2",
		"water_surface_has_collider": false,
		"sources": []
	}
	for object_id in SOURCES:
		bench.call("select_source", object_id)
		for _frame in 8:
			await process_frame
		var plot: Control = bench.get("profile_plot")
		var source_report: Dictionary = {"id": object_id, "cross_section": plot.get("points"), "poses": []}
		for view in ["perfil", "altura-raposa", "superior"]:
			bench.call("set_view", view)
			for _frame in 3:
				await process_frame
			_save_capture("%s-%s-view.png" % [object_id, view])
		for animation_name in POSES:
			var clip := animation_player.get_animation(animation_name)
			assert(clip != null, "Animation missing: " + String(animation_name))
			assert(bool(bench.call("play_pose", animation_name, true)), "Could not start pose: " + String(animation_name))
			var pose_record: Dictionary = {"animation": String(animation_name), "duration_s": clip.length, "samples": []}
			var sample_count := 16
			var interval := maxf(clip.length, 0.25) / float(sample_count)
			for sample_index in sample_count:
				await create_timer(interval).timeout
				var measurement: Dictionary = bench.call("get_measurements")
				var actual_nose: Vector3 = bench.call("_nearest_nose_point", fox_mesh, 1)
				var marker: Marker3D = bench.get("mouth_marker")
				measurement["nose_marker_calibration_error_m"] = marker.global_position.distance_to(actual_nose)
				measurement["bone_attachment_error_m"] = bone_estimate.global_position.distance_to(actual_nose)
				measurement["sample_time_s"] = interval * float(sample_index + 1)
				pose_record.samples.append(measurement)
			assert(pose_record.samples.all(func(sample): return float(sample.nose_marker_calibration_error_m) < 0.001),
				"Geometry marker diverged from skinned nose in %s/%s" % [object_id, animation_name])
			if animation_name in [&"Idle_2_HeadLow", &"Eating"]:
				bench.call("set_view", "altura-raposa")
				for _frame in 3:
					await process_frame
				_save_capture("%s-%s-pose.png" % [object_id, animation_name])
			source_report.poses.append(pose_record)
		report.sources.append(source_report)
		print("Water diagnostics complete: ", object_id)
	var file := FileAccess.open(ProjectSettings.globalize_path("%s/measurements.json" % OUTPUT), FileAccess.WRITE)
	file.store_string(JSON.stringify(report, "  "))
	file.close()
	print("Saved measurements and water contact captures: ", ProjectSettings.globalize_path(OUTPUT))
	quit(0)

func _save_capture(file_name: String) -> void:
	var path := ProjectSettings.globalize_path("%s/%s" % [OUTPUT, file_name])
	assert(root.get_texture().get_image().save_png(path) == OK, "Failed to save " + path)
