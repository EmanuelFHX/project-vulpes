extends Node3D
class_name FoxAnimationController3D

signal visual_animation_finished(animation_name: StringName)

@export var fox_path: NodePath = NodePath("FoxVisual3D")
@export var camera_path: NodePath = NodePath("PreviewCamera")
@export var show_controls := true
@export var manage_camera := true

var _fox: Node3D
var _camera: Camera3D
var _player: AnimationPlayer
var _tree: AnimationTree
var _playback: AnimationNodeStateMachinePlayback
var _selector: OptionButton
var _play_button: Button
var _loop_toggle: CheckButton
var _speed: SpinBox
var _info: Label
var _animation_names: Array[StringName] = []
var _current_animation: StringName
var _orbit_yaw := 0.45
var _orbit_pitch := 0.2
var _orbit_distance := 2.5
var _orbit_dragging := false

func _ready() -> void:
	_fox = get_node_or_null(fox_path) as Node3D
	_camera = get_node_or_null(camera_path) as Camera3D
	if _fox == null or _camera == null:
		push_error("Preview requer FoxVisual3D e PreviewCamera.")
		return
	_player = _fox.find_child("AnimationPlayer", true, false) as AnimationPlayer
	if _player == null:
		push_error("O GLB não contém AnimationPlayer importado.")
		return
	_build_animation_tree()
	if _tree == null:
		return
	_player.animation_finished.connect(_on_visual_animation_finished)
	if show_controls:
		_build_controls()
	if manage_camera:
		_update_camera()

func _build_animation_tree() -> void:
	var state_machine := AnimationNodeStateMachine.new()
	for animation_name in _player.get_animation_list():
		if String(animation_name).ends_with("RESET"):
			continue
		var animation := AnimationNodeAnimation.new()
		animation.animation = animation_name
		state_machine.add_node(StringName(animation_name), animation)
		_animation_names.append(animation_name)
	if _animation_names.is_empty():
		push_error("Nenhum clipe foi importado no GLB.")
		return
	var hub := &"Idle" if _animation_names.has(&"Idle") else _animation_names[0]
	for animation_name in _animation_names:
		if animation_name == hub:
			continue
		for pair in [[hub, animation_name], [animation_name, hub]]:
			var transition := AnimationNodeStateMachineTransition.new()
			transition.xfade_time = 0.18
			state_machine.add_transition(pair[0], pair[1], transition)
	if _animation_names.has(&"Walk") and _animation_names.has(&"Gallop"):
		for pair in [[&"Walk", &"Gallop"], [&"Gallop", &"Walk"]]:
			var transition := AnimationNodeStateMachineTransition.new()
			transition.xfade_time = 0.18
			state_machine.add_transition(pair[0], pair[1], transition)
	_tree = AnimationTree.new()
	_tree.name = "AnimationTree"
	_tree.tree_root = state_machine
	add_child(_tree)
	_tree.anim_player = _tree.get_path_to(_player)
	var animation_root := _player.get_node_or_null(_player.root_node)
	if animation_root != null:
		_tree.root_node = _tree.get_path_to(animation_root)
	_tree.active = true
	_playback = _tree.get("parameters/playback") as AnimationNodeStateMachinePlayback
	_playback.start(hub)

func _build_controls() -> void:
	var layer := CanvasLayer.new()
	layer.name = "PreviewControls"
	layer.layer = 10
	add_child(layer)
	var panel := PanelContainer.new()
	panel.position = Vector2(16, 16)
	panel.custom_minimum_size = Vector2(320, 0)
	layer.add_child(panel)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 8)
	panel.add_child(column)
	var title := Label.new()
	title.text = "Fox — Animation Preview"
	title.add_theme_font_size_override("font_size", 18)
	column.add_child(title)
	_selector = OptionButton.new()
	_selector.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	for animation_name in _animation_names:
		_selector.add_item(String(animation_name))
	_selector.item_selected.connect(_on_animation_selected)
	column.add_child(_selector)
	_info = Label.new()
	column.add_child(_info)
	var row := HBoxContainer.new()
	column.add_child(row)
	_play_button = Button.new()
	_play_button.text = "Pausar"
	_play_button.pressed.connect(_toggle_play)
	row.add_child(_play_button)
	var restart := Button.new()
	restart.text = "Reiniciar"
	restart.pressed.connect(_restart_animation)
	row.add_child(restart)
	_loop_toggle = CheckButton.new()
	_loop_toggle.text = "Loop"
	_loop_toggle.button_pressed = true
	_loop_toggle.toggled.connect(_set_loop)
	row.add_child(_loop_toggle)
	var speed_row := HBoxContainer.new()
	column.add_child(speed_row)
	var speed_label := Label.new()
	speed_label.text = "Velocidade"
	speed_row.add_child(speed_label)
	_speed = SpinBox.new()
	_speed.min_value = 0.1
	_speed.max_value = 2.0
	_speed.step = 0.1
	_speed.value = 1.0
	_speed.suffix = "×"
	_speed.value_changed.connect(_on_speed_changed)
	speed_row.add_child(_speed)
	var help := Label.new()
	help.text = "Botão direito + arrasto orbita; roda aproxima/afasta."
	help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(help)
	if not _animation_names.is_empty():
		var initial_index := _animation_names.find(&"Idle")
		if initial_index < 0:
			initial_index = 0
		_selector.select(initial_index)
		_select_animation(_animation_names[initial_index])

