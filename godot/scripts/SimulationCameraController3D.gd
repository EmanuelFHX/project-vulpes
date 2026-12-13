extends Node3D

signal camera_mode_changed(mode: StringName, label: String)

const MODES: Array[StringName] = [&"livre", &"orbital", &"terceira_pessoa", &"primeira_pessoa", &"cinematografica", &"aerea", &"superior", &"estatica"]
const LABELS: Array[String] = ["Livre", "Orbital", "Terceira pessoa", "Primeira pessoa aproximada", "Cinematográfica", "Aérea", "Superior ortográfica", "Estática"]

@export var target_path := NodePath("../IntegratedPreview/MovementRoot")
@export var camera_path := NodePath("../IntegratedPreview/PreviewCamera")
@export var terrain_path := NodePath("../IntegratedPreview/World/WorldGeography3D/Terrain/TerrainMesh")
@export_range(0.1, 20.0, 0.1) var follow_smoothing := 5.0
@export_range(0.1, 100.0, 0.1) var free_speed := 12.0
@export_range(1.0, 80.0, 0.5) var distance := 5.0
@export_range(1.0, 120.0, 0.5) var height := 80.0
@export_range(20.0, 300.0, 1.0) var top_ortho_size := 250.0
@export var aerial_follows_target := false

var _target: Node3D
var _camera: Camera3D
var _terrain: Node3D
var _mode: StringName = &"terceira_pessoa"
var _yaw := 0.55
var _pitch := 0.35
var _free_mouse_look := false
var _free_yaw := 0.0
var _free_pitch := -0.12
var _static_position := Vector3.ZERO
var _static_focus := Vector3.ZERO
var _cinematic_phase := 0.0

func _ready() -> void:
	_target = get_node_or_null(target_path) as Node3D
	_camera = get_node_or_null(camera_path) as Camera3D
	_terrain = get_node_or_null(terrain_path) as Node3D
	assert(_target != null and _camera != null, "Gerenciador requer alvo e Camera3D existentes")
	_camera.make_current()
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	_camera.near = 0.05
	var preview := _target.get_parent()
	if preview.has_method("set_camera_mode"):
		preview.call("set_camera_mode", &"desacoplada")
	_free_yaw = _camera.global_rotation.y
	if _target != null and _camera != null:
		_static_focus = _focus_point()
		_set_mode(&"terceira_pessoa")

func _exit_tree() -> void:
	if Input.mouse_mode == Input.MOUSE_MODE_CAPTURED:
		Input.mouse_mode = Input.MOUSE_MODE_VISIBLE

func _process(delta: float) -> void:
	if _camera == null or _target == null:
		return
	var focus := _focus_point()
	var desired := _camera.global_position
	var look_target := focus
	var up := Vector3.UP
	match _mode:
		&"livre":
			_update_free_motion(delta)
			desired = _camera.global_position
			look_target = desired + (-_camera.global_basis.z)
			_free_yaw = _camera.global_rotation.y
			_free_pitch = _camera.global_rotation.x
		&"orbital":
			desired = focus + Vector3(sin(_yaw) * cos(_pitch), sin(_pitch), cos(_yaw) * cos(_pitch)) * distance
		&"terceira_pessoa":
			var heading := _target.global_rotation.y
			desired = focus - Vector3(sin(heading), 0.0, cos(heading)) * distance + Vector3.UP * clampf(height * 0.012, 0.6, 1.8)
		&"primeira_pessoa":
			var view_direction := _target.global_basis * Vector3.FORWARD
			desired = _target.global_position + Vector3.UP * 0.58
			look_target = desired + view_direction * 12.0
		&"cinematografica":
			var heading := _target.global_rotation.y
			var side := Vector3(cos(heading), 0.0, -sin(heading))
			desired = focus - Vector3(sin(heading), 0.0, cos(heading)) * distance * 0.72 + side * distance * 0.55 + Vector3.UP * clampf(height * 0.055, 0.8, 5.0)
		&"aerea":
			var center := focus if aerial_follows_target else Vector3.ZERO
			desired = center + Vector3(0.0, height, height * 1.4)
		&"superior":
			var center := focus if aerial_follows_target else Vector3.ZERO
			desired = center + Vector3.UP * height
			up = Vector3.FORWARD
		&"estatica":
			desired = _static_position
			look_target = _static_focus
	if _mode != &"livre" and _mode != &"estatica":
		desired = _avoid_world_intersection(focus, desired)
		_camera.global_position = _camera.global_position.lerp(desired, _weight(delta))
		if _mode == &"cinematografica":
			_cinematic_phase = fposmod(_cinematic_phase + delta * 0.12, TAU)
			look_target += Vector3(0.0, sin(_cinematic_phase) * 0.035, 0.0)
		_smooth_look_at(look_target, up, delta)
		if _mode == &"superior":
			_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
			_camera.size = top_ortho_size
		else:
			_camera.projection = Camera3D.PROJECTION_PERSPECTIVE
			_camera.fov = 48.0

