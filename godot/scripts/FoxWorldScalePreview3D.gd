extends Node3D
class_name FoxWorldScalePreview3D

const SCALE_FACTORS := {"Plane_005": 0.50, "Cylinder_018": 3.0, "Cube": 2.25}
const LOCATIONS := {
	"Clareira": Vector2(0.0, 0.0),
	"Floresta": Vector2(-48.0, 0.0),
	"Rio": Vector2(61.0, 0.0),
	"Caverna": Vector2(-80.0, -68.0),
	"Arbustos": Vector2(-42.0, -4.0),
}
const CAMERA_NAMES := ["Orbital", "Terceira pessoa", "Nível da raposa", "Lateral", "Aérea"]

@export var movement_path := NodePath("MovementRoot")
@export var camera_path := NodePath("PreviewCamera")
@export var world_path := NodePath("World")
@export_range(0.5, 5.0, 0.1) var third_person_height := 1.55
@export_range(1.5, 8.0, 0.1) var third_person_distance := 3.7
@export_range(0.15, 1.0, 0.05) var fox_level_height := 0.45
@export_range(1.5, 8.0, 0.1) var fox_level_distance := 2.4
@export_range(2.0, 12.0, 0.1) var lateral_distance := 3.8
@export_range(4.0, 30.0, 0.5) var aerial_height := 8.0

var _movement: FoxMovementController3D
var _camera: Camera3D
var _terrain: Node3D
var _diagnostic: Label
var _status: Label
var _location_picker: OptionButton
var _camera_picker: OptionButton
var _mode := 0
var _yaw := 0.55
var _pitch := 0.32
var _distance := 4.0
var _dragging := false
var _proposal_active := false
var _scale_batches: Array[Dictionary] = []

func _ready() -> void:
	_movement = get_node(movement_path) as FoxMovementController3D
	_camera = get_node(camera_path) as Camera3D
	_terrain = get_node(NodePath(String(world_path) + "/WorldGeography3D/Terrain/TerrainMesh")) as Node3D
	assert(_movement != null and _camera != null and _terrain != null, "Prévia 007D requer movimento, câmera e geografia")
	_prepare_scale_variants()
	_build_controls()
	_select_location(0)
	_camera.make_current()

func _process(delta: float) -> void:
	var diag := _movement.get_diagnostics()
	_diagnostic.text = "Estado: %s | clipe: %s\nVel. visual: %.2f m/s | playback: %.2f×\nPosição: %.1f, %.1f | altura %.2f m | inclinação %.1f°" % [diag.estado, diag.animacao, diag.velocidade_visual, diag.playback_multiplier, diag.posicao_local.x, diag.posicao_local.y, diag.altura, diag.inclinacao_graus]
	var target := _movement.global_position + Vector3.UP * 0.35
	var goal := _camera_goal()
	_camera.global_position = _camera.global_position.lerp(goal, 1.0 - exp(-3.5 * delta))
	_camera.look_at(target, Vector3.BACK if _mode == 4 else Vector3.UP)

func _prepare_scale_variants() -> void:
	for node in get_node(world_path).find_children("*", "MultiMeshInstance3D", true, false):
		var batch := node as MultiMeshInstance3D
		if batch.multimesh == null or batch.multimesh.mesh == null:
			continue
		var factor: float = SCALE_FACTORS.get(batch.multimesh.mesh.resource_name, 1.0)
		if is_equal_approx(factor, 1.0):
			continue
		batch.multimesh = batch.multimesh.duplicate(true) as MultiMesh
		var baseline: PackedFloat32Array = batch.multimesh.buffer
		var stride := 12 + (4 if batch.multimesh.use_colors else 0) + (4 if batch.multimesh.use_custom_data else 0)
		assert(baseline.size() >= batch.multimesh.instance_count * stride, "MultiMesh deve expor buffer de transform completo")
		var maximum_instance_scale := 0.0
		for index in range(batch.multimesh.instance_count):
			var base := index * stride
			var sx := Vector3(baseline[base], baseline[base + 1], baseline[base + 2]).length()
			var sy := Vector3(baseline[base + 3], baseline[base + 4], baseline[base + 5]).length()
			var sz := Vector3(baseline[base + 6], baseline[base + 7], baseline[base + 8]).length()
			maximum_instance_scale = maxf(maximum_instance_scale, maxf(sx, maxf(sy, sz)))
		var baseline_bounds := batch.multimesh.custom_aabb
		var growth := batch.multimesh.mesh.get_aabb().size.length() * maximum_instance_scale * maxf(factor - 1.0, 0.0) * 0.5
		var proposal_bounds := baseline_bounds.grow(growth) if growth > 0.0 and baseline_bounds.has_volume() else baseline_bounds
		_scale_batches.append({"multimesh": batch.multimesh, "factor": factor, "baseline": baseline, "stride": stride, "baseline_bounds": baseline_bounds, "proposal_bounds": proposal_bounds})

