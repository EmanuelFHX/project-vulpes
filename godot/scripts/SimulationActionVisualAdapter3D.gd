extends Node
class_name SimulationActionVisualAdapter3D

const ACTION_ANIMATIONS := {
	"wait": "Idle",
	"observe": "Idle_2",
	"approach": "Walk",
	"inspect": "Idle_2_HeadLow",
	"eat": "Eating",
	"drink": "Idle_2_HeadLow",
	"rest": "Idle_2_HeadLow",
}

var _seen_events: Dictionary = {}
var _diagnostics := {
	"action": "",
	"action_id": "",
	"state": "unknown",
	"result": "",
	"animation": "Idle",
	"provisional": false,
	"reason": "",
}

func consume_event(event: Dictionary) -> Dictionary:
	var event_type := str(event.get("event_type", ""))
	var payload_value: Variant = event.get("payload", {})
	if typeof(payload_value) != TYPE_DICTIONARY:
		return _command("unknown", "", "unknown", "", "Idle", false, "payload ausente ou inválido")
	var payload: Dictionary = payload_value
	if event_type in ["activity.progress", "activity.completed", "activity.interrupted"]:
		return consume_activity_event(event_type, payload, str(event.get("event_id", event_type)))
	if event_type == "session.snapshot":
		return reset_from_snapshot()
	if event_type in ["life.state_changed", "life.recovery.updated"]:
		var state_value: Variant = payload.get("state", {})
		return consume_life_state(state_value, str(event.get("event_id", event_type)))

	var action_id := ""
	var action_kind := ""
	var state := ""
	var result := ""
	var reason := ""
	var action_value: Variant
	match event_type:
		"decision.accepted":
			action_value = payload.get("action", {})
			if typeof(action_value) != TYPE_DICTIONARY:
				return _command("", "", "unknown", "", "Idle", false, "action ausente ou inválida")
			var action: Dictionary = action_value
			action_id = str(action.get("id", ""))
			action_kind = str(action.get("kind", ""))
			state = "accepted"
		"action.started":
			action_id = str(payload.get("action_id", ""))
			action_kind = str(payload.get("kind", ""))
			state = "started"
		"action.completed":
			action_id = str(payload.get("action_id", ""))
			action_kind = str(payload.get("kind", ""))
			state = "completed"
			var status := str(payload.get("status", ""))
			if status not in ["succeeded", "failed", "rejected"]:
				return _command(action_kind, action_id, "unknown", "", "Idle", false, "status de conclusão ausente")
			result = status
			if action_kind == "rest" and bool(payload.get("activity_continues", false)):
				state = "active"
				result = "in_progress"
		"action.rejected":
			action_id = str(payload.get("action_id", ""))
			action_kind = str(payload.get("kind", ""))
			if action_kind.is_empty() and typeof(payload.get("action")) == TYPE_DICTIONARY:
				action_kind = str(payload.action.get("kind", ""))
			state = "rejected"
			reason = str(payload.get("reason", payload.get("error_code", "")))
		_:
			return _command("", "", "unknown", "", "Idle", false, "evento não reconhecido")

	if action_kind.is_empty() or (action_id.is_empty() and state != "rejected"):
		return _command(action_kind, action_id, "unknown", "", "Idle", false, "identificador ou tipo de ação ausente")
	if not ACTION_ANIMATIONS.has(action_kind) and state != "rejected":
		return _command(action_kind, action_id, "unknown", "", "Idle", false, "ação sem animação mapeada")
	var animation := str(ACTION_ANIMATIONS.get(action_kind, "Idle"))
	var provisional := action_kind in ["drink", "rest"]
	if state == "started" and reason.is_empty():
		match action_kind:
			"approach": reason = "trajetória visual interpola poses autoritativas; não representa o caminho lógico"
			"eat": reason = "alimento não sincronizado visualmente; animação não confirma consumo"
			"drink": reason = "provisório: Idle_2_HeadLow representa drink; contato anatômico não comprovado"
			"rest": reason = "aproximação provisória de repouso; o modelo não inclui clipe deitado"
	if state == "started" and reason.is_empty():
		reason = "visual only; action authority remains in the backend"
	var key := "%s:%s:%s" % [action_id, state, str(event.get("event_id", "")) if action_id.is_empty() else result]
	if _seen_events.has(key):
		return _command(action_kind, action_id, state, result, animation, provisional, "evento duplicado")
	if _seen_events.size() >= 256:
		_seen_events.clear()
	_seen_events[key] = true
	return _command(action_kind, action_id, state, result, animation, provisional, reason, state == "started", state == "rejected" or result in ["failed", "rejected"], state == "completed" and result == "succeeded")

