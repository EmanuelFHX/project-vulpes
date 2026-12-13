extends Node3D
class_name FoxMovementController3D

## Visual-only locomotion preview; inputs use terrain-local X/Z and never write simulation state.
@export var terrain_path: NodePath
@export var fox_path: NodePath = NodePath("SurfaceTilt/FoxVisual3D")
@export var animation_controller_path: NodePath
@export_range(0.1, 4.0, 0.01) var walk_speed_mps := 0.23
@export_range(0.1, 8.0, 0.01) var run_speed_mps := 0.71
@export_range(0.2, 2.0, 0.1) var live_presentation_speed_mps := 0.75
@export_range(0.1, 8.0, 0.1) var max_animation_playback_multiplier := 3.0
@export_range(1.0, 40.0, 0.5) var visual_speed_smoothing := 18.0
@export_range(1.0, 90.0, 1.0) var max_slope_degrees := 38.0
@export_range(0.1, 2.0, 0.1) var sample_spacing_m := 0.5
@export_range(1.0, 30.0, 0.5) var tilt_smoothing := 9.0
@export_range(1.0, 30.0, 0.5) var yaw_smoothing := 7.0
@export_range(1.0, 30.0, 0.5) var height_smoothing := 12.0
@export_range(0.0, 35.0, 0.5) var max_body_tilt_degrees := 20.0

var _terrain: Node3D
var _tilt: Node3D
var _animation: Node
var _reference := Vector3.ZERO
var _target := Vector3.ZERO
var _direction := Vector2.ZERO
var _visual_speed := 0.0
var _commanded_speed := 0.0
var _desired_yaw := 0.0
var _authorized := false
var _state := "parado"
var _last_rejection := ""
var _external_authority := false
var _external_target := Vector3.ZERO
var _external_yaw := 0.0
var _external_pose_active := false
var _external_action := ""
var _visual_queue: Array[Dictionary] = []
var _current_visual: Dictionary = {}
var _visual_elapsed := 0.0
var _presentation_speed := 1.0
var _virtual_seconds_per_real_second := 12.0
var _presentation_paused := false
var _visual_state := "ociosa"
signal visual_playback_changed(state: String, pending: int)

func _ready() -> void:
	_terrain = get_node_or_null(terrain_path) as Node3D
	_tilt = get_node_or_null(fox_path) as Node3D
	_animation = get_node_or_null(animation_controller_path)
	assert(_tilt != null, "FoxMovementController3D requer o pivô SurfaceTilt/FoxVisual3D")
	assert(_terrain != null and _terrain.has_method("height_at") and _terrain.has_method("is_walkable_at"), "Terreno deve expor height_at/is_walkable_at")
	assert(_animation != null and _animation.has_method("set_locomotion"), "AnimationController3D requer set_locomotion")
	if _animation.has_signal("visual_animation_finished"):
		_animation.connect("visual_animation_finished", _on_visual_animation_finished)
	assert(_segment_is_walkable(Vector3.ZERO, Vector3(1.0, 0.0, 0.0)), "Self-check: amostragem deve aceitar trecho caminhável")
	assert(not _walkable(Vector3(100000.0, 0.0, 100000.0)), "Self-check: terreno deve rejeitar ponto fora dos limites")
	reset_visual_state()