func _input(event: InputEvent) -> void:
	if not manage_camera:
		return
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_RIGHT:
			_orbit_dragging = event.pressed
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_UP:
			_orbit_distance = maxf(1.0, _orbit_distance - 0.2)
			_update_camera()
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			_orbit_distance = minf(6.0, _orbit_distance + 0.2)
			_update_camera()
	elif event is InputEventMouseMotion and _orbit_dragging:
		_orbit_yaw -= event.relative.x * 0.006
		_orbit_pitch = clampf(_orbit_pitch + event.relative.y * 0.004, -0.25, 0.8)
		_update_camera()

func _on_animation_selected(index: int) -> void:
	if index >= 0 and index < _animation_names.size():
		_select_animation(_animation_names[index])

func _select_animation(animation_name: StringName) -> void:
	_current_animation = animation_name
	var animation_index := _animation_names.find(animation_name)
	if animation_index >= 0 and _selector.selected != animation_index:
		_selector.select(animation_index)
	var animation := _player.get_animation(animation_name)
	if animation != null:
		animation.loop_mode = Animation.LOOP_LINEAR if _loop_toggle.button_pressed else Animation.LOOP_NONE
	if _current_animation != animation_name:
		_playback.travel(animation_name)
	_tree.active = true
	_play_button.text = "Pausar"
	_info.text = "Animação: %s  •  %.2f s" % [String(animation_name), animation.length if animation != null else 0.0]

func set_locomotion(animation_name: StringName, playback_speed: float = 1.0) -> bool:
	if _playback == null or _tree == null or _player == null or not _animation_names.has(animation_name):
		return false
	if _current_animation != animation_name:
		_playback.travel(animation_name)
	var animation := _player.get_animation(animation_name)
	if animation != null:
		animation.loop_mode = Animation.LOOP_LINEAR
	_player.speed_scale = maxf(playback_speed, 0.0)
	_tree.active = true
	_current_animation = animation_name
	return true

func play_visual_animation(animation_name: StringName, looping: bool = false, playback_speed: float = 1.0) -> bool:
	if _playback == null or _tree == null or _player == null or not _animation_names.has(animation_name):
		return false
	var animation := _player.get_animation(animation_name)
	if animation == null:
		return false
	animation.loop_mode = Animation.LOOP_LINEAR if looping else Animation.LOOP_NONE
	if _current_animation != animation_name:
		_playback.travel(animation_name)
	_player.speed_scale = maxf(playback_speed, 0.0)
	_tree.active = true
	_current_animation = animation_name
	return true

func get_available_animations() -> Array[StringName]:
	return _animation_names.duplicate()

func _on_visual_animation_finished(animation_name: StringName) -> void:
	if animation_name == _current_animation:
		visual_animation_finished.emit(animation_name)

func get_current_animation() -> StringName:
	return _current_animation

func _toggle_play() -> void:
	_tree.active = not _tree.active
	_play_button.text = "Pausar" if _tree.active else "Reproduzir"

func _restart_animation() -> void:
	_playback.start(_current_animation, true)
	_tree.active = true
	_play_button.text = "Pausar"

func _set_loop(enabled: bool) -> void:
	if _player == null or _current_animation.is_empty():
		return
	var animation := _player.get_animation(_current_animation)
	if animation != null:
		animation.loop_mode = Animation.LOOP_LINEAR if enabled else Animation.LOOP_NONE

func _on_speed_changed(value: float) -> void:
	if _player != null:
		_player.speed_scale = value

func _update_camera() -> void:
	if _camera == null or not manage_camera:
		return
	var focus := Vector3(0, 0.3, 0)
	var offset := Vector3(sin(_orbit_yaw) * cos(_orbit_pitch), sin(_orbit_pitch), cos(_orbit_yaw) * cos(_orbit_pitch)) * _orbit_distance
	_camera.position = focus + offset
	_camera.look_at(focus, Vector3.UP)
