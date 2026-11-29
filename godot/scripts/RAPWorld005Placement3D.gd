@tool
extends Node3D

## Places the seven art-only structures against the existing generated heightfield.
## This script does not alter terrain, water, walkability, or vegetation.
func _ready() -> void:
	var terrain := get_node_or_null("../WorldGeography3D/Terrain/TerrainMesh")
	if terrain == null or not terrain.has_method("height_at"):
		return
	for item in get_children():
		if not item is Node3D:
			continue
		var pos: Vector3 = item.position
		pos.y = float(terrain.call("height_at", pos.x, pos.z)) + 0.1
		item.position = pos
		item.set_meta("rap_world_005_grounded_to_heightfield", true)