func _set_proposal(enabled: bool) -> void:
	if enabled == _proposal_active:
		return
	_proposal_active = enabled
	var changed := 0
	for entry in _scale_batches:
		var multimesh: MultiMesh = entry.multimesh
		var factor: float = entry.factor if enabled else 1.0
		var baseline: PackedFloat32Array = entry.baseline
		var stride: int = entry.stride
		multimesh.custom_aabb = entry.proposal_bounds if enabled else entry.baseline_bounds
		var buffer := baseline.duplicate()
		if enabled:
			for index in range(multimesh.instance_count):
				var base := index * stride
				for component in range(9):
					buffer[base + component] *= factor
		multimesh.buffer = buffer
		changed += multimesh.instance_count
	_status.text = ("Proposta experimental ativa" if enabled else "Escala atual restaurada") + " — %d peças de malha; centros e orientações preservados." % changed

func _build_controls() -> void:
	var layer := CanvasLayer.new()
	layer.layer = 10
	add_child(layer)
	var panel := PanelContainer.new()
	panel.position = Vector2(16, 72)
	panel.custom_minimum_size.x = 420.0
	layer.add_child(panel)
	var column := VBoxContainer.new()
	panel.add_child(column)
	var title := Label.new()
	title.text = "Raposa e escala ambiental — comparação experimental"
	column.add_child(title)
	var variants := HBoxContainer.new()
	column.add_child(variants)
	_add_button(variants, "Escala atual", func(): _set_proposal(false))
	_add_button(variants, "Proposta", func(): _set_proposal(true))
	_location_picker = OptionButton.new()
	for name in LOCATIONS:
		_location_picker.add_item(name)
	_location_picker.item_selected.connect(_select_location)
	column.add_child(_location_picker)
	var movement_row := HBoxContainer.new()
	column.add_child(movement_row)
	_add_button(movement_row, "Caminhar", _walk_forward)
	_add_button(movement_row, "Observar", func(): _movement.observe_direction(Vector2.RIGHT))
	_add_button(movement_row, "Parar", _movement.stop_movement)
	_camera_picker = OptionButton.new()
	for name in CAMERA_NAMES:
		_camera_picker.add_item(name)
	_camera_picker.item_selected.connect(_set_camera_mode)
	column.add_child(_camera_picker)
	var speed := HSlider.new()
	speed.min_value = 0.0
	speed.max_value = 1.5
	speed.step = 0.01
	speed.value = _movement.walk_speed_mps
	speed.value_changed.connect(_movement.set_visual_speed)
	column.add_child(speed)
	_diagnostic = Label.new()
	column.add_child(_diagnostic)
	_status = Label.new()
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(_status)
	var note := Label.new()
	note.text = "Mouse direito orbita; roda ajusta distância. Escalas são locais à prévia e não alteram a cena fonte."
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(note)

func _select_location(index: int) -> void:
	var names: Array = LOCATIONS.keys()
	if index < 0 or index >= names.size():
		return
	_location_picker.select(index)
	var point: Vector2 = LOCATIONS[names[index]]
	var placed := _movement.set_position_immediate(Vector3(point.x, 0.0, point.y))
	_status.text = "%s: raposa posicionada pelo sampler." % names[index] if placed else "%s fora da área caminhável; posição anterior preservada." % names[index]

func _set_camera_mode(index: int) -> void:
	_mode = clampi(index, 0, CAMERA_NAMES.size() - 1)
	_camera_picker.select(_mode)

func _walk_forward() -> void:
	var p: Vector3 = _terrain.to_local(_movement.global_position)
	var front := _movement.global_basis * Vector3.BACK
	var local_direction := (_terrain.global_basis.inverse() * front).normalized()
	_movement.set_visual_speed(maxf(_movement.get_diagnostics().velocidade_comandada, _movement.walk_speed_mps))
	var destination := p + Vector3(local_direction.x, 0.0, local_direction.z) * 4.0
	_status.text = "Caminhada autorizada." if _movement.set_authorized_target(destination) else "Trecho recusado pelo sampler; sem desvio automático."

func _camera_goal() -> Vector3:
	var back := _movement.global_basis * Vector3.BACK
	match _mode:
		1: return _movement.global_position + back * third_person_distance + Vector3.UP * third_person_height
		2: return _movement.global_position + back * fox_level_distance + Vector3.UP * fox_level_height
		3: return _movement.global_position + _movement.global_basis * Vector3.RIGHT * lateral_distance + Vector3.UP * 1.05
		4: return _movement.global_position + Vector3.UP * aerial_height
		_: return _movement.global_position + Vector3(sin(_yaw) * cos(_pitch), sin(_pitch), cos(_yaw) * cos(_pitch)) * _distance

func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_RIGHT:
			_dragging = event.pressed
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_UP:
			_distance = maxf(1.4, _distance - 0.35)
		elif event.pressed and event.button_index == MOUSE_BUTTON_WHEEL_DOWN:
			_distance = minf(16.0, _distance + 0.35)
	elif event is InputEventMouseMotion and _dragging and _mode == 0:
		_yaw -= event.relative.x * 0.006
		_pitch = clampf(_pitch + event.relative.y * 0.004, -0.1, 1.0)

func _add_button(parent: Node, text: String, callback: Callable) -> void:
	var button := Button.new()
	button.text = text
	button.pressed.connect(callback)
	parent.add_child(button)
