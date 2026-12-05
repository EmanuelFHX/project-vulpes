extends SceneTree

const Spatial = preload("res://scripts/SimulationSpatialConvention3D.gd")
const Client = preload("res://scripts/LiveSocketClient.gd")

var failures: Array[String] = []

func _initialize() -> void:
	call_deferred("_run")

func _check(condition: bool, message: String) -> void:
	if not condition:
		failures.append(message)

func _run() -> void:
	var cardinals := [
		[Vector2(0, 7), Vector3(0, 0, -7)], [Vector2(0, -7), Vector3(0, 0, 7)],
		[Vector2(7, 0), Vector3(7, 0, 0)], [Vector2(-7, 0), Vector3(-7, 0, 0)],
		[Vector2(5, 3), Vector3(5, 0, -3)], [Vector2(-5, 3), Vector3(-5, 0, -3)],
		[Vector2(-5, -3), Vector3(-5, 0, 3)], [Vector2(5, -3), Vector3(5, 0, 3)],
	]
	for item in cardinals:
		var python: Vector2 = item[0]
		var godot: Vector3 = Spatial.python_to_godot(python, Spatial.V2)
		_check(godot.is_equal_approx(item[1]), "Python→Godot v2: %s" % python)
		_check(Spatial.godot_to_python(godot, Spatial.V2).is_equal_approx(python), "round trip v2: %s" % python)
		_check(Spatial.python_to_godot(python, Spatial.V1).z == python.y, "v1 mapping changed")
	for heading in [0.0, 45.0, 90.0, 135.0, 180.0, -135.0, -90.0, -45.0]:
		var forward := Spatial.heading_forward(heading, Spatial.V2)
		var theta := deg_to_rad(heading)
		var expected := Vector3(cos(theta), 0, -sin(theta))
		_check(forward.is_equal_approx(expected), "heading→yaw v2: %.1f" % heading)
	var client := Client.new()
	client.session_id = "0123456789abcdef0123456789abcdef"
	client._begin_snapshot_epoch()
	var received: Array[int] = []
	client.event_received.connect(func(event: Dictionary): received.append(int(event.sequence)))
	_check(client._consume_packet(_packet(client.session_id, 900, "session.snapshot", {})), "reconnect snapshot accepted")
	_check(client.last_sequence == 900, "snapshot sequence baseline")
	_check(client._consume_packet(_packet(client.session_id, 901, "cycle.started", {})), "incremental after snapshot")
	_check(client._consume_packet(_packet(client.session_id, 901, "cycle.started", {})), "duplicate ignored")
	_check(received == [900, 901], "deduplicated delivery")
	client._begin_snapshot_epoch()
	_check(client._consume_packet(_packet(client.session_id, 2, "session.snapshot", {})), "lower-sequence reconnect snapshot accepted")
	_check(client.last_sequence == 2, "reconnect sequence reset")
	_check(not client._consume_packet(_packet(client.session_id, 4, "cycle.started", {})), "sequence gap forces resynchronization")
	_check(client.last_sequence == -1 and client.awaiting_snapshot, "gap starts new snapshot epoch")
	client.free()

	var packed: PackedScene = load("res://scenes/SimulationWorld3D.tscn")
	_check(packed != null, "SimulationWorld3D scene loads")
	if packed == null:
		_finish()
		return
	var world := packed.instantiate()
	root.add_child(world)
	await process_frame
	await process_frame
	var fox: Node3D = world.call("get_fox_visual")
	var adapter: Node = world.get_node("LiveAdapter")
	_check(world.find_children("FoxVisual3D", "Node3D", true, false).size() == 1, "exactly one fox visual exists")
	adapter.set("session_id", "0123456789abcdef0123456789abcdef")
	adapter.set("convention", Spatial.V2)
	_check(fox != null, "one integrated fox exists")
	_check(world.get_node("IntegratedPreview/World/WorldGeography3D").get_child_count() > 0, "optimized world is present")
	world.call("set_integrated_mode", true)
	_check(not world.get("demo_enabled"), "integrated mode disables demo")
	_check(not world.call("request_action", &"approach", Vector2(2, 0)), "local command is blocked while integrated")
	var movement_guard: Node = world.get_node("IntegratedPreview/MovementRoot")
	_check(not movement_guard.call("set_authorized_target", Vector3(2, 0, 0)), "movement controller blocks direct local targets")
	_check(not movement_guard.call("set_position_immediate", Vector3(2, 0, 0)), "movement controller blocks direct local reposition")
	world.call("reset_visual")
	world.call("set_demo_enabled", true)
	_check(not world.get("demo_enabled"), "demo cannot be re-enabled while integrated")
	var before_camera: Vector3 = world.get_node("IntegratedPreview/MovementRoot").global_position
	world.call("set_camera_mode", &"panorâmica")
	_check(world.get_node("IntegratedPreview/MovementRoot").global_position.is_equal_approx(before_camera), "camera mode does not move the fox")
	var pose := {"x": 0.0, "y": 0.0}
	adapter.call("_on_event", {"sequence": 0, "event_type": "session.snapshot", "timestamp": "mock", "payload": {
		"spatial": {"environment_id": Spatial.ENV_ECOSYSTEM_V1}, "fox_position": pose, "fox_heading_degrees": 0.0,
		"objects": [], "resources": [], "functional_entities": _functional_entities(),
	}})
	_check(bool(adapter.get("synchronized")), "mock v2 snapshot synchronizes")
	var directions := [
		[Vector2(0, 7), 90.0], [Vector2(0, -7), -90.0],
		[Vector2(7, 0), 0.0], [Vector2(-7, 0), 180.0],
	]
	var sequence := 1
	for item in directions:
		var pos: Vector2 = item[0]
		adapter.call("_on_event", {"sequence": sequence, "event_type": "cycle.started", "timestamp": "mock", "payload": {
			"perception": {"environment_id": Spatial.ENV_ECOSYSTEM_V1, "fox_position": {"x": pos.x, "y": pos.y}, "fox_heading_degrees": item[1]},
		}})
		var auth: Vector3 = adapter.get("authoritative_godot")
		_check(auth.is_equal_approx(Vector3(pos.x, 0, -pos.y)), "mock cardinal pose not reflected twice")
		var target_forward := Spatial.heading_forward(item[1], Spatial.V2)
		for frame in range(150):
			await process_frame
		var movement: Node3D = world.get_node("IntegratedPreview/MovementRoot")
		var visual: Dictionary = movement.call("get_diagnostics")
		_check((visual.posicao_local as Vector2).distance_to(Vector2(pos.x, -pos.y)) < 0.1, "visual position follows authoritative cardinal pose")
		var visual_forward := fox.global_basis * Vector3(0, 0, 1)
		var visual_horizontal := Vector3(visual_forward.x, 0.0, visual_forward.z).normalized()
		_check(visual_horizontal.dot(target_forward) > 0.9, "fox model yaw follows authoritative heading")
		var visual_yaw := float(adapter.get("visual_yaw"))
		_check(absf(wrapf(visual_yaw - atan2(visual_forward.x, visual_forward.z), -PI, PI)) < 0.1, "live diagnostic yaw uses model forward, not tilted Euler yaw")
		sequence += 1
	adapter.call("_on_event", {"sequence": sequence, "event_type": "session.snapshot", "timestamp": "mock", "payload": {
		"spatial": {"environment_id": Spatial.ENV_V1}, "fox_position": pose, "fox_heading_degrees": 0.0,
	}})
	_check(not bool(adapter.get("synchronized")), "incompatible environment rejected")
	_check(not str(adapter.get("error_message")).is_empty(), "environment rejection diagnosis present")
	adapter.call("_on_event", {"sequence": sequence + 1, "event_type": "session.snapshot", "timestamp": "mock", "payload": {
		"spatial": {"environment_id": Spatial.ENV_ECOSYSTEM_V1}, "fox_position": pose, "fox_heading_degrees": 0.0,
		"objects": [], "resources": [], "functional_entities": _functional_entities(),
	}})
	adapter.call("_on_event", {"sequence": sequence + 2, "event_type": "spatial.updated", "timestamp": "mock", "payload": {
		"spatial": {"current_position": {"x": 8.0, "y": 2.0}},
	}})
	_check(not bool(adapter.get("synchronized")), "spatial update without environment identity is rejected")
	var listener := TCPServer.new()
	var port := 18943
	_check(listener.listen(port, "127.0.0.1") == OK, "loopback mock websocket listener starts")
	if listener.is_listening():
		var session := "0123456789abcdef0123456789abcdef"
		_check(bool(adapter.call("connect_session", session, port)), "adapter arms mock WebSocket session")
		var socket := await _accept_mock_peer(listener)
		if socket != null:
			for frame in range(120):
				socket.poll()
				await process_frame
				if socket.get_ready_state() == WebSocketPeer.STATE_OPEN:
					break
			socket.send_text(_packet(session, 700, "session.snapshot", {
		"spatial": {"environment_id": Spatial.ENV_ECOSYSTEM_V1}, "fox_position": {"x": 11, "y": -6}, "fox_heading_degrees": 45.0,
		"objects": [], "resources": [], "functional_entities": _functional_entities(),
			}))
			for frame in range(120):
				socket.poll()
				await process_frame
				if bool(adapter.get("synchronized")):
					break
			_check(bool(adapter.get("synchronized")), "live socket initial snapshot accepted")
			_check(int(adapter.get("last_sequence")) == 700, "live snapshot sequence captured")
			socket.close(1000, "mock reconnect test")
			var reconnected := await _accept_mock_peer(listener)
			if reconnected != null:
				for frame in range(120):
					reconnected.poll()
					await process_frame
					if reconnected.get_ready_state() == WebSocketPeer.STATE_OPEN:
						break
				reconnected.send_text(_packet(session, 2, "session.snapshot", {
					"spatial": {"environment_id": Spatial.ENV_ECOSYSTEM_V1}, "fox_position": {"x": -9, "y": 4}, "fox_heading_degrees": -135.0,
					"objects": [], "resources": [], "functional_entities": _functional_entities(),
				}))
				for frame in range(120):
					reconnected.poll()
					await process_frame
					if int(adapter.get("last_sequence")) == 2 and bool(adapter.get("synchronized")):
						break
				_check(bool(adapter.get("synchronized")), "reconnect recovered from lower-sequence snapshot")
				_check(int(adapter.get("last_sequence")) == 2, "reconnect establishes new sequence baseline")
				reconnected.close(1000, "mock done")
		adapter.call("disconnect_session")
		listener.stop()
	world.queue_free()
	await process_frame
	_finish()

