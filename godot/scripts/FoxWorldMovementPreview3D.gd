extends Node3D

const ROUTES := {
	"Clareira inicial": [Vector2(0, 0), Vector2(10, 0), Vector2(14, 9), Vector2(3, 14), Vector2(-12, 8), Vector2(0, 0)],
	"Região florestal": [Vector2(-42, 0), Vector2(-48, 7), Vector2(-54, 0), Vector2(-48, -8), Vector2(-42, 0)],
	"Colinas moderadas": [Vector2(-40, 40), Vector2(-38, 48), Vector2(-34, 56), Vector2(-31, 64), Vector2(-35, 56), Vector2(-40, 40)],
	"Margem do rio": [Vector2(61, -8), Vector2(61, 0), Vector2(61, 8), Vector2(61, 16), Vector2(61, 8), Vector2(61, -8)],
	"Entorno do lago": [Vector2(36, 80), Vector2(40, 94), Vector2(46, 105), Vector2(43, 104), Vector2(38, 90), Vector2(36, 80)],
}

@export var movement_path := NodePath("MovementRoot")
@export var camera_path := NodePath("PreviewCamera")
@export var demonstration_enabled := true

var _movement: FoxMovementController3D
var _camera: Camera3D
var _route_picker: OptionButton
var _speed_slider: HSlider
var _diagnostics: Label
var _status: Label
var _route: Array
var _waypoint_index := 0
var _route_active := false
var _segment_started := false
var _camera_mode := "acompanhamento"
var _camera_distance := 1.8
var _camera_height := 0.9
var _demo_controls: CanvasLayer
var _demo_hud_visible := true

func _ready() -> void:
	_movement = get_node_or_null(movement_path) as FoxMovementController3D
	_camera = get_node_or_null(camera_path) as Camera3D
	assert(_movement != null and _camera != null, "Prévia do mundo requer MovementRoot e PreviewCamera")
	var spawn := find_child("FoxSpawn", true, false) as Node3D
	if spawn != null:
		var terrain := get_node("World/WorldGeography3D/Terrain/TerrainMesh")
		var local_spawn: Vector3 = terrain.to_local(spawn.global_position)
		assert(_movement.set_position_immediate(local_spawn), "FoxSpawn precisa ficar em região caminhável")
	if demonstration_enabled:
		_build_controls()
		_select_route(0)
	_camera.make_current()

func _process(delta: float) -> void:
	if _movement == null:
		return
	var diagnostics: Dictionary = _movement.get_diagnostics()
	if _diagnostics != null:
		_diagnostics.text = "Estado: %s | animação: %s | velocidade: %.2f m/s\nPosição: %.1f, %.1f | altura: %.2f m | inclinação: %.1f°" % [diagnostics.estado, diagnostics.animacao, diagnostics.velocidade_mps, diagnostics.posicao_local.x, diagnostics.posicao_local.y, diagnostics.altura, diagnostics.inclinacao_graus]
	if _status != null and not String(diagnostics.rejeicao).is_empty():
		_status.text = String(diagnostics.rejeicao)
	if demonstration_enabled and _route_active and _segment_started and diagnostics.estado == "parado":
		_waypoint_index += 1
		_segment_started = false
		if _waypoint_index >= _route.size():
			_route_active = false
			_status.text = "Percurso demonstrativo concluído."
		else:
			_authorize_next_segment()
	if _camera_mode == "acompanhamento":
		var target := _movement.global_position + Vector3(0.0, 0.35, 0.0)
		var camera_goal := target + Vector3(_camera_distance * 0.56, _camera_height, _camera_distance * 0.67)
		_camera.global_position = _camera.global_position.lerp(camera_goal, 1.0 - exp(-delta * 3.0))
		_camera.look_at(target, Vector3.UP)
	elif _camera_mode == "panorâmica":
		var center := Vector3.ZERO
		_camera.global_position = _camera.global_position.lerp(center + Vector3(0.0, 82.0, 115.0), 1.0 - exp(-delta * 2.0))
		_camera.look_at(center, Vector3.UP)

