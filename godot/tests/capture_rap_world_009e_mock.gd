extends SceneTree

const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")

func _initialize() -> void:
	call_deferred("_capture")

func _event(live: Node, kind: String, sequence: int, payload: Dictionary) -> void:
	live.call("_on_event", {"sequence": sequence, "event_id": "mock-%d" % sequence, "session_id": "0123456789abcdef0123456789abcdef", "event_type": kind, "timestamp": "mock", "payload": payload})

func _save(name: String) -> void:
	for frame in 12:
		await process_frame
	var path := ProjectSettings.globalize_path("res://screenshots/rap-world-009e-%s.png" % name)
	assert(get_root().get_texture().get_image().save_png(path) == OK)
	print("RAP-WORLD-009E capture: ", path)

func _capture() -> void:
	var packed: PackedScene = load("res://scenes/SimulationWorld3D.tscn")
	assert(packed != null)
	var world := packed.instantiate()
	world.name = "SimulationWorld3D"
	root.add_child(world)
	for frame in 45:
		await process_frame
	world.call("set_integrated_mode", true)
	world.call("set_camera_mode", &"aerea")
	world.call("set_camera_height", 95.0)
	var live: Node = world.get_node("LiveAdapter")
	var session := "0123456789abcdef0123456789abcdef"
	live.set("session_id", session)
	live.set("convention", Spatial.V2)
	_event(live, "session.snapshot", 0, {
		"spatial": {"environment_id": Spatial.ENV_V2},
		"fox_position": {"x": 0.0, "y": 0.0}, "fox_heading_degrees": 0.0,
		"objects": [{"object_id": "tronco-fixture-mock", "appearance": "Tronco fixture mock", "apparent_properties": {}, "apparent_state": {}, "discovered_properties": []}],
		"resources": [
			{"object_id": "agua-fixture-mock", "type": "water", "position": {"x": 2.0, "y": -2.0}, "available": true, "quantity": 2.0, "unit_size": 1.0, "interaction_reach_m": 1.5},
			{"object_id": "alimento-fixture-mock", "type": "food", "position": {"x": 4.0, "y": -2.0}, "available": true, "quantity": 3.0, "unit_size": 1.0, "interaction_reach_m": 1.5},
		],
	})
	var registry: Node = live.call("get_entity_registry")
	registry.call("set_markers_visible", true)
	world.call("set_interface_mode", &"pesquisador")
	await _save("pesquisador")
	var picker: OptionButton = world.get("_entity_picker")
	for index in picker.item_count:
		if picker.get_item_metadata(index) == "agua-fixture-mock":
			picker.select(index)
			world.call("_on_entity_selected", index)
			break
	var diagnostics_scroll := world.get("_entity_details").get_parent().get_parent() as ScrollContainer
	world.call("set_camera_mode", &"terceira_pessoa")
	world.call("set_camera_distance", 8.0)
	world.call("set_camera_height", 4.0)
	for frame in 3:
		await process_frame
	diagnostics_scroll.scroll_vertical = 10000
	await _save("entidades-pesquisador")
	world.call("set_interface_mode", &"imersivo")
	await _save("imersivo")
	world.queue_free()
	await process_frame
	quit(0)
