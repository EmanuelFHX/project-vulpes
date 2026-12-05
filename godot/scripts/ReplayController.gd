extends Node

const REPLAY_PATH := "res://data/e003_phase_b_replay.json"
const WorldScene := preload("res://scenes/World.tscn")
const FoxScene := preload("res://scenes/Fox.tscn")
const LiveSocketClient := preload("res://scripts/LiveSocketClient.gd")
const SpatialConvention := preload("res://scripts/SimulationSpatialConvention3D.gd")

var replay: Dictionary = {}
var cycle_index := -1
var playing := false
var accumulator := 0.0
var world_view: Node3D
var fox_view: Node3D
var status_label: Label
var timeline_label: RichTextLabel
var play_button: Button
var replay_controls: HBoxContainer
var view_options: HBoxContainer
var live_controls: HBoxContainer
var session_input: LineEdit
var live_client: Node
var display_mode := "replay"
var live_log: Array[String] = []
var physiology_bars: Dictionary = {}
var physiology_readouts: Dictionary = {}
var resources_label: Label
var learning_history: RichTextLabel
var learning_toggle: CheckButton
var learning_lines: Array[String] = []
var spatial_map_toggle: CheckButton

func _ready() -> void:
	_load_replay()
	_build_interface()
	_replace_world(replay.get("scene_objects", []))
	_show_cycle(-1)

func _process(delta: float) -> void:
	if display_mode != "replay" or not playing:
		return
	accumulator += delta
	if accumulator >= 5.0:
		accumulator = 0.0
		if cycle_index + 1 >= replay.get("cycles", []).size():
			_set_playing(false)
		else:
			_step()

func _load_replay() -> void:
	if not FileAccess.file_exists(REPLAY_PATH):
		push_error("Replay JSON não encontrado: " + REPLAY_PATH)
		return
	var file := FileAccess.open(REPLAY_PATH, FileAccess.READ)
	var parsed = JSON.parse_string(file.get_as_text())
	if typeof(parsed) != TYPE_DICTIONARY or parsed.get("schema_version") != 1:
		push_error("Replay JSON inválido ou versão não suportada.")
		return
	replay = parsed