func _process(delta: float) -> void:
	if _external_authority:
		_process_authoritative_playback(delta)
		rotation.y = lerp_angle(rotation.y, _desired_yaw, 1.0 - exp(-yaw_smoothing * delta))
		_update_visual_position(false, delta)
		_update_tilt(delta)
		return
	rotation.y = lerp_angle(rotation.y, _desired_yaw, 1.0 - exp(-yaw_smoothing * delta))
	_update_tilt(delta)
	if not _authorized:
		_visual_speed = lerpf(_visual_speed, 0.0, 1.0 - exp(-visual_speed_smoothing * delta))
		_update_visual_position(false, delta)
		return
	_visual_speed = lerpf(_visual_speed, _commanded_speed, 1.0 - exp(-visual_speed_smoothing * delta))
	_update_locomotion()
	var remaining := Vector2(_target.x - _reference.x, _target.z - _reference.z)
	var movement_direction := remaining.normalized() if remaining.length_squared() > 0.000001 else Vector2.ZERO
	var world_units_per_local_unit := (_terrain.global_basis * Vector3(movement_direction.x, 0.0, movement_direction.y)).length()
	var step := minf(remaining.length(), _visual_speed * delta / maxf(world_units_per_local_unit, 0.0001))
	if step > 0.0:
		var direction := remaining.normalized()
		var next := Vector3(_reference.x + direction.x * step, 0.0, _reference.z + direction.y * step)
		if not _segment_is_walkable(_reference, next):
			stop_movement()
			_last_rejection = "Trecho deixou de ser caminhável; movimento visual interrompido."
			return
		_reference = next
		set_direction(direction)
	if remaining.length() <= 0.025:
		_authorized = false
		_reference = _target
		_state = "parado"
		_update_animation(&"Idle", 1.0)
	_update_visual_position(false, delta)

func set_reference_position(local_position: Vector3) -> void:
	if _external_authority:
		return
	_reference = Vector3(local_position.x, 0.0, local_position.z)
	_target = _reference
	_authorized = false
	_commanded_speed = 0.0
	_visual_speed = 0.0
	_state = "parado"
	_update_animation(&"Idle", 1.0)
	_update_visual_position(true)

func set_authorized_target(local_target: Vector3) -> bool:
	if _external_authority:
		return false
	if _commanded_speed <= 0.0:
		_last_rejection = "Destino rejeitado: defina velocidade visual positiva."
		return false
	var candidate := Vector3(local_target.x, 0.0, local_target.z)
	if not _segment_is_walkable(_reference, candidate):
		stop_movement()
		_last_rejection = "Destino rejeitado: segmento em linha reta não é caminhável."
		return false
	_target = candidate
	_authorized = true
	_last_rejection = ""
	var delta := Vector2(_target.x - _reference.x, _target.z - _reference.z)
	if delta.length_squared() <= 0.0001:
		stop_movement()
		return true
	_update_locomotion()
	set_direction(delta.normalized())
	return true

func set_direction(direction: Vector2) -> void:
	if _external_authority:
		return
	if direction.length_squared() < 0.0001:
		return
	_direction = direction.normalized()
	var world_direction: Vector3 = (_terrain.global_basis * Vector3(_direction.x, 0.0, _direction.y)).normalized()
	var parent_node := get_parent() as Node3D
	var parent_direction: Vector3 = (parent_node.global_basis.inverse() * world_direction).normalized()
	_desired_yaw = atan2(parent_direction.x, parent_direction.z)

func set_visual_speed(meters_per_second: float) -> void:
	set_authorized_speed(meters_per_second)

func set_authorized_speed(meters_per_second: float) -> void:
	if _external_authority:
		return
	if not is_finite(meters_per_second):
		return
	_commanded_speed = maxf(meters_per_second, 0.0)
	if _commanded_speed <= 0.0:
		stop_movement()
	elif _authorized:
		_update_locomotion()

func stop_movement() -> void:
	if _external_authority:
		return
	_authorized = false
	_commanded_speed = 0.0
	_target = _reference
	_state = "parado"
	_update_animation(&"Idle", 1.0)

func observe_direction(direction: Vector2, inspect_ground: bool = false) -> void:
	if _external_authority:
		return
	stop_movement()
	set_direction(direction)
	_state = "inspecionando" if inspect_ground else "observando"
	_update_animation(&"Idle_2_HeadLow" if inspect_ground else &"Idle_2", 1.0)

func reset_visual_state() -> void:
	if _external_authority:
		return
	_reference = Vector3.ZERO
	_target = _reference
	_direction = Vector2(0.0, 1.0)
	_visual_speed = walk_speed_mps
	_commanded_speed = walk_speed_mps
	_authorized = false
	_state = "parado"
	_last_rejection = ""
	rotation = Vector3.ZERO
	_desired_yaw = 0.0
	_update_visual_position(true)
	set_direction(_direction)
	_update_animation(&"Idle", 1.0)

