extends CanvasLayer
## Painel local somente leitura para observar uma existência Vulpes.

const POLL_INTERVAL := 5.0
const UI_THEME := preload("res://themes/cognitive_observatory.tres")
const PANEL_BG := Color("#171F19")
const SURFACE := Color("#202A22")
const PANEL_EDGE := Color("#303B32")
const TEXT_COLOR := Color("#E8EBE7")
const MUTED_COLOR := Color("#A3AEA4")
const GREEN := Color("#91B69A")
const HEALTH := Color("#79BD98")
const YELLOW := Color("#DBB65E")
const ORANGE := Color("#D89A70")
const BLUE := Color("#72AEC8")

var _session_id := ""
var _base_url := ""
var _authorization_header := ""
var _runtime_mode := ""
var _connection_status := "Aguardando conexão"
var _visual_playback_status := ""
var _presentation_mode := "live"
var _simulation_speed := 1.0
var _passive_activity_acceleration := false
var _presentation_waiting := false
var _inference_state := ""
var _inference_started_msec := 0
var _inference_error_stage := ""
var _poll_elapsed := 0.0
var _request_busy := false
var _request_kind := "history"
var _pending_controls: Array[Dictionary] = []
var _diagnostics_visible := false
var _collapsed := false
var _hidden_by_user := false
var _active_tab := "Pensamentos"
var _width_ratio := 0.30
var _resize_drag_origin := Vector2.ZERO
var _resize_origin_width := 0.0
var _resizing := false
var _payload: Dictionary = {}
var _live_event: Dictionary = {}
var _activity_progress: Dictionary = {}
var _latest_snapshot_sequence := -1

var _panel: PanelContainer
var _resize_grip: Control
var _status_label: Label
var _activity_label: Label
var _time_label: Label
var _physiology_label: Label
var _diagnostics_label: Label
var _content_label: RichTextLabel
var _intent_card: PanelContainer
var _intention_label: Label
var _objective_label: Label
var _strategy_label: Label
var _thought_flow: VBoxContainer
var _tabs: HBoxContainer
var _tab_buttons: Dictionary = {}
var _reopen_button: Button
var _resume_button: Button
var _runtime_controls: Control
var _meters: Dictionary = {}
var _http: HTTPRequest


func _ready() -> void:
	_build_interface()
	_http = HTTPRequest.new()
	_http.timeout = 8.0
	_http.request_completed.connect(_on_request_completed)
	add_child(_http)
	get_viewport().size_changed.connect(_layout_panel)
	_reopen_button = _button("◉  Observatório")
	_reopen_button.visible = false
	_reopen_button.anchor_left = 1.0
	_reopen_button.anchor_right = 1.0
	_reopen_button.anchor_top = 0.0
	_reopen_button.anchor_bottom = 0.0
	_reopen_button.offset_left = -196.0
	_reopen_button.offset_right = -12.0
	_reopen_button.offset_top = 12.0
	_reopen_button.offset_bottom = 44.0
	_reopen_button.pressed.connect(_toggle_hidden)
	add_child(_reopen_button)
	_layout_panel()


func _process(delta: float) -> void:
	if _inference_state == "running":
		_refresh_operation_status()
	if _session_id.is_empty() or _hidden_by_user or _request_busy:
		return
	_poll_elapsed += delta
	if _poll_elapsed >= POLL_INTERVAL:
		_poll_elapsed = 0.0
		_request_history()


func _input(event: InputEvent) -> void:
	_update_resize(event)
	if not _panel.visible or not event is InputEventKey or not event.pressed or event.echo:
		return
	var tabs := ["Pensamentos", "Memórias", "Descobertas", "Diário", "Perfil"]
	var index := int(event.keycode) - KEY_F9
	if index >= 0 and index < tabs.size():
		_select_tab(tabs[index])
		get_viewport().set_input_as_handled()


func configure(session_id: String, port: int, bearer_token: String) -> void:
	_session_id = session_id.strip_edges()
	_runtime_mode = OS.get_environment("VULPES_RUNTIME_MODE")
	_base_url = "http://127.0.0.1:%d" % port if port > 0 and port <= 65535 else ""
	_authorization_header = "Authorization: Bearer " + bearer_token if not bearer_token.is_empty() else ""
	_poll_elapsed = POLL_INTERVAL
	if _session_id.is_empty() or _base_url.is_empty() or _authorization_header.is_empty():
		set_connection_status("Configuração incompleta")
		return
	_resume_button.visible = _runtime_mode == "offline"
	_runtime_controls.visible = true
	set_connection_status("Conectando…")
	_request_history()


func request_pause() -> void:
	_request_control("/v1/existences/%s/pause" % _session_id, "")


func request_resume() -> void:
	if _runtime_mode != "offline":
		set_connection_status("Retomada real requer nova autorização no terminal")
		return
	_request_control("/v1/existences/%s/runs" % _session_id, JSON.stringify({
		"cycles": 25, "timeout_seconds": 3600, "presentation_mode": _presentation_mode,
		"simulation_speed": _simulation_speed,
		"passive_activity_acceleration": _passive_activity_acceleration,
	}))


func set_presentation_mode(mode: String) -> void:
	if mode in ["live", "accelerated"]:
		_presentation_mode = mode
		_send_presentation_update()

func set_simulation_speed(speed: float) -> void:
	if speed in [0.5, 1.0, 2.0, 5.0, 10.0]:
		_simulation_speed = speed
		_send_presentation_update()

func set_passive_activity_acceleration(enabled: bool) -> void:
	_passive_activity_acceleration = enabled
	_send_presentation_update()

func _send_presentation_update() -> void:
	_request_control("/v1/existences/%s/presentation" % _session_id, JSON.stringify({
		"presentation_mode": _presentation_mode,
		"simulation_speed": _simulation_speed,
		"passive_activity_acceleration": _passive_activity_acceleration,
	}))


func request_interrupt() -> void:
	var snapshot: Dictionary = _payload.get("snapshot", {}) if _payload.get("snapshot") is Dictionary else {}
	var real_operation: Dictionary = snapshot.get("real_operation", {}) if snapshot.get("real_operation") is Dictionary else {}
	if _runtime_mode == "real":
		var operation_id := str(real_operation.get("operation_id", ""))
		if operation_id.is_empty():
			set_connection_status("Nenhuma operação real ativa para interromper")
			return
		_request_control("/v1/existences/%s/real-operations/%s/interrupt" % [_session_id, operation_id], "")
	else:
		request_pause()


func consume_snapshot(snapshot: Dictionary) -> void:
	var authoritative_snapshot: Dictionary = snapshot.get("snapshot", snapshot) if snapshot.get("snapshot", snapshot) is Dictionary else {}
	if snapshot.get("snapshot") is Dictionary:
		_payload = snapshot.duplicate(true)
	else:
		_payload["snapshot"] = snapshot.duplicate(true)
	_activity_progress = authoritative_snapshot.get("active_activity", {}).duplicate(true) if authoritative_snapshot.get("active_activity") is Dictionary else {}
	var sequence := int(snapshot.get("_stream_sequence", snapshot.get("sequence", -1)))
	if sequence >= 0:
		_latest_snapshot_sequence = maxi(_latest_snapshot_sequence, sequence)
	var cycles: Array = _payload.get("cycles", []) if _payload.get("cycles") is Array else []
	var live_data: Variant = _live_event.get("payload", _live_event.get("data", _live_event))
	var live_cycle_id := str(live_data.get("cycle_id", "")) if live_data is Dictionary else ""
	var live_sequence := int(_live_event.get("sequence", -1))
	if sequence >= 0 and live_sequence >= 0 and live_sequence <= _latest_snapshot_sequence:
		_live_event.clear()
	elif not live_cycle_id.is_empty():
		for cycle in cycles:
			if cycle is Dictionary and str(cycle.get("cycle_id", "")) == live_cycle_id:
				_live_event.clear()
				break
	_refresh_display()