func _build_interface() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var panel := PanelContainer.new()
	panel.position = Vector2(18, 18)
	panel.custom_minimum_size = Vector2(390, 680)
	layer.add_child(panel)
	var panel_scroll := ScrollContainer.new()
	panel_scroll.custom_minimum_size = Vector2(390, 660)
	panel_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	panel.add_child(panel_scroll)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 10)
	column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	panel_scroll.add_child(column)
	var title := Label.new()
	title.text = "RAPOSA ARTIFICIAL  /  E-003"
	title.add_theme_font_size_override("font_size", 20)
	column.add_child(title)
	status_label = Label.new()
	status_label.text = "Replay auditável · provedor NVIDIA histórico · sem novas chamadas"
	status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(status_label)
	var modes := HBoxContainer.new()
	column.add_child(modes)
	var replay_mode := Button.new()
	replay_mode.text = "Replay local"
	replay_mode.pressed.connect(_switch_to_replay)
	modes.add_child(replay_mode)
	var live_mode := Button.new()
	live_mode.text = "Observação ao vivo"
	live_mode.pressed.connect(_switch_to_live)
	modes.add_child(live_mode)
	replay_controls = HBoxContainer.new()
	column.add_child(replay_controls)
	var start := Button.new()
	start.text = "▶ Iniciar"
	start.pressed.connect(_start)
	replay_controls.add_child(start)
	play_button = Button.new()
	play_button.text = "▶ Reproduzir"
	play_button.pressed.connect(func(): _set_playing(not playing))
	replay_controls.add_child(play_button)
	var step_button := Button.new()
	step_button.text = "Avançar ciclo"
	step_button.pressed.connect(_step)
	replay_controls.add_child(step_button)
	var restart := Button.new()
	restart.text = "↺ Reiniciar"
	restart.pressed.connect(_restart)
	replay_controls.add_child(restart)
	view_options = HBoxContainer.new()
	column.add_child(view_options)
	spatial_map_toggle = CheckButton.new()
	spatial_map_toggle.text = "Mapa conhecido"
	spatial_map_toggle.toggled.connect(_on_spatial_map_toggled)
	view_options.add_child(spatial_map_toggle)
	learning_toggle = CheckButton.new()
	learning_toggle.text = "Histórico de aprendizado"
	learning_toggle.toggled.connect(_on_learning_toggled)
	view_options.add_child(learning_toggle)
	live_controls = HBoxContainer.new()
	live_controls.visible = false
	column.add_child(live_controls)
	session_input = LineEdit.new()
	session_input.placeholder_text = "session_id de POST /live-demo/sessions"
	session_input.custom_minimum_size.x = 230
	live_controls.add_child(session_input)
	var connect_button := Button.new()
	connect_button.text = "Conectar"
	connect_button.pressed.connect(_connect_live)
	live_controls.add_child(connect_button)
	var disconnect_button := Button.new()
	disconnect_button.text = "Desconectar"
	disconnect_button.pressed.connect(_disconnect_live)
	live_controls.add_child(disconnect_button)
	var physiology_title := Label.new()
	physiology_title.text = "Estado fisiológico · backend"
	physiology_title.add_theme_font_size_override("font_size", 16)
	column.add_child(physiology_title)
	var physiology_grid := GridContainer.new()
	physiology_grid.columns = 3
	physiology_grid.add_theme_constant_override("h_separation", 8)
	physiology_grid.add_theme_constant_override("v_separation", 4)
	column.add_child(physiology_grid)
	var names := {"health": "Saúde", "energy": "Energia", "hunger": "Fome", "thirst": "Sede"}
	for key in ["health", "energy", "hunger", "thirst"]:
		var name_label := Label.new()
		name_label.text = names[key]
		physiology_grid.add_child(name_label)
		var meter := ProgressBar.new()
		meter.min_value = 0
		meter.max_value = 100
		meter.show_percentage = false
		meter.custom_minimum_size.x = 180
		meter.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		physiology_grid.add_child(meter)
		physiology_bars[key] = meter
		var readout := Label.new()
		readout.text = "—"
		readout.custom_minimum_size.x = 48
		physiology_grid.add_child(readout)
		physiology_readouts[key] = readout
	resources_label = Label.new()
	resources_label.text = "Recursos · aguardando payload"
	resources_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(resources_label)
	timeline_label = RichTextLabel.new()
	timeline_label.fit_content = true
	timeline_label.scroll_active = true
	timeline_label.custom_minimum_size = Vector2(360, 330)
	column.add_child(timeline_label)
	learning_history = RichTextLabel.new()
	learning_history.fit_content = true
	learning_history.scroll_active = true
	learning_history.custom_minimum_size = Vector2(360, 260)
	learning_history.visible = false
	column.add_child(learning_history)

func _on_spatial_map_toggled(value: bool) -> void:
	if is_instance_valid(world_view):
		world_view.call("set_spatial_map_visible", value)

func _on_learning_toggled(value: bool) -> void:
	if is_instance_valid(learning_history):
		learning_history.visible = value

func _add_learning_line(line: String) -> void:
	learning_lines.append(line)
	while learning_lines.size() > 80:
		learning_lines.pop_front()
	if not is_instance_valid(learning_history):
		return
	learning_history.clear()
	for entry in learning_lines:
		learning_history.append_text(entry + "\n")

func _clear_learning() -> void:
	learning_lines.clear()
	if is_instance_valid(learning_history):
		learning_history.clear()

func _replace_world(objects: Array) -> void:
	if is_instance_valid(world_view):
		world_view.queue_free()
	world_view = WorldScene.instantiate() as Node3D
	add_child(world_view)
	world_view.call("build", objects)
	world_view.call("add_camera")
	if is_instance_valid(spatial_map_toggle):
		world_view.call("set_spatial_map_visible", spatial_map_toggle.button_pressed)
	fox_view = FoxScene.instantiate() as Node3D
	world_view.add_child(fox_view)

