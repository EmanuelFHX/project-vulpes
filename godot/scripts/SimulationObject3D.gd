@tool
extends Node3D
class_name SimulationObject3D

enum DisplayShape { GENERIC, WATER, FOOD, TREE, ROCK, SHELTER }

@export var object_id: String = "object-01"
@export var semantic_kind: String = "object"
@export var simulation_enabled: bool = true
@export var appearance: String = "Objeto observável."
@export var usable_actions: PackedStringArray = []
@export var collision_radius_m: float = 0.0
@export var blocks_movement: bool = false
@export var blocks_vision: bool = false
@export_enum("none", "water", "food") var resource_type: String = "none"
@export var resource_quantity: float = 0.0
@export var display_shape: DisplayShape = DisplayShape.GENERIC
@export var visual_color: Color = Color("a66c3d")

func _enter_tree() -> void:
	add_to_group("raposa_simulation_objects")

func _ready() -> void:
	if get_child_count() == 0:
		_build_preview()

func _build_preview() -> void:
	var mesh_instance := MeshInstance3D.new()
	var mesh: Mesh
	var material := StandardMaterial3D.new()
	material.albedo_color = visual_color
	material.roughness = 0.85
	match display_shape:
		DisplayShape.WATER:
			var water_mesh := CylinderMesh.new()
			water_mesh.top_radius = 0.65
			water_mesh.bottom_radius = 0.72
			water_mesh.height = 0.24
			mesh = water_mesh
			material.albedo_color = Color("4b9dc2")
		DisplayShape.FOOD:
			var food_mesh := SphereMesh.new()
			food_mesh.radius = 0.38
			food_mesh.height = 0.7
			mesh = food_mesh
			material.albedo_color = Color("b44d39")
		DisplayShape.TREE:
			var tree_mesh := CylinderMesh.new()
			tree_mesh.top_radius = 0.12
			tree_mesh.bottom_radius = 0.2
			tree_mesh.height = 2.6
			mesh = tree_mesh
			mesh_instance.position.y = 1.3
			material.albedo_color = Color("507443")
		DisplayShape.ROCK:
			var rock_mesh := SphereMesh.new()
			rock_mesh.radius = 0.55
			rock_mesh.height = 0.75
			mesh = rock_mesh
			material.albedo_color = Color("77766f")
		DisplayShape.SHELTER:
			var shelter_mesh := BoxMesh.new()
			shelter_mesh.size = Vector3(2.4, 1.7, 2.0)
			mesh = shelter_mesh
			mesh_instance.position.y = 0.85
			material.albedo_color = Color("755638")
		_:
			var generic_mesh := SphereMesh.new()
			generic_mesh.radius = 0.4
			generic_mesh.height = 0.8
			mesh = generic_mesh
	mesh_instance.mesh = mesh
	mesh_instance.material_override = material
	mesh_instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	add_child(mesh_instance)
	mesh_instance.owner = get_tree().edited_scene_root if Engine.is_editor_hint() else null
