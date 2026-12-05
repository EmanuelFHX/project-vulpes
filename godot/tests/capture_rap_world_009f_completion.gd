extends SceneTree

const CAMERA_MODES: Array[StringName] = [&"livre", &"orbital", &"terceira_pessoa", &"primeira_pessoa", &"cinematografica", &"aerea", &"superior", &"estatica"]
const INTERFACE_MODES: Array[StringName] = [&"imersivo", &"observador", &"pesquisador"]
const OUTPUT := "res://screenshots/rap-world-009f-supplement"

var _world: Node
var _live: Node
var _events: Array[Dictionary] = []
var _profile := ""
var _session_id := ""
var _port := 8019
var _base_url := ""

func _initialize() -> void:
	call_deferred("_run")

func _on_event(event: Dictionary) -> void:
	_events.append({
		"sequence": event.get("sequence", -1),
		"event_type": event.get("event_type", ""),
		"payload": event.get("payload", {}),
	})

func _request(path: String, body := "") -> Variant:
	var http := HTTPRequest.new()
	http.timeout = 120.0
	root.add_child(http)
	assert(http.request(_base_url + path, ["Content-Type: application/json"], HTTPClient.METHOD_POST, body) == OK)
	var response: Array = await http.request_completed
	http.queue_free()
	assert(response[0] == HTTPRequest.RESULT_SUCCESS and int(response[1]) >= 200 and int(response[1]) < 300,
		"Failed bounded 009F request: %s" % response[3].get_string_from_utf8())
	return JSON.parse_string(response[3].get_string_from_utf8())

func _wait_synced(previous := "") -> bool:
	var deadline := Time.get_ticks_msec() + 30000
	while Time.get_ticks_msec() < deadline:
		if bool(_live.get("synchronized")):
			var snapshot := JSON.stringify(_live.get("last_snapshot"))
			if previous.is_empty() or snapshot != previous:
				return true
		await process_frame
	return false

func _capture(name: String) -> void:
	for _frame in 12:
		await process_frame
	var path := ProjectSettings.globalize_path("%s/009f-%s-%s.png" % [OUTPUT, _profile, name])
	assert(root.get_texture().get_image().save_png(path) == OK, "Failed screenshot: " + path)
	print("009F supplement capture: ", path)

func _safe(value: Variant) -> Variant:
	if typeof(value) == TYPE_VECTOR2:
		return {"x": value.x, "y": value.y}
	if typeof(value) == TYPE_VECTOR3:
		return {"x": value.x, "y": value.y, "z": value.z}
	if typeof(value) == TYPE_DICTIONARY:
		var result := {}
		for key in value:
			result[str(key)] = _safe(value[key])
		return result
	if typeof(value) == TYPE_ARRAY:
		var result: Array = []
		for item in value:
			result.append(_safe(item))
		return result
	if typeof(value) == TYPE_STRING_NAME:
		return str(value)
	return value

func _visual_quantities() -> Dictionary:
	var visuals: Node = _world.get_node("EcosystemVisuals")
	var quantities := {}
	for collection_name in ["berry_nodes", "water_anchors"]:
		for id in visuals.get(collection_name):
			var node: Node = visuals.get(collection_name)[id]
			quantities[id] = {"quantity": float(node.get_meta("quantity")), "available": bool(node.get_meta("available"))}
	return quantities

