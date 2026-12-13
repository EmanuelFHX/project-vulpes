extends Node3D
class_name SimulationWorld3D

const CAMERA_CONTROLLER_SCRIPT := preload("res://scripts/SimulationCameraController3D.gd")
const OBSERVATORY_SCRIPT := preload("res://scripts/CognitiveObservatoryPanel3D.gd")
const OBSERVATORY_THEME := preload("res://themes/cognitive_observatory.tres")

signal visual_state_changed(state: Dictionary)
signal simulation_ready

@export var preview_path := NodePath("IntegratedPreview")
@export var demo_enabled := true

var _preview: Node3D
var _movement: FoxMovementController3D
var _camera: Camera3D
var _camera_controller: Node
var _atmosphere: DayNightPreview3D
var _atmosphere_panel: CanvasLayer
var _panel: Control
var _diagnostics: Label
var _status: Label
var _camera_picker: OptionButton
var _interface_picker: OptionButton
var _speed := 0.23
var _camera_mode := "acompanhamento"
var _interface_mode := "pesquisador"
var _integrated := false
var _ready_emitted := false
var _live_adapter: Node
var _session_input: LineEdit
var _port_input: SpinBox
var _action_buttons: Array[Button] = []
var _simulation_time_visual: Dictionary = {}
var _entity_picker: OptionButton
var _entity_details: Label
var _entity_markers_button: Button
var _observatory: CanvasLayer
var _diagnostics_visible := false
var _runtime_toolbar: PanelContainer
var _runtime_camera_picker: OptionButton
var _connection_badge: Label
var _playback_picker: OptionButton
var _simulation_speed_picker: OptionButton
var _playback_pause_button: Button
var _presentation_mode_picker: OptionButton
var _rest_acceleration_button: Button
var _connection_text := "Demonstração visual"
var _presentation_paused := false

func _ready() -> void:
	_preview = get_node_or_null(preview_path) as Node3D
	assert(_preview != null, "SimulationWorld3D requer a prévia integrada 007C")
	_movement = _preview.get_node("MovementRoot") as FoxMovementController3D
	_movement.visual_playback_changed.connect(_on_visual_playback_changed)
	_camera = _preview.get_node("PreviewCamera") as Camera3D
	_camera_controller = get_node_or_null("CameraController")
	_live_adapter = get_node_or_null("LiveAdapter")
	_observatory = OBSERVATORY_SCRIPT.new()
	_observatory.name = "CognitiveObservatory"
	add_child(_observatory)
	_build_runtime_toolbar()
	if _live_adapter != null:
		_live_adapter.authoritative_snapshot_received.connect(_on_observatory_snapshot)
		_live_adapter.authoritative_event_received.connect(_on_observatory_event)
		_live_adapter.diagnostics_changed.connect(_on_observatory_diagnostics)
	_atmosphere = _preview.find_child("DirectionalLight3D", true, false) as DayNightPreview3D
	assert(_movement != null and _camera != null, "Controladores da raposa ou câmera ausentes")
	assert(_camera_controller != null, "SimulationWorld3D requer seu gerenciador central de câmeras")
	if _camera_controller != null:
		_camera_controller.camera_mode_changed.connect(_on_camera_mode_changed)
	_atmosphere_panel = _preview.find_child("AtmospherePanel", true, false) as CanvasLayer
	if _atmosphere_panel != null:
		_atmosphere_panel.hide()
	_build_panel()
	if _preview.has_method("set_demo_hud_visible"):
		_preview.call("set_demo_hud_visible", false)
	_ready_emitted = true
	simulation_ready.emit()
	_connect_from_launch_args()
	call_deferred("_set_window_title")

func _set_window_title() -> void:
	DisplayServer.window_set_title("Project Vulpes — Cognitive Observatory")

func _connect_from_launch_args() -> void:
	var session_id := ""
	var port := 8000
	var environment_id := ""
	for argument in OS.get_cmdline_user_args():
		if argument.begins_with("--vulpes-session="):
			session_id = argument.trim_prefix("--vulpes-session=")
		elif argument.begins_with("--vulpes-port="):
			var parsed_port := argument.trim_prefix("--vulpes-port=").to_int()
			if parsed_port > 0 and parsed_port <= 65535:
				port = parsed_port
		elif argument.begins_with("--vulpes-environment="):
			environment_id = argument.trim_prefix("--vulpes-environment=")
	if not session_id.is_empty():
		_session_input.text = session_id
		_port_input.value = port
		if not environment_id.is_empty() and _live_adapter != null:
			_live_adapter.set("expected_environment_id", environment_id)
		var token := OS.get_environment("VULPES_OBSERVATORY_TOKEN")
		_observatory.call("configure", session_id, port, token)
		set_interface_mode(&"imersivo")
		call_deferred("_connect_live")

