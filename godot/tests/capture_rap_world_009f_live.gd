extends SceneTree

var _world: Node
var _live: Node
var _events: Array[Dictionary] = []
var _operation_completed := false
var _profile := ""
var _session_id := ""
var _port := 8019
var _base_url := ""
var _last_reported_error := ""
var _metrics := {}


func _initialize() -> void:
	call_deferred("_run")


func _on_event(event: Dictionary) -> void:
	var payload: Dictionary = event.get("payload", {})
	if event.get("event_type") == "session.snapshot":
		print("009F snapshot simulation_time: ", JSON.stringify(payload.get("simulation_time", {})))
		var functional: Array = payload.get("functional_entities", [])
		print("009F functional snapshot count/first: ", functional.size(), " / ", JSON.stringify(functional[0]) if not functional.is_empty() else "missing")
	_events.append({
		"sequence": event.get("sequence", -1),
		"event_type": event.get("event_type", ""),
		"action": payload.get("action_kind", payload.get("action", "")),
		"result": payload.get("status", ""),
	})
	if event.get("event_type") == "operation.completed":
		_operation_completed = true


func _request(method: int, path: String, body := "") -> Variant:
	var request := HTTPRequest.new()
	root.add_child(request)
	var error := request.request(
		_base_url + path, ["Content-Type: application/json"], method, body
	)
	assert(error == OK, "Falha ao iniciar HTTPRequest local: %s" % error_string(error))
	var response: Array = await request.request_completed
	request.queue_free()
	assert(response[0] == HTTPRequest.RESULT_SUCCESS, "Falha HTTP local: %s" % response[0])
	assert(int(response[1]) >= 200 and int(response[1]) < 300,
		"Backend respondeu HTTP %d: %s" % [response[1], response[3].get_string_from_utf8()])
	return JSON.parse_string(response[3].get_string_from_utf8())


func _wait_synced(previous_snapshot := "") -> bool:
	var deadline := Time.get_ticks_msec() + 30000
	while Time.get_ticks_msec() < deadline:
		if bool(_live.get("synchronized")):
			var current := str(_live.get("last_snapshot"))
			if previous_snapshot.is_empty() or current != previous_snapshot:
				return true
		await process_frame
	return false


func _capture(stage: String) -> void:
	for _frame in 10:
		await process_frame
	var path := ProjectSettings.globalize_path(
		"res://screenshots/rap-world-009f-%s-%s.png" % [_profile, stage]
	)
	var image := root.get_texture().get_image()
	assert(image != null and image.get_width() > 0, "Viewport sem imagem renderizada")
	assert(image.save_png(path) == OK, "Não foi possível salvar captura: " + path)
	print("RAP-WORLD-009F screenshot: ", path)


func _json_safe(value: Variant) -> Variant:
	if typeof(value) == TYPE_VECTOR2:
		return {"x": value.x, "y": value.y}
	if typeof(value) == TYPE_VECTOR3:
		return {"x": value.x, "y": value.y, "z": value.z}
	if typeof(value) == TYPE_DICTIONARY:
		var result := {}
		for key in value:
			result[str(key)] = _json_safe(value[key])
		return result
	if typeof(value) == TYPE_ARRAY:
		var result: Array = []
		for item in value:
			result.append(_json_safe(item))
		return result
	if typeof(value) == TYPE_STRING_NAME:
		return str(value)
	return value

func _functional_quantities() -> Dictionary:
	var visuals: Node = _world.get_node("EcosystemVisuals")
	var result := {}
	for id in visuals.get("berry_nodes"):
		var node: Node = visuals.get("berry_nodes")[id]
		result[id] = {"quantity": node.get_meta("quantity"), "available": node.get_meta("available")}
	for id in visuals.get("water_anchors"):
		var node: Node = visuals.get("water_anchors")[id]
		result[id] = {"quantity": node.get_meta("quantity"), "available": node.get_meta("available")}
	return result