func consume_event(event: Dictionary) -> void:
	var sequence := int(event.get("sequence", -1))
	if sequence >= 0 and sequence <= _latest_snapshot_sequence:
		return
	_live_event = event.duplicate(true)
	var event_payload: Dictionary = event.get("payload", {}) if event.get("payload") is Dictionary else {}
	var event_type := str(event.get("event_type", ""))
	if event_type == "cognition.inference.started":
		_inference_state = "running"
		_inference_started_msec = Time.get_ticks_msec()
		_inference_error_stage = ""
	elif event_type == "cognition.inference.finished":
		_inference_state = "response_received" if event_payload.get("status") == "response_received" else str(event_payload.get("status", "provider_error"))
		_inference_error_stage = str(event_payload.get("error_stage", ""))
	elif event_type == "presentation.mode":
		var mode := str(event_payload.get("mode", "live"))
		if mode in ["live", "accelerated"]:
			_presentation_mode = mode
	elif event_type == "presentation.backpressure":
		_presentation_waiting = bool(event_payload.get("waiting", false))
	elif event_type == "presentation.time_scale":
		if _activity_progress.get("kind") == "rest":
			_activity_progress["simulation_speed"] = float(event_payload.get("simulation_speed", _simulation_speed))
			_activity_progress["virtual_seconds_per_real_second"] = float(event_payload.get("virtual_seconds_per_real_second", 12.0))
	elif event_type == "activity.progress":
		_activity_progress = event_payload.duplicate(true)
	elif event_type in ["activity.completed", "activity.interrupted"]:
		_activity_progress = event_payload.duplicate(true)
		_activity_progress["status"] = "completed" if event_type == "activity.completed" else "interrupted"
	_refresh_display()


func set_connection_status(status: String) -> void:
	_connection_status = status
	_refresh_operation_status()

func set_visual_playback_status(state: String, pending: int) -> void:
	var label := "Apresentação pausada" if state == "pausada" else "Mundo reproduzindo" if state == "reproduzindo" else "Mundo apresentando ações"
	_visual_playback_status = "%s (%d pendentes)" % [label, pending] if pending > 0 else ""
	_refresh_operation_status()


func set_diagnostics_visible(visible: bool) -> void:
	_diagnostics_visible = visible
	if is_instance_valid(_diagnostics_label):
		_diagnostics_label.visible = visible


func toggle_panel() -> void:
	_toggle_hidden()


func capture_current_view(directory: String) -> String:
	if directory.is_empty():
		return ""
	await RenderingServer.frame_post_draw
	var absolute_directory := ProjectSettings.globalize_path(directory) if directory.begins_with("user://") or directory.begins_with("res://") else directory
	var make_directory_error := DirAccess.make_dir_recursive_absolute(absolute_directory)
	if make_directory_error != OK and make_directory_error != ERR_ALREADY_EXISTS:
		return ""
	var timestamp := Time.get_datetime_string_from_system().replace(":", "-")
	var resolution := get_viewport().get_visible_rect().size
	var filename := "%s-%s-%dx%d.png" % [timestamp, _active_tab.to_lower(), int(resolution.x), int(resolution.y)]
	var output_path := absolute_directory.path_join(filename)
	var save_error := get_viewport().get_texture().get_image().save_png(output_path)
	return output_path if save_error == OK else ""


