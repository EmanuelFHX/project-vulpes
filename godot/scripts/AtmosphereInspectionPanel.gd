extends CanvasLayer
class_name AtmosphereInspectionPanel
## Inspection controls for visual atmosphere. No simulation or backend state is changed.

var _atmosphere: DayNightPreview3D
var _details: PanelContainer
var _toggle_button: Button
var _time_slider: HSlider
var _time_label: Label
var _preview_toggle: CheckButton
var _fps_label: Label
var _fps_visible := false


func _ready() -> void:
	layer = 20
	_atmosphere = get_node_or_null("../Environment/DirectionalLight3D") as DayNightPreview3D
	if _atmosphere == null:
		push_warning("Painel atmosférico requer Environment/DirectionalLight3D.")
		return
	_build_interface()
	_atmosphere.day_fraction_changed.connect(_sync_time)
	_sync_time(_atmosphere.day_fraction)


func set_inspection_visible(visible: bool) -> void:
	if _details == null:
		return
	_details.visible = visible
	if visible:
		show()
	else:
		hide()


func is_inspection_visible() -> bool:
	return _details != null and _details.visible


func _process(_delta: float) -> void:
	if _fps_visible and is_instance_valid(_fps_label):
		_fps_label.text = "FPS: %d" % Engine.get_frames_per_second()


func _unhandled_input(event: InputEvent) -> void:
	if _details == null:
		return
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_F6:
		_details.visible = not _details.visible
		get_viewport().set_input_as_handled()


func _build_interface() -> void:
	var layer_root := Control.new()
	layer_root.name = "AtmosphereControls"
	layer_root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	add_child(layer_root)
	_toggle_button = Button.new()
	_toggle_button.text = "Atmosfera [F6]"
	_toggle_button.position = Vector2(18.0, 18.0)
	_toggle_button.pressed.connect(_toggle_details)
	layer_root.add_child(_toggle_button)
	_details = PanelContainer.new()
	_details.position = Vector2(18.0, 58.0)
	_details.custom_minimum_size = Vector2(370.0, 0.0)
	_details.visible = false
	layer_root.add_child(_details)
	var content := VBoxContainer.new()
	content.add_theme_constant_override("separation", 8)
	_details.add_child(content)
	var title := Label.new()
	title.text = "Atmosfera — PRÉVIA VISUAL"
	title.add_theme_font_size_override("font_size", 18)
	content.add_child(title)
	var authority_note := Label.new()
	authority_note.text = "Ferramenta de inspeção; não avança o tempo da simulação."
	authority_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	content.add_child(authority_note)
	_time_label = Label.new()
	content.add_child(_time_label)
	_time_slider = HSlider.new()
	_time_slider.min_value = 0.0
	_time_slider.max_value = 1439.0
	_time_slider.step = 1.0
	_time_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_time_slider.value = _atmosphere.day_fraction * 1439.0
	_time_slider.value_changed.connect(_on_time_changed)
	content.add_child(_time_slider)
	var presets := HBoxContainer.new()
	content.add_child(presets)
	_add_preset(presets, "Amanhecer", 0.25)
	_add_preset(presets, "Meio-dia", 0.5)
	_add_preset(presets, "Entardecer", 0.75)
	_add_preset(presets, "Noite", 0.875)
	_preview_toggle = CheckButton.new()
	_preview_toggle.text = "Reproduzir ciclo de prévia"
	_preview_toggle.button_pressed = _atmosphere.is_preview_playing()
	_preview_toggle.toggled.connect(_on_preview_toggled)
	content.add_child(_preview_toggle)
	var speed_row := HBoxContainer.new()
	content.add_child(speed_row)
	var speed_label := Label.new()
	speed_label.text = "Velocidade (horas simuladas/s)"
	speed_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	speed_row.add_child(speed_label)
	var speed := SpinBox.new()
	speed.min_value = 0.1
	speed.max_value = 24.0
	speed.step = 0.1
	speed.value = _atmosphere.preview_hours_per_second
	speed.suffix = " h/s"
	speed.value_changed.connect(_atmosphere.set_preview_speed)
	speed_row.add_child(speed)
	var options := HBoxContainer.new()
	content.add_child(options)
	var fog := CheckButton.new()
	fog.text = "Névoa"
	fog.button_pressed = _atmosphere.fog_enabled
	fog.toggled.connect(_atmosphere.set_fog_enabled)
	options.add_child(fog)
	var clouds := CheckButton.new()
	clouds.text = "Nuvens"
	clouds.button_pressed = _atmosphere.clouds_enabled
	clouds.toggled.connect(_atmosphere.set_clouds_enabled)
	options.add_child(clouds)
	var diagnostics := HBoxContainer.new()
	content.add_child(diagnostics)
	var fps_toggle := CheckButton.new()
	fps_toggle.text = "Exibir FPS"
	fps_toggle.toggled.connect(_on_fps_toggled)
	diagnostics.add_child(fps_toggle)
	_fps_label = Label.new()
	_fps_label.visible = false
	diagnostics.add_child(_fps_label)
	var restore := Button.new()
	restore.text = "Restaurar padrão"
	restore.pressed.connect(_restore_defaults.bind(fog, clouds, speed))
	content.add_child(restore)


func _add_preset(container: HBoxContainer, title: String, fraction: float) -> void:
	var button := Button.new()
	button.text = title
	button.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	button.pressed.connect(_set_preset.bind(fraction))
	container.add_child(button)


func _toggle_details() -> void:
	_details.visible = not _details.visible


func _set_preset(fraction: float) -> void:
	_atmosphere.set_day_fraction(fraction)
	_preview_toggle.button_pressed = false


func _on_time_changed(minutes: float) -> void:
	_atmosphere.set_day_fraction(minutes / 1439.0)


func _on_preview_toggled(playing: bool) -> void:
	_atmosphere.set_preview_playing(playing)


func _on_fps_toggled(enabled: bool) -> void:
	_fps_visible = enabled
	_fps_label.visible = enabled


func _sync_time(fraction: float) -> void:
	if not is_instance_valid(_time_slider):
		return
	var total_minutes := mini(1439, roundi(fraction * 1439.0))
	var hour: int = total_minutes / 60
	var minute := total_minutes % 60
	_time_label.text = "Horário: %02d:%02d" % [hour, minute]
	_time_slider.set_value_no_signal(total_minutes)
	if is_instance_valid(_preview_toggle):
		_preview_toggle.set_pressed_no_signal(_atmosphere.is_preview_playing())


func _restore_defaults(fog: CheckButton, clouds: CheckButton, speed: SpinBox) -> void:
	_atmosphere.restore_atmosphere_defaults()
	fog.set_pressed_no_signal(true)
	clouds.set_pressed_no_signal(false)
	speed.set_value_no_signal(1.0)
	_preview_toggle.set_pressed_no_signal(false)