func _switch_to_live() -> void:
	_set_playing(false)
	display_mode = "live"
	replay_controls.visible = false
	view_options.visible = true
	live_controls.visible = true
	_clear_learning()
	_replace_world([])
	status_label.text = "Ao vivo · leitura somente · conecte uma sessão do backend local"
	timeline_label.clear()
	timeline_label.append_text("[b]Observação ao vivo[/b]\n1. Crie uma sessão mock com POST /live-demo/sessions.\n2. Cole o session_id e conecte.\n3. Inicie explicitamente POST /live-demo/sessions/{id}/run.\n\nConectar não inicia ciclos e o visualizador não envia ações.")
	if live_client == null:
		live_client = LiveSocketClient.new()
		add_child(live_client)
		live_client.connection_changed.connect(_on_connection_changed)
		live_client.event_received.connect(_on_live_event)
		live_client.protocol_error.connect(_on_protocol_error)

func _switch_to_replay() -> void:
	_disconnect_live()
	display_mode = "replay"
	live_controls.visible = false
	replay_controls.visible = true
	view_options.visible = replay.has("spatial") or replay.has("learning")
	_clear_learning()
	cycle_index = -1
	_replace_world(replay.get("scene_objects", []))
	_show_cycle(-1)

func _connect_live() -> void:
	if session_input.text.strip_edges().length() != 32:
		_on_protocol_error("Informe o session_id de 32 caracteres hexadecimais.")
		return
	_clear_learning()
	if live_client == null:
		_switch_to_live()
	live_client.call("connect_to_session", session_input.text, 8000)

func _disconnect_live() -> void:
	if live_client != null:
		live_client.call("disconnect_from_session")

func _on_connection_changed(state: String) -> void:
	if display_mode == "live":
		status_label.text = "Observação ao vivo · " + state

func _on_protocol_error(message: String) -> void:
	status_label.text = "Observação ao vivo · " + message