func _build_interface() -> void:
	_panel = PanelContainer.new()
	_panel.name = "ObservatoryPanel"
	_panel.theme = UI_THEME
	var panel_style := _style(PANEL_BG, PANEL_EDGE, 16)
	panel_style.set_content_margin_all(14.0)
	_panel.add_theme_stylebox_override("panel", panel_style)
	add_child(_panel)

	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 9)
	_panel.add_child(column)

	var header := HBoxContainer.new()
	header.add_theme_constant_override("separation", 8)
	column.add_child(header)
	var title := Label.new()
	title.text = "Vulpes · 001"
	title.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	title.add_theme_font_size_override("font_size", 21)
	header.add_child(title)
	var collapse_button := _icon_button("⌄", "Recolher ou expandir")
	collapse_button.pressed.connect(_toggle_collapsed)
	header.add_child(collapse_button)
	var hide_button := _icon_button("×", "Ocultar Observatório")
	hide_button.pressed.connect(_toggle_hidden)
	header.add_child(hide_button)

	_status_label = Label.new()
	_status_label.text = "Aguardando conexão"
	_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_status_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_status_label.add_theme_color_override("font_color", GREEN)
	_status_label.add_theme_font_size_override("font_size", 12)
	column.add_child(_status_label)
	_activity_label = _header_detail_label()
	_time_label = _header_detail_label()
	_physiology_label = _header_detail_label()
	column.add_child(_activity_label)
	column.add_child(_time_label)
	column.add_child(_physiology_label)
	var controls := HBoxContainer.new()
	_runtime_controls = controls
	_runtime_controls.visible = false
	controls.add_theme_constant_override("separation", 6)
	column.add_child(controls)
	_resume_button = _icon_button("▶", "Retomar execução offline limitada")
	_resume_button.add_theme_color_override("font_color", HEALTH)
	_resume_button.pressed.connect(request_resume)
	controls.add_child(_resume_button)
	var pause_button := _icon_button("Ⅱ", "Pausar existência")
	pause_button.pressed.connect(request_pause)
	controls.add_child(pause_button)
	var interrupt_button := _icon_button("■", "Interromper operação")
	interrupt_button.add_theme_color_override("font_color", ORANGE)
	interrupt_button.pressed.connect(request_interrupt)
	controls.add_child(interrupt_button)

	var meter_names := {"health": "Saúde", "energy": "Energia", "hunger": "Fome", "thirst": "Sede"}
	var meter_colors := {"health": HEALTH, "energy": YELLOW, "hunger": ORANGE, "thirst": BLUE}
	var meter_grid := GridContainer.new()
	meter_grid.columns = 2
	meter_grid.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	meter_grid.add_theme_constant_override("h_separation", 12)
	meter_grid.add_theme_constant_override("v_separation", 8)
	column.add_child(meter_grid)
	for key in ["health", "energy", "hunger", "thirst"]:
		var cell := VBoxContainer.new()
		cell.add_theme_constant_override("separation", 2)
		meter_grid.add_child(cell)
		var row := HBoxContainer.new()
		cell.add_child(row)
		var name_label := Label.new()
		name_label.text = meter_names[key]
		name_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		name_label.add_theme_color_override("font_color", MUTED_COLOR)
		name_label.add_theme_font_size_override("font_size", 12)
		row.add_child(name_label)
		var value_label := Label.new()
		value_label.text = "—"
		value_label.custom_minimum_size.x = 36
		value_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		value_label.add_theme_font_size_override("font_size", 12)
		row.add_child(value_label)
		var bar := ProgressBar.new()
		bar.min_value = 0
		bar.max_value = 100
		bar.show_percentage = false
		bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		bar.custom_minimum_size.y = 7
		bar.add_theme_stylebox_override("background", _style(Color("#303B32"), Color.TRANSPARENT, 4))
		bar.add_theme_stylebox_override("fill", _style(meter_colors[key], Color.TRANSPARENT, 4))
		cell.add_child(bar)
		_meters[key] = {"bar": bar, "label": value_label}

	_tabs = HBoxContainer.new()
	_tabs.add_theme_constant_override("separation", 2)
	column.add_child(_tabs)
	for tab in ["Pensamentos", "Memórias", "Descobertas", "Diário", "Perfil"]:
		var tab_button := _button(tab)
		tab_button.custom_minimum_size = Vector2(0.0, 38.0)
		tab_button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
		tab_button.toggle_mode = true
		tab_button.add_theme_font_size_override("font_size", 10)
		tab_button.pressed.connect(_select_tab.bind(tab))
		tab_button.tooltip_text = tab
		_tabs.add_child(tab_button)
		_tab_buttons[tab] = tab_button

	var content_scroll := ScrollContainer.new()
	content_scroll.name = "ObservatoryContentScroll"
	content_scroll.size_flags_vertical = Control.SIZE_EXPAND_FILL
	content_scroll.horizontal_scroll_mode = ScrollContainer.SCROLL_MODE_DISABLED
	content_scroll.vertical_scroll_mode = ScrollContainer.SCROLL_MODE_AUTO
	column.add_child(content_scroll)
	var content_column := VBoxContainer.new()
	content_column.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	content_column.add_theme_constant_override("separation", 8)
	content_scroll.add_child(content_column)
	_intent_card = PanelContainer.new()
	_intent_card.add_theme_stylebox_override("panel", _style(SURFACE, Color("#38463B"), 10))
	content_column.add_child(_intent_card)
	var intent_column := VBoxContainer.new()
	intent_column.add_theme_constant_override("separation", 5)
	_intent_card.add_child(intent_column)
	var intent_caption := Label.new()
	intent_caption.text = "INTENÇÃO ATUAL"
	intent_caption.add_theme_color_override("font_color", GREEN)
	intent_caption.add_theme_font_size_override("font_size", 11)
	intent_column.add_child(intent_caption)
	_intention_label = Label.new()
	_intention_label.text = "Aguardando uma decisão declarada."
	_intention_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_intention_label.add_theme_font_size_override("font_size", 15)
	intent_column.add_child(_intention_label)
	_objective_label = _header_detail_label()
	intent_column.add_child(_objective_label)
	_strategy_label = _header_detail_label()
	intent_column.add_child(_strategy_label)
	_thought_flow = VBoxContainer.new()
	_thought_flow.add_theme_constant_override("separation", 5)
	content_column.add_child(_thought_flow)
	_content_label = RichTextLabel.new()
	_content_label.bbcode_enabled = false
	_content_label.fit_content = true
	_content_label.scroll_active = false
	_content_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_content_label.add_theme_color_override("default_color", TEXT_COLOR)
	_content_label.add_theme_font_size_override("normal_font_size", 14)
	content_column.add_child(_content_label)
	_intent_card.hide()
	_thought_flow.hide()
	_content_label.size_flags_vertical = Control.SIZE_EXPAND_FILL

	_diagnostics_label = Label.new()
	_diagnostics_label.visible = false
	_diagnostics_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_diagnostics_label.add_theme_color_override("font_color", MUTED_COLOR)
	_diagnostics_label.add_theme_font_size_override("font_size", 10)
	column.add_child(_diagnostics_label)
	_resize_grip = Control.new()
	_resize_grip.name = "ObservatoryResizeGrip"
	_resize_grip.anchor_left = 1.0
	_resize_grip.anchor_right = 1.0
	_resize_grip.anchor_top = 0.35
	_resize_grip.anchor_bottom = 0.65
	_resize_grip.mouse_filter = Control.MOUSE_FILTER_STOP
	_resize_grip.mouse_default_cursor_shape = Control.CURSOR_HSIZE
	_resize_grip.gui_input.connect(_on_resize_grip_input)
	var grip_mark := ColorRect.new()
	grip_mark.color = Color(GREEN, 0.65)
	grip_mark.anchor_left = 0.42
	grip_mark.anchor_right = 0.58
	grip_mark.anchor_top = 0.25
	grip_mark.anchor_bottom = 0.75
	grip_mark.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_resize_grip.add_child(grip_mark)
	add_child(_resize_grip)
	_apply_tab_styles()
	_refresh_display()


func _layout_panel() -> void:
	var viewport := get_viewport().get_visible_rect().size
	var available_width := maxf(1.0, viewport.x - 24.0)
	var width := minf(maxf(minf(350.0, available_width), viewport.x * _width_ratio), minf(660.0, available_width))
	_panel.anchor_left = 1.0
	_panel.anchor_right = 1.0
	_panel.anchor_top = 0.0
	_panel.anchor_bottom = 1.0
	_panel.offset_left = -width - 12.0
	_panel.offset_right = -12.0
	_panel.offset_top = 12.0
	_panel.offset_bottom = -12.0
	_resize_grip.offset_left = -width - 15.0
	_resize_grip.offset_right = -width - 3.0
	for button in _tabs.get_children():
		var full_tab_name := str(button.tooltip_text)
		button.text = str({"Pensamentos": "Pens.", "Memórias": "Mem.", "Descobertas": "Desc.", "Diário": "Diário", "Perfil": "Perfil"}.get(full_tab_name, full_tab_name)) if viewport.x < 400.0 else full_tab_name
		button.add_theme_font_size_override("font_size", 9 if viewport.x < 400.0 else 10 if viewport.x < 1450.0 else 11)
	_apply_tab_styles()


func _request_history() -> void:
	if not is_instance_valid(_http) or _request_busy or _session_id.is_empty() or _base_url.is_empty() or _authorization_header.is_empty():
		return
	var path := "/observatory/existences/%s" % _session_id.uri_encode()
	_request_kind = "history"
	_request_busy = true
	var error := _http.request(_base_url + path, [_authorization_header], HTTPClient.METHOD_GET)
	if error != OK:
		_request_busy = false
		set_connection_status("Falha ao iniciar consulta")
		_diagnostics_label.text = "Erro HTTPRequest: %s" % error
		call_deferred("_flush_pending_control")


func _request_control(path: String, body: String) -> void:
	if _session_id.is_empty() or _base_url.is_empty() or _authorization_header.is_empty():
		return
	if _request_busy:
		if path.ends_with("/presentation"):
			for index in range(_pending_controls.size() - 1, -1, -1):
				if str(_pending_controls[index].get("path", "")).ends_with("/presentation"):
					_pending_controls[index] = {"path": path, "body": body}
					return
		_pending_controls.append({"path": path, "body": body})
		return
	_send_control_now(path, body)


func _send_control_now(path: String, body: String) -> void:
	var headers := PackedStringArray([_authorization_header])
	if not body.is_empty():
		headers.append("Content-Type: application/json")
	_request_kind = "control"
	_request_busy = true
	var error := _http.request(_base_url + path, headers, HTTPClient.METHOD_POST, body)
	if error != OK:
		_request_busy = false
		set_connection_status("Não foi possível enviar o controle")
		call_deferred("_flush_pending_control")


func _flush_pending_control() -> void:
	if _request_busy or _pending_controls.is_empty():
		return
	var next: Dictionary = _pending_controls.pop_front()
	_send_control_now(str(next.get("path", "")), str(next.get("body", "")))


