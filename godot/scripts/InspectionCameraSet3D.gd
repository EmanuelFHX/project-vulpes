extends Node3D

## Runtime-only inspection cameras for art review: 1 aerial, 2 panorama, 3 fox eye.
@export var aerial_camera_path: NodePath = NodePath("AerialCamera")
@export var panorama_camera_path: NodePath = NodePath("InspectionCamera")
@export var fox_eye_camera_path: NodePath = NodePath("FoxEyeCamera")
@export_range(1.0, 2.5, 0.05) var fox_eye_height_m := 1.65
@export var fox_eye_target := Vector3(12.0, 5.0, -25.0)

var _cameras: Array[Camera3D] = []

func _ready() -> void:
	var aerial := get_node_or_null(aerial_camera_path) as Camera3D
	var panorama := get_node_or_null(panorama_camera_path) as Camera3D
	var fox_eye := get_node_or_null(fox_eye_camera_path) as Camera3D
	if aerial != null:
		aerial.look_at(Vector3(0.0, 5.0, 0.0), Vector3.UP)
		_cameras.append(aerial)
	if panorama != null:
		_cameras.append(panorama)
	if fox_eye != null:
		var terrain := get_node_or_null("../Terrain/TerrainMesh")
		var eye_position := fox_eye.position
		if terrain != null and terrain.has_method("height_at"):
			eye_position.y = float(terrain.call("height_at", eye_position.x, eye_position.z)) + fox_eye_height_m
			fox_eye_target.y = float(terrain.call("height_at", fox_eye_target.x, fox_eye_target.z)) + 4.0
		fox_eye.position = eye_position
		fox_eye.look_at(fox_eye_target, Vector3.UP)
		_cameras.append(fox_eye)
	if panorama != null:
		panorama.make_current()

func _unhandled_input(event: InputEvent) -> void:
	if Engine.is_editor_hint() or not event is InputEventKey or not event.pressed or event.echo:
		return
	var view_index := -1
	match event.keycode:
		KEY_1: view_index = 0
		KEY_2: view_index = 1
		KEY_3: view_index = 2
	if view_index >= 0 and view_index < _cameras.size():
		_cameras[view_index].make_current()