func _process(_delta: float) -> void:
	if _movement == null:
		return
	var state := get_visual_state()
	var fps := Engine.get_frames_per_second()
	if _interface_mode == "observador":
		_diagnostics.text = "Hora: %s | estado: %s | animação: %s | velocidade: %.2f m/s | câmera: %s" % [_time_label(), state.estado, state.animacao, state.velocidade_mps, _camera_mode]
	else:
		var target_text := "sem coordenada-alvo autoritativa" if _integrated else str(state.alvo_local)
		_diagnostics.text = "Modo: %s | estado: %s | animação: %s | pos: %s | alvo: %s | orientação: %.1f° | v comandada: %.2f m/s | v visual: %.2f m/s | playback: %.2f× | terreno: %.2f m | inclinação: %.1f° | FPS: %d | quadro: %.2f ms | câmera: %s | hora: %s" % ["INTEGRADO" if _integrated else "DEMONSTRAÇÃO VISUAL" if demo_enabled else "CONTROLE EXTERNO", state.estado, state.animacao, state.posicao_local, target_text, state.orientacao_graus, _speed, state.velocidade_mps, state.playback_multiplier, state.altura, state.inclinacao_graus, fps, 1000.0 / maxf(float(fps), 1.0), _camera_mode, _time_label()]
	if _interface_mode == "pesquisador" and _live_adapter != null:
		var live: Dictionary = _live_adapter.call("get_diagnostics")
		_diagnostics.text += "\nLive %s | sessão %s | ambiente %s | protocolo %s | convenção %s | seq %s | snapshot %s | Python %s heading %.1f° | Godot %s | visual %s yaw %.1f° | sync %s | divergência %s | diagnóstico %s" % [live.connection, live.session_id, live.environment_id, live.protocol_version, live.coordinate_system, live.last_sequence, live.last_snapshot, live.authoritative_python, live.authoritative_heading, live.authoritative_godot, live.interpolated_godot, rad_to_deg(float(live.visual_yaw)), live.sync_state, live.spatial_divergence, live.error]
		var action: Dictionary = live.get("action_visual", {})
		var action_name := str(action.get("action", ""))
		var action_result := str(action.get("result", ""))
		_diagnostics.text += "\nAção %s (%s) | estado %s | resultado %s | animação %s%s%s" % [action_name if not action_name.is_empty() else "desconhecida", action.get("action_id", "n/d") if not action.get("action_id", "").is_empty() else "n/d", action.get("state", "desconhecido"), action_result if not action_result.is_empty() else "desconhecido", action.get("animation", "nenhuma"), " [provisório]" if action.get("provisional", false) else "", " | " + str(action.get("reason", "")) if not str(action.get("reason", "")).is_empty() else ""]
		var temporal: Dictionary = live.get("simulation_time", {})
		var playback: Dictionary = live.get("visual_playback", {})
		_refresh_entity_diagnostics(live.get("entities", {}))
		_diagnostics.text += "\nPlayback %s | ações pendentes %s | autoridade %s | visual %s | velocidade %.1f× | pausa %s" % [playback.get("state", "ocioso"), playback.get("pending_actions", 0), playback.get("authoritative_position", "n/d"), playback.get("visual_position", "n/d"), float(playback.get("speed_multiplier", 1.0)), playback.get("paused", false)]
		_diagnostics.text += "\nTempo %s | origem %s | contrato %s | dia %s %s | acumulado %s µs | última ação %s µs | período %s | divergência %.4f | idade %s ms" % [temporal.get("status", "indisponível"), temporal.get("source", "n/d"), temporal.get("contract_version", "n/d"), temporal.get("day", "n/d"), temporal.get("time", "n/d"), temporal.get("elapsed_simulation_microseconds", "n/d"), temporal.get("last_action_duration_microseconds", "n/d"), temporal.get("solar_period", "n/d"), float(temporal.get("divergence_fraction", 0.0)), temporal.get("age_milliseconds", "n/d")]
	visual_state_changed.emit(state)

func set_authorized_position(local_position: Vector3) -> bool:
	if _integrated:
		return false
	return _movement.set_position_immediate(local_position)

func set_target(local_target: Vector3, speed_mps: float = -1.0) -> bool:
	if _integrated:
		return false
	if speed_mps >= 0.0:
		set_visual_speed(speed_mps)
	return _movement.set_authorized_target(local_target)

func set_visual_speed(speed_mps: float) -> void:
	if _integrated:
		return
	if is_finite(speed_mps) and speed_mps >= 0.0:
		_speed = speed_mps
		_movement.set_authorized_speed(speed_mps)

func set_orientation(direction_xz: Vector2) -> void:
	if _integrated:
		return
	_movement.set_direction(direction_xz)

func request_action(action: StringName, target_xz: Vector2 = Vector2.ZERO) -> bool:
	if _integrated:
		return false
	match action:
		&"wait":
			_movement.stop_movement()
			return true
		&"observe":
			_movement.observe_direction(target_xz, false)
			return true
		&"inspect":
			_movement.observe_direction(target_xz, true)
			return true
		&"approach":
			if _speed <= 0.0:
				_speed = 0.23
			_movement.set_authorized_speed(_speed)
			return _movement.set_authorized_target(Vector3(target_xz.x, 0.0, target_xz.y))
	return false