func _on_request_completed(result: int, response_code: int, _headers: PackedStringArray, body: PackedByteArray) -> void:
	_request_busy = false
	if result != HTTPRequest.RESULT_SUCCESS or response_code < 200 or response_code >= 300:
		set_connection_status("Sem conexão · HTTP %d" % response_code)
		_diagnostics_label.text = "Resultado HTTPRequest: %d · código HTTP: %d" % [result, response_code]
		call_deferred("_flush_pending_control")
		return
	var parsed: Variant = JSON.parse_string(body.get_string_from_utf8())
	if not parsed is Dictionary:
		set_connection_status("Resposta inválida")
		call_deferred("_flush_pending_control")
		return
	if _request_kind == "control":
		if parsed.has("biology"):
			consume_snapshot(parsed)
		elif parsed.has("status"):
			set_connection_status("Controle · %s" % _friendly_status(parsed.get("status", "")))
		_poll_elapsed = POLL_INTERVAL
		_request_kind = "history"
		call_deferred("_flush_pending_control")
		return
	consume_snapshot(parsed)
	set_connection_status("Conectado · histórico atualizado")
	_refresh_operation_status()
	_diagnostics_label.text = "Consulta histórica · HTTP %d" % response_code
	call_deferred("_flush_pending_control")


func _refresh_display() -> void:
	if not is_instance_valid(_content_label):
		return
	var snapshot: Dictionary = _payload.get("snapshot", {}) if _payload.get("snapshot") is Dictionary else {}
	var biology: Dictionary = snapshot.get("biology", {}) if snapshot.get("biology") is Dictionary else {}
	var levels: Dictionary = biology.get("levels", biology) if biology.get("levels", biology) is Dictionary else {}
	for key in _meters:
		var raw: Variant = levels.get(key, null)
		var meter: Dictionary = _meters[key]
		var bar: ProgressBar = meter["bar"]
		var readout: Label = meter["label"]
		if raw is int or raw is float:
			bar.value = clampf(float(raw), 0.0, 100.0)
			readout.text = "%.0f%%" % float(raw)
		else:
			readout.text = "—"
	var cycles: Array = _payload.get("cycles", []) if _payload.get("cycles") is Array else []
	var latest: Dictionary = cycles.back() if not cycles.is_empty() and cycles.back() is Dictionary else {}
	var activity: Variant = latest.get("action_kind", "")
	if _optional_string(activity).is_empty():
		var goal: Variant = snapshot.get("active_goal", snapshot.get("current_goal", ""))
		activity = goal.get("objective", "") if goal is Dictionary else goal
	var activity_text := _optional_string(activity)
	if _activity_progress.get("status") == "in_progress" and _activity_progress.get("kind") == "rest":
		var energy := float(_activity_progress.get("energy_current", levels.get("energy", 0.0)))
		var target := float(_activity_progress.get("energy_target", energy))
		var progress_value: Variant = _activity_progress.get("energy_progress")
		var progress := "recuperação não registrada" if not (progress_value is int or progress_value is float) else "recuperação %.0f%%" % (clampf(float(progress_value), 0.0, 1.0) * 100.0)
		var speed := float(_activity_progress.get("simulation_speed", snapshot.get("simulation_speed", _simulation_speed)))
		activity_text = "Repouso · transcorrido %s · até %s · Energia %.1f/%.1f%% · %s · %.1f×" % [
			_format_virtual_duration(int(_activity_progress.get("elapsed_simulation_microseconds", 0))),
			_format_virtual_duration(int(_activity_progress.get("total_simulation_microseconds", 0))),
			energy, target, progress, speed,
		]
	_activity_label.text = "Atividade · %s" % (_friendly_action(activity_text) if not activity_text.is_empty() else "Não informada")
	var clock: Dictionary = snapshot.get("simulation_time", {}) if snapshot.get("simulation_time") is Dictionary else {}
	_time_label.text = "Dia %s · %s" % [str(clock.get("day", "—")), _friendly_time(clock)]
	_physiology_label.text = "Estado fisiológico · %s" % _friendly_status(biology.get("life_status", snapshot.get("life_status", "Não informado")))
	_refresh_intent(snapshot, cycles)
	_render_thought_flow(cycles)
	_content_label.text = _tab_text(snapshot)
	var showing_thoughts := _active_tab == "Pensamentos"
	_intent_card.visible = showing_thoughts
	_thought_flow.visible = showing_thoughts
	_content_label.visible = not showing_thoughts
	_diagnostics_label.visible = _diagnostics_visible
	_refresh_operation_status()


func _refresh_operation_status() -> void:
	if not is_instance_valid(_status_label):
		return
	var snapshot: Dictionary = _payload.get("snapshot", {}) if _payload.get("snapshot") is Dictionary else {}
	var operation: Dictionary = snapshot.get("real_operation", {}) if snapshot.get("real_operation") is Dictionary else {}
	var cycles: Array = _payload.get("cycles", []) if _payload.get("cycles") is Array else []
	var latest: Dictionary = cycles.back() if not cycles.is_empty() and cycles.back() is Dictionary else {}
	var live_data: Variant = _live_event.get("payload", _live_event.get("data", _live_event))
	if live_data is Dictionary and live_data.has("status"):
		latest = live_data
	var operation_status := str(operation.get("status", snapshot.get("operation_status", ""))).to_lower()
	var cycle_status := str(latest.get("status", "")).to_lower()
	var detail := "Conectado · aguardando execução cognitiva"
	if operation_status == "failed":
		var failure := _friendly_cycle_failure(latest)
		detail = "Conectado · operação encerrada" + (": " + failure.trim_suffix("; nenhuma ação foi executada.") if not failure.is_empty() else " após falhas")
	elif operation_status == "limit_reached":
		var limit_reason := "limite operacional"
		if str(latest.get("result_error_code", "")) == "simulation_time_limit":
			limit_reason = "tempo simulado disponível insuficiente para a próxima ação"
		elif int(operation.get("max_actions", 0)) > 0 and int(operation.get("actions_reserved", 0)) >= int(operation.get("max_actions", 0)):
			limit_reason = "limite de ações"
		elif int(operation.get("max_calls", 0)) > 0 and int(operation.get("calls_reserved", 0)) >= int(operation.get("max_calls", 0)):
			limit_reason = "limite de inferências"
		elif int(operation.get("max_tokens", 0)) > 0 and int(operation.get("tokens_reserved", 0)) >= int(operation.get("max_tokens", 0)):
			limit_reason = "limite de tokens"
		detail = "Operação encerrada · %s atingido" % limit_reason
	elif operation_status == "budget_exhausted":
		detail = "Operação encerrada · orçamento esgotado"
	elif operation_status == "interrupted":
		detail = "Operação interrompida"
	elif operation_status == "paused":
		detail = "Operação pausada"
	elif operation_status == "completed":
		detail = "Operação concluída"
	elif operation_status == "cancelled":
		detail = "Operação cancelada"
	elif cycle_status == "invalid_response":
		detail = "Decisão rejeitada · execução continua" if operation_status == "running" else "Última decisão rejeitada"
	elif cycle_status == "provider_error":
		detail = "Falha do provedor · operação ativa" if operation_status == "running" else "Falha do provedor"
	elif cycle_status == "budget_exhausted":
		detail = "Limite de tempo simulado atingido" if str(latest.get("result_error_code", "")) == "simulation_time_limit" else "Orçamento encerrado"
	elif cycle_status == "interrupted":
		detail = "Operação interrompida"
	elif cycle_status == "paused":
		detail = "Operação pausada"
	elif cycle_status in ["started", "execution_started"]:
		detail = "Decisão em andamento" if cycle_status == "started" else "Executando plano"
	elif operation_status == "running":
		detail = "Execução cognitiva ativa"
	if operation_status == "running":
		if _inference_state == "running":
			var elapsed := maxi(0, int((Time.get_ticks_msec() - _inference_started_msec) / 1000))
			detail = "Aguardando decisão da IA · %02d:%02d" % [elapsed / 60, elapsed % 60]
		elif _inference_state == "response_received":
			detail = "Resposta recebida · validando decisão"
		elif _inference_state == "provider_error":
			var phase := _friendly_inference_stage(_inference_error_stage)
			detail = "Tempo limite da %s excedido · nenhuma ação executada" % phase if not _inference_error_stage.is_empty() else "Provedor indisponível · nenhuma ação executada"
		elif _inference_state == "blocked":
			detail = "Inferência bloqueada pelos limites da operação"
		elif _inference_state == "interrupted":
			detail = "Inferência interrompida"
	if operation_status == "running" and _presentation_waiting:
		detail = "Aguardando a fila visual; próximo ciclo cognitivo em espera"
	var connection := _connection_status
	if connection.begins_with("Conectado ·") or connection == "sincronizado":
		connection = "Conectado"
	var status_parts := PackedStringArray()
	if _runtime_mode == "offline":
		status_parts.append("Offline")
	elif _runtime_mode == "real":
		status_parts.append("IA supervisionada")
	status_parts.append("Observação ao vivo" if _presentation_mode == "live" else "Simulação acelerada")
	if not connection.is_empty():
		status_parts.append(connection)
	if not _visual_playback_status.is_empty():
		status_parts.append(_visual_playback_status)
	var existence_status := str(snapshot.get("status", "")).to_lower()
	if existence_status == "active":
		status_parts.append("Existência ativa")
	elif existence_status == "closed":
		status_parts.append("Existência encerrada")
	status_parts.append(detail)
	_status_label.text = " · ".join(status_parts)


