@tool
extends Node3D

@export var show_sector_grid: bool = false:
	set(value):
		show_sector_grid = value
		_rebuild()
@export var show_sector_labels: bool = true:
	set(value):
		show_sector_labels = value
		_rebuild()
@export_range(-10.0, 100.0, 0.5) var overlay_height_m: float = 39.0:
	set(value):
		overlay_height_m = value
		_rebuild()

func _ready() -> void:
	_rebuild()

func _rebuild() -> void:
	if not is_inside_tree():
		return
	for child in get_children():
		remove_child(child)
		child.free()
	if not show_sector_grid:
		return
	var lines := ImmediateMesh.new()
	lines.surface_begin(Mesh.PRIMITIVE_LINES)
	var grid_material := StandardMaterial3D.new()
	grid_material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	grid_material.albedo_color = Color(0.95, 0.85, 0.35, 0.85)
	grid_material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	for segment in range(6):
		var coordinate := -125.0 + 50.0 * float(segment)
		lines.surface_add_vertex(Vector3(coordinate, overlay_height_m, -125.0))
		lines.surface_add_vertex(Vector3(coordinate, overlay_height_m, 125.0))
		lines.surface_add_vertex(Vector3(-125.0, overlay_height_m, coordinate))
		lines.surface_add_vertex(Vector3(125.0, overlay_height_m, coordinate))
	lines.surface_end()
	var line_instance := MeshInstance3D.new()
	line_instance.name = "SectorGridLines"
	line_instance.mesh = lines
	line_instance.material_override = grid_material
	add_child(line_instance)
	line_instance.owner = get_tree().edited_scene_root if Engine.is_editor_hint() else null
	if not show_sector_labels:
		return
	for row in range(5):
		for column in range(5):
			var label := Label3D.new()
			label.name = "Sector_%s%d" % [String.chr(65 + column), row + 1]
			label.text = "%s%d" % [String.chr(65 + column), row + 1]
			label.position = Vector3(-100.0 + column * 50.0, overlay_height_m + 0.2, -100.0 + row * 50.0)
			label.font_size = 48
			label.pixel_size = 0.012
			label.modulate = Color(1.0, 0.92, 0.58, 0.95)
			label.no_depth_test = true
			add_child(label)
			label.owner = get_tree().edited_scene_root if Engine.is_editor_hint() else null

