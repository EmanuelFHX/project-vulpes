@tool
extends Node3D

const CURRENT_SCENES := {
	"cave": "res://scenes/natures/structures/caves/cave.tscn",
	"burrow": "res://scenes/natures/structures/burrows/burrow.tscn",
	"hollow_log": "res://scenes/natures/structures/hollow_logs/hollow_log.tscn",
	"rock_shelter": "res://scenes/natures/structures/rock_shelters/rock_shelter.tscn",
}
const ARCHIVE_SCENES := {
	"cave": "res://scenes/natures/structures/procedural_archive/cave_procedural.tscn",
	"burrow": "res://scenes/natures/structures/procedural_archive/burrow_procedural.tscn",
	"hollow_log": "res://scenes/natures/structures/procedural_archive/hollow_log_procedural.tscn",
	"rock_shelter": "res://scenes/natures/structures/procedural_archive/rock_shelter_procedural.tscn",
}
const ROCK_ASSETS := [
	"res://assets/external/natural_structures/imported/quaternius/Rock_Medium_1.gltf",
	"res://assets/external/natural_structures/imported/quaternius/Rock_Medium_2.gltf",
	"res://assets/external/natural_structures/imported/quaternius/Rock_Medium_3.gltf",
]
const CAVE_ASSET := "res://assets/external/natural_structures/imported/cave_entrance.glb"
const ROWS := [
	{"kind": "cave", "label": "Caverna principal", "z": -14.0},
	{"kind": "burrow", "label": "Tocas naturais · variantes", "z": -4.0},
	{"kind": "hollow_log", "label": "Troncos ocos · variantes", "z": 6.0},
	{"kind": "rock_shelter", "label": "Abrigos rochosos · variantes", "z": 16.0},
]

func _ready() -> void:
	if Engine.is_editor_hint() and get_node_or_null("GalleryContents") != null:
		return
	_build_gallery()


func _build_gallery() -> void:
	# Gallery-only neutral lighting for material inspection; world lighting is untouched.
	if get_node_or_null("GalleryLighting") == null:
		var lighting := Node3D.new()
		lighting.name = "GalleryLighting"
		add_child(lighting)
		_set_owner(lighting)
		var key := DirectionalLight3D.new()
		key.name = "NeutralKeyLight"
		key.rotation_degrees = Vector3(-48.0, -32.0, 0.0)
		key.light_energy = 1.35
		key.shadow_enabled = true
		lighting.add_child(key)
		_set_owner(key)
		var fill := WorldEnvironment.new()
		fill.name = "GalleryEnvironment"
		var environment := Environment.new()
		environment.background_mode = Environment.BG_SKY
		environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
		environment.ambient_light_color = Color("b8b7ad")
		environment.ambient_light_energy = 0.65
		fill.environment = environment
		lighting.add_child(fill)
		_set_owner(fill)
	var content := get_node_or_null("GalleryContents") as Node3D
	if content == null:
		content = Node3D.new()
		content.name = "GalleryContents"
		add_child(content)
		_set_owner(content)
	for child in content.get_children():
		content.remove_child(child)
		child.free()
	for row in ROWS:
		_add_structure_pair(content, row)
	_add_external_asset_shelf(content)
	_add_fox_scale_key(content)


func _add_structure_pair(parent: Node3D, row: Dictionary) -> void:
	var kind := String(row.kind)
	var label := String(row.label)
	var z := float(row.z)
	for side in 2:
		var x := -6.0 if side == 0 else 6.0
		var platform := _platform(label.replace(" ", "_") + ("_procedural" if side == 0 else "_external"), Vector3(x, -0.16, z), Color("4b4e4a" if side == 0 else "55584d"))
		parent.add_child(platform)
		_set_owner(platform)
		var path := String(ARCHIVE_SCENES[kind]) if side == 0 else String(CURRENT_SCENES[kind])
		var packed := load(path) as PackedScene
		if packed == null:
			push_warning("Gallery could not load " + path)
			continue
		var item := packed.instantiate() as Node3D
		item.name = "%s_%s" % [kind, "ProceduralArchive" if side == 0 else "ExternalAssetComposition"]
		if item.get("variant") != null and kind != "cave":
			item.set("variant", 1 + int(side))
		item.position = Vector3(x, 0.0, z)
		parent.add_child(item)
		_set_owner(item)
		_add_label(parent, "%s\n%s" % [label, "Procedural 005B" if side == 0 else "Assets externos / biblioteca"], Vector3(x, 0.28, z - 3.8), 0.004)
		_add_scale_bar(parent, Vector3(x + 4.15, 0.0, z + 2.3))