func _on_live_event(event: Dictionary) -> void:
	if display_mode != "live":
		return
	var kind: String = str(event.get("event_type", ""))
	var payload: Dictionary = event.get("payload", {})
	_apply_payload_state(payload)
	status_label.text = "Observação ao vivo · sequência %s · %s" % [str(event.get("sequence", "?")), kind]
	match kind:
		"session.snapshot":
			_clear_learning()
			if payload.get("status") != "active":
				_clear_physiology()
				status_label.text = "Observação ao vivo · aguardando sessão ativa"
				return
			var objects: Array = payload.get("objects", [])
			if not (payload.get("biology") is Dictionary):
				_clear_physiology()
			_apply_payload_state(payload)
			var position: Dictionary = payload.get("fox_position", {"x": 0.0, "y": 0.0})
			var spatial: Variant = payload.get("spatial", {})
			if spatial is Dictionary:
				world_view.call("update_spatial", spatial)
			world_view.call("clear_live_objects")
			world_view.call("update_live_observation", objects, position, float(payload.get("fox_heading_degrees", 0.0)))
			fox_view.call("move_to", _live_position_to_godot(position))
			live_log.clear()
			_add_live_line("Snapshot · sessão %s · posição %s" % [str(event.get("session_id", "")), str(position)])
			_add_live_line("Objetivo atual: %s · último ciclo: %s" % [str(payload.get("current_goal", "—")), str(payload.get("last_cycle_completed", "—"))])
			_show_goal_state(payload)
			var snapshot_learning: Variant = payload.get("learning", {})
			if snapshot_learning is Dictionary:
				_show_learning(snapshot_learning)
			var snapshot_behavior: Variant = payload.get("behavior", {})
			if snapshot_behavior is Dictionary:
				_show_behavior(snapshot_behavior)
		"cycle.started":
			_apply_perception(payload.get("perception", {}))
			var perceived: Array = payload.get("perception", {}).get("visible_objects", [])
			var ids: Array[String] = []
			for item in perceived:
				ids.append(str(item.get("object_ref", {}).get("object_id", "")))
			_add_live_line("Ciclo iniciado · percebe %s · memórias %s" % [str(ids), str(payload.get("memories", []).size())])
		"decision.accepted":
			_add_live_line("Objetivo: %s · decisão: %s %s" % [str(payload.get("objective", "—")), str(payload.get("action", {}).get("kind", "—")), str(payload.get("action", {}).get("parameters", {}))])
			_add_live_line("Motivo operacional: %s · memórias: %s" % [str(payload.get("operational_rationale", "")), str(payload.get("memories_used", []))])
		"action.started":
			var action: Dictionary = payload.get("parameters", {})
			var target: Dictionary = action.get("target", {})
			world_view.call("show_action", str(payload.get("kind", "")), str(target.get("object_id", "")))
			_add_live_line("Ação iniciada: %s · %s" % [str(payload.get("kind", "")), str(target.get("object_id", action.get("position", "")))])
		"action.completed":
			if payload.get("result_perception") is Dictionary:
				_apply_perception(payload["result_perception"])
			_add_live_line("Resultado confirmado: %s · %s" % [str(payload.get("kind", "")), str(payload.get("status", ""))])
		"action.rejected":
			_add_live_line("Ação rejeitada: %s · %s" % [str(payload.get("kind", payload.get("action", {}).get("kind", ""))), str(payload.get("reason", ""))])
		"discovery.recorded":
			var discovery: Dictionary = payload.get("discovery", {})
			var object_id := str(discovery.get("object_ref", {}).get("object_id", ""))
			var description := str(discovery.get("property", {}).get("description", ""))
			world_view.call("reveal_live_discovery", object_id, description)
			_add_live_line("Descoberta confirmada: %s" % description)
		"cycle.completed":
			_add_live_line("Ciclo concluído: %s · latência %s ms · tokens %s" % [str(payload.get("status", "")), str(payload.get("provider_latency_ms", "—")), str(payload.get("token_usage", "—"))])
		"motivation.assessed":
			_show_goal_state(payload)
		"spatial.observed", "spatial.updated":
			var spatial: Variant = payload.get("spatial", {})
			if spatial is Dictionary:
				world_view.call("update_spatial", spatial)
				_add_live_line("Mapa cognitivo atualizado: %s locais lembrados · %s posições visitadas" % [
					str(spatial.get("known_places", []).size()),
					str(spatial.get("visited_positions", []).size()),
				])
		"goal.transitioned":
			_add_live_line("Transição de objetivo: %s → %s · %s" % [
				str(payload.get("from_lifecycle", "—")),
				str(payload.get("to_lifecycle", "—")),
				str(payload.get("reason", "")),
			])
		"learning.experience.recorded", "learning.knowledge.created", "learning.knowledge.reinforced", "learning.knowledge.revised":
			var event_learning: Variant = payload.get("learning", payload)
			if event_learning is Dictionary:
				_add_live_line("Evento de aprendizado: %s" % kind)
				if kind == "learning.experience.recorded":
					var experience: Variant = event_learning.get("experience", event_learning)
					var experience_summary := str(experience.get("summary", experience.get("content", "Resumo indisponível"))) if experience is Dictionary else str(experience)
					_add_live_line("Experiência registrada: %s" % experience_summary)
					_add_learning_line("Experiência registrada: %s" % experience_summary)
				else:
					var learned: Variant = event_learning.get("knowledge", event_learning)
					if learned is Dictionary and learned.has("statement"):
						_show_learning({"knowledge": [learned]})
					else:
						_show_learning(event_learning)
		"behavior.trait.changed":
			var change: Dictionary = payload.get("change", {})
			var updated_profile: Variant = payload.get("profile", {})
			if updated_profile is Dictionary and not updated_profile.is_empty():
				_show_behavior({"compact": updated_profile})
			_add_live_line("Tendência atualizada: %s %s → %s · %s" % [
				str(change.get("trait", "")), str(change.get("before", "")),
				str(change.get("after", "")), str(change.get("rationale", "")),
			])
			_add_learning_line("Experiência %s alterou %s: %s → %s" % [
				str(change.get("experience_id", "")), str(change.get("trait", "")),
				str(change.get("before", "")), str(change.get("after", "")),
			])
		_:
			if "physiolog" in kind.to_lower() or "resource" in kind.to_lower():
				_add_live_line("Evento fisiológico: %s · %s" % [kind, _describe_state_payload(payload)])

