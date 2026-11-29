extends Node3D
class_name FoxAnimationGallery3D

@export var fox_path: NodePath = NodePath("FoxVisual3D")
@export var camera_path: NodePath = NodePath("GalleryCamera")

var _fox: Node3D
var _camera: Camera3D
var _player: AnimationPlayer
var _selector: OptionButton
var _info: Label
var _play_button: Button
var _loop_toggle: CheckButton
var _speed: SpinBox
var _fps_label: Label
var _fps_elapsed := 0.0
var _animation_names: Array[StringName] = []
var _current_animation: StringName = &""
var _orbit_yaw := 0.3
var _orbit_pitch := 0.18
var _orbit_distance := 2.25
var _orbit_dragging := false

func _ready() -> void:
	_fox = get_node_or_null(fox_path) as Node3D
	_camera = get_node_or_null(camera_path) as Camera3D
	if _fox == null or _camera == null:
		push_error("Galeria requer FoxVisual3D e GalleryCamera.")
		return
	_player = _fox.find_child("AnimationPlayer", true, false) as AnimationPlayer
	if _player == null:
		push_error("O GLB não contém AnimationPlayer importado.")
		return
	_build_ui()
	_load_animation_list()
	_update_camera()

func _input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		if event.keycode == KEY_F9:
			_capture_current_frame()
		elif event.keycode == KEY_F10 and not _animation_names.is_empty():
			_capture_all_animations()
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_RIGHT:
			_orbit_dragging = event.pressed
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_UP:
			_orbit_distance = maxf(0.9, _orbit_distance - 0.18)
			_update_camera()
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			_orbit_distance = minf(5.0, _orbit_distance + 0.18)
			_update_camera()
	elif event is InputEventMouseMotion and _orbit_dragging:
		_orbit_yaw -= event.relative.x * 0.006
		_orbit_pitch = clampf(_orbit_pitch + event.relative.y * 0.004, -0.35, 0.9)
		_update_camera()

func _process(delta: float) -> void:
	_fps_elapsed += delta
	if _fps_elapsed >= 0.5 and _fps_label != null:
		_fps_label.text = "FPS: %d" % Engine.get_frames_per_second()
		_fps_elapsed = 0.0

func _build_ui() -> void:
	var layer := CanvasLayer.new()
	layer.name = "GalleryControls"
	layer.layer = 10
	add_child(layer)
	var panel := PanelContainer.new()
	panel.position = Vector2(16, 16)
	panel.custom_minimum_size = Vector2(350, 0)
	layer.add_child(panel)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 8)
	panel.add_child(column)
	var title := Label.new()
	title.text = "Galeria de animações — Fox"
	title.add_theme_font_size_override("font_size", 18)
	column.add_child(title)
	_selector = OptionButton.new()
	_selector.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_selector.item_selected.connect(_on_animation_selected)
	column.add_child(_selector)
	_info = Label.new()
	_info.text = "Animação: —"
	column.add_child(_info)
	var actions := HBoxContainer.new()
	column.add_child(actions)
	_play_button = Button.new()
	_play_button.text = "Reproduzir"
	_play_button.pressed.connect(_toggle_play)
	actions.add_child(_play_button)
	var restart := Button.new()
	restart.text = "Reiniciar"
	restart.pressed.connect(_restart_animation)
	actions.add_child(restart)
	_loop_toggle = CheckButton.new()
	_loop_toggle.text = "Loop"
	_loop_toggle.button_pressed = true
	_loop_toggle.toggled.connect(_apply_loop_mode)
	actions.add_child(_loop_toggle)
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
	var capture_help := Label.new()
	capture_help.text = "Capturas de validação"
	capture_help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(capture_help)
	var capture_row := HBoxContainer.new()
	column.add_child(capture_row)
	var capture_current := Button.new()
	capture_current.text = "Capturar pose"
	capture_current.pressed.connect(_capture_current_frame)
	capture_row.add_child(capture_current)
	var capture_all := Button.new()
	capture_all.text = "Capturar clipes"
	capture_all.pressed.connect(_capture_all_animations)
	capture_row.add_child(capture_all)
	_fps_label = Label.new()
	column.add_child(_fps_label)