func stop_movement() -> void:
	if _integrated:
		return
	_movement.stop_movement()

func reset_visual() -> void:
	if _integrated:
		return
	_movement.reset_visual_state()
	_demo_spawn()

func set_demo_enabled(enabled: bool) -> void:
	if enabled and _integrated:
		return
	demo_enabled = enabled
	if _preview.has_method("set_demo_enabled"):
		_preview.call("set_demo_enabled", enabled)
	_status.text = "Demonstração visual ativa." if enabled else "Demonstração desativada; aguardando comandos externos."
	_refresh_action_controls()

func set_integrated_mode(enabled: bool) -> void:
	_integrated = enabled
	if _atmosphere != null:
		_atmosphere.set_integrated_mode(enabled)
	if _atmosphere_panel != null and _atmosphere_panel.has_method("set_integrated_mode"):
		_atmosphere_panel.call("set_integrated_mode", enabled)
	if _live_adapter != null and _atmosphere_panel != null and _atmosphere_panel.has_method("set_temporal_status"):
		var live_state: Dictionary = _live_adapter.call("get_diagnostics")
		var temporal: Dictionary = live_state.get("simulation_time", {})
		_atmosphere_panel.call("set_temporal_status", str(temporal.get("status", "sem contrato temporal")), str(temporal.get("time", "indisponível")))
	if enabled:
		set_demo_enabled(false)
	_movement.set_external_authority(enabled)
	_refresh_action_controls()
	_status.text = "Modo integrado: backend autoritativo; demonstração e comandos locais bloqueados." if enabled else "Modo integrado encerrado; demonstração continua desativada."

func apply_authoritative_pose(local_position: Vector3, yaw: float) -> String:
	if not _integrated:
		return "Pose recusada: modo integrado inativo."
	return _movement.apply_authoritative_visual_pose(local_position, yaw)

func reconcile_authoritative_pose(local_position: Vector3, yaw: float) -> String:
	if not _integrated:
		return "Pose recusada: modo integrado inativo."
	return _movement.reconcile_authoritative_visual_pose(local_position, yaw)

func enqueue_authoritative_action(action: String, animation: StringName, looping: bool,
		status: String, path: Array[Dictionary], duration_us: int = 0) -> bool:
	if not _integrated:
		return false
	return _movement.enqueue_authoritative_action(action, animation, looping, status, path, duration_us)

func set_virtual_time_scale(virtual_seconds_per_real_second: float) -> void:
	if _movement != null:
		_movement.set_virtual_time_scale(virtual_seconds_per_real_second)

func get_visual_playback_diagnostics() -> Dictionary:
	return _movement.get_visual_playback_diagnostics() if _movement != null else {}

func is_visual_playback_pending() -> bool:
	return _movement != null and _movement.is_visual_playback_pending()

func apply_action_visual_command(command: Dictionary) -> void:
	if _movement == null or not _integrated:
		return
	var operation := str(command.get("visual_command", "none"))
	if operation == "play":
		var animation := StringName(str(command.get("animation", "Idle")))
		_movement.set_authoritative_action(str(command.get("action", "")), animation, bool(command.get("loop", false)))
	elif operation == "complete":
		_movement.complete_authoritative_action(str(command.get("action", "")), str(command.get("result", "")))
	elif operation == "freeze":
		_movement.freeze_authoritative_visual()
	elif operation == "neutral" or str(command.get("state", "")) == "unknown" and str(command.get("reason", "")).begins_with("snapshot"):
		_movement.set_authoritative_action("", &"Idle", true)

func get_fox_visual() -> Node3D:
	return _preview.get_node_or_null("MovementRoot/SurfaceTilt/FoxVisual3D") as Node3D

func set_camera_mode(mode: StringName) -> bool:
	if _camera_controller == null or not _camera_controller.call("set_mode", mode):
		return false
	_camera_mode = String(_camera_controller.call("get_mode_label"))
	return true

func set_camera_distance(meters: float) -> void:
	if _camera_controller != null:
		_camera_controller.call("set_distance", meters)

func set_camera_height(meters: float) -> void:
	if _camera_controller != null:
		_camera_controller.call("set_height", meters)

func set_aerial_camera_follow(enabled: bool) -> void:
	if _camera_controller != null:
		_camera_controller.call("set_aerial_follow", enabled)

func set_day_fraction(value: float) -> void:
	if not _integrated and _atmosphere != null:
		_atmosphere.set_day_fraction(value)

func apply_authoritative_time_visual(fraction: float) -> void:
	if _integrated and _atmosphere != null:
		_atmosphere.set_authoritative_day_fraction(fraction)