func _show_learning(learning: Dictionary) -> void:
	var experiences: Variant = learning.get("recent_experiences", [])
	if experiences is Array:
		for experience in experiences:
			var summary := str(experience) if experience is String else str(experience.get("summary", experience.get("content", "Resumo indisponível"))) if experience is Dictionary else "Resumo indisponível"
			_add_learning_line("Experiência recente: %s" % summary)
	var knowledge: Variant = learning.get("knowledge", [])
	if knowledge is Array:
		for entry in knowledge:
			if not entry is Dictionary:
				continue
			_add_learning_line("Conhecimento: %s · confiança %s · apoios %s · contradições %s · validade %s" % [
				str(entry.get("statement", "Enunciado indisponível")),
				str(entry.get("confidence_label", "—")),
				str(entry.get("support_count", "—")),
				str(entry.get("contradiction_count", "—")),
				str(entry.get("validity_state", "—")),
			])
	var recovered: Variant = learning.get("recovered", {})
	if recovered is Dictionary:
		for category in ["semantic", "procedural"]:
			var recovered_items: Variant = recovered.get(category, [])
			if not recovered_items is Array:
				continue
			for entry in recovered_items:
				var recovered_text := str(entry.get("statement", entry.get("id", "Conhecimento sem resumo"))) if entry is Dictionary else str(entry)
				if entry is Dictionary:
					recovered_text += " · confiança %s · apoios %s · contradições %s · validade %s" % [
						str(entry.get("confidence_label", "—")),
						str(entry.get("support_count", "—")),
						str(entry.get("contradiction_count", "—")),
						str(entry.get("validity_state", "—")),
					]
				_add_learning_line("Conhecimento recuperado: %s" % recovered_text)
	var metrics: Variant = learning.get("context_metrics", {})
	if metrics is Dictionary:
		_add_learning_line("Contexto: %s caracteres · conhecimentos %s semânticos/%s procedurais · experiências %s (omitidas %s)" % [
			str(metrics.get("context_chars", "—")),
			str(metrics.get("semantic_selected", "—")),
			str(metrics.get("procedural_selected", "—")),
			str(metrics.get("experiences_selected", "—")),
			str(metrics.get("experiences_omitted", "—")),
		])

func _show_behavior(behavior: Dictionary) -> void:
	var compact: Variant = behavior.get("compact", behavior.get("values", {}))
	if compact is Dictionary and not compact.is_empty():
		var labels := []
		for behavior_key in ["curiosity", "caution", "persistence", "familiarity", "flexibility"]:
			labels.append("%s %s" % [behavior_key, str(compact.get(behavior_key, "—"))])
		_add_learning_line("Perfil comportamental · " + " · ".join(labels))
	var changes: Variant = behavior.get("recent_changes", [])
	if changes is Array:
		for change in changes:
			if change is Dictionary:
				_add_learning_line("Alteração recente: %s %s → %s · experiência %s · %s" % [
					str(change.get("trait", "")), str(change.get("before_value", "")),
					str(change.get("after_value", "")), str(change.get("experience_id", "")),
					str(change.get("rationale", "")),
				])

func _apply_perception(perception: Dictionary) -> void:
	if perception.is_empty():
		return
	_apply_payload_state(perception)
	var position: Dictionary = perception.get("fox_position", {"x": 0.0, "y": 0.0})
	var objects: Array = []
	for item in perception.get("visible_objects", []):
		var visible: Dictionary = item.duplicate(true)
		visible["object_id"] = visible.get("object_ref", {}).get("object_id", "")
		objects.append(visible)
	world_view.call("update_live_observation", objects, position, float(perception.get("fox_heading_degrees", 0.0)))
	fox_view.call("move_to", _live_position_to_godot(position))

func _live_position_to_godot(position: Dictionary) -> Dictionary:
	var converted := SpatialConvention.python_to_godot(
		Vector2(float(position.get("x", 0.0)), float(position.get("y", 0.0))),
		SpatialConvention.V2,
	)
	return {"x": converted.x, "y": 0.0, "z": converted.z}

func _show_goal_state(payload: Dictionary) -> void:
	var goal_value: Variant = payload.get("active_goal", {})
	var goal: Dictionary = goal_value if goal_value is Dictionary else {}
	if goal.is_empty():
		var fallback_goal: Variant = payload.get("goal", {})
		goal = fallback_goal if fallback_goal is Dictionary else {}
	var title := str(goal.get("objective", "sem objetivo interno ativo"))
	var kind := str(goal.get("goal_type", goal.get("kind", "—")))
	var motivations: Array = payload.get("motivations", payload.get("motivation_snapshot", []))
	var summary: Array[String] = []
	for item in motivations:
		var severity := " · CRÍTICO" if item.get("critical", false) else ""
		summary.append("%s %s/100" % [
			str(item.get("kind", "—")),
			str(item.get("intensity", "—")) + severity,
		])
	_add_live_line("Objetivo: %s (%s) · motivações: %s" % [
		title, kind, ", ".join(PackedStringArray(summary)),
	])

