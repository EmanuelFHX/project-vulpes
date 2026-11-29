@tool
extends Node3D
class_name VegetationGallery3D

const CATEGORY_ORDER := ["trees", "bushes", "grass", "ferns", "mushrooms", "rocks", "logs", "flowers"]
const COLUMNS := 12
const CELL_SIZE := 7.0

@export_tool_button("Reconstruir exposição da biblioteca") var rebuild_button: Callable = rebuild_gallery

func _ready() -> void:
	if get_node_or_null("GeneratedGallery") == null:
		var generated := Node3D.new()
		generated.name = "GeneratedGallery"
		add_child(generated)
	if get_node("GeneratedGallery").get_child_count() == 0:
		call_deferred("rebuild_gallery")

func rebuild_gallery() -> void:
	var generated := get_node_or_null("GeneratedGallery")
	if generated == null:
		generated = Node3D.new()
		generated.name = "GeneratedGallery"
		add_child(generated)
	for child in generated.get_children():
		generated.remove_child(child)
		child.free()

	var group_start_z := -48.0
	for category in CATEGORY_ORDER:
		var paths := _scene_paths_for(category)
		var title := Label3D.new()
		title.name = "%sTitle" % category.capitalize()
		title.text = "%s (%d)" % [category.capitalize(), paths.size()]
		title.position = Vector3(-CELL_SIZE * (COLUMNS - 1) * 0.5, 0.65, group_start_z)
		title.font_size = 40
		title.pixel_size = 0.01
		title.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		generated.add_child(title)
		var group_rows := maxi(1, ceili(float(paths.size()) / float(COLUMNS)))
		for index in paths.size():
			var packed := load(paths[index]) as PackedScene
			if packed == null:
				push_warning("Vegetation gallery could not load %s" % paths[index])
				continue
			var item := packed.instantiate() as Node3D
			var column := index % COLUMNS
			var row := index / COLUMNS
			var x := (float(column) - float(COLUMNS - 1) * 0.5) * CELL_SIZE
			var z := group_start_z + 4.0 + float(row) * CELL_SIZE
			item.position = Vector3(x, 0.0, z)
			generated.add_child(item)
			_add_nameplate(generated, item.name, item.position + Vector3(0.0, 0.1, 1.6))
			_add_scale_reference(generated, "Scale_%s" % item.name, item.position + Vector3(2.1, 0.0, 0.0))
		group_start_z += (group_rows + 1.0) * CELL_SIZE
	print("Vegetation gallery: %d models shown." % _total_scene_count())

func _scene_paths_for(category: String) -> PackedStringArray:
	var folder := "res://scenes/natures/library/%s" % category
	var directory := DirAccess.open(folder)
	var paths := PackedStringArray()
	if directory == null:
		return paths
	for filename in directory.get_files():
		if filename.to_lower().ends_with(".tscn"):
			paths.append(folder.path_join(filename))
	paths.sort()
	return paths

func _total_scene_count() -> int:
	var total := 0
	for category in CATEGORY_ORDER:
		total += _scene_paths_for(category).size()
	return total

func _add_nameplate(parent: Node, label_name: String, at: Vector3) -> void:
	var label := Label3D.new()
	label.name = "Name_%s" % label_name
	label.text = label_name
	label.position = at
	label.font_size = 24
	label.pixel_size = 0.008
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	label.modulate = Color("26382B")
	parent.add_child(label)

func _add_scale_reference(parent: Node, label_name: String, at: Vector3) -> void:
	var reference := MeshInstance3D.new()
	reference.name = label_name
	var pole := CylinderMesh.new()
	pole.top_radius = 0.025
	pole.bottom_radius = 0.025
	pole.height = 1.0
	reference.mesh = pole
	reference.position = at + Vector3(0.0, 0.5, 0.0)
	var material := StandardMaterial3D.new()
	material.albedo_color = Color("D1C6A7")
	material.shading_mode = BaseMaterial3D.SHADING_MODE_PER_PIXEL
	reference.material_override = material
	parent.add_child(reference)
