@tool
extends StaticBody3D
class_name SimulationObstacle3D

@export var obstacle_id: String = "obstacle-01"
@export_range(0.1, 100.0, 0.05) var navigation_radius_m: float = 0.7
@export var blocks_vision: bool = false

func _enter_tree() -> void:
	add_to_group("raposa_navigation_obstacles")