func set_temporal_diagnostics(state: Dictionary) -> void:
	var previous_status := str(_simulation_time_visual.get("status", ""))
	_simulation_time_visual = state.duplicate(true)
	if previous_status != str(state.get("status", "")) and _atmosphere_panel != null and _atmosphere_panel.has_method("set_temporal_status"):
		_atmosphere_panel.call("set_temporal_status", str(state.get("status", "")), str(state.get("time", "indisponível")))

func get_visual_state() -> Dictionary:
	var state: Dictionary = _movement.get_diagnostics()
	var fox := _preview.get_node("MovementRoot/SurfaceTilt/FoxVisual3D") as Node3D
	state["orientacao_graus"] = rad_to_deg(_movement.rotation.y)
	state["modo_demonstracao"] = demo_enabled
	state["posicao_mundo"] = fox.global_position
	state["camera"] = _camera_mode
	return state

func _demo_spawn() -> void:
	var spawn := _preview.find_child("FoxSpawn", true, false) as Node3D
	if spawn == null:
		return
	var terrain := _preview.get_node("World/WorldGeography3D/Terrain/TerrainMesh") as Node3D
	_movement.set_position_immediate(terrain.to_local(spawn.global_position))

func _time_label() -> String:
	if _atmosphere == null:
		return "indisponível"
	if _integrated:
		var live: Dictionary = _live_adapter.call("get_diagnostics") if _live_adapter != null else {}
		var temporal: Dictionary = live.get("simulation_time", {})
		return "Dia %s — %s (%s)" % [temporal.get("day", "?"), temporal.get("time", "indisponível"), temporal.get("status", "sem sincronização")]
	var minutes := int(round(_atmosphere.day_fraction * 1440.0)) % 1440
	var label := "%02d:%02d" % [minutes / 60, minutes % 60]
	return "%s (prévia visual)" % label

func _build_panel() -> void:
	var layer := CanvasLayer.new()
	layer.name = "SimulationDiagnostics"
	layer.layer = 20
	add_child(layer)
	var panel := PanelContainer.new()
	panel.name = "Panel"
	panel.position = Vector2(16, 16)
	panel.custom_minimum_size.x = 470
	layer.add_child(panel)
	_panel = panel
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(470, 640)
	scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	panel.add_child(scroll)
	var column := VBoxContainer.new()
	scroll.add_child(column)
	var title := Label.new()
	title.text = "Mundo de simulação — controle visual explícito"
	column.add_child(title)
	var live_row := HBoxContainer.new()
	column.add_child(live_row)
	_session_input = LineEdit.new()
	_session_input.placeholder_text = "Session ID (32 hex)"
	_session_input.custom_minimum_size.x = 210
	live_row.add_child(_session_input)
	_port_input = SpinBox.new()
	_port_input.min_value = 1
	_port_input.max_value = 65535
	_port_input.value = 8000
	live_row.add_child(_port_input)
	var live_actions := HBoxContainer.new()
	column.add_child(live_actions)
	_add_button(live_actions, "Conectar live", _connect_live)
	_add_button(live_actions, "Desconectar", _disconnect_live)
	_add_button(live_actions, "Sair do integrado", _leave_integrated)
	_diagnostics = Label.new()
	_diagnostics.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_diagnostics.custom_minimum_size.x = 440
	column.add_child(_diagnostics)
	var actions := HBoxContainer.new()
	column.add_child(actions)
	_add_action_button(actions, "wait", func(): request_action(&"wait"))
	_add_action_button(actions, "observe", func(): request_action(&"observe", Vector2.LEFT))
	_add_action_button(actions, "approach +X", func(): request_action(&"approach", _current_local_position() + Vector2(5, 0)))
	var action_row_2 := HBoxContainer.new()
	column.add_child(action_row_2)
	_add_action_button(action_row_2, "inspect", func(): request_action(&"inspect", Vector2.UP))
	_add_action_button(action_row_2, "Parar", stop_movement)
	_add_action_button(action_row_2, "Reiniciar", reset_visual)
	var controls := HBoxContainer.new()
	column.add_child(controls)
	_add_button(controls, "Acompanhar", func(): set_camera_mode(&"acompanhamento"))
	_add_button(controls, "Panorâmica", func(): set_camera_mode(&"panorâmica"))
	_add_button(controls, "Desacoplar câmera", func(): set_camera_mode(&"desacoplada"))
	var demo_control := HBoxContainer.new()
	column.add_child(demo_control)
	_add_action_button(demo_control, "Alternar demonstração", func(): set_demo_enabled(not demo_enabled))
	var camera_row := HBoxContainer.new()
	column.add_child(camera_row)
	var camera_title := Label.new()
	camera_title.text = "Câmera"
	camera_row.add_child(camera_title)
	_camera_picker = OptionButton.new()
	for index in CAMERA_CONTROLLER_SCRIPT.MODES.size():
		_camera_picker.add_item("%d — %s" % [index + 1, CAMERA_CONTROLLER_SCRIPT.LABELS[index]])
	_camera_picker.item_selected.connect(_on_camera_selected)
	_camera_picker.select(CAMERA_CONTROLLER_SCRIPT.MODES.find(_camera_controller.call("get_mode")))
	camera_row.add_child(_camera_picker)
	var interface_row := HBoxContainer.new()
	column.add_child(interface_row)
	var interface_title := Label.new()
	interface_title.text = "Interface"
	interface_row.add_child(interface_title)
	_interface_picker = OptionButton.new()
	_interface_picker.add_item("Imersivo")
	_interface_picker.add_item("Observador")
	_interface_picker.add_item("Pesquisador")
	_interface_picker.select(2)
	_interface_picker.item_selected.connect(_on_interface_selected)
	interface_row.add_child(_interface_picker)
	var entity_row := HBoxContainer.new()
	column.add_child(entity_row)
	_entity_picker = OptionButton.new()
	_entity_picker.custom_minimum_size.x = 220
	_entity_picker.item_selected.connect(_on_entity_selected)
	entity_row.add_child(_entity_picker)
	_entity_markers_button = Button.new()
	_entity_markers_button.text = "Mostrar marcadores"
	_entity_markers_button.pressed.connect(_toggle_entity_markers)
	entity_row.add_child(_entity_markers_button)
	_entity_details = Label.new()
	_entity_details.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(_entity_details)
	var hour := HSlider.new()
	hour.min_value = 0.0
	hour.max_value = 1.0
	hour.step = 1.0 / 1440.0
	hour.value = 0.5
	hour.value_changed.connect(set_day_fraction)
	column.add_child(hour)
	_status = Label.new()
	_status.text = "DEMONSTRAÇÃO VISUAL: percursos fixos exigem comando explícito."
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_status.custom_minimum_size.x = 440
	column.add_child(_status)
	_add_button(column, "Imersivo (H) · modos de interface (Tab)", func(): set_interface_mode(&"imersivo"))
	panel.custom_minimum_size.x = 470
	panel.size.x = 470