func _friendly_inference_stage(stage: String) -> String:
	return {"connect": "conexão", "read": "leitura", "write": "envio",
		"pool": "conexão disponível", "overall_request": "requisição"}.get(stage, "requisição")


func _refresh_intent(snapshot: Dictionary, cycles: Array) -> void:
	var latest: Dictionary = cycles.back() if not cycles.is_empty() and cycles.back() is Dictionary else {}
	var live_data: Variant = _live_event.get("payload", _live_event.get("data", _live_event))
	if live_data is Dictionary and (live_data.has("operational_rationale") or live_data.has("objective")):
		latest = live_data
	var intention := _optional_string(latest.get("declared_intention", ""))
	var plan: Variant = snapshot.get("strategic_plan", {})
	if intention.is_empty() and plan is Dictionary and plan.get("status", "") == "active":
		intention = _optional_string(plan.get("declared_intention", ""))
	if intention.is_empty():
		intention = "Relato natural não disponível na política offline." if _runtime_mode == "offline" else "Aguardando relato declarado."
	_intention_label.text = intention
	_intention_label.add_theme_color_override("font_color", TEXT_COLOR if not intention.is_empty() and (latest.has("declared_intention") or plan is Dictionary and plan.get("status", "") == "active") else MUTED_COLOR)
	var active_goal: Variant = snapshot.get("active_goal", snapshot.get("current_goal", {}))
	var objective := _optional_string(active_goal.get("objective", "")) if active_goal is Dictionary else _optional_string(active_goal)
	if objective.is_empty():
		objective = _optional_string(latest.get("objective", ""))
	_objective_label.text = "Objetivo · %s" % objective if not objective.is_empty() else "Sem objetivo ativo informado"
	if plan is Dictionary and not plan.is_empty():
		_strategy_label.text = "Plano · %s · %s" % [_friendly_text(plan.get("objective", "")), _friendly_status(plan.get("status", ""))]
	else:
		var strategy := _optional_string(latest.get("objective", ""))
		_strategy_label.text = "Estratégia · %s" % strategy if not strategy.is_empty() else "Estratégia · não informada"


func _render_thought_flow(cycles: Array) -> void:
	for child in _thought_flow.get_children():
		_thought_flow.remove_child(child)
		child.queue_free()
	var live_data: Variant = _live_event.get("payload", _live_event.get("data", _live_event))
	var live_intention := _optional_string(live_data.get("declared_intention", "")) if live_data is Dictionary else ""
	var latest_intention := _optional_string(cycles.back().get("declared_intention", "")) if not cycles.is_empty() and cycles.back() is Dictionary else ""
	if not live_intention.is_empty() and live_intention != latest_intention:
		_add_timeline_entry("Intenção declarada", live_intention, live_data.get("simulation_time", {}), GREEN)
	var groups: Array[Dictionary] = []
	var start := maxi(0, cycles.size() - 12)
	for index in range(cycles.size() - 1, start - 1, -1):
		var cycle: Variant = cycles[index]
		if not cycle is Dictionary:
			continue
		var intention := _optional_string(cycle.get("declared_intention", ""))
		var rationale := _optional_string(cycle.get("operational_rationale", ""))
		var action: Variant = cycle.get("action_kind", "")
		if _optional_string(action).is_empty() and cycle.get("action") is Dictionary:
			action = cycle["action"].get("kind", "")
		var result := _optional_string(cycle.get("result_status", ""))
		var failure := _friendly_cycle_failure(cycle)
		var plan_id := _optional_string(cycle.get("strategic_plan_id", cycle.get("plan_id", "")))
		var key := "%s|%s|%s|%s|%s|%s" % [intention, rationale, _optional_string(action), result, failure, plan_id]
		var time := _short_virtual_time(cycle.get("simulation_time", {}))
		if not groups.is_empty() and groups.back()["key"] == key:
			groups.back()["count"] += 1
			groups.back()["oldest_time"] = time
		else:
			groups.append({"key": key, "count": 1, "intention": intention, "rationale": rationale, "action": action,
				"result": result, "failure": failure, "newest_time": time, "oldest_time": time})
	for group in groups:
		var time_range := str(group["newest_time"])
		if group["oldest_time"] != group["newest_time"]:
			time_range = "%s–%s" % [group["oldest_time"], group["newest_time"]]
		var count := int(group["count"])
		var rationale := str(group["rationale"])
		if live_intention.is_empty() or not (str(group["intention"]) == live_intention and group == groups.front()):
			var intention := str(group["intention"])
			var category := "Intenção declarada" if not intention.is_empty() else "Decisão offline" if _runtime_mode == "offline" else "Decisão"
			var report := intention if not intention.is_empty() else _friendly_action(group["action"])
			if report.is_empty() or report == "Não informado":
				report = "Decisão sem relato textual disponível"
			_add_timeline_entry(category, report + (" · %d decisões" % count if count > 1 else ""), {"time_of_day": time_range} if not time_range.is_empty() else {}, GREEN if not intention.is_empty() else MUTED_COLOR)
			if not rationale.is_empty() and rationale != intention:
				_add_timeline_entry("Justificativa declarada", rationale, {"time_of_day": time_range} if not time_range.is_empty() else {}, MUTED_COLOR)
		var result := str(group["result"])
		if not result.is_empty():
			var confirmed := "%s · %s" % [_friendly_action(group["action"]), _friendly_status(result)]
			_add_timeline_entry("Resultado confirmado", confirmed + (" · %d ações" % count if count > 1 else ""), {"time_of_day": time_range} if not time_range.is_empty() else {}, HEALTH)
		if not str(group["failure"]).is_empty():
			_add_timeline_entry("Decisão rejeitada", str(group["failure"]) + (" · %d tentativas" % count if count > 1 else ""), {"time_of_day": time_range} if not time_range.is_empty() else {}, ORANGE)
	if _thought_flow.get_child_count() == 0:
		var empty := Label.new()
		empty.text = "O fluxo será preenchido quando houver decisões e resultados registrados."
		empty.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
		empty.add_theme_color_override("font_color", MUTED_COLOR)
		empty.add_theme_font_size_override("font_size", 12)
		_thought_flow.add_child(empty)