func set_position_immediate(local_position: Vector3) -> bool:
	if _external_authority:
		return false
	var candidate := Vector3(local_position.x, 0.0, local_position.z)
	if not _walkable(candidate):
		_last_rejection = "Posição rejeitada: ponto não caminhável."
		return false
	set_reference_position(candidate)
	_last_rejection = ""
	return true

func set_external_authority(enabled: bool) -> void:
	_external_authority = enabled
	_external_pose_active = false
	_visual_queue.clear()
	_current_visual.clear()
	_visual_state = "ociosa"
	_authorized = false
	_commanded_speed = 0.0
	_visual_speed = 0.0
	_external_action = ""
	if enabled:
		_reference = Vector3(_reference.x, 0.0, _reference.z)
		_target = _reference
		_state = "aguardando estado autoritativo"
		_update_animation(&"Idle", 1.0)
	else:
		reset_visual_state()

func apply_authoritative_visual_pose(local_position: Vector3, yaw: float) -> String:
	_external_authority = true
	_external_target = Vector3(local_position.x, 0.0, local_position.z)
	_external_yaw = wrapf(yaw, -PI, PI)
	_external_pose_active = true
	if not _has_visual_playback():
		_desired_yaw = _external_yaw
		_state = "posição autoritativa atualizada"
	var map_size := float(_terrain.get("map_size_m"))
	var in_bounds := absf(local_position.x) <= map_size * 0.5 and absf(local_position.z) <= map_size * 0.5
	var walkable := _walkable(_external_target)
	_last_rejection = "" if walkable else "Divergência geográfica: pose autoritativa fora da área caminhável local."
	return "" if walkable else _last_rejection if in_bounds else "Divergência geográfica: pose autoritativa fora dos limites do terreno."

func reconcile_authoritative_visual_pose(local_position: Vector3, yaw: float) -> String:
	_visual_queue.clear()
	_current_visual.clear()
	var result := apply_authoritative_visual_pose(local_position, yaw)
	if not result.is_empty():
		return result
	_reference = _external_target
	_target = _reference
	rotation.y = _external_yaw
	_visual_speed = 0.0
	_visual_state = "reconciliada"
	_state = "pose reconciliada por snapshot"
	_update_visual_position(true)
	_emit_visual_state()
	return ""

func enqueue_authoritative_action(action: String, animation: StringName, looping: bool,
		status: String, path: Array[Dictionary], duration_us: int = 0) -> bool:
	if not _external_authority or path.size() > 32:
		_visual_state = "trajetória visual excedeu limite por ação"
		_emit_visual_state()
		return false
	if _visual_queue.size() + (1 if not _current_visual.is_empty() else 0) >= 128:
		if not _walkable(_external_target):
			_visual_state = "fila visual cheia; pose autoritativa não caminhável"
			_emit_visual_state()
			return false
		_visual_queue.clear()
		_current_visual.clear()
		_reference = _external_target
		_target = _reference
		rotation.y = _external_yaw
		_visual_speed = 0.0
		_visual_state = "reconciliada após limite da fila visual"
		_state = "fila visual cheia; pose reconciliada para recuperar sincronização"
		_update_visual_position(true)
		_emit_visual_state()
		return true
	var cursor := _visual_queue_tail()
	for segment in path:
		if typeof(segment.get("from")) != TYPE_VECTOR3 or typeof(segment.get("to")) != TYPE_VECTOR3:
			return false
		var start: Vector3 = segment.from
		var finish: Vector3 = segment.to
		if cursor.distance_to(start) > 0.05 or not _segment_is_walkable(start, finish):
			_visual_state = "trajetória autoritativa descontínua ou não caminhável"
			_emit_visual_state()
			return false
		cursor = finish
	_visual_queue.append({"action": action, "animation": animation, "loop": looping,
		"status": status, "path": path.duplicate(true), "elapsed": 0.0,
		"duration_us": maxi(0, duration_us)})
	if not path.is_empty():
		_external_target = path.back().to
	_visual_state = "pendente"
	_emit_visual_state()
	return true

func is_visual_playback_pending() -> bool:
	return _has_visual_playback()

func set_presentation_speed(multiplier: float) -> void:
	if is_finite(multiplier) and multiplier >= 0.5 and multiplier <= 2.0:
		_presentation_speed = multiplier

