extends SceneTree

const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")

var _sequence := 0

func _initialize() -> void:
	call_deferred("_capture_states")

func _event(kind: String, payload: Dictionary) -> void:
	_sequence += 1
	root.get_node("SimulationWorld3D/LiveAdapter").call("_on_event", {
		"sequence": _sequence, "event_id": "mock-%d" % _sequence,
		"event_type": kind, "timestamp": "mock", "payload": payload,
	})

func _capture(name: String, settle_frames: int = 8) -> void:
	for frame in range(settle_frames):
		await process_frame
	var path := ProjectSettings.globalize_path("res://screenshots/rap-world-009c-%s.png" % name)
	var error := get_root().get_texture().get_image().save_png(path)
	assert(error == OK, "Não foi possível salvar captura %s: %s" % [name, error_string(error)])
	print("RAP-WORLD-009C capture: ", path)

func _capture_states() -> void:
	var packed: PackedScene = load("res://scenes/SimulationWorld3D.tscn")
	assert(packed != null)
	var world := packed.instantiate()
	world.name = "SimulationWorld3D"
	root.add_child(world)
	for frame in range(30):
		await process_frame
	var live: Node = world.get_node("LiveAdapter")
	live.set("session_id", "0123456789abcdef0123456789abcdef")
	live.set("convention", Spatial.V2)
	world.call("set_integrated_mode", true)
	world.call("set_interface_mode", &"imersivo")
	world.call("set_camera_mode", &"terceira_pessoa")
	world.call("set_camera_distance", 3.0)
	world.call("set_camera_height", 100.0)
	_event("session.snapshot", {"spatial": {"environment_id": Spatial.ENV_V2}, "fox_position": {"x": 0.0, "y": 0.0}, "fox_heading_degrees": 0.0})
	_event("action.started", {"action_id": "observe-1", "kind": "observe", "parameters": {}})
	await _capture("observe")
	_event("action.started", {"action_id": "approach-1", "kind": "approach", "parameters": {}})
	_event("cycle.started", {"perception": {"environment_id": Spatial.ENV_V2, "fox_position": {"x": 3.0, "y": 0.0}, "fox_heading_degrees": 0.0}})
	for frame in range(5):
		await process_frame
	await _capture("approach")
	for frame in range(120):
		await process_frame
	_event("action.started", {"action_id": "inspect-1", "kind": "inspect", "parameters": {}})
	await _capture("inspect")
	_event("action.started", {"action_id": "eat-1", "kind": "eat", "parameters": {}})
	await _capture("eat", 32)
	_event("action.rejected", {"action_id": "rejected-1", "kind": "eat", "reason": "mock rejection", "error_code": "not_available"})
	await _capture("rejected-neutral")
	_event("action.started", {"action_id": "drink-1", "kind": "drink", "parameters": {}})
	await _capture("drink-provisorio")
	_event("action.started", {"action_id": "rest-1", "kind": "rest", "parameters": {}})
	await _capture("rest-provisorio")
	_event("action.started", {"action_id": "approach-reconnect", "kind": "approach", "parameters": {}})
	_event("cycle.started", {"perception": {"environment_id": Spatial.ENV_V2, "fox_position": {"x": -4.0, "y": 2.0}, "fox_heading_degrees": 90.0}})
	for frame in range(10):
		await process_frame
	live.call("_on_connection_changed", "desconectado; tentando reconectar")
	_event("session.snapshot", {"spatial": {"environment_id": Spatial.ENV_V2}, "fox_position": {"x": 1.0, "y": -2.0}, "fox_heading_degrees": 0.0})
	await _capture("reconnect-snapshot")
	world.queue_free()
	await process_frame
	quit(0)