func _add_timeline_entry(category: String, content: String, time_value: Variant, accent: Color) -> void:
	var entry := VBoxContainer.new()
	entry.add_theme_constant_override("separation", 3)
	var heading := HBoxContainer.new()
	heading.add_theme_constant_override("separation", 6)
	entry.add_child(heading)
	var marker := Label.new()
	marker.text = "•"
	marker.add_theme_color_override("font_color", accent)
	heading.add_child(marker)
	var kind := Label.new()
	kind.text = category
	kind.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	kind.add_theme_color_override("font_color", accent)
	kind.add_theme_font_size_override("font_size", 11)
	heading.add_child(kind)
	var time := _header_detail_label()
	time.text = _short_virtual_time(time_value)
	time.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	heading.add_child(time)
	var body := Label.new()
	body.text = content
	body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	body.add_theme_font_size_override("font_size", 13)
	entry.add_child(body)
	var separator := ColorRect.new()
	separator.color = Color("#303B32")
	separator.custom_minimum_size.y = 1.0
	entry.add_child(separator)
	_thought_flow.add_child(entry)


func _short_virtual_time(value: Variant) -> String:
	if value is Dictionary:
		var time := _friendly_time(value)
		return time if time != "Horário virtual não informado" else ""
	return ""


func _optional_string(value: Variant) -> String:
	return "" if value == null else str(value).strip_edges()


func _tab_text(snapshot: Dictionary) -> String:
	match _active_tab:
		"Pensamentos":
			var cycles: Array = _payload.get("cycles", []) if _payload.get("cycles") is Array else []
			var latest: Dictionary = cycles.back() if not cycles.is_empty() and cycles.back() is Dictionary else {}
			var live_data: Variant = _live_event.get("payload", _live_event.get("data", _live_event))
			if live_data is Dictionary and (live_data.has("operational_rationale") or live_data.has("objective")):
				latest = live_data
			var plan: Variant = snapshot.get("strategic_plan", {})
			var plan_text := "Sem plano informado"
			if plan is Dictionary and not plan.is_empty():
				plan_text = "%s · %s" % [_friendly_text(plan.get("objective", "Plano")), _friendly_status(plan.get("status", ""))]
			var lines := PackedStringArray(["Plano · %s" % plan_text, "Situação · %s" % _friendly_status(latest.get("status", snapshot.get("operation_status", "Não informada")))])
			if not latest.is_empty():
				var requested_action: Variant = latest.get("action_kind", "")
				if _optional_string(requested_action).is_empty() and latest.get("action") is Dictionary:
					requested_action = latest["action"].get("kind", "")
				lines.append("Intenção declarada · %s" % _friendly_text(latest.get("declared_intention", "Não disponível")))
				lines.append("Justificativa declarada · %s" % _friendly_text(latest.get("operational_rationale", "Não disponível")))
				lines.append("Objetivo · %s" % _friendly_text(latest.get("objective", "Não informado")))
				lines.append("Ação solicitada · %s" % _friendly_action(requested_action))
				lines.append("Resultado · %s" % _friendly_status(latest.get("result_status", "Não informado")))
			lines.append("\nFluxo recente de ciclos")
			lines.append_array(_recent_cycles_text(cycles))
			return "\n".join(lines)
		"Memórias":
			var memory_text := _records_text(_payload.get("memories", []), "memory")
			var hypotheses: Array = _payload.get("hypotheses", []) if _payload.get("hypotheses") is Array else []
			if not hypotheses.is_empty():
				memory_text += "\n\nHipóteses pendentes\n" + _records_text(hypotheses, "hypothesis")
			return memory_text
		"Descobertas":
			return _records_text(_payload.get("discoveries", []), "discovery")
		"Diário":
			return _records_text(_payload.get("diary", []), "diary")
		"Perfil":
			var behavior: Dictionary = snapshot.get("behavior", {}) if snapshot.get("behavior") is Dictionary else {}
			var values: Variant = behavior.get("compact", behavior.get("values", behavior))
			return _profile_text(values)
	return "Sem dados disponíveis"


func _records_text(records: Variant, kind: String) -> String:
	if not records is Array or records.is_empty():
		return "Nenhum registro fornecido"
	if kind == "diary":
		return _diary_records_text(records)
	var grouped: Dictionary = {}
	var order: Array[String] = []
	for record in records:
		if not record is Dictionary:
			continue
		var title := ""
		var detail := ""
		var virtual_time := _friendly_time(record.get("simulation_time", {}))
		match kind:
			"memory":
				title = _friendly_text(record.get("content", "Memória registrada"))
				detail = "%s · %s" % [_memory_type(record.get("memory_type", "")), virtual_time]
			"discovery":
				var property_data: Variant = record.get("property", {})
				var description: Variant = property_data.get("description", "") if property_data is Dictionary else ""
				title = _friendly_text(description if not str(description).is_empty() else record.get("description", "Descoberta registrada"))
				var object_ref: Variant = record.get("object_ref", {})
				var object_name: Variant = object_ref.get("name", "") if object_ref is Dictionary else ""
				detail = "Objeto · %s · %s" % [_friendly_text(object_name) if not str(object_name).is_empty() else "observado", virtual_time]
			"hypothesis":
				title = _friendly_text(record.get("statement", record.get("claim", "Hipótese registrada")))
				detail = "%s · evidências %s" % [_friendly_status(record.get("status", "pending")), str(record.get("evidence_count", "não informado"))]
			"diary":
				title = "Dia %s · %s" % [str(record.get("day", "—")), _friendly_text(record.get("text", "Registro"))]
				detail = "%s · %s" % [virtual_time, _diary_source(record.get("source", ""))]
		var display := "%s\n%s" % [title, detail]
		if not grouped.has(display):
			grouped[display] = 0
			order.append(display)
		grouped[display] += 1
	var lines := PackedStringArray()
	for display in order:
		var count: int = grouped[display]
		lines.append(display + (" · %d registros" % count if count > 1 else ""))
	return "\n\n".join(lines) if not lines.is_empty() else "Nenhum registro fornecido"