func _apply_payload_state(payload: Dictionary) -> void:
	var state: Dictionary = payload
	for nested_key in ["perception", "result_perception"]:
		var nested: Variant = payload.get(nested_key, {})
		if nested is Dictionary:
			if nested.has("resources"):
				resources_label.text = _format_resources(nested["resources"])
			for state_key in ["biology", "physiology", "resources"]:
				if nested.has(state_key):
					state[state_key] = nested[state_key]
	for key in ["physiology", "biology", "state_after"]:
		if payload.get(key) is Dictionary:
			state = payload[key]
	for transition_key in ["transition", "physiological_transition", "biological_transition"]:
		var transition = payload.get(transition_key, {})
		if transition is Dictionary and transition.get("state_after") is Dictionary:
			state = transition["state_after"]
	var environment_event: Variant = payload.get("event", {})
	if environment_event is Dictionary:
		var event_data: Variant = environment_event.get("data", {})
		if event_data is Dictionary and event_data.get("state") is Dictionary:
			state = event_data["state"]
	for key in physiology_bars:
		var value = state.get(key, null)
		if typeof(value) not in [TYPE_INT, TYPE_FLOAT] or not is_finite(float(value)):
			continue
		var numeric_value := float(value)
		var meter: ProgressBar = physiology_bars[key]
		meter.visible = true
		meter.value = clampf(numeric_value, 0.0, 100.0)
		meter.add_theme_stylebox_override("fill", _meter_fill(numeric_value))
		(meter as Control).tooltip_text = "%s · %s/100" % [key, _format_number(numeric_value)]
		(physiology_readouts[key] as Label).text = _format_number(numeric_value)
	if payload.has("resources"):
		resources_label.text = _format_resources(payload["resources"])
	elif payload.get("perception") is Dictionary and payload["perception"].has("resources"):
		resources_label.text = _format_resources(payload["perception"]["resources"])

func _clear_physiology() -> void:
	for key in physiology_bars:
		var meter: ProgressBar = physiology_bars[key]
		meter.value = 0.0
		meter.visible = false
		(meter as Control).tooltip_text = "Estado fisiológico indisponível nesta sessão"
		(physiology_readouts[key] as Label).text = "—"

func _format_resources(resources: Variant) -> String:
	if not resources is Array or resources.is_empty():
		return "Recursos · nenhum informado"
	var entries := PackedStringArray()
	for resource in resources:
		if resource is Dictionary:
			var resource_id := str(resource.get("object_id", resource.get("resource_id", "")))
			var name := str(resource.get("name", "Água" if resource_id == "water-01" else "Alimento" if resource_id == "food-01" else resource_id if not resource_id.is_empty() else "recurso"))
			var amount = resource.get("amount", resource.get("quantity", resource.get("units", null)))
			var availability := " disponível" if bool(resource.get("available", false)) else " esgotado"
			entries.append(name + availability if amount == null else "%s: %s%s" % [name, str(amount), availability])
		else:
			entries.append(str(resource))
	return "Recursos · " + ", ".join(entries)

func _describe_state_payload(payload: Dictionary) -> String:
	var details := PackedStringArray()
	for key in ["biology", "physiology", "resources", "transition", "physiological_transition"]:
		if payload.has(key):
			details.append("%s: %s" % [key, str(payload[key])])
	return " · ".join(details) if not details.is_empty() else "estado atualizado pelo backend"

func _format_number(value: float) -> String:
	return "%.1f" % value

func _meter_fill(value: float) -> StyleBoxFlat:
	var fill := StyleBoxFlat.new()
	fill.bg_color = Color("63b583") if value >= 50.0 else Color("d49b4a") if value >= 25.0 else Color("cb665d")
	fill.corner_radius_top_left = 3
	fill.corner_radius_top_right = 3
	fill.corner_radius_bottom_left = 3
	fill.corner_radius_bottom_right = 3
	return fill

func _add_live_line(line: String) -> void:
	live_log.append(line)
	while live_log.size() > 10:
		live_log.pop_front()
	timeline_label.clear()
	for entry in live_log:
		timeline_label.append_text(entry + "\n")

