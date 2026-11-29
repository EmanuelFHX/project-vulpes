@tool
extends Node3D
class_name WalkableRegion3D

## Polygon footprint in world coordinates; it constrains Python movement after export.
@export var region_id: String = "walkable-01"
@export var vertices_xz: PackedVector2Array = PackedVector2Array([
	Vector2(-10, -10), Vector2(10, -10), Vector2(10, 10), Vector2(-10, 10)
])

func _enter_tree() -> void:
	add_to_group("raposa_walkable_regions")
