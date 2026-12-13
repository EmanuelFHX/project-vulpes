extends SceneTree

const Adapter := preload("res://scripts/SimulationActionVisualAdapter3D.gd")
const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var adapter := Adapter.new()
	var mapping := {
		"wait": "Idle", "observe": "Idle_2", "approach": "Walk",
		"inspect": "Idle_2_HeadLow", "eat": "Eating", "drink": "Idle_2_HeadLow", "rest": "Idle_2_HeadLow",
	}
	var sequence := 0
	for action in mapping:
		sequence += 1
		var action_id := "mock-%02d" % sequence
		var accepted: Dictionary = adapter.consume_event(_event("decision.accepted", {"action": {"id": action_id, "kind": action, "parameters": {}}}, sequence))
		assert(accepted.state == "accepted" and accepted.visual_command == "none")
		var started: Dictionary = adapter.consume_event(_event("action.started", {"action_id": action_id, "kind": action, "parameters": {}}, sequence + 100))
		assert(started.state == "started" and started.play_animation and started.animation == mapping[action])
		if action in ["drink", "rest"]:
			assert(started.provisional)
		if action == "drink":
			assert(started.reason.contains("Idle_2_HeadLow"))
		var duplicate: Dictionary = adapter.consume_event(_event("action.started", {"action_id": action_id, "kind": action, "parameters": {}}, sequence + 100))
		assert(not duplicate.play_animation and duplicate.reason == "evento duplicado")
		var completed: Dictionary = adapter.consume_event(_event("action.completed", {"action_id": action_id, "kind": action, "status": "succeeded", "result_perception": null}, sequence + 200))
		assert(completed.result == "succeeded" and completed.visual_command == "complete")
	var rejected := adapter.consume_event(_event("action.rejected", {"action": {"kind": "eat", "parameters": {}}, "reason": "unavailable", "error_code": "not_available"}, 501))
	assert(rejected.state == "rejected" and rejected.visual_command == "neutral" and not rejected.play_animation)
	var second_rejection := adapter.consume_event(_event("action.rejected", {"action": {"kind": "drink", "parameters": {}}, "reason": "different rejection"}, 505))
	assert(second_rejection.state == "rejected" and second_rejection.reason == "different rejection")
	var failed := adapter.consume_event(_event("action.completed", {"action_id": "mock-fail", "kind": "inspect", "status": "failed"}, 502))
	assert(failed.result == "failed" and failed.visual_command == "neutral")
	var incomplete := adapter.consume_event(_event("action.started", {"kind": "eat"}, 503))
	assert(incomplete.state == "unknown" and not incomplete.play_animation)
	var unknown := adapter.consume_event(_event("environment.changed", {}, 504))
	assert(unknown.state == "unknown" and not unknown.play_animation)
	var invalid := adapter.consume_event({"event_type": "action.started", "payload": null})
	assert(invalid.state == "unknown" and not invalid.play_animation)
	var snapshot: Dictionary = adapter.reset_from_snapshot()
	assert(snapshot.state == "unknown" and snapshot.visual_command == "neutral")
	var disconnected: Dictionary = adapter.disconnect_visual()
	assert(disconnected.state == "interrupted" and disconnected.visual_command == "freeze")
	adapter.free()
	var packed: PackedScene = load("res://scenes/SimulationWorld3D.tscn")
	assert(packed != null)
	var world: Node = packed.instantiate()
	root.add_child(world)
	for frame in range(3):
		await process_frame
	var live: Node = world.get_node("LiveAdapter")
	live.set("session_id", "0123456789abcdef0123456789abcdef")
	live.set("convention", Spatial.V2)
	world.call("set_integrated_mode", true)
	live.call("_on_event", {"sequence": 0, "event_type": "session.snapshot", "timestamp": "mock", "payload": {
		"spatial": {"environment_id": Spatial.ENV_ECOSYSTEM_V1}, "fox_position": {"x": 0.0, "y": 0.0}, "fox_heading_degrees": 0.0,
		"objects": [], "resources": [], "functional_entities": _functional_entities(),
	}})
	assert(live.get("synchronized"))
	await process_frame
	var initial_ui: String = world.get("_diagnostics").text
	assert(initial_ui.contains("sem coordenada-alvo autoritativa"))
	assert(not initial_ui.contains("alvo: (0, 0)"))
	var mapping_to_test := {"wait": "Idle", "observe": "Idle_2", "inspect": "Idle_2_HeadLow", "eat": "Eating", "drink": "Idle_2_HeadLow", "rest": "Idle_2_HeadLow"}
	var controller: Node = world.get_node("IntegratedPreview/MovementRoot/AnimationController")
	var available_animations: Array[StringName] = controller.call("get_available_animations")
	assert(available_animations.size() == 12)
	for animation in ["Idle", "Idle_2", "Walk", "Gallop", "Idle_2_HeadLow", "Eating"]:
		assert(available_animations.has(StringName(animation)))
	var seq := 1
	live.call("_on_event", {"sequence": seq, "event_type": "action.started", "timestamp": "mock", "payload": {"action_id": "eat-failed", "kind": "eat", "parameters": {}}})
	assert(String(controller.call("get_current_animation")) == "Idle", "ação só entra na apresentação depois do resultado")
	seq += 1
	live.call("_on_event", {"sequence": seq, "event_type": "action.completed", "timestamp": "mock", "payload": {"action_id": "eat-failed", "kind": "eat", "status": "failed", "result_perception": null}})
	assert(String(controller.call("get_current_animation")) == "Idle")
	seq += 1
	live.call("_on_event", {"sequence": seq, "event_type": "action.started", "timestamp": "mock", "payload": {"action_id": "eat-rejection", "kind": "eat", "parameters": {}}})
	seq += 1
	live.call("_on_event", {"sequence": seq, "event_type": "action.rejected", "timestamp": "mock", "event_id": "pre-action-rejection", "payload": {"action": {"kind": "eat", "parameters": {}}, "reason": "mock rejected", "error_code": "not_available"}})
	assert(String(controller.call("get_current_animation")) == "Idle")
	assert(live.get("action_visual").call("get_diagnostics").state == "rejected")
	seq += 1
	var movement: FoxMovementController3D = world.get_node("IntegratedPreview/MovementRoot")
	var yaw_before_route := movement.rotation.y
	live.call("_on_event", {"sequence": seq, "event_type": "action.started", "timestamp": "mock", "payload": {"action_id": "approach-1", "kind": "approach", "parameters": {}}})
	seq += 1
	var result_perception := {"environment_id": Spatial.ENV_ECOSYSTEM_V1, "fox_position": {"x": 2.0, "y": 1.0}, "fox_heading_degrees": 45.0, "visible_objects": [], "resources": []}
	live.call("_on_event", {"sequence": seq, "event_type": "action.completed", "timestamp": "mock", "payload": {
		"action_id": "approach-1", "kind": "approach", "status": "succeeded", "result_perception": result_perception,
		"movement_path": [
			{"from": {"x": 0.0, "y": 0.0}, "to": {"x": 0.0, "y": 1.0}},
			{"from": {"x": 0.0, "y": 1.0}, "to": {"x": 1.0, "y": 1.0}},
			{"from": {"x": 1.0, "y": 1.0}, "to": {"x": 2.0, "y": 1.0}},
		],
	}})
	seq += 1
	live.call("_on_event", {"sequence": seq, "event_type": "cycle.started", "timestamp": "mock", "payload": {"perception": {
		"environment_id": Spatial.ENV_ECOSYSTEM_V1, "fox_position": {"x": 2.0, "y": 1.0}, "fox_heading_degrees": 45.0,
	}}})
	seq += 1
	live.call("_on_event", {"sequence": seq, "event_type": "spatial.updated", "timestamp": "mock", "payload": {"spatial": {
		"environment_id": Spatial.ENV_ECOSYSTEM_V1, "current_position": {"x": 2.0, "y": 0.0},
	}}})
	for frame in range(5):
		await process_frame
	var fox_controller: Node = world.get_node("IntegratedPreview/MovementRoot/AnimationController")
	assert(String(fox_controller.call("get_current_animation")) in ["Walk", "Gallop"])
	assert(bool(movement.call("is_visual_playback_pending")), "a pose final não deve eliminar a trajetória pendente")
	var mid_position: Vector2 = movement.call("get_diagnostics").posicao_local
	assert(mid_position.distance_to(Vector2(2.0, -1.0)) > 0.1, "a apresentação deve percorrer o caminho, não saltar ao destino")
	await create_timer(0.35).timeout
	var intermediate_yaw := movement.rotation.y
	var final_yaw := Spatial.heading_to_yaw(45.0, live.get("convention"))
	assert(absf(angle_difference(yaw_before_route, intermediate_yaw)) > 0.1
		and absf(angle_difference(intermediate_yaw, final_yaw)) > 0.1,
		"o heading deve mudar gradualmente, sem saltar diretamente ao valor final: antes=%f meio=%f final=%f" % [yaw_before_route, intermediate_yaw, final_yaw])
	movement.set_presentation_speed(1.5)
	assert(is_equal_approx(float(movement.get_visual_playback_diagnostics().speed_multiplier), 1.5))
	movement.set_presentation_paused(true)
	var paused_position: Vector2 = movement.get_diagnostics().posicao_local
	await create_timer(0.2).timeout
	assert(movement.get_diagnostics().posicao_local.distance_to(paused_position) < 0.01,
		"pausa visual deve congelar apenas a apresentação")
	movement.set_presentation_paused(false)
	movement.set_presentation_speed(1.0)
	await create_timer(6.5).timeout
	assert(String(fox_controller.call("get_current_animation")) == "Idle")
	var final_position: Vector2 = movement.call("get_diagnostics").posicao_local
	assert(final_position.distance_to(Vector2(2.0, -1.0)) < 0.04, "a fila deve terminar na pose autoritativa: %s" % final_position)
	assert(absf(angle_difference(movement.rotation.y, final_yaw)) < 0.08,
		"a orientação final autoritativa deve ser alcançada gradualmente")
	var rest_id := "rest-visible"
	live.call("_on_event", {"sequence": seq, "event_type": "action.started", "timestamp": "mock", "payload": {"action_id": rest_id, "kind": "rest", "parameters": {}}})
	seq += 1
	live.call("_on_event", {"sequence": seq, "event_type": "action.completed", "timestamp": "mock", "payload": {"action_id": rest_id, "kind": "rest", "status": "succeeded", "result_perception": result_perception, "movement_path": []}})
	seq += 1
	await create_timer(0.1).timeout
	assert(String(fox_controller.call("get_current_animation")) == "Idle_2_HeadLow", "descanso deve permanecer visualmente apresentado")
	await create_timer(4.5).timeout
	assert(String(fox_controller.call("get_current_animation")) == "Idle")
	var empty_visual_path: Array[Dictionary] = []
	for index in range(128):
		assert(movement.enqueue_authoritative_action("wait", &"Idle", false, "succeeded", empty_visual_path))
	assert(str(movement.call("apply_authoritative_visual_pose", Vector3(3.0, 0.0, 0.0), 0.0)).is_empty())
	assert(movement.enqueue_authoritative_action("approach", &"Walk", true, "succeeded", [
		{"from": Vector3(2.0, 0.0, 0.0), "to": Vector3(3.0, 0.0, 0.0)},
	]), "fila cheia deve reconciliar a pose autoritativa, sem bloquear o protocolo")
	assert(not bool(movement.call("is_visual_playback_pending")), "reconciliação de sobrecarga deve limpar backlog")
	var overflow_position: Vector2 = movement.call("get_diagnostics").posicao_local
	assert(overflow_position.distance_to(Vector2(3.0, 0.0)) < 0.04)
	assert(movement.enqueue_authoritative_action("wait", &"Idle", false, "succeeded", empty_visual_path))
	await process_frame
	assert(movement.get_visual_playback_diagnostics().pending_actions == 1, "primeira ação deve estar em reprodução")
	for index in range(127):
		assert(movement.enqueue_authoritative_action("wait", &"Idle", false, "succeeded", empty_visual_path))
	assert(movement.get_visual_playback_diagnostics().pending_actions == 128, "contagem inclui reprodução + fila")
	assert(str(movement.apply_authoritative_visual_pose(Vector3(4.0, 0.0, 0.0), 0.0)).is_empty())
	assert(movement.enqueue_authoritative_action("approach", &"Walk", true, "succeeded", [
		{"from": Vector3(3.0, 0.0, 0.0), "to": Vector3(4.0, 0.0, 0.0)},
	]), "a 129ª ação não pode ser aceita além da ação em reprodução")
	assert(not movement.is_visual_playback_pending(), "reconciliação precisa contar a ação corrente")
	live.call("_on_event", {"sequence": seq + 2, "event_type": "action.started", "timestamp": "mock", "payload": {"action_id": "approach-disconnect", "kind": "approach", "parameters": {}}})
	live.call("_on_event", {"sequence": seq + 3, "event_type": "cycle.started", "timestamp": "mock", "payload": {"perception": {
		"environment_id": Spatial.ENV_ECOSYSTEM_V1, "fox_position": {"x": 4.0, "y": 1.0}, "fox_heading_degrees": 0.0,
	}}})
	for frame in range(2):
		await process_frame
	assert(bool(world.get_node("IntegratedPreview/MovementRoot").get("_external_pose_active")))
	live.call("_on_connection_changed", "desconectado; tentando reconectar")
	assert(not bool(live.get("synchronized")))
	assert(not bool(world.get_node("IntegratedPreview/MovementRoot").get("_external_pose_active")))
	live.call("_on_event", {"sequence": 0, "event_type": "session.snapshot", "timestamp": "reconnect-mock", "payload": {
		"spatial": {"environment_id": Spatial.ENV_ECOSYSTEM_V1}, "fox_position": {"x": 1.0, "y": 1.0}, "fox_heading_degrees": 0.0,
		"objects": [], "resources": [], "functional_entities": _functional_entities(),
	}})
	assert(live.get("synchronized"))
	assert(String(fox_controller.call("get_current_animation")) == "Idle")
	var reconnect_diagnostics: Dictionary = live.get("action_visual").call("get_diagnostics")
	assert(reconnect_diagnostics.action == "" and reconnect_diagnostics.state == "unknown")
	world.queue_free()
	await process_frame
	print("RAP-WORLD-009C ACTION MOCK | seven_actions=ok | rejected_failed=neutral | duplicate_rejection=ok | duplicate=ok | disconnect_during_motion_freeze=ok | snapshot_reconciliation=ok | live_animation_integration=ok")
	quit(0)

func _event(kind: String, payload: Dictionary, sequence: int) -> Dictionary:
	return {"event_type": kind, "event_id": "mock-event-%d" % sequence, "payload": payload}

func _functional_entities() -> Array:
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://data/ecosystem_initial_v1.json"))
	var result: Array = []
	for entity in parsed.objects:
		result.append({"object_id": entity.object_id, "category": entity.category, "position": entity.position,
			"interaction_position": entity.interaction_position, "resource_type": entity.get("resource_type"),
			"quantity": entity.get("quantity"), "available": true if entity.get("quantity") != null else null})
	return result
