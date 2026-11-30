@tool
extends Node3D
class_name VegetationAsset3D

enum Category { TREES, BUSHES, GRASS, FERNS, MUSHROOMS, ROCKS, LOGS, FLOWERS }

@export_category("Biblioteca")
@export var asset_id := ""
@export var category: Category = Category.TREES
@export var painter_eligible := true

@export_category("Distribuição futura")
@export_range(0.05, 8.0, 0.05) var scale_min := 0.8
@export_range(0.05, 8.0, 0.05) var scale_max := 1.2
@export_range(0.0, 60.0, 1.0) var maximum_ground_slope_degrees := 25.0
@export_range(0.0, 30.0, 0.1) var minimum_spacing_m := 4.0
@export var random_yaw := true

@export_category("Apresentação")
@export var cast_shadows := true:
	set(value):
		cast_shadows = value
		_apply_shadow_setting()

@export_category("Colisão visual opcional")
@export var create_simple_collision := false:
	set(value):
		create_simple_collision = value
		_refresh_collision()
@export_range(0.05, 5.0, 0.05) var collision_radius_m := 0.25
@export_range(0.1, 20.0, 0.1) var collision_height_m := 1.5

var _collision_body: StaticBody3D

func _ready() -> void:
	_apply_shadow_setting()
	_refresh_collision()

func _apply_shadow_setting() -> void:
	if not is_inside_tree():
		return
	var shadow_mode := GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cast_shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for node in find_children("*", "GeometryInstance3D", true, false):
		(node as GeometryInstance3D).cast_shadow = shadow_mode

func _refresh_collision() -> void:
	if not is_inside_tree():
		return
	if is_instance_valid(_collision_body):
		_collision_body.queue_free()
		_collision_body = null
	if not create_simple_collision:
		return
	_collision_body = StaticBody3D.new()
	_collision_body.name = "OptionalVisualCollision"
	# Layer zero keeps this optional authoring aid out of simulation queries.
	_collision_body.collision_layer = 0
	_collision_body.collision_mask = 0
	var shape_node := CollisionShape3D.new()
	var shape := CylinderShape3D.new()
	shape.radius = collision_radius_m
	shape.height = collision_height_m
	shape_node.shape = shape
	shape_node.position.y = collision_height_m * 0.5
	_collision_body.add_child(shape_node)
	add_child(_collision_body)
	if Engine.is_editor_hint():
		_collision_body.owner = get_tree().edited_scene_root
		shape_node.owner = get_tree().edited_scene_root