func _run() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() < 3:
		push_error("Uso: -- <perfil> <session_id> <porta>")
		quit(2)
		return
	_profile = args[0]
	_session_id = args[1]
	_port = int(args[2])
	_base_url = "http://127.0.0.1:%d" % _port
	DisplayServer.window_set_size(Vector2i(1280, 720))
	var packed: PackedScene = load("res://scenes/SimulationWorld3D.tscn")
	assert(packed != null)
	_world = packed.instantiate()
	root.add_child(_world)
	for _frame in 45:
		await process_frame
	_world.call("set_interface_mode", &"pesquisador")
	_world.call("set_camera_mode", &"terceira_pessoa")
	_world.call("set_camera_distance", 8.0)
	_world.call("set_camera_height", 3.5)
	_live = _world.get_node("LiveAdapter")
	var client: Node = _live.get_node("LiveSocketClient")
	client.event_received.connect(_on_event)
	client.protocol_error.connect(func(message: String): print("009F protocol_error: ", message))
	_live.diagnostics_changed.connect(func(state: Dictionary):
		if not bool(_live.get("synchronized")) and not str(state.get("error", "")).is_empty() and str(state.get("error", "")) != _last_reported_error:
			_last_reported_error = str(state.get("error", ""))
			print("009F live_error: ", state.get("error"))
	)
	var sync_started := Time.get_ticks_msec()
	assert(bool(_live.call("connect_session", _session_id, _port)), "Adapter recusou a sessão")
	if not await _wait_synced():
		print("009F sync timeout diagnostics: ", JSON.stringify(_json_safe(_live.call("get_diagnostics"))))
		quit(3)
		return
	_metrics["initial_sync_ms"] = Time.get_ticks_msec() - sync_started
	await _capture("snapshot")

	var run_started := Time.get_ticks_msec()
	var job: Dictionary = await _request(
		HTTPClient.METHOD_POST,
		"/live-demo/sessions/%s/run" % _session_id,
		JSON.stringify({"cycles": 3})
	)
	var job_id := str(job.get("job_id", ""))
	assert(not job_id.is_empty(), "Backend não retornou job_id")
	var result: Dictionary = {}
	var deadline := Time.get_ticks_msec() + 60000
	while Time.get_ticks_msec() < deadline:
		result = await _request(
			HTTPClient.METHOD_GET,
			"/live-demo/sessions/%s/runs/%s" % [_session_id, job_id]
		)
		if str(result.get("status", "")) != "running":
			break
		await create_timer(0.25).timeout
	var expected_job_status := "stopped" if _profile == "inspect-rejected" else "completed"
	assert(str(result.get("status", "")) == expected_job_status, "Execução terminou em %s" % result.get("status"))
	_metrics["bounded_run_ms"] = Time.get_ticks_msec() - run_started
	if expected_job_status == "completed":
		while not _operation_completed and Time.get_ticks_msec() < deadline:
			await process_frame
		assert(_operation_completed, "Evento operation.completed não chegou via WebSocket")
	else:
		for _frame in 12:
			await process_frame
		assert(_events.any(func(event: Dictionary): return event.event_type == "action.rejected"),
			"Rejeição autoritativa não chegou via WebSocket")
	var cycles: Variant = await _request(
		HTTPClient.METHOD_GET,
		"/live-demo/sessions/%s/cycles" % _session_id
	)
	var expected_cycle_count := 1 if _profile == "inspect-rejected" else 3
	assert(typeof(cycles) == TYPE_ARRAY and cycles.size() == expected_cycle_count, "Quantidade inesperada de ciclos persistidos")
	for cycle in cycles:
		var expected_cycle_status := "rejected" if _profile == "inspect-rejected" else "completed"
		assert(str(cycle.get("status", "")) == expected_cycle_status, "Ciclo inesperado: " + str(cycle.get("status")))
	assert(bool(_live.get("synchronized")), "A sincronização foi perdida durante os eventos autoritativos")
	await _capture("resultado")

	var before_reconnect := str(_live.get("last_snapshot"))
	var reconnect_started := Time.get_ticks_msec()
	client.call("disconnect_from_session")
	for _frame in 3:
		await process_frame
	client.call("connect_to_session", _session_id, _port)
	assert(await _wait_synced(before_reconnect), "Snapshot de reconexão não sincronizou")
	_metrics["reconnect_sync_ms"] = Time.get_ticks_msec() - reconnect_started
	await _capture("reconexao")
	var evidence := {
		"profile": _profile,
		"session_id": _session_id,
		"environment_id": _live.get("environment_id"),
		"protocol_version": _live.get("protocol_version"),
		"coordinate_system": _live.get("convention"),
		"snapshot_after_reconnect": _live.get("last_snapshot"),
		"diagnostics_after_reconnect": _json_safe(_live.call("get_diagnostics")),
		"functional_quantities_after_reconnect": _functional_quantities(),
		"events_received": _events,
		"cycles": cycles,
		"job": result,
		"benchmark": {
			"resolution": DisplayServer.window_get_size(),
			"renderer": ProjectSettings.get_setting("rendering/renderer/rendering_method"),
			"fps_at_capture": Engine.get_frames_per_second(),
			"frame_process_ms_at_capture": Performance.get_monitor(Performance.TIME_PROCESS) * 1000.0,
			"memory_static_bytes_at_capture": Performance.get_monitor(Performance.MEMORY_STATIC),
			"metrics_ms": _metrics,
			"provider_latency_ms": cycles.map(func(cycle: Dictionary): return cycle.get("provider_latency_ms", null)),
			"events_received": _events.size(),
		},
	}
	var evidence_path := ProjectSettings.globalize_path(
		"res://screenshots/rap-world-009f-%s-evidence.json" % _profile
	)
	var file := FileAccess.open(evidence_path, FileAccess.WRITE)
	assert(file != null, "Não foi possível gravar evidência JSON")
	file.store_string(JSON.stringify(evidence, "  "))
	file.close()
	print("RAP-WORLD-009F evidence: ", evidence_path)
	_world.call("set_interface_mode", &"imersivo")
	await _capture("imersivo")
	quit(0)
