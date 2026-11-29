@tool
extends "res://scripts/World3DAuthoring.gd"

## Reuses the existing JSON authoring contract while deriving walkability from
## the procedural terrain's slope and visual water exclusion zones.
func _terrain_sample(space: PhysicsDirectSpaceState3D, x: float, z: float) -> Dictionary:
	var terrain := get_node_or_null("Terrain/TerrainMesh")
	if terrain != null and terrain.has_method("is_walkable_at"):
		var local_point: Vector3 = terrain.to_local(Vector3(x, 0.0, z))
		return {
			"height": float(terrain.call("height_at", local_point.x, local_point.z)),
			"walkable": bool(terrain.call("is_walkable_at", local_point.x, local_point.z, max_slope_degrees)),
		}
	return super._terrain_sample(space, x, z)
