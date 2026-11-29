extends SceneTree

const SCENE_PATH := "res://scenes/WorldGeography3D.tscn"
const OUTPUT_DIR := "res://../docs/assets"

func _initialize() -> void:
	call_deferred("_capture")

func _capture() -> void:
	var packed := load(SCENE_PATH) as PackedScene
	assert(packed != null, "WorldGeography3D scene must load")
	var world := packed.instantiate()
	root.add_child(world)
	await process_frame
	await process_frame
	var output_absolute := ProjectSettings.globalize_path(OUTPUT_DIR)
	DirAccess.make_dir_recursive_absolute(output_absolute)
	var camera_paths := ["Cameras/AerialCamera", "Cameras/InspectionCamera", "Cameras/FoxEyeCamera"]
	var file_names := ["rap-world-002-aerea.png", "rap-world-002-panorama.png", "rap-world-002-raposa.png"]
	for index in range(camera_paths.size()):
		var camera := world.get_node(camera_paths[index]) as Camera3D
		camera.make_current()
		await process_frame
		await process_frame
		var image := root.get_texture().get_image()
		var path := output_absolute.path_join(file_names[index])
		var error := image.save_png(path)
		assert(error == OK, "Could not save screenshot: " + path)
		print("Saved graphical inspection: " + path)
	var close_camera := Camera3D.new()
	world.add_child(close_camera)
	close_camera.position = Vector3(48.0, 10.0, 72.0)
	close_camera.look_at(Vector3(78.0, 0.0, 88.0), Vector3.UP)
	close_camera.make_current()
	await process_frame
	await process_frame
	var close_image := root.get_texture().get_image()
	var close_path := output_absolute.path_join("rap-world-002-conexao-rio-lago.png")
	assert(close_image.save_png(close_path) == OK, "Could not save close-up screenshot")
	print("Saved graphical inspection: " + close_path)
	quit(0)
