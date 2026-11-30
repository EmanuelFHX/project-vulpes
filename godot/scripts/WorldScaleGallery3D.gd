extends Node3D
class_name WorldScaleGallery3D

const SAMPLES := [
	{"name":"Raposa", "path":"res://scenes/animals/FoxVisual3D.tscn", "factor":1.0, "height":0.577},
	{"name":"Grama alta · grass", "path":"res://scenes/natures/library/grass/grass.tscn", "factor":0.50},
	{"name":"Grama · grass_2", "path":"res://scenes/natures/library/grass/grass_2.tscn", "factor":0.55},
	{"name":"Grama curta", "path":"res://scenes/natures/library/grass/grass_short.tscn", "factor":0.86},
	{"name":"Planta · plant_3", "path":"res://scenes/natures/library/grass/plant_3.tscn", "factor":0.70},
	{"name":"Arbusto", "path":"res://scenes/natures/library/bushes/bush_1.tscn", "factor":1.0},
	{"name":"Arbusto com bagas", "path":"res://scenes/natures/library/bushes/bushberries_1.tscn", "factor":1.0},
	{"name":"Pinheiro adulto · amostra", "path":"res://scenes/natures/library/trees/pinetree_1.tscn", "factor":3.0},
	{"name":"Pinheiro · amostra", "path":"res://scenes/natures/library/trees/pinetree_2.tscn", "factor":2.25},
	{"name":"Bétula adulta · amostra", "path":"res://scenes/natures/library/trees/birchtree_1.tscn", "factor":2.25},
	{"name":"Árvore comum jovem", "path":"res://scenes/natures/library/trees/commontree_1.tscn", "factor":1.15},
	{"name":"Rocha", "path":"res://scenes/natures/library/rocks/rock_1.tscn", "factor":1.0},
	{"name":"Rocha musgosa", "path":"res://scenes/natures/library/rocks/rock_moss_1.tscn", "factor":1.0},
	{"name":"Tronco caído", "path":"res://scenes/natures/library/logs/woodlog.tscn", "factor":1.0},
	{"name":"Toco", "path":"res://scenes/natures/library/logs/treestump.tscn", "factor":1.0},
]

@export var row_spacing := 6.5
@export var model_column_spacing := 1.8

var _current_column: Node3D
var _proposal_column: Node3D
var _camera: Camera3D
var _framing: OptionButton

func _ready() -> void:
	_current_column = Node3D.new()
	_current_column.name = "EscalaAtual"
	add_child(_current_column)
	_proposal_column = Node3D.new()
	_proposal_column.name = "PropostaExperimental"
	add_child(_proposal_column)
	_build_floor()
	for index in range(SAMPLES.size()):
		_add_sample(SAMPLES[index], index)
	_build_controls()

func _add_sample(sample: Dictionary, index: int) -> void:
	var packed := load(sample.path) as PackedScene
	assert(packed != null, "Asset da galeria ausente: " + sample.path)
	var current := packed.instantiate() as Node3D
	var proposed := packed.instantiate() as Node3D
	_current_column.add_child(current)
	_proposal_column.add_child(proposed)
	var row := index / 5
	var column := index % 5
	var z := float(row) * row_spacing
	var center_x := (float(column) - 2.0) * 4.6
	current.position = Vector3(center_x - model_column_spacing * 0.5, 0.0, z)
	proposed.position = Vector3(center_x + model_column_spacing * 0.5, 0.0, z)
	var factor: float = sample.factor
	proposed.scale = Vector3.ONE * factor
	var current_bounds := _bounds(current)
	var proposed_bounds := _bounds(proposed)
	current.position.y = -current_bounds.position.y
	proposed.position.y = -proposed_bounds.position.y
	_add_label("ATUAL · " + String(sample.name) + "\n%.2f m" % current_bounds.size.y, current.position + Vector3(0.0, current_bounds.size.y + 0.22, 0.0))
	_add_label("PROPOSTA ×%.2f\n%.2f m" % [factor, proposed_bounds.size.y], proposed.position + Vector3(0.0, proposed_bounds.size.y + 0.22, 0.0))
	_add_ruler(current.position + Vector3(-0.65, 0.0, 0.0))
	_add_ruler(proposed.position + Vector3(-0.65, 0.0, 0.0))
	_add_label(String(sample.name), Vector3(center_x, 0.12, z + row_spacing * 0.44))
	if index == 0:
		for column_name in ["EscalaAtual", "PropostaExperimental"]:
			var controller := Node3D.new()
			controller.name = column_name + "AnimationController"
			controller.set_script(load("res://scripts/FoxAnimationController3D.gd"))
			controller.set("fox_path", NodePath("../" + column_name + "/FoxVisual3D"))
			controller.set("camera_path", NodePath("../GalleryCamera"))
			controller.set("show_controls", false)
			controller.set("manage_camera", false)
			add_child(controller)