func _run() -> void:
	var args := OS.get_cmdline_user_args()
	assert(args.size() >= 3, "Usage: -- <profile> <session_id> <port>")
	_profile = args[0]
	_session_id = args[1]
	_port = int(args[2])
	_base_url = "http://127.0.0.1:%d" % _port
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUTPUT))
	DisplayServer.window_set_size(Vector2i(1280, 720))
	_world = load("res://scenes/SimulationWorld3D.tscn").instantiate()
	root.add_child(_world)
	for _frame in 45:
		await process_frame
	_world.call("set_interface_mode", &"pesquisador")
	_world.call("set_camera_mode", &"terceira_pessoa")
	_live = _world.get_node("LiveAdapter")
	var client: Node = _live.get_node("LiveSocketClient")
	client.event_received.connect(_on_event)
	var sync_start := Time.get_ticks_msec()
	assert(bool(_live.call("connect_session", _session_id, _port)))
	assert(await _wait_synced())
	var initial_sync_ms := Time.get_ticks_msec() - sync_start
	var initial_snapshot := str(_live.get("last_snapshot"))
	await _capture("snapshot")
	var fox: Node3D = _world.call("get_fox_visual")
	var synced_position := fox.global_position
	assert(not bool(_world.call("set_authorized_position", synced_position + Vector3.RIGHT)))
	assert(not bool(_world.call("set_target", synced_position + Vector3.RIGHT)))
	_world.call("set_demo_enabled", true)
	assert(not bool(_world.get("demo_enabled")), "Connected session enabled local demonstration")
	assert(fox.global_position.is_equal_approx(synced_position), "Local control changed authoritative fox pose")

	var run_start := Time.get_ticks_msec()
	var result: Dictionary = await _request("/rap-world-009f/sessions/%s/run/%s" % [_session_id, _profile])
	var run_ms := Time.get_ticks_msec() - run_start
	assert(str(result.get("session_id", "")) == _session_id)
	assert(int(result.get("cycles_executed", 0)) > 0)
	await _capture("resultado")

	var previous_snapshot := JSON.stringify(_live.get("last_snapshot"))
	var reconnect_start := Time.get_ticks_msec()
	client.call("disconnect_from_session")
	for _frame in 3:
		await process_frame
	client.call("connect_to_session", _session_id, _port)
	assert(await _wait_synced(previous_snapshot), "No fresh snapshot after reconnect")
	var reconnect_ms := Time.get_ticks_msec() - reconnect_start
	var final_snapshot := str(_live.get("last_snapshot"))
	var time_state: Dictionary = _live.get_node("TimeVisualAdapter").call("get_diagnostics")
	assert(int(time_state.get("elapsed_simulation_microseconds", -1)) == int(result.simulation_time.elapsed_simulation_microseconds), "Reconnect advanced or lost simulation time")
	var visual_quantities := _visual_quantities()
	for entity in result.functional_quantities:
		if entity.get("quantity") != null:
			assert(is_equal_approx(float(visual_quantities[entity.object_id].quantity), float(entity.quantity)), "Resource state differs after reconnect: " + str(entity.object_id))
	await _capture("reconexao")

	var frames_before := Engine.get_frames_drawn()
	var benchmark_start := Time.get_ticks_msec()
	while Time.get_ticks_msec() - benchmark_start < 10000:
		await process_frame
	var elapsed_ms := Time.get_ticks_msec() - benchmark_start
	var frames := Engine.get_frames_drawn() - frames_before
	var fps_mean := float(frames) * 1000.0 / maxf(float(elapsed_ms), 1.0)
	var benchmark := {
		"duration_ms": elapsed_ms,
		"frames": frames,
		"mean_fps": fps_mean,
		"mean_frame_ms": float(elapsed_ms) / maxf(float(frames), 1.0),
		"resolution": DisplayServer.window_get_size(),
		"renderer": ProjectSettings.get_setting("rendering/renderer/rendering_method"),
		"memory_static_bytes": Performance.get_monitor(Performance.MEMORY_STATIC),
		"engine_fps_vsync": Engine.get_frames_per_second(),
		"window_vsync_mode": DisplayServer.window_get_vsync_mode(),
	}

	for camera_mode in CAMERA_MODES:
		_world.call("set_interface_mode", &"pesquisador")
		assert(bool(_world.call("set_camera_mode", camera_mode)), "Camera mode rejected: " + str(camera_mode))
		await _capture("camera-%s" % str(camera_mode))
	_world.call("set_camera_mode", &"terceira_pessoa")
	for interface_mode in INTERFACE_MODES:
		assert(bool(_world.call("set_interface_mode", interface_mode)), "Interface mode rejected: " + str(interface_mode))
		await _capture("interface-%s" % str(interface_mode))

	var evidence := {
		"profile": _profile,
		"session_id": _session_id,
		"environment_id": _live.get("environment_id"),
		"initial_snapshot_timestamp": initial_snapshot,
		"run_result": result,
		"snapshot_after_reconnect": _safe(final_snapshot),
		"temporal_diagnostics_after_reconnect": time_state,
		"visual_quantities_after_reconnect": visual_quantities,
		"events_received": _events,
		"benchmark": benchmark,
		"latencies_ms": {"initial_sync": initial_sync_ms, "bounded_actions": run_ms, "reconnect_sync": reconnect_ms},
		"camera_modes_tested": CAMERA_MODES.map(func(mode: StringName): return str(mode)),
		"interface_modes_tested": INTERFACE_MODES.map(func(mode: StringName): return str(mode)),
		"local_commands_blocked": true,
	}
	var file := FileAccess.open(ProjectSettings.globalize_path("%s/009f-%s-evidence.json" % [OUTPUT, _profile]), FileAccess.WRITE)
	assert(file != null)
	file.store_string(JSON.stringify(evidence, "  "))
	file.close()
	print("009F supplement evidence: ", JSON.stringify({"profile": _profile, "cycles": result.cycles_executed, "benchmark": benchmark, "latencies_ms": evidence.latencies_ms}))
	quit(0)