func _packet(session: String, sequence: int, event_type: String, payload: Dictionary) -> String:
	return JSON.stringify({"schema_version": 1, "session_id": session, "event_id": "mock-%d" % sequence,
		"sequence": sequence, "event_type": event_type, "timestamp": "2026-11-30T00:00:00Z", "payload": payload})

func _functional_entities() -> Array:
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://data/ecosystem_initial_v1.json"))
	var result: Array = []
	for entity in parsed.objects:
		result.append({"object_id": entity.object_id, "category": entity.category, "position": entity.position,
			"interaction_position": entity.interaction_position, "resource_type": entity.get("resource_type"),
			"quantity": entity.get("quantity"), "available": true if entity.get("quantity") != null else null})
	return result

func _accept_mock_peer(listener: TCPServer) -> WebSocketPeer:
	for frame in range(400):
		if listener.is_connection_available():
			var peer := WebSocketPeer.new()
			var result := peer.accept_stream(listener.take_connection())
			_check(result == OK, "mock server accepts WebSocket stream")
			return peer
		await process_frame
	_check(false, "timed out waiting for local mock WebSocket connection")
	return null

func _finish() -> void:
	if failures.is_empty():
		print("RAP-WORLD-009B GODOT MOCK VALIDATION | spatial=v1,v2 | directions=8 | reconnect=snapshot | demo=blocked | environment=mismatch rejected")
		quit(0)
	else:
		for failure in failures:
			push_error(failure)
		quit(1)
