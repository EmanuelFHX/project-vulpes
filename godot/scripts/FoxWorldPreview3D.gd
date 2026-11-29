extends Node3D
class_name FoxWorldPreview3D

@export var world_path: NodePath = NodePath("World")
@export var fox_path: NodePath = NodePath("FoxVisual3D")
@export var camera_path: NodePath = NodePath("PreviewCamera")

var _fox: Node3D
var _camera: Camera3D
var _fps_label: Label
var _fps_timer := 0.0

func _ready() -> void:
	await get_tree().physics_frame
	_fox = get_node_or_null(fox_path) as Node3D
	_camera = get_node_or_null(camera_path) as Camera3D
	if _fox == null or _camera == null:
		push_error("Prévia requer FoxVisual3D e PreviewCamera.")
		return
	_camera.make_current()
	var spawn := _find_spawn()
	if spawn != null:
		_fox.global_transform = spawn.global_transform
		_fox.global_position.y = _find_ground_height(spawn.global_position) + 0.015
	else:
		push_warning("Marcador FoxSpawn não encontrado; usando posição inicial da cena.")
	_position_camera()
	var world := get_node_or_null(world_path)
	var atmosphere := world.find_child("DirectionalLight3D", true, false) as DayNightPreview3D if world != null else null
	if atmosphere != null and atmosphere.has_method("set_day_fraction"):
		atmosphere.call("set_day_fraction", 0.5)
	_build_fps_label()

func _process(delta: float) -> void:
	_fps_timer += delta
	if _fps_timer >= 0.5 and _fps_label != null:
		_fps_label.text = "FPS: %d" % Engine.get_frames_per_second()
		_fps_timer = 0.0

func _find_spawn() -> Node3D:
	var root := get_node_or_null(world_path)
	return root.find_child("FoxSpawn", true, false) as Node3D if root != null else null

func _find_ground_height(origin: Vector3) -> float:
	var query := PhysicsRayQueryParameters3D.create(origin + Vector3.UP * 3.0, origin - Vector3.UP * 30.0)
	query.collision_mask = 4
	query.collide_with_areas = false
	var hit := get_world_3d().direct_space_state.intersect_ray(query)
	return float(hit.position.y) if not hit.is_empty() else origin.y - 1.2

func _position_camera() -> void:
	_camera.global_position = _fox.global_position + Vector3(1.0, 2.6, 2.0)
	_camera.look_at(_fox.global_position + Vector3(0, 0.3, 0), Vector3.UP)

func _build_fps_label() -> void:
	var layer := CanvasLayer.new()
	layer.name = "PreviewStatus"
	add_child(layer)
	_fps_label = Label.new()
	_fps_label.position = Vector2(12, 38)
	layer.add_child(_fps_label)