func _build_runtime_toolbar() -> void:
	var layer := CanvasLayer.new()
	layer.name = "RuntimeToolbar"
	layer.layer = 25
	add_child(layer)
	_runtime_toolbar = PanelContainer.new()
	_runtime_toolbar.theme = OBSERVATORY_THEME
	var toolbar_style := StyleBoxFlat.new()
	toolbar_style.bg_color = Color("#171F19E8")
	toolbar_style.border_color = Color("#303B32")
	toolbar_style.set_border_width_all(1)
	toolbar_style.set_corner_radius_all(16)
	toolbar_style.content_margin_left = 8.0
	toolbar_style.content_margin_right = 8.0
	toolbar_style.content_margin_top = 5.0
	toolbar_style.content_margin_bottom = 5.0
	_runtime_toolbar.add_theme_stylebox_override("panel", toolbar_style)
	_runtime_toolbar.anchor_left = 0.0
	_runtime_toolbar.anchor_right = 0.68
	_runtime_toolbar.anchor_top = 1.0
	_runtime_toolbar.anchor_bottom = 1.0
	_runtime_toolbar.offset_left = 12.0
	_runtime_toolbar.offset_right = -12.0
	_runtime_toolbar.offset_top = -50.0
	_runtime_toolbar.offset_bottom = -10.0
	layer.add_child(_runtime_toolbar)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 5)
	_runtime_toolbar.add_child(row)
	_runtime_camera_picker = OptionButton.new()
	_runtime_camera_picker.custom_minimum_size = Vector2(150.0, 34.0)
	for index in CAMERA_CONTROLLER_SCRIPT.MODES.size():
		_runtime_camera_picker.add_item(CAMERA_CONTROLLER_SCRIPT.LABELS[index])
	_runtime_camera_picker.item_selected.connect(_on_runtime_camera_selected)
	_runtime_camera_picker.select(CAMERA_CONTROLLER_SCRIPT.MODES.find(_camera_controller.call("get_mode")))
	row.add_child(_runtime_camera_picker)
	_playback_picker = OptionButton.new()
	_playback_picker.custom_minimum_size = Vector2(78.0, 34.0)
	for label in ["0,5×", "1×", "1,5×", "2×"]:
		_playback_picker.add_item(label)
	_playback_picker.item_selected.connect(_on_playback_speed_selected)
	_playback_picker.select(1)
	_movement.set_presentation_speed(1.0)
	row.add_child(_playback_picker)
	_simulation_speed_picker = OptionButton.new()
	_simulation_speed_picker.custom_minimum_size = Vector2(100.0, 34.0)
	for label in ["Tempo 0,5×", "Tempo 1×", "Tempo 2×", "Tempo 5×", "Tempo 10×"]:
		_simulation_speed_picker.add_item(label)
	_simulation_speed_picker.select(1)
	_simulation_speed_picker.item_selected.connect(func(index: int):
		var speeds := [0.5, 1.0, 2.0, 5.0, 10.0]
		if index >= 0 and index < speeds.size() and _observatory != null:
			_observatory.call("set_simulation_speed", speeds[index])
	)
	_simulation_speed_picker.tooltip_text = "Meta de ritmo virtual: 1 dia em 4 h, 2 h, 1 h, 24 min ou 12 min. A caminhada física e latência podem tornar o dia real mais longo; fisiologia e relógio continuam autoritativos."
	row.add_child(_simulation_speed_picker)
	_rest_acceleration_button = _add_button(row, "⏩ Repouso ×10", _toggle_rest_acceleration)
	_rest_acceleration_button.toggle_mode = true
	_rest_acceleration_button.tooltip_text = "Acelerar somente atividades passivas: repouso até 10×. Volta ao ritmo selecionado quando terminarem."
	_presentation_mode_picker = OptionButton.new()
	_presentation_mode_picker.custom_minimum_size = Vector2(105.0, 34.0)
	_presentation_mode_picker.add_item("Ao vivo")
	_presentation_mode_picker.add_item("Acelerada")
	_presentation_mode_picker.item_selected.connect(_on_presentation_mode_selected)
	_presentation_mode_picker.tooltip_text = "Ao vivo aplica contrapressão pela fila visual; acelerada não espera a reprodução."
	row.add_child(_presentation_mode_picker)
	_playback_pause_button = _add_button(row, "Ⅱ", _toggle_presentation_pause)
	_playback_pause_button.tooltip_text = "Pausa a apresentação. Em modo ao vivo, a contrapressão também aguarda a fila; use Pausar existência para pausar explicitamente a cognição."
	var observatory_button := _add_button(row, "◉", func(): _observatory.call("toggle_panel"))
	observatory_button.tooltip_text = "Mostrar ou ocultar Observatório · F8"
	var diagnostics_button := _add_button(row, "⋯", func(): _toggle_diagnostics())
	diagnostics_button.tooltip_text = "Diagnóstico técnico · F3"
	_connection_badge = Label.new()
	_connection_badge.text = "Demonstração visual"
	_connection_badge.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_connection_badge.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	row.add_child(_connection_badge)
	get_viewport().size_changed.connect(_layout_runtime_toolbar)

