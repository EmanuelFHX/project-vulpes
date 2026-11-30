extends SceneTree

const SCENE := "res://scenes/SimulationWorld3D.tscn"
const OUTPUT := "res://screenshots/rap-world-008"
const CAMERA_CONTROLLER_SCRIPT := preload("res://scripts/SimulationCameraController3D.gd")

func _initialize() -> void:
	call_deferred("_capture")

func _capture() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("Capturas RAP-WORLD-008 exigem renderer gráfico")
		quit(1)
		return
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUTPUT))
	var world := (load(SCENE) as PackedScene).instantiate() as SimulationWorld3D
	root.add_child(world)
	await process_frame
	world.set_demo_enabled(false)
	world.set_day_fraction(0.5)
	world.set_interface_mode(&"imersivo")
	for _frame in 3:
		await process_frame
	for mode in CAMERA_CONTROLLER_SCRIPT.MODES:
		world.set_camera_mode(mode)
		for _frame in 45:
			await process_frame
		var file_name := "%02d_%s.png" % [CAMERA_CONTROLLER_SCRIPT.MODES.find(mode) + 1, String(mode)]
		var path := OUTPUT.path_join(file_name)
		var result := get_root().get_texture().get_image().save_png(ProjectSettings.globalize_path(path))
		if result != OK:
			push_error("Falha salvando captura: " + path)
		else:
			print("RAP-WORLD-008 CAPTURE | " + path)
	quit()