func _bounds(root_node: Node3D) -> AABB:
	var bounds := AABB()
	var has_bounds := false
	for node in root_node.find_children("*", "MeshInstance3D", true, false):
		var mesh_node := node as MeshInstance3D
		if mesh_node.mesh == null:
			continue
		for corner in _corners(mesh_node.get_aabb()):
			var point: Vector3 = root_node.global_transform.affine_inverse() * mesh_node.global_transform * corner
			bounds = AABB(point, Vector3.ZERO) if not has_bounds else bounds.expand(point)
			has_bounds = true
	return bounds

func _corners(aabb: AABB) -> Array[Vector3]:
	var p := aabb.position
	var e := aabb.end
	return [Vector3(p.x,p.y,p.z), Vector3(e.x,p.y,p.z), Vector3(p.x,e.y,p.z), Vector3(p.x,p.y,e.z), Vector3(e.x,e.y,p.z), Vector3(e.x,p.y,e.z), Vector3(p.x,e.y,e.z), e]

func _add_ruler(position: Vector3) -> void:
	var pole := MeshInstance3D.new()
	var mesh := BoxMesh.new()
	mesh.size = Vector3(0.035, 1.0, 0.035)
	pole.mesh = mesh
	pole.position = position + Vector3(0.0, 0.5, 0.0)
	add_child(pole)
	for mark in range(6):
		var tick := MeshInstance3D.new()
		var tick_mesh := BoxMesh.new()
		tick_mesh.size = Vector3(0.18, 0.015, 0.04)
		tick.mesh = tick_mesh
		tick.position = position + Vector3(0.07, float(mark) * 0.2, 0.0)
		add_child(tick)

func _add_label(text_value: String, position: Vector3) -> void:
	var label := Label3D.new()
	label.text = text_value
	label.position = position
	label.font_size = 28
	label.pixel_size = 0.012
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	add_child(label)

func _build_floor() -> void:
	var floor := MeshInstance3D.new()
	var mesh := BoxMesh.new()
	mesh.size = Vector3(24.0, 0.08, float(ceili(float(SAMPLES.size()) / 5.0)) * row_spacing + 2.0)
	floor.mesh = mesh
	floor.position = Vector3(0.0, -0.06, float(ceili(float(SAMPLES.size()) / 5.0) - 1) * row_spacing * 0.5)
	var material := StandardMaterial3D.new()
	material.albedo_color = Color(0.53, 0.55, 0.54)
	floor.material_override = material
	add_child(floor)
	_camera = Camera3D.new()
	_camera.name = "GalleryCamera"
	_camera.position = Vector3(0.0, 19.0, -15.0)
	_camera.fov = 65.0
	_camera.current = true
	add_child(_camera)
	_camera.look_at(Vector3(0.0, 0.0, float(ceili(float(SAMPLES.size()) / 5.0) - 1) * row_spacing * 0.5), Vector3.UP)
	var environment := WorldEnvironment.new()
	var environment_data := Environment.new()
	environment_data.background_mode = Environment.BG_COLOR
	environment_data.background_color = Color(0.68, 0.76, 0.81)
	environment_data.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment_data.ambient_light_color = Color(0.72, 0.75, 0.72)
	environment_data.ambient_light_energy = 0.8
	environment.environment = environment_data
	add_child(environment)
	var light := DirectionalLight3D.new()
	light.rotation_degrees = Vector3(-48.0, -24.0, 0.0)
	light.light_energy = 1.0
	add_child(light)

func _build_controls() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var panel := PanelContainer.new()
	panel.position = Vector2(16, 16)
	layer.add_child(panel)
	var row := HBoxContainer.new()
	panel.add_child(row)
	var current := Button.new()
	current.text = "Atual"
	current.pressed.connect(func():
		_current_column.visible = true
		_proposal_column.visible = false
	)
	row.add_child(current)
	var proposed := Button.new()
	proposed.text = "Proposta"
	proposed.pressed.connect(func():
		_current_column.visible = false
		_proposal_column.visible = true
	)
	row.add_child(proposed)
	_framing = OptionButton.new()
	for name in ["Visão geral", "Gramíneas e raposa", "Árvores e arbustos", "Rochas e troncos"]:
		_framing.add_item(name)
	_framing.item_selected.connect(_focus_group)
	row.add_child(_framing)
	_focus_group(0)

func _focus_group(index: int) -> void:
	_framing.select(index)
	var row := index - 1
	if row < 0:
		_camera.position = Vector3(0.0, 19.0, -15.0)
		_camera.look_at(Vector3(0.0, 0.0, row_spacing), Vector3.UP)
		return
	var focus_z := float(row) * row_spacing
	_camera.position = Vector3(0.0, 14.0, focus_z - 12.0)
	_camera.look_at(Vector3(0.0, 3.0, focus_z), Vector3.UP)