func _layout_runtime_toolbar() -> void:
	if _runtime_toolbar != null:
		_runtime_toolbar.anchor_right = 0.68 if get_viewport().get_visible_rect().size.x >= 900.0 else 1.0

func _on_runtime_camera_selected(index: int) -> void:
	if index >= 0 and index < CAMERA_CONTROLLER_SCRIPT.MODES.size():
		set_camera_mode(CAMERA_CONTROLLER_SCRIPT.MODES[index])

func _on_playback_speed_selected(index: int) -> void:
	var speeds := [0.5, 1.0, 1.5, 2.0]
	if index >= 0 and index < speeds.size():
		_movement.set_presentation_speed(float(speeds[index]))

func _on_presentation_mode_selected(index: int) -> void:
	if _observatory != null and _observatory.has_method("set_presentation_mode"):
		_observatory.call("set_presentation_mode", "live" if index == 0 else "accelerated")

func _toggle_rest_acceleration() -> void:
	if _observatory != null:
		_observatory.call("set_passive_activity_acceleration", _rest_acceleration_button.button_pressed)

func _toggle_presentation_pause() -> void:
	_presentation_paused = not _presentation_paused
	_movement.set_presentation_paused(_presentation_paused)
	_playback_pause_button.text = "▶" if _presentation_paused else "Ⅱ"
	_playback_pause_button.tooltip_text = "Retomar apresentação visual" if _presentation_paused else "Pausar somente a apresentação visual"

func _on_visual_playback_changed(state: String, pending: int) -> void:
	if _connection_badge == null:
		return
	var suffix := " · apresentação %s (%d)" % [state, pending] if pending > 0 else ""
	_connection_badge.text = _connection_text + suffix
	if _observatory != null and _observatory.has_method("set_visual_playback_status"):
		_observatory.call("set_visual_playback_status", state, pending)

func _toggle_diagnostics() -> void:
	_diagnostics_visible = not _diagnostics_visible
	set_interface_mode(&"pesquisador" if _diagnostics_visible else &"imersivo")
	_observatory.call("set_diagnostics_visible", _diagnostics_visible)

func _input(event: InputEvent) -> void:
	if not (event is InputEventKey and event.pressed and not event.echo):
		return
	if event.keycode == KEY_F8:
		_observatory.call("toggle_panel")
		get_viewport().set_input_as_handled()
	elif event.keycode == KEY_F3:
		_diagnostics_visible = not _diagnostics_visible
		set_interface_mode(&"pesquisador" if _diagnostics_visible else &"imersivo")
		_observatory.call("set_diagnostics_visible", _diagnostics_visible)
		get_viewport().set_input_as_handled()
	elif event.keycode == KEY_F4:
		var capture_directory := OS.get_environment("VULPES_CAPTURE_DIR")
		if not capture_directory.is_empty():
			_observatory.call("capture_current_view", capture_directory)
			get_viewport().set_input_as_handled()
	elif event.keycode == KEY_F6:
		_toggle_atmosphere_panel()
		get_viewport().set_input_as_handled()