func _build_controls() -> void:
	var layer := CanvasLayer.new()
	layer.name = "DemoControls"
	layer.layer = 10
	add_child(layer)
	_demo_controls = layer
	var panel := PanelContainer.new()
	panel.position = Vector2(16, 72)
	panel.custom_minimum_size.x = 400.0
	layer.add_child(panel)
	var column := VBoxContainer.new()
	panel.add_child(column)
	var title := Label.new()
	title.text = "Movimentação visual no mundo — RAP-WORLD-007C"
	column.add_child(title)
	_route_picker = OptionButton.new()
	for route_name in ROUTES:
		_route_picker.add_item(route_name)
	_route_picker.item_selected.connect(_select_route)
	column.add_child(_route_picker)
	var route_buttons := HBoxContainer.new()
	column.add_child(route_buttons)
	_add_button(route_buttons, "Posicionar início", func(): _position_route_start())
	_add_button(route_buttons, "Iniciar percurso", func(): _start_route())
	_add_button(route_buttons, "Parar", func(): _stop_route())
	var manual := HBoxContainer.new()
	column.add_child(manual)
	_add_button(manual, "Virar ←", func(): _movement.set_direction(Vector2(-1, 0)))
	_add_button(manual, "Virar ↑", func(): _movement.set_direction(Vector2(0, -1)))
	_add_button(manual, "Virar →", func(): _movement.set_direction(Vector2(1, 0)))
	_add_button(manual, "Observar", func(): _movement.observe_direction(Vector2(-1, 0)))
	var speed_label := Label.new()
	speed_label.text = "Velocidade visual (m/s)"
	column.add_child(speed_label)
	_speed_slider = HSlider.new()
	_speed_slider.min_value = 0.0
	_speed_slider.max_value = 1.5
	_speed_slider.step = 0.01
	_speed_slider.value = _movement.walk_speed_mps
	_speed_slider.value_changed.connect(_on_speed_changed)
	column.add_child(_speed_slider)
	_diagnostics = Label.new()
	_diagnostics.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(_diagnostics)
	_status = Label.new()
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(_status)
	var note := Label.new()
	note.text = "Percursos são demonstrações fixas; destinos e segmentos recusados não são recalculados."
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(note)

func _select_route(index: int) -> void:
	_route_active = false
	_segment_started = false
	var names := ROUTES.keys()
	if index < 0 or index >= names.size():
		return
	if _status == null:
		return
	if _route_picker != null and _route_picker.selected != index:
		_route_picker.select(index)
	_route = ROUTES[names[index]]
	_status.text = "Percurso carregado: %s — %d pontos." % [names[index], _route.size()]

func _position_route_start() -> bool:
	if _route.is_empty():
		return false
	var start: Vector2 = _route[0]
	if _movement.set_position_immediate(Vector3(start.x, 0.0, start.y)):
		_waypoint_index = 1
		_status.text = "Início posicionado por comando explícito."
		return true
	else:
		_status.text = "Início rejeitado pelo amostrador de caminhabilidade."
		return false

func _start_route() -> void:
	if _route.size() < 2:
		return
	if not _position_route_start():
		return
	_route_active = true
	_authorize_next_segment()

func _authorize_next_segment() -> void:
	if _waypoint_index >= _route.size():
		_route_active = false
		return
	var point: Vector2 = _route[_waypoint_index]
	_movement.set_visual_speed(_speed_slider.value if _speed_slider.value > 0.0 else _movement.walk_speed_mps)
	_segment_started = _movement.set_authorized_target(Vector3(point.x, 0.0, point.y))
	if not _segment_started:
		_route_active = false
		_status.text = "Trecho recusado pelo terreno; percurso interrompido sem desvio."
	else:
		_status.text = "Trecho %d/%d autorizado." % [_waypoint_index, _route.size() - 1]

func _stop_route() -> void:
	_route_active = false
	_segment_started = false
	_movement.stop_movement()
	if _status != null:
		_status.text = "Movimento visual parado."

func _on_speed_changed(value: float) -> void:
	_movement.set_visual_speed(value)
	if value <= 0.0:
		_route_active = false
		_segment_started = false

func set_camera_mode(mode: StringName) -> void:
	if not ["acompanhamento", "panorâmica", "desacoplada"].has(String(mode)):
		return
	_camera_mode = String(mode)
	if _camera_mode == "desacoplada":
		return
	if _camera_mode == "acompanhamento":
		_camera.global_position = _movement.global_position + Vector3(_camera_distance * 0.56, _camera_height, _camera_distance * 0.67)
		_camera.look_at(_movement.global_position + Vector3(0, 0.35, 0), Vector3.UP)

func set_camera_distance(value: float) -> void:
	_camera_distance = clampf(value, 1.0, 30.0)

func set_camera_height(value: float) -> void:
	_camera_height = clampf(value, 0.3, 100.0)

func set_demo_enabled(enabled: bool) -> void:
	demonstration_enabled = enabled
	if not enabled:
		_stop_route()
	if _demo_controls != null:
		_demo_controls.visible = enabled and _demo_hud_visible

func set_demo_hud_visible(visible: bool) -> void:
	_demo_hud_visible = visible
	if _demo_controls != null:
		_demo_controls.visible = demonstration_enabled and visible

func _add_button(parent: Node, text: String, callback: Callable) -> void:
	var button := Button.new()
	button.text = text
	button.pressed.connect(callback)
	parent.add_child(button)