func _start() -> void:
	if playing:
		return
	if cycle_index + 1 >= replay.get("cycles", []).size():
		_restart()
	_set_playing(true)
	_step()

func _step() -> void:
	if replay.is_empty() or cycle_index + 1 >= replay.get("cycles", []).size():
		_set_playing(false)
		return
	cycle_index += 1
	var cycle: Dictionary = replay["cycles"][cycle_index]
	var perception: Dictionary = cycle.get("perception", {})
	var fox_pos: Dictionary = perception.get("fox_position", {}).get("godot_3d", {"x": 0.0, "y": 0.0, "z": 0.0})
	var post: Dictionary = cycle.get("result", {}).get("perception", {})
	if not post.is_empty():
		fox_pos = post.get("fox_position", {}).get("godot_3d", fox_pos)
	fox_view.call("move_to", fox_pos)
	var visible: Array = post.get("visible_objects", perception.get("visible_objects", []))
	world_view.call("update_visibility", visible)
	var new_discoveries: Array = cycle.get("result", {}).get("discoveries", [])
	world_view.call("apply_discoveries", new_discoveries)
	var action_kind: String = str(cycle.get("action", {}).get("kind", ""))
	var target_id: String = str(cycle.get("action", {}).get("target_id", ""))
	world_view.call("show_action", action_kind, target_id)
	var world_objects: Dictionary = world_view.get("object_nodes")
	fox_view.call("perform_action", action_kind, world_objects.get(target_id))
	_show_cycle(cycle_index)

func _show_cycle(index: int) -> void:
	if index < 0:
		timeline_label.clear()
		timeline_label.append_text("[b]Sessão E-003-phase-B[/b]\nReplay dos registros persistidos.\n\nPressione Iniciar ou Avançar ciclo.\nA clareira é uma representação visual; somente a linha do tempo e as percepções vêm do banco.")
		return
	var c: Dictionary = replay["cycles"][index]
	var action: Dictionary = c.get("action", {})
	var result: Dictionary = c.get("result", {})
	status_label.text = "Ciclo %d de %d · %s" % [index + 1, replay["cycles"].size(), result.get("status", "sem resultado")]
	timeline_label.clear()
	timeline_label.append_text("[b]Ciclo %d[/b] · %s\n" % [index + 1, c.get("timestamp", "")])
	timeline_label.append_text("[b]Percepção:[/b] %d objetos visíveis; posição da raposa %s\n" % [c.get("perception", {}).get("visible_objects", []).size(), str(c.get("perception", {}).get("fox_position", {}).get("python_2d", {}))])
	timeline_label.append_text("[b]Objetivo:[/b] %s\n" % str(c.get("objective", "—")))
	timeline_label.append_text("[b]Ação:[/b] %s → %s\n" % [str(action.get("kind", "—")), str(action.get("target_id", "posição"))])
	timeline_label.append_text("[b]Resultado:[/b] %s\n" % str(result.get("status", "—")))
	for discovery in result.get("discoveries", []):
		timeline_label.append_text("[b]Descoberta após inspeção:[/b] %s\n" % str(discovery.get("property", {}).get("description", "")))
	if result.get("discoveries", []).is_empty():
		timeline_label.append_text("[b]Descobertas novas:[/b] nenhuma\n")
	if index >= 1:
		timeline_label.append_text("[b]Continuidade disponível:[/b] a sessão inclui experiências e a descoberta do ciclo anterior. Isso demonstra disponibilidade contextual, não prova por si só uso causal pelo modelo.\n")
	timeline_label.append_text("\n[b]Proveniência:[/b] sessão SQLite E-003; reprodução sem inferência.")

func _restart() -> void:
	_set_playing(false)
	cycle_index = -1
	fox_view.call("reset_to", {"x": 0.0, "y": 0.0, "z": 0.0})
	world_view.call("reset_visibility")
	world_view.call("show_action", "", "")
	fox_view.call("perform_action", "", null)
	_show_cycle(-1)

func _set_playing(value: bool) -> void:
	playing = value
	accumulator = 0.0
	if is_instance_valid(fox_view):
		fox_view.call("set_motion_paused", not playing)
	if is_instance_valid(play_button):
		play_button.text = "Ⅱ Pausar" if playing else "▶ Reproduzir"