func _unhandled_input(event: InputEvent) -> void:
	if not (event is InputEventKey and event.pressed and not event.echo):
		return
	if event.keycode == KEY_H:
		set_interface_mode(&"imersivo" if _interface_mode != "imersivo" else &"observador")
		get_viewport().set_input_as_handled()
	elif event.keycode == KEY_TAB:
		var modes: Array[StringName] = [&"imersivo", &"observador", &"pesquisador"]
		var index := modes.find(StringName(_interface_mode))
		set_interface_mode(modes[(index + 1) % modes.size()])
		get_viewport().set_input_as_handled()

func set_interface_mode(mode: StringName) -> bool:
	if not [&"imersivo", &"observador", &"pesquisador"].has(mode):
		return false
	_interface_mode = String(mode)
	var visible := _interface_mode != "imersivo"
	if _panel != null:
		_panel.visible = visible
	if _preview != null and _preview.has_method("set_demo_hud_visible"):
		_preview.call("set_demo_hud_visible", false)
	if mode != &"imersivo" and _atmosphere_panel != null:
		_atmosphere_panel.hide()
	if _entity_picker != null:
		_entity_picker.visible = mode == &"pesquisador"
	if _entity_markers_button != null:
		_entity_markers_button.visible = mode == &"pesquisador"
	if _entity_details != null:
		_entity_details.visible = mode == &"pesquisador"
	if mode != &"pesquisador" and _live_adapter != null:
		var registry: Node = _live_adapter.call("get_entity_registry")
		registry.call("set_markers_visible", false)
	if _interface_picker != null:
		_interface_picker.select(["imersivo", "observador", "pesquisador"].find(_interface_mode))
	return true

func _toggle_panel() -> void:
	set_interface_mode(&"imersivo" if _interface_mode != "imersivo" else &"pesquisador")
	if _interface_mode == "imersivo" and demo_enabled and _preview.has_method("set_demo_hud_visible"):
		_preview.call("set_demo_hud_visible", true)

func _toggle_atmosphere_panel() -> void:
	if _atmosphere_panel == null:
		return
	var is_open: bool = _atmosphere_panel.visible and bool(_atmosphere_panel.call("is_inspection_visible"))
	if not is_open:
		set_interface_mode(&"imersivo")
		_atmosphere_panel.call("set_inspection_visible", true)
	else:
		_atmosphere_panel.call("set_inspection_visible", false)

func _on_camera_selected(index: int) -> void:
	if index >= 0 and index < CAMERA_CONTROLLER_SCRIPT.MODES.size():
		set_camera_mode(CAMERA_CONTROLLER_SCRIPT.MODES[index])

func _on_interface_selected(index: int) -> void:
	var modes: Array[StringName] = [&"imersivo", &"observador", &"pesquisador"]
	if index >= 0 and index < modes.size():
		set_interface_mode(modes[index])

func _refresh_entity_diagnostics(summary: Dictionary) -> void:
	if _entity_picker == null or _entity_details == null:
		return
	var registry: Node = _live_adapter.call("get_entity_registry") if _live_adapter != null else null
	if registry == null:
		_entity_details.text = "Entidades: indisponíveis"
		return
	var ids: Array = registry.call("get_entity_ids")
	var selected_id := ""
	if _entity_picker.item_count > 0 and _entity_picker.selected >= 0:
		selected_id = str(_entity_picker.get_item_metadata(_entity_picker.selected))
	var existing: Array[String] = []
	for index in _entity_picker.item_count:
		existing.append(str(_entity_picker.get_item_metadata(index)))
	if existing != ids:
		_entity_picker.clear()
		for id in ids:
			_entity_picker.add_item(str(id))
			_entity_picker.set_item_metadata(_entity_picker.item_count - 1, id)
		if not ids.is_empty():
			var restore_index := ids.find(selected_id)
			_entity_picker.select(restore_index if restore_index >= 0 else 0)
	if ids.is_empty():
		_entity_details.text = "Entidades percebidas: 0 | registro parcial; ausência não significa remoção."
		return
	var entity_id := str(_entity_picker.get_item_metadata(_entity_picker.selected))
	var record: Dictionary = registry.call("get_entity", entity_id)
	var position_text := str(record.get("position_python", "desconhecida"))
	var visual_text := str(record.get("position_visual", "sem representação posicionada"))
	var quantity_text := str(record.get("quantity", "desconhecida"))
	_entity_details.text = "Entidade %s | tipo %s | posição Python %s | visual %s | associação %s | disponibilidade %s | quantidade %s | tamanho da unidade %s | visível à raposa %s | stale %s | atualização seq %s | origem %s" % [entity_id, record.get("type", "desconhecido"), position_text, visual_text, record.get("association", "sem nó visual"), record.get("available", "desconhecida"), quantity_text, record.get("unit_size", "desconhecido"), "sim" if record.get("perceived", false) else "não confirmada/desatualizada", record.get("stale", "desconhecido"), record.get("last_update_sequence", "desconhecida"), record.get("source", "desconhecida")]
	_entity_markers_button.text = "Ocultar marcadores" if summary.get("markers_visible", false) else "Mostrar marcadores"

