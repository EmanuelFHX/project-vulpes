extends SceneTree

const Spatial = preload("res://scripts/SimulationSpatialConvention3D.gd")

func _initialize() -> void:
	call_deferred("_capture")

func _capture() -> void:
	var world := (load("res://scenes/SimulationWorld3D.tscn") as PackedScene).instantiate()
	root.add_child(world)
	for frame in range(90):
		await process_frame
	var adapter: Node = world.get_node("LiveAdapter")
	adapter.set("convention", Spatial.V2)
	world.call("set_integrated_mode", true)
	adapter.call("_on_event", {"sequence": 8, "event_type": "session.snapshot", "timestamp": "MOCK", "payload": {
		"spatial": {"environment_id": Spatial.ENV_V2},
		"fox_position": {"x": 19.0, "y": -11.0}, "fox_heading_degrees": 45.0,
	}})
	for frame in range(120):
		await process_frame
	var image: Image = get_root().get_texture().get_image()
	var file_path := ProjectSettings.globalize_path("res://screenshots/rap-world-009b-integracao-mock.png")
	var error: Error = image.save_png(file_path)
	if error != OK:
		push_error("Screenshot save failed: %s" % error_string(error))
	else:
		print("RAP-WORLD-009B mock screenshot: " + file_path)
	quit(0 if error == OK else 1)