func _diary_records_text(records: Array) -> String:
	var groups: Array[Dictionary] = []
	for record in records:
		if not record is Dictionary:
			continue
		var source := str(record.get("source", ""))
		var evidence: Dictionary = record.get("evidence", {}) if record.get("evidence") is Dictionary else {}
		var title := _diary_cycle_title(evidence) if source == "cycle" else _friendly_text(record.get("text", "Registro"))
		var day_value: Variant = record.get("day", null)
		var day := str(day_value) if day_value is int and day_value > 0 else "sem data virtual"
		var time := _friendly_time(record.get("simulation_time", {}))
		if source == "goal_transition":
			var objective := str(evidence.get("objective", ""))
			var lifecycle := _friendly_status(evidence.get("to_lifecycle", ""))
			title = "Objetivo atualizado · %s · %s" % [_friendly_text(objective), lifecycle]
		var key := "%s|%s|%s" % [source, day, title]
		if source == "cycle" and not groups.is_empty() and groups.back()["key"] == key:
			groups.back()["count"] += 1
			groups.back()["last_time"] = time
		else:
			groups.append({"key": key, "count": 1, "day": day, "time": time, "last_time": time, "title": title, "source": source})
	var lines := PackedStringArray()
	for group in groups:
		var time_range := str(group["time"])
		if group["last_time"] != group["time"]:
			time_range += "–" + str(group["last_time"])
		var day_label := "Dia %s" % group["day"] if group["day"] != "sem data virtual" else "Data virtual não informada"
		var repeat_text := " · %d ações" % group["count"] if group["count"] > 1 else ""
		lines.append("%s · %s%s\n%s · %s" % [day_label, group["title"], repeat_text, time_range, _diary_source(group["source"])])
	return "\n\n".join(lines) if not lines.is_empty() else "Nenhum registro fornecido"


func _diary_cycle_title(evidence: Dictionary) -> String:
	var action := _optional_string(evidence.get("action_kind", ""))
	var result := _optional_string(evidence.get("result_status", ""))
	var action_names := {"approach": "Deslocamento", "observe": "Observação", "inspect": "Investigação", "eat": "Alimentação", "drink": "Hidratação", "rest": "Descanso", "wait": "Espera"}
	var result_names := {
		"approach": {"succeeded": "Deslocamento realizado", "rejected": "Deslocamento rejeitado", "failed": "Deslocamento interrompido", "interrupted": "Deslocamento interrompido"},
		"observe": {"succeeded": "Observação concluída", "rejected": "Observação rejeitada", "failed": "Observação interrompida", "interrupted": "Observação interrompida"},
		"inspect": {"succeeded": "Investigação concluída", "rejected": "Investigação rejeitada", "failed": "Investigação interrompida", "interrupted": "Investigação interrompida"},
		"eat": {"succeeded": "Alimentação realizada", "rejected": "Alimentação rejeitada", "failed": "Alimentação interrompida", "interrupted": "Alimentação interrompida"},
		"drink": {"succeeded": "Hidratação realizada", "rejected": "Hidratação rejeitada", "failed": "Hidratação interrompida", "interrupted": "Hidratação interrompida"},
		"rest": {"succeeded": "Descanso concluído", "rejected": "Descanso rejeitado", "failed": "Descanso interrompido", "interrupted": "Descanso interrompido"},
		"wait": {"succeeded": "Espera concluída", "rejected": "Espera rejeitada", "failed": "Espera interrompida", "interrupted": "Espera interrompida"},
	}
	if action.is_empty():
		return "Ciclo concluído"
	if result_names.has(action) and result_names[action].has(result):
		return str(result_names[action][result])
	return "%s · %s" % [str(action_names.get(action, "Atividade")), _friendly_status(result)]


func _recent_cycles_text(cycles: Array) -> PackedStringArray:
	var grouped: Array[Dictionary] = []
	for index in range(cycles.size() - 1, maxi(-1, cycles.size() - 6), -1):
		var cycle: Variant = cycles[index]
		if not cycle is Dictionary:
			continue
		var action := _optional_string(cycle.get("action_kind", ""))
		var result := _optional_string(cycle.get("result_status", cycle.get("status", "")))
		var plan_id := _optional_string(cycle.get("plan_id", ""))
		var key := "%s|%s|%s" % [action, result, plan_id]
		if not grouped.is_empty() and grouped.back()["key"] == key:
			grouped.back()["count"] += 1
		else:
			grouped.append({"key": key, "count": 1, "time": _friendly_time(cycle.get("simulation_time", {})), "action": action, "result": result})
	var lines := PackedStringArray()
	for group in grouped:
		lines.append("%s · %s · %s%s" % [group["time"], _friendly_action(group["action"]), _friendly_status(group["result"]), " ×%d" % group["count"] if group["count"] > 1 else ""])
	return lines


func _format_value(value: Variant) -> String:
	if value is Dictionary:
		var lines := PackedStringArray()
		for key in value:
			lines.append("%s: %s" % [_friendly_key(str(key)), _format_value(value[key])])
		return ", ".join(lines)
	if value is Array:
		var items := PackedStringArray()
		for item in value:
			items.append(_format_value(item))
		return ", ".join(items)
	return str(value)


func _profile_text(value: Variant) -> String:
	if not value is Dictionary or value.is_empty():
		return "Perfil comportamental\nDados não informados"
	var labels := {"curiosity": "Curiosidade", "caution": "Cautela", "persistence": "Persistência", "familiarity": "Familiaridade", "flexibility": "Flexibilidade"}
	var lines := PackedStringArray(["Perfil comportamental"])
	for key in ["curiosity", "caution", "persistence", "familiarity", "flexibility"]:
		if value.has(key):
			var raw: Variant = value[key]
			var numeric := float(raw) if raw is int or raw is float else -1.0
			var display := "%.0f%%" % (numeric * 100.0 if numeric <= 1.0 else numeric) if numeric >= 0.0 else _friendly_text(raw)
			lines.append("%s · %s" % [labels[key], display])
	return "\n".join(lines)


func _select_tab(tab: String) -> void:
	_active_tab = tab
	_apply_tab_styles()
	_refresh_display()


func _apply_tab_styles() -> void:
	for tab in _tab_buttons:
		var button: Button = _tab_buttons[tab]
		var selected: bool = str(tab) == _active_tab
		button.button_pressed = selected
		var normal := _style(SURFACE if selected else PANEL_BG, GREEN if selected else Color.TRANSPARENT, 8)
		var hovered := _style(Color("#263329"), GREEN if selected else Color("#526457"), 8)
		var pressed := _style(Color("#2B3A2E"), GREEN, 8)
		for style in [normal, hovered, pressed]:
			style.content_margin_left = 3.0
			style.content_margin_right = 3.0
			style.content_margin_top = 7.0
			style.content_margin_bottom = 7.0
		button.add_theme_stylebox_override("normal", normal)
		button.add_theme_stylebox_override("hover", hovered)
		button.add_theme_stylebox_override("pressed", normal if selected else pressed)
		button.add_theme_stylebox_override("focus", hovered)
		button.add_theme_color_override("font_color", TEXT_COLOR if selected else MUTED_COLOR)
		button.add_theme_color_override("font_hover_color", TEXT_COLOR)


func _toggle_collapsed() -> void:
	_collapsed = not _collapsed
	for child in (_panel.get_child(0) as VBoxContainer).get_children():
		if child != (_panel.get_child(0) as VBoxContainer).get_child(0):
			child.visible = not _collapsed
	_panel.anchor_bottom = 0.0 if _collapsed else 1.0
	_panel.offset_bottom = 48.0 if _collapsed else -12.0
	_resize_grip.visible = not _collapsed


func _toggle_hidden() -> void:
	_hidden_by_user = not _hidden_by_user
	_panel.visible = not _hidden_by_user
	_resize_grip.visible = not _hidden_by_user and not _collapsed
	_reopen_button.visible = _hidden_by_user
	if not _hidden_by_user:
		_poll_elapsed = POLL_INTERVAL


func _adjust_width(change: float) -> void:
	_width_ratio = clampf(_width_ratio + change, 0.22, 0.52)
	_layout_panel()


