extends Camera3D
class_name FlyCamera3D

@export var move_speed_m_s: float = 8.0
@export var fast_multiplier: float = 3.0
@export var mouse_sensitivity: float = 0.0025
@export var follow_target_path: NodePath
@export var follow_offset := Vector3(0, 7, 11)
@export var follow_smoothing: float = 5.0

var follow_enabled := false
var _yaw := 0.0
var _pitch := -0.35
var _mouse_look := false
var _follow_target: Node3D
var _capture_requested := true

func _ready() -> void:
	if not follow_target_path.is_empty():
		_follow_target = get_node_or_null(follow_target_path) as Node3D
	rotation = Vector3(_pitch, _yaw, 0)
	_mouse_look = true
	# In F6 the game window can still be acquiring OS focus while _ready runs.
	# Defer capture so that startup focus cannot discard the mouse mode change.
	call_deferred("_capture_mouse")

func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_FOCUS_IN and _capture_requested and not follow_enabled:
		call_deferred("_capture_mouse")

func _capture_mouse() -> void:
	if is_inside_tree() and _capture_requested and not follow_enabled:
		_mouse_look = true
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED

func _input(event: InputEvent) -> void:
	if event is InputEventKey and event.pressed and not event.echo:
		if event.keycode == KEY_F:
			follow_enabled = not follow_enabled
			_capture_requested = not follow_enabled
			if follow_enabled:
				_mouse_look = false
				Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
			else:
				call_deferred("_capture_mouse")
		elif event.keycode == KEY_ESCAPE and _mouse_look:
			_mouse_look = false
			_capture_requested = false
			Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	if event is InputEventMouseButton and event.pressed and event.button_index in [MOUSE_BUTTON_LEFT, MOUSE_BUTTON_RIGHT]:
		follow_enabled = false
		_capture_requested = true
		_mouse_look = true
		Input.mouse_mode = Input.MOUSE_MODE_CAPTURED
	if event is InputEventMouseMotion and _mouse_look and not follow_enabled:
		_yaw -= event.relative.x * mouse_sensitivity
		_pitch = clampf(_pitch - event.relative.y * mouse_sensitivity, -1.45, 1.35)
		rotation = Vector3(_pitch, _yaw, 0)

func _process(delta: float) -> void:
	if follow_enabled and is_instance_valid(_follow_target):
		var desired := _follow_target.global_position + follow_offset.rotated(Vector3.UP, _follow_target.rotation.y)
		global_position = global_position.lerp(desired, 1.0 - exp(-follow_smoothing * delta))
		look_at(_follow_target.global_position + Vector3.UP * 0.7, Vector3.UP)
		return
	var input := Vector3(
		float(Input.is_key_pressed(KEY_D)) - float(Input.is_key_pressed(KEY_A)),
		float(Input.is_key_pressed(KEY_E)) - float(Input.is_key_pressed(KEY_Q)),
		float(Input.is_key_pressed(KEY_S)) - float(Input.is_key_pressed(KEY_W))
	)
	if input.length_squared() > 0:
		var speed := move_speed_m_s * (fast_multiplier if Input.is_key_pressed(KEY_SHIFT) else 1.0)
		global_position += (global_basis * input.normalized()) * speed * delta

func set_follow_target(target: Node3D) -> void:
	_follow_target = target
	if target == null:
		follow_enabled = false