func _unhandled_input(event: InputEvent) -> void:
	var hovered := get_viewport().gui_get_hovered_control()
	var pointer_over_ui := hovered != null
	if event is InputEventKey and event.pressed and not event.echo:
		if event.keycode >= KEY_1 and event.keycode <= KEY_8:
			_set_mode(MODES[event.keycode - KEY_1])
			get_viewport().set_input_as_handled()
		elif event.keycode == KEY_R:
			restore_defaults()
			get_viewport().set_input_as_handled()
		elif event.keycode == KEY_ESCAPE:
			_free_mouse_look = false
			Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
			get_viewport().set_input_as_handled()
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_RIGHT:
			if not pointer_over_ui or not event.pressed:
				_free_mouse_look = event.pressed
				Input.mouse_mode = Input.MOUSE_MODE_CAPTURED if _free_mouse_look else Input.MOUSE_MODE_VISIBLE
				get_viewport().set_input_as_handled()
		elif not pointer_over_ui and event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_UP:
			_adjust_zoom(0.88)
			get_viewport().set_input_as_handled()
		elif not pointer_over_ui and event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			_adjust_zoom(1.14)
			get_viewport().set_input_as_handled()
	if event is InputEventMouseMotion and _free_mouse_look:
		if _mode == &"livre":
			_free_yaw -= event.relative.x * 0.0025
			_free_pitch = clampf(_free_pitch - event.relative.y * 0.0025, -1.35, 1.35)
			_camera.global_rotation = Vector3(_free_pitch, _free_yaw, 0.0)
		elif _mode == &"orbital":
			_yaw -= event.relative.x * 0.004
			_pitch = clampf(_pitch - event.relative.y * 0.003, 0.12, 1.35)
			get_viewport().set_input_as_handled()

func set_mode(mode: StringName) -> bool:
	var aliases := {&"acompanhamento": &"terceira_pessoa", &"panorâmica": &"aerea", &"desacoplada": &"estatica"}
	var resolved: StringName = aliases.get(mode, mode)
	if not MODES.has(resolved):
		return false
	_set_mode(resolved)
	return true

func get_mode() -> StringName:
	return _mode

func get_mode_label() -> String:
	var index := MODES.find(_mode)
	return LABELS[index] if index >= 0 else "Desconhecida"

func get_camera() -> Camera3D:
	return _camera

func set_distance(value: float) -> void:
	if is_finite(value):
		distance = clampf(value, 1.5, 80.0)

func set_height(value: float) -> void:
	if is_finite(value):
		height = clampf(value, 2.0, 120.0)

func set_aerial_follow(enabled: bool) -> void:
	aerial_follows_target = enabled

func restore_defaults() -> void:
	distance = 5.0
	height = 80.0
	free_speed = 12.0
	_yaw = 0.55
	_pitch = 0.35
	_set_mode(&"terceira_pessoa")

func _set_mode(mode: StringName) -> void:
	if not MODES.has(mode) or _camera == null:
		return
	_free_mouse_look = false
	Input.mouse_mode = Input.MOUSE_MODE_VISIBLE
	_mode = mode
	if _mode == &"estatica":
		_static_position = _camera.global_position
		_static_focus = _focus_point()
	elif _mode == &"livre":
		_free_yaw = _camera.global_rotation.y
		_free_pitch = _camera.global_rotation.x
	_camera.make_current()
	camera_mode_changed.emit(_mode, get_mode_label())

func _focus_point() -> Vector3:
	return _target.global_position + Vector3.UP * 0.48

func _weight(delta: float) -> float:
	return 1.0 - exp(-follow_smoothing * delta)

func _smooth_look_at(target: Vector3, up: Vector3, delta: float) -> void:
	var direction := target - _camera.global_position
	if direction.length_squared() < 0.0001:
		return
	var desired_basis := Basis.looking_at(direction.normalized(), up)
	_camera.global_basis = _camera.global_basis.slerp(desired_basis, _weight(delta)).orthonormalized()

func _avoid_world_intersection(focus: Vector3, desired: Vector3) -> Vector3:
	var safe := desired
	var state := get_world_3d().direct_space_state
	if state != null:
		var query := PhysicsRayQueryParameters3D.create(focus, safe)
		query.collision_mask = 1
		query.collide_with_areas = false
		var hit := state.intersect_ray(query)
		if not hit.is_empty():
			safe = hit.position + hit.normal * 0.45
	if _terrain != null and _terrain.has_method("height_at"):
		var local := _terrain.to_local(safe)
		var ground_y := float(_terrain.call("height_at", local.x, local.z)) + 0.85
		if local.y < ground_y:
			safe = _terrain.to_global(Vector3(local.x, ground_y, local.z))
	return safe

func _update_free_motion(delta: float) -> void:
	var direction := Vector3.ZERO
	var forward := -_camera.global_basis.z
	var right := _camera.global_basis.x
	if Input.is_key_pressed(KEY_W):
		direction += forward
	if Input.is_key_pressed(KEY_S):
		direction -= forward
	if Input.is_key_pressed(KEY_D):
		direction += right
	if Input.is_key_pressed(KEY_A):
		direction -= right
	if Input.is_key_pressed(KEY_E):
		direction += Vector3.UP
	if Input.is_key_pressed(KEY_Q):
		direction -= Vector3.UP
	if direction.length_squared() > 0.0:
		var multiplier := 3.0 if Input.is_key_pressed(KEY_SHIFT) else 1.0
		var candidate := _camera.global_position + direction.normalized() * free_speed * multiplier * delta
		_camera.global_position = _avoid_world_intersection(_camera.global_position, candidate)

func _adjust_zoom(multiplier: float) -> void:
	if _mode == &"livre":
		free_speed = clampf(free_speed * (2.0 - multiplier), 1.0, 80.0)
	else:
		distance = clampf(distance * multiplier, 1.5, 80.0)
		height = clampf(height * multiplier, 2.0, 120.0)