func _on_resize_grip_input(event: InputEvent) -> void:
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		if event.pressed:
			_resizing = true
			_resize_origin_width = _panel.size.x
			_resize_drag_origin = get_viewport().get_mouse_position()
		else:
			_resizing = false
	_resize_grip.accept_event()


func _update_resize(event: InputEvent) -> void:
	if not _resizing:
		return
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT and not event.pressed:
		_resizing = false
	elif event is InputEventMouseMotion:
		var delta_x := _resize_drag_origin.x - get_viewport().get_mouse_position().x
		var viewport_width := get_viewport().get_visible_rect().size.x
		_width_ratio = clampf((_resize_origin_width + delta_x) / viewport_width, 0.22, 0.52)
		_layout_panel()


func _header_detail_label() -> Label:
	var label := Label.new()
	label.add_theme_color_override("font_color", MUTED_COLOR)
	label.add_theme_font_size_override("font_size", 11)
	label.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	return label


func _friendly_text(value: Variant) -> String:
	if value == null or str(value).is_empty():
		return "Não informado"
	return _format_value(value)


func _friendly_key(key: String) -> String:
	var labels := {
		"health": "Saúde", "energy": "Energia", "hunger": "Fome", "thirst": "Sede",
		"curiosity": "Curiosidade", "persistence": "Persistência", "caution": "Cautela",
		"sociability": "Sociabilidade", "memory_type": "Tipo de memória", "created_at": "Registrada em",
		"objective": "Objetivo", "status": "Situação", "statement": "Conhecimento",
		"evidence_count": "Evidências", "validity_state": "Validade"
	}
	return str(labels.get(key, key.replace("_", " ").capitalize()))


func _friendly_action(value: Variant) -> String:
	var labels := {
		"approach": "Deslocamento", "observe": "Observação", "inspect": "Investigação",
		"eat": "Alimentar-se", "drink": "Beber", "rest": "Descansar", "wait": "Aguardar",
		"move": "Mover-se", "explore": "Explorar", "none": "Sem ação"
	}
	var raw := str(value)
	return str(labels.get(raw.to_lower(), _friendly_text(value)))


func _friendly_status(value: Variant) -> String:
	var labels := {
		"running": "Em andamento", "active": "Ativo", "completed": "Concluído",
		"succeeded": "Concluído", "rejected": "Rejeitado", "failed": "Falhou",
		"paused": "Pausado", "pending": "Pendente", "cancelled": "Cancelado",
		"normal": "Estável", "collapsed": "Colapso", "recovering": "Em recuperação", "healthy": "Estável",
		"incapacitated": "Incapacitado"
	}
	var raw := str(value)
	return str(labels.get(raw.to_lower(), _friendly_text(value)))


func _friendly_cycle_failure(cycle: Dictionary) -> String:
	var reason_code := str(cycle.get("validation_reason_code", ""))
	var plan_reasons := {
		"exploration-direction-not-authorized": "A direção escolhida não estava entre as rotas seguras atuais.",
		"exploration-route-unavailable": "Não havia rota exploratória autorizada neste estado.",
		"strategy-has-no-authorized-action": "A estratégia não tinha uma ação compatível com a percepção atual.",
		"observation-direction-not-authorized": "A direção pedida não estava entre as orientações de observação disponíveis.",
		"plan-first-step-mismatch": "A primeira etapa do plano não corresponde à ação escolhida; nenhuma ação foi executada.",
		"plan-step-not-authorized": "Uma etapa do plano não estava autorizada pela percepção atual; nenhuma ação foi executada.",
		"plan-resource-not-observed": "O plano incluiu um recurso não observado como disponível; nenhuma ação foi executada.",
	}
	if plan_reasons.has(reason_code):
		return str(plan_reasons[reason_code])
	var error_message := str(cycle.get("result_error", ""))
	if error_message.begins_with("Formato das etapas do plano incompatível"):
		return error_message
	if str(cycle.get("status", "")) == "invalid_response":
		return "Decisão rejeitada pelo contrato; nenhuma ação foi executada."
	if str(cycle.get("status", "")) == "provider_error":
		if not error_message.is_empty():
			return error_message
		return "Falha do provedor; nenhuma ação foi executada."
	var error_type := str(cycle.get("validation_error_type", ""))
	if error_type == "CognitiveDecisionValidationError":
		var fields: Variant = cycle.get("validation_fields", [])
		if fields is Array:
			for field in fields:
				if str(field).begins_with("plan."):
					return "Formato das etapas do plano incompatível; nenhuma ação foi executada."
		return "A decisão não corresponde ao formato esperado; nenhuma ação foi executada."
	if error_type == "StrategicPlanValidationError":
		return "Plano incompatível com as opções percebidas; nenhuma ação foi executada."
	if error_type == "ActionNotAvailable":
		return "A ação solicitada não estava disponível; nenhuma ação foi executada."
	if error_type == "ActionParametersValidationError":
		return "Parâmetros da ação incompatíveis; nenhuma ação foi executada."
	if str(cycle.get("status", "")) == "provider_error":
		return "Falha de comunicação com o provedor; nenhuma ação foi executada."
	return ""


func _memory_type(value: Variant) -> String:
	var labels := {"episodic": "Memória episódica", "semantic": "Memória semântica", "procedural": "Memória procedural", "spatial": "Memória espacial", "hypothesis": "Hipótese"}
	var raw := str(value)
	return str(labels.get(raw.to_lower(), "Memória registrada"))


func _diary_source(value: Variant) -> String:
	var labels := {"cycle": "Atividade", "goal_transition": "Mudança de objetivo", "biology": "Fisiologia", "lifecycle": "Ciclo de vida"}
	var raw := str(value)
	return str(labels.get(raw, "Registro da existência"))


func _friendly_time(value: Variant) -> String:
	if not value is Dictionary:
		return "Horário virtual não informado"
	if value.has("time_of_day"):
		return str(value["time_of_day"])
	if value.has("time_of_day_microseconds"):
		var day_length := float(value.get("day_length_microseconds", 86_400_000_000))
		if day_length <= 0.0:
			return "Horário virtual não informado"
		var seconds := int(float(value["time_of_day_microseconds"]) / day_length * 86400.0) % 86400
		return "%02d:%02d:%02d" % [seconds / 3600, (seconds / 60) % 60, seconds % 60]
	return "Horário virtual não informado"


func _format_virtual_duration(duration_us: int) -> String:
	var minutes := maxi(0, duration_us / 60_000_000)
	return "%dh %02dmin" % [minutes / 60, minutes % 60] if minutes >= 60 else "%dmin" % minutes


func _button(text_value: String) -> Button:
	var button := Button.new()
	button.text = text_value
	button.custom_minimum_size.y = 36.0
	button.focus_mode = Control.FOCUS_ALL
	button.text_overrun_behavior = TextServer.OVERRUN_TRIM_ELLIPSIS
	return button


func _icon_button(icon: String, description: String) -> Button:
	var button := _button(icon)
	button.tooltip_text = description
	button.custom_minimum_size = Vector2(38.0, 38.0)
	return button


func _style(fill_color: Color, border_color: Color, radius: int) -> StyleBoxFlat:
	var style := StyleBoxFlat.new()
	style.bg_color = fill_color
	style.border_color = border_color
	style.set_border_width_all(1 if border_color != Color.TRANSPARENT else 0)
	style.set_corner_radius_all(radius)
	return style