func _on_entity_selected(_index: int) -> void:
	if _live_adapter != null:
		_refresh_entity_diagnostics(_live_adapter.call("get_diagnostics").get("entities", {}))

func _toggle_entity_markers() -> void:
	if _live_adapter == null:
		return
	var live: Dictionary = _live_adapter.call("get_diagnostics")
	var entities: Dictionary = live.get("entities", {})
	var registry: Node = _live_adapter.call("get_entity_registry")
	registry.call("set_markers_visible", not bool(entities.get("markers_visible", false)))

func _on_camera_mode_changed(mode: StringName, label: String) -> void:
	_camera_mode = label
	if _camera_picker != null:
		_camera_picker.select(CAMERA_CONTROLLER_SCRIPT.MODES.find(mode))
	if _runtime_camera_picker != null:
		_runtime_camera_picker.select(CAMERA_CONTROLLER_SCRIPT.MODES.find(mode))

func _on_observatory_snapshot(snapshot: Dictionary) -> void:
	var display_snapshot := snapshot.duplicate(true)
	display_snapshot["_stream_sequence"] = int(_live_adapter.get_diagnostics().get("last_sequence", -1))
	var speeds := [0.5, 1.0, 2.0, 5.0, 10.0]
	var selected_speed := speeds.find(float(snapshot.get("selected_simulation_speed", 1.0)))
	if _simulation_speed_picker != null and selected_speed >= 0:
		_simulation_speed_picker.select(selected_speed)
	if _rest_acceleration_button != null:
		_rest_acceleration_button.set_pressed_no_signal(bool(snapshot.get("passive_activity_acceleration", false)))
	if _presentation_mode_picker != null:
		_presentation_mode_picker.select(0 if snapshot.get("presentation_mode", "live") == "live" else 1)
	_observatory.call("consume_snapshot", display_snapshot)

func _on_observatory_event(event: Dictionary) -> void:
	if str(event.get("event_type", "")) == "presentation.mode" and _presentation_mode_picker != null:
		var event_payload: Dictionary = event.get("payload", {}) if event.get("payload") is Dictionary else {}
		_presentation_mode_picker.select(0 if event_payload.get("mode", "live") == "live" else 1)
	_observatory.call("consume_event", event)

func _on_observatory_diagnostics(state: Dictionary) -> void:
	var sync_state := str(state.get("sync_state", "desconectado"))
	_connection_text = _friendly_sync_state(sync_state)
	_observatory.call("set_connection_status", _connection_text)
	if _connection_badge != null:
		_connection_badge.text = str(state.get("error", "")) if not str(state.get("error", "")).is_empty() else _connection_text
		_on_visual_playback_changed(str(_movement.get_visual_playback_diagnostics().get("state", "ociosa")),
			int(_movement.get_visual_playback_diagnostics().get("pending_actions", 0)))

func _friendly_sync_state(value: String) -> String:
	var labels := {
		"connected": "Conectado", "synchronized": "Sincronizado", "sync": "Sincronizado",
		"spatial_temporal_synchronized": "Sincronizado", "connecting": "Conectando",
		"disconnected": "Desconectado", "error": "Falha de conexão"
	}
	return str(labels.get(value.to_lower(), value))

func _current_local_position() -> Vector2:
	var d := _movement.get_diagnostics()
	return d.posicao_local

func _add_button(parent: Node, text: String, callback: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.custom_minimum_size = Vector2(38.0, 34.0)
	button.pressed.connect(callback)
	parent.add_child(button)
	return button

func _add_action_button(parent: Node, text: String, callback: Callable) -> Button:
	var button := Button.new()
	button.text = text
	button.pressed.connect(callback)
	parent.add_child(button)
	_action_buttons.append(button)
	return button

func _refresh_action_controls() -> void:
	for button in _action_buttons:
		button.disabled = _integrated

func _connect_live() -> void:
	if _live_adapter == null or not bool(_live_adapter.call("connect_session", _session_input.text, int(_port_input.value))):
		_status.text = "Não foi possível iniciar a conexão live. Confira o diagnóstico."
	else:
		_observatory.call("configure", _session_input.text, int(_port_input.value), OS.get_environment("VULPES_OBSERVATORY_TOKEN"))
		_status.text = "Modo integrado armado; aguardando snapshot autoritativo."

func _disconnect_live() -> void:
	if _live_adapter != null:
		_live_adapter.call("disconnect_session")

func _leave_integrated() -> void:
	if _live_adapter != null and bool(_live_adapter.call("leave_integrated_mode")):
		_status.text = "Modo integrado encerrado; demonstração permanece desativada."