func set_virtual_time_scale(virtual_seconds_per_real_second: float) -> void:
	if is_finite(virtual_seconds_per_real_second) and virtual_seconds_per_real_second > 0.0:
		_virtual_seconds_per_real_second = virtual_seconds_per_real_second

func set_presentation_paused(paused: bool) -> void:
	_presentation_paused = paused
	_visual_state = "pausada" if paused and _has_visual_playback() else "pendente" if _has_visual_playback() else "ociosa"
	_emit_visual_state()

func get_visual_playback_diagnostics() -> Dictionary:
	return {"state": _visual_state, "pending_actions": _visual_queue.size() + (1 if not _current_visual.is_empty() else 0),
		"pending_virtual_microseconds": _pending_virtual_microseconds(),
		"authoritative_position": Vector2(_external_target.x, _external_target.z),
		"visual_position": Vector2(_reference.x, _reference.z), "speed_multiplier": _presentation_speed,
		"paused": _presentation_paused}

func _process_authoritative_playback(delta: float) -> void:
	if _presentation_paused:
		_visual_speed = 0.0
		return
	if _current_visual.is_empty() and not _visual_queue.is_empty():
		_current_visual = _visual_queue.pop_front()
		_visual_elapsed = 0.0
		_external_action = str(_current_visual.action)
		_state = "reprodução visual: %s" % _external_action
		_visual_state = "reproduzindo"
		if _external_action == "approach" and not _current_visual.path.is_empty():
			_update_animation(&"Walk", 1.0)
		else:
			var clip := StringName(str(_current_visual.animation))
			if _animation != null and _animation.has_method("play_visual_animation"):
				_animation.call("play_visual_animation", clip, true, 1.0)
		_emit_visual_state()
	if _current_visual.is_empty():
		_visual_speed = 0.0
		return
	if _external_action == "approach" and not _current_visual.path.is_empty():
		_advance_visual_path(delta)
		if not _current_visual.is_empty():
			return
	else:
		_visual_elapsed += delta
		var duration_us := int(_current_visual.get("duration_us", 0))
		var duration := (float(duration_us) / 1000000.0 /
			(_virtual_seconds_per_real_second * _presentation_speed)) if duration_us > 0 else (
			4.0 if _external_action == "rest" else 1.0 if _external_action in ["observe", "wait"] else 1.5)
		if _visual_elapsed < duration:
			return
	_finish_visual_action()

func _advance_visual_path(delta: float) -> void:
	var path: Array = _current_visual.path
	if path.is_empty():
		_finish_visual_action()
		return
	var segment: Dictionary = path[0]
	var endpoint: Vector3 = segment.to
	var remaining := Vector2(endpoint.x - _reference.x, endpoint.z - _reference.z)
	var distance := remaining.length()
	if distance <= 0.025:
		_reference = endpoint
		path.pop_front()
		_current_visual.path = path
		if path.is_empty():
			_finish_visual_action()
		return
	var direction := remaining / distance
	_set_external_direction(direction)
	var factor := (_terrain.global_basis * Vector3(direction.x, 0.0, direction.y)).length()
	var desired_speed := live_presentation_speed_mps * _presentation_speed
	var braking_speed := sqrt(maxf(0.0, 2.0 * 0.9 * distance))
	var target_speed := minf(desired_speed, braking_speed)
	_visual_speed = move_toward(_visual_speed, target_speed, 0.9 * delta)
	var step := minf(distance, _visual_speed * delta / maxf(factor, 0.0001))
	var next := Vector3(_reference.x + direction.x * step, 0.0, _reference.z + direction.y * step)
	if not _segment_is_walkable(_reference, next):
		_visual_state = "trajetória interrompida: trecho deixou de ser caminhável"
		_current_visual.clear()
		_visual_speed = 0.0
		_update_animation(&"Idle", 1.0)
		_emit_visual_state()
		return
	_reference = next
	_update_animation(&"Walk", clampf(_visual_speed / maxf(live_presentation_speed_mps, 0.01), 0.1, max_animation_playback_multiplier))