func get_diagnostics() -> Dictionary:
	return _diagnostics.duplicate()

func reset_from_snapshot() -> Dictionary:
	_seen_events.clear()
	return _command("", "", "unknown", "", "Idle", false, "snapshot; histórico não reproduzido")

func consume_activity_snapshot(activity: Dictionary) -> Dictionary:
	if activity.get("kind") != "rest" or activity.get("status") != "in_progress":
		return reset_from_snapshot()
	return _command("rest", str(activity.get("plan_id", "")), "active", "in_progress",
		ACTION_ANIMATIONS.rest, true, "repouso contínuo autoritativo", true)

func consume_activity_event(event_type: String, payload: Dictionary, event_id: String) -> Dictionary:
	var plan_id := str(payload.get("plan_id", ""))
	if event_type == "activity.progress":
		return _command("rest", plan_id, "active", "in_progress", ACTION_ANIMATIONS.rest,
			true, "repouso contínuo autoritativo")
	var completed := event_type == "activity.completed"
	return _command("rest", plan_id, "completed" if completed else "interrupted",
		"completed" if completed else "interrupted", ACTION_ANIMATIONS.rest, true,
		"período de repouso concluído" if completed else str(payload.get("reason", "repouso interrompido")),
		false, true, completed)

func consume_life_state(value: Variant, source_id: String = "snapshot") -> Dictionary:
	if typeof(value) != TYPE_DICTIONARY:
		return _command("", source_id, "unknown", "", "Idle", false, "estado fisiológico ausente")
	var status := str(value.get("status", value.get("life_status", "")))
	if status in ["COLLAPSED", "RECOVERING"]:
		return _command("collapse", source_id, "active", status.to_lower(), "Idle_2_HeadLow",
			true, "aproximação provisória de repouso; sem clipe de colapso dedicado", true)
	if status == "RECOVERED" or status in ["NORMAL", "DEBILITATED", "EXHAUSTED"]:
		return _command("recovery", source_id, "completed", status.to_lower(), "Idle",
			false, "estado fisiológico autoritativo", false, false, true)
	return _command("", source_id, "unknown", "", "Idle", false, "estado fisiológico desconhecido")

func disconnect_visual() -> Dictionary:
	return _command("", "", "interrupted", "", "Idle", false, "visualização interrompida")

func _command(action: String, action_id: String, state: String, result: String, animation: String, provisional: bool, reason: String, play_animation: bool = false, neutral: bool = false, completed: bool = false) -> Dictionary:
	if state == "interrupted":
		reason = "visual interrupted; waiting for a new snapshot"
	elif state == "unknown" and reason.begins_with("snapshot"):
		reason = "snapshot reset; history not replayed"
	elif state == "unknown":
		reason = "unknown or incomplete event; no action animation"
	_diagnostics = {
		"action": action,
		"action_id": action_id,
		"state": state,
		"result": result,
		"animation": animation,
		"provisional": provisional,
		"reason": reason,
	}
	return {
		"action": action,
		"action_id": action_id,
		"state": state,
		"result": result,
		"animation": animation,
		"play_animation": play_animation,
		"loop": action in ["wait", "observe", "eat", "drink", "rest", "collapse"],
		"visual_command": "play" if play_animation else "freeze" if state == "interrupted" else "neutral" if neutral or state == "rejected" or result in ["failed", "rejected"] or state == "unknown" and reason.begins_with("snapshot") else "complete" if completed else "none",
		"provisional": provisional,
		"reason": reason,
	}
