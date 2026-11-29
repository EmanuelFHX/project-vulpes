extends Node3D

## Runtime-only gallery views: 1 overview and 2 free inspection camera.
@export var overview_camera_path: NodePath = NodePath("OverviewCamera")
@export var inspection_camera_path: NodePath = NodePath("InspectionCamera")

func _ready() -> void:
	var overview := get_node_or_null(overview_camera_path) as Camera3D
	if overview != null:
		overview.look_at(Vector3(0.0, 0.0, 38.0))
	var inspection := get_node_or_null(inspection_camera_path) as Camera3D
	if inspection != null:
		inspection.make_current()

func _unhandled_input(event: InputEvent) -> void:
	if Engine.is_editor_hint() or not event is InputEventKey or not event.pressed or event.echo:
		return
	match event.keycode:
		KEY_1:
			var overview := get_node_or_null(overview_camera_path) as Camera3D
			if overview != null:
				overview.make_current()
		KEY_2:
			var inspection := get_node_or_null(inspection_camera_path) as Camera3D
			if inspection != null:
				inspection.make_current()