func _add_external_asset_shelf(parent: Node3D) -> void:
	var z := 28.0
	_add_label(parent, "Assets adquiridos · medidas e materiais originais", Vector3(0.0, 0.55, z - 3.6), 0.005)
	var cave := (load(CAVE_ASSET) as PackedScene).instantiate() as Node3D
	cave.name = "OpenGameArt_CaveEntrance"
	cave.scale = Vector3.ONE * 0.45
	cave.position = Vector3(-6.0, -0.55, z)
	parent.add_child(cave)
	_set_owner(cave)
	_add_label(parent, "Cave Entrance · CC0", Vector3(-6.0, 0.2, z + 2.9), 0.004)
	for index in ROCK_ASSETS.size():
		var packed := load(ROCK_ASSETS[index]) as PackedScene
		if packed == null:
			continue
		var rock := packed.instantiate() as Node3D
		rock.name = "Quaternius_Rock_%d" % (index + 1)
		rock.position = Vector3(-1.0 + float(index) * 5.0, 0.0, z)
		rock.scale = Vector3.ONE * 0.72
		parent.add_child(rock)
		_set_owner(rock)
		_add_label(parent, "Rock Medium %d · CC0" % (index + 1), Vector3(rock.position.x, 0.2, z + 2.6), 0.004)
	_add_scale_bar(parent, Vector3(7.5, 0.0, z + 1.8))


func _add_fox_scale_key(parent: Node3D) -> void:
	var fox := MeshInstance3D.new()
	fox.name = "FoxScaleReference_0_65m"
	var capsule := CapsuleMesh.new()
	capsule.radius = 0.19
	capsule.height = 0.65
	fox.mesh = capsule
	var material := StandardMaterial3D.new()
	material.albedo_color = Color("bd7044")
	material.roughness = 1.0
	fox.material_override = material
	fox.position = Vector3(10.0, 0.325, 28.0)
	parent.add_child(fox)
	_set_owner(fox)
	_add_label(parent, "Escala: raposa 0,65 m", fox.position + Vector3(0.0, 0.75, 0.0), 0.004)


func _platform(label: String, at: Vector3, color: Color) -> MeshInstance3D:
	var pad := MeshInstance3D.new()
	pad.name = "Pad_%s" % label
	var plane := BoxMesh.new()
	plane.size = Vector3(10.5, 0.22, 8.0)
	pad.mesh = plane
	pad.position = at
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.roughness = 1.0
	pad.material_override = material
	return pad


func _add_label(parent: Node, text_value: String, at: Vector3, pixel_size: float) -> void:
	var label := Label3D.new()
	label.name = "Label_%d" % parent.get_child_count()
	label.text = text_value
	label.position = at
	label.font_size = 36
	label.pixel_size = pixel_size
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	label.modulate = Color("f1eadb")
	parent.add_child(label)
	_set_owner(label)


func _add_scale_bar(parent: Node, at: Vector3) -> void:
	var bar := MeshInstance3D.new()
	bar.name = "ScaleBar_%d" % parent.get_child_count()
	var box := BoxMesh.new()
	box.size = Vector3(0.045, 1.0, 0.045)
	bar.mesh = box
	bar.position = at + Vector3.UP * 0.5
	var material := StandardMaterial3D.new()
	material.albedo_color = Color("e4d5a9")
	bar.material_override = material
	parent.add_child(bar)
	_set_owner(bar)
	_add_label(parent, "1 m", at + Vector3(0.0, 1.1, 0.0), 0.0035)


func _set_owner(node: Node) -> void:
	if owner != null:
		node.owner = owner
	for child in node.get_children():
		_set_owner(child)
