@tool
extends Node3D
class_name VegetationPreviewPatch3D

@export_node_path("MeshInstance3D") var terrain_path: NodePath = NodePath("../../Terrain/TerrainMesh")
@export_tool_button("Alinhar recursos ao relevo") var align_button: Callable = align_to_terrain

func _ready() -> void:
	call_deferred("align_to_terrain")

func align_to_terrain() -> void:
	var terrain := get_node_or_null(terrain_path)
	if terrain == null or not terrain.has_method("height_at"):
		return
	for child in get_children():
		var instance := child as Node3D
		var world_position: Vector3 = instance.global_position
		world_position.y = float(terrain.call("height_at", world_position.x, world_position.z))
		instance.global_position = world_position
