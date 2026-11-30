extends Node3D
class_name SimulationWorld3D

const CAMERA_CONTROLLER_SCRIPT := preload("res://scripts/SimulationCameraController3D.gd")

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

func _ready() -> void:
	_preview = get_node_or_null(preview_path) as Node3D
	assert(_preview != null, "SimulationWorld3D requer a prévia integrada 007C")
	_movement = _preview.get_node("MovementRoot") as FoxMovementController3D
	_camera = _preview.get_node("PreviewCamera") as Camera3D
	_camera_controller = get_node_or_null("CameraController")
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
	simulation_ready.emit()

func _process(_delta: float) -> void:
	if _movement == null:
		return
	var state := get_visual_state()
	var fps := Engine.get_frames_per_second()
	if _interface_mode == "observador":
		_diagnostics.text = "Hora: %s | estado: %s | animação: %s | velocidade: %.2f m/s | câmera: %s" % [_time_label(), state.estado, state.animacao, state.velocidade_mps, _camera_mode]
	else:
		_diagnostics.text = "Modo: %s | estado: %s | animação: %s | pos: %s | alvo: %s | orientação: %.1f° | v comandada: %.2f m/s | v visual: %.2f m/s | playback: %.2f× | terreno: %.2f m | inclinação: %.1f° | FPS: %d | quadro: %.2f ms | câmera: %s | hora: %s" % ["DEMONSTRAÇÃO VISUAL" if demo_enabled else "CONTROLE EXTERNO", state.estado, state.animacao, state.posicao_local, state.alvo_local, state.orientacao_graus, _speed, state.velocidade_mps, state.playback_multiplier, state.altura, state.inclinacao_graus, fps, 1000.0 / maxf(float(fps), 1.0), _camera_mode, _time_label()]
	visual_state_changed.emit(state)

func set_authorized_position(local_position: Vector3) -> bool:
	return _movement.set_position_immediate(local_position)

func set_target(local_target: Vector3, speed_mps: float = -1.0) -> bool:
	if speed_mps >= 0.0:
		set_visual_speed(speed_mps)
	return _movement.set_authorized_target(local_target)

func set_visual_speed(speed_mps: float) -> void:
	if is_finite(speed_mps) and speed_mps >= 0.0:
		_speed = speed_mps
		_movement.set_authorized_speed(speed_mps)

func set_orientation(direction_xz: Vector2) -> void:
	_movement.set_direction(direction_xz)

func request_action(action: StringName, target_xz: Vector2 = Vector2.ZERO) -> bool:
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
	_movement.stop_movement()

func reset_visual() -> void:
	_movement.reset_visual_state()
	_demo_spawn()

func set_demo_enabled(enabled: bool) -> void:
	demo_enabled = enabled
	if _preview.has_method("set_demo_enabled"):
		_preview.call("set_demo_enabled", enabled)
	_status.text = "Demonstração visual ativa." if enabled else "Demonstração desativada; aguardando comandos externos."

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
	if _atmosphere != null:
		_atmosphere.set_day_fraction(value)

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
	var minutes := int(round(_atmosphere.day_fraction * 1440.0)) % 1440
	return "%02d:%02d" % [minutes / 60, minutes % 60]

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
	var column := VBoxContainer.new()
	panel.add_child(column)
	var title := Label.new()
	title.text = "Mundo de simulação — controle visual explícito"
	column.add_child(title)
	_diagnostics = Label.new()
	_diagnostics.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(_diagnostics)
	var actions := HBoxContainer.new()
	column.add_child(actions)
	_add_button(actions, "wait", func(): request_action(&"wait"))
	_add_button(actions, "observe", func(): request_action(&"observe", Vector2.LEFT))
	_add_button(actions, "approach +X", func(): request_action(&"approach", _current_local_position() + Vector2(5, 0)))
	_add_button(actions, "inspect", func(): request_action(&"inspect", Vector2.UP))
	_add_button(actions, "Parar", stop_movement)
	_add_button(actions, "Reiniciar", reset_visual)
	var controls := HBoxContainer.new()
	column.add_child(controls)
	_add_button(controls, "Acompanhar", func(): set_camera_mode(&"acompanhamento"))
	_add_button(controls, "Panorâmica", func(): set_camera_mode(&"panorâmica"))
	_add_button(controls, "Desacoplar câmera", func(): set_camera_mode(&"desacoplada"))
	_add_button(controls, "Alternar demonstração", func(): set_demo_enabled(not demo_enabled))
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
	var hour := HSlider.new()
	hour.min_value = 0.0
	hour.max_value = 1.0
	hour.step = 1.0 / 1440.0
	hour.value = 0.5
	hour.value_changed.connect(set_day_fraction)
	column.add_child(hour)
	_status = Label.new()
	_status.text = "DEMONSTRAÇÃO VISUAL: percursos fixos exigem comando explícito."
	column.add_child(_status)
	_add_button(column, "Imersivo (H) · modos de interface (Tab)", func(): set_interface_mode(&"imersivo"))

func _input(event: InputEvent) -> void:
	if not (event is InputEventKey and event.pressed and not event.echo):
		return
	if event.keycode == KEY_F8:
		_toggle_panel()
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

func _on_camera_mode_changed(mode: StringName, label: String) -> void:
	_camera_mode = label
	if _camera_picker != null:
		_camera_picker.select(CAMERA_CONTROLLER_SCRIPT.MODES.find(mode))

func _current_local_position() -> Vector2:
	var d := _movement.get_diagnostics()
	return d.posicao_local

func _add_button(parent: Node, text: String, callback: Callable) -> void:
	var button := Button.new()
	button.text = text
	button.pressed.connect(callback)
	parent.add_child(button)