func _finish_visual_action() -> void:
	_current_visual.clear()
	_visual_speed = 0.0
	_external_action = ""
	_update_animation(&"Idle", 1.0)
	if _visual_queue.is_empty():
		_desired_yaw = _external_yaw
	_visual_state = "pendente" if not _visual_queue.is_empty() else "concluída"
	_state = "apresentação concluída" if _visual_queue.is_empty() else "aguardando próxima ação visual"
	_emit_visual_state()

func _visual_queue_tail() -> Vector3:
	for index in range(_visual_queue.size() - 1, -1, -1):
		var queued_path: Array = _visual_queue[index].path
		if not queued_path.is_empty():
			return queued_path.back().to
	if not _current_visual.is_empty():
		var current_path: Array = _current_visual.path
		if not current_path.is_empty():
			return current_path.back().to
	return _reference

func _has_visual_playback() -> bool:
	return not _current_visual.is_empty() or not _visual_queue.is_empty()

func _pending_virtual_microseconds() -> int:
	var total := int(_current_visual.get("duration_us", 0)) if not _current_visual.is_empty() else 0
	for action in _visual_queue:
		total += int(action.get("duration_us", 0))
	return total

func _set_external_direction(direction: Vector2) -> void:
	var world_direction: Vector3 = (_terrain.global_basis * Vector3(direction.x, 0.0, direction.y)).normalized()
	var parent_node := get_parent() as Node3D
	var parent_direction: Vector3 = (parent_node.global_basis.inverse() * world_direction).normalized()
	_desired_yaw = atan2(parent_direction.x, parent_direction.z)

func _emit_visual_state() -> void:
	visual_playback_changed.emit(_visual_state, _visual_queue.size() + (1 if not _current_visual.is_empty() else 0))

func set_authoritative_action(action: String, animation_name: StringName, looping: bool = false) -> bool:
	if not _external_authority:
		return false
	if action == "collapse":
		_visual_queue.clear()
		_current_visual.clear()
		_visual_speed = 0.0
		_visual_state = "interrompida por colapso"
	_external_action = action
	_state = "ação autoritativa: %s" % action
	_visual_speed = 0.0
	if action == "approach":
		_update_animation(&"Idle", 1.0)
		return true
	if _animation != null and _animation.has_method("play_visual_animation"):
		return bool(_animation.call("play_visual_animation", animation_name, looping, 1.0))
	return false

func set_authoritative_action_result(status: String) -> void:
	if not _external_authority:
		return
	if status == "rejected" or status == "failed":
		_external_action = ""
		_visual_speed = 0.0
		_state = "ação autoritativa %s; representação neutra" % status
		_update_animation(&"Idle", 1.0)

func complete_authoritative_action(action: String, status: String) -> void:
	if not _external_authority or status != "succeeded":
		return
	if action in ["eat", "inspect"]:
		_external_action = ""
		_state = "ação %s concluída pelo backend" % action
		_update_animation(&"Idle", 1.0)
	elif action == "approach" and _reference.distance_to(_external_target) <= 0.025:
		_external_action = ""
		_state = "ação approach concluída; estado visual reconciliado"
		_update_animation(&"Idle", 1.0)

func freeze_authoritative_visual() -> void:
	if not _external_authority:
		return
	_external_target = _reference
	_external_pose_active = false
	_external_action = ""
	_visual_speed = 0.0
	_state = "desconectado; pose visual congelada até novo snapshot"
	_update_animation(&"Idle", 1.0)

func get_diagnostics() -> Dictionary:
	var local := _terrain.to_local(_tilt.global_position) if _terrain != null and _tilt != null else Vector3.ZERO
	return {
		"estado": _state, "animacao": String(_animation.get_current_animation()) if _animation != null and _animation.has_method("get_current_animation") else "indisponível",
		"velocidade_mps": _visual_speed if _authorized or _external_authority else 0.0,
		"velocidade_comandada": _commanded_speed if _authorized else 0.0,
		"velocidade_visual": _visual_speed if _authorized or _external_authority else 0.0,
		"playback_multiplier": _animation_playback_multiplier(), "posicao_local": Vector2(local.x, local.z),
		"alvo_local": Vector2(_external_target.x, _external_target.z) if _external_authority else Vector2(_target.x, _target.z),
		"fila_visual": get_visual_playback_diagnostics(),
		"altura": local.y, "inclinacao_graus": rad_to_deg(_surface_normal(_reference).angle_to(Vector3.UP)),
		"rejeicao": _last_rejection
	}