func _load_animation_list() -> void:
	_selector.clear()
	_animation_names.clear()
	for animation_name in _player.get_animation_list():
		if String(animation_name).ends_with("RESET"):
			continue
		_animation_names.append(animation_name)
		_selector.add_item(String(animation_name))
	if _animation_names.is_empty():
		_info.text = "Nenhuma animação foi importada."
		_play_button.disabled = true
		return
	var preferred := _animation_names.find(&"Idle")
	if preferred < 0:
		preferred = 0
	_selector.select(preferred)
	_select_animation(_animation_names[preferred])

func _on_animation_selected(index: int) -> void:
	if index >= 0 and index < _animation_names.size():
		_select_animation(_animation_names[index])

func _select_animation(animation_name: StringName) -> void:
	_current_animation = animation_name
	var animation_index := _animation_names.find(animation_name)
	if animation_index >= 0 and _selector.selected != animation_index:
		_selector.select(animation_index)
	_apply_loop_mode(_loop_toggle.button_pressed)
	_player.speed_scale = _speed.value
	_player.play(animation_name)
	_play_button.text = "Pausar"
	_sync_animation_info()

func _toggle_play() -> void:
	if _player.is_playing():
		_player.pause()
		_play_button.text = "Reproduzir"
	else:
		if _current_animation.is_empty():
			return
		_player.play(_current_animation)
		_play_button.text = "Pausar"

func _restart_animation() -> void:
	if not _current_animation.is_empty():
		_player.play(_current_animation)
		_player.seek(0.0, true)
		_play_button.text = "Pausar"

func _apply_loop_mode(enabled: bool) -> void:
	if _player == null or _current_animation.is_empty():
		return
	var animation := _player.get_animation(_current_animation)
	if animation != null:
		animation.loop_mode = Animation.LOOP_LINEAR if enabled else Animation.LOOP_NONE

func _on_speed_changed(value: float) -> void:
	if _player != null:
		_player.speed_scale = value

func _sync_animation_info() -> void:
	if _player == null or _current_animation.is_empty():
		return
	var animation := _player.get_animation(_current_animation)
	if animation != null:
		_info.text = "Animação: %s  •  %.2f s" % [String(_current_animation), animation.length]

func _update_camera() -> void:
	if _camera == null:
		return
	var focus := Vector3(0, 0.30, 0)
	var offset := Vector3(sin(_orbit_yaw) * cos(_orbit_pitch), sin(_orbit_pitch), cos(_orbit_yaw) * cos(_orbit_pitch)) * _orbit_distance
	_camera.position = focus + offset
	_camera.look_at(focus, Vector3.UP)

func _capture_current_frame() -> void:
	await RenderingServer.frame_post_draw
	_save_viewport_image("godot-gallery-%s.png" % String(_current_animation))

func _capture_all_animations() -> void:
	var previous_animation := _current_animation
	var previous_speed := _player.speed_scale
	_player.speed_scale = 0.0
	for animation_name in _animation_names:
		var animation := _player.get_animation(animation_name)
		if animation == null:
			continue
		_current_animation = animation_name
		_selector.select(_animation_names.find(animation_name))
		_sync_animation_info()
		animation.loop_mode = Animation.LOOP_NONE
		_player.play(animation_name)
		_player.seek(animation.length * 0.48, true)
		await get_tree().process_frame
		await RenderingServer.frame_post_draw
		_save_viewport_image("godot-gallery-%s.png" % String(animation_name))
	_player.speed_scale = previous_speed
	if not previous_animation.is_empty():
		_select_animation(previous_animation)

func _save_viewport_image(file_name: String) -> void:
	var output_directory := ProjectSettings.globalize_path("res://../docs/assets/rap-world-007a")
	var error := DirAccess.make_dir_recursive_absolute(output_directory)
	if error != OK:
		push_error("Não foi possível criar diretório de capturas: %s" % error_string(error))
		return
	var image := get_viewport().get_texture().get_image()
	error = image.save_png(output_directory.path_join(file_name))
	if error != OK:
		push_error("Falha ao salvar captura %s: %s" % [file_name, error_string(error)])
	else:
		print("FOX_GALLERY_CAPTURE ", output_directory.path_join(file_name))