func _walkable(point: Vector3) -> bool:
	return bool(_terrain.call("is_walkable_at", point.x, point.z, max_slope_degrees))

func _segment_is_walkable(from: Vector3, to: Vector3) -> bool:
	var local_delta := Vector3(to.x - from.x, 0.0, to.z - from.z)
	var world_length := (_terrain.global_basis * local_delta).length()
	var count := maxi(1, ceili(world_length / sample_spacing_m))
	for index in range(count + 1):
		var point := from.lerp(to, float(index) / float(count))
		if not _walkable(point):
			return false
	return true

func _surface_normal(point: Vector3) -> Vector3:
	var dx := (float(_terrain.call("height_at", point.x + 0.25, point.z)) - float(_terrain.call("height_at", point.x - 0.25, point.z))) * 2.0
	var dz := (float(_terrain.call("height_at", point.x, point.z + 0.25)) - float(_terrain.call("height_at", point.x, point.z - 0.25))) * 2.0
	return Vector3(-dx, 1.0, -dz).normalized()

func _update_visual_position(immediate: bool = false, delta: float = 0.016) -> void:
	var point := Vector3(_reference.x, float(_terrain.call("height_at", _reference.x, _reference.z)), _reference.z)
	var target_world := _terrain.to_global(point)
	if not immediate:
		target_world.y = lerpf(global_position.y, target_world.y, 1.0 - exp(-height_smoothing * delta))
	global_position = target_world
	_update_tilt(maxf(get_process_delta_time(), 0.016))

func _update_tilt(delta: float) -> void:
	var normal := _surface_normal(_reference)
	var world_normal := (_terrain.global_basis.inverse().transposed() * normal).normalized()
	var local_normal := (global_basis.inverse() * world_normal).normalized()
	var normal_angle := local_normal.angle_to(Vector3.UP)
	if normal_angle > deg_to_rad(max_body_tilt_degrees):
		local_normal = Vector3.UP.slerp(local_normal, deg_to_rad(max_body_tilt_degrees) / normal_angle).normalized()
	var model_forward := Vector3.FORWARD
	var forward := model_forward - local_normal * model_forward.dot(local_normal)
	var z_axis := -forward.normalized()
	var x_axis := local_normal.cross(z_axis).normalized()
	var desired := Basis(x_axis, local_normal, z_axis).orthonormalized()
	_tilt.basis = _tilt.basis.slerp(desired, 1.0 - exp(-tilt_smoothing * delta))

func _update_locomotion() -> void:
	_state = "correndo" if _commanded_speed > walk_speed_mps * 1.35 else "caminhando"
	var is_running := _state == "correndo"
	_update_animation(&"Gallop" if is_running else &"Walk", _animation_playback_multiplier())

func _animation_playback_multiplier() -> float:
	var speed := _visual_speed if _external_authority else _commanded_speed
	if speed <= 0.0:
		return 0.0
	var reference_speed := run_speed_mps if speed > walk_speed_mps * 1.35 else walk_speed_mps
	return clampf(speed / maxf(reference_speed, 0.01), 0.1, max_animation_playback_multiplier)

func _update_animation(name: StringName, speed: float) -> void:
	if _animation != null and _animation.has_method("set_locomotion"):
		if not bool(_animation.call("set_locomotion", name, speed)) and name != &"Idle":
			_animation.call("set_locomotion", &"Idle", 1.0)

func _on_visual_animation_finished(animation_name: StringName) -> void:
	if not _external_authority or _external_action not in ["inspect", "eat"]:
		return
	if _animation != null and _animation.has_method("get_current_animation") and _animation.call("get_current_animation") == animation_name:
		_state = "animação %s terminou; resultado continua sob autoridade do backend" % _external_action
		_update_animation(&"Idle", 1.0)

