extends Node3D
class_name EcosystemPlanningPreview3D

const WORLD_SCENE := preload("res://scenes/WorldGeography3DDecoratedOptimized.tscn")
const FOX_SCENE := preload("res://scenes/animals/FoxVisual3D.tscn")
const ANIMATION_CONTROLLER := preload("res://scripts/FoxAnimationController3D.gd")
const CATEGORY_COLORS := {
	"water": Color("318bdb"),
	"food": Color("55ad55"),
	"investigable": Color("f0c833"),
	"structure": Color("9b63cf"),
}

@export var candidate_path := "res://data/ecosystem_initial_v1_candidate.json"
@export var validation_path := "res://data/ecosystem_initial_v1a_validation.json"

var _entities: Array[Dictionary] = []
var _validation_by_id: Dictionary = {}
var _markers: Dictionary = {}
var _world: Node3D
var _camera: Camera3D
var _selected_id := ""
var _view_mode := "superior"
var _filter := "todas"
var _markers_visible := true
var _status_label: Label
var _diagnostics_layer: CanvasLayer
var _selector: OptionButton
var _category_selector: OptionButton
var _planning_fox: Node3D
var _connectivity_nodes: Array[MultiMeshInstance3D] = []


func _ready() -> void:
	_load_proposal()
	_world = WORLD_SCENE.instantiate()
	_world.name = "OptimizedWorld"
	add_child(_world)
	var atmosphere_panel := _world.find_child("AtmospherePanel", true, false) as CanvasLayer
	if atmosphere_panel != null:
		atmosphere_panel.visible = false
	_create_camera()
	_create_ui()
	_create_markers()
	_create_planning_instances()
	_create_connectivity_overlay()
	_refresh_list()
	set_view_mode("superior")


func select_entity(entity_id: String) -> void:
	_selected_id = entity_id
	if _selector != null:
		for index in range(_selector.item_count):
			if _selector.get_item_metadata(index) == entity_id:
				_selector.select(index)
				break
	_update_status()
	if _view_mode == "aproximacao":
		_focus_selected()
	_update_planning_fox(entity_id)


func _update_planning_fox(entity_id: String) -> void:
	if _planning_fox == null:
		return
	for entity in _entities:
		if entity.id != entity_id or entity.get("interaction_position_godot_xyz") == null:
			continue
		var point: Array = entity.interaction_position_godot_xyz
		_planning_fox.position = Vector3(point[0], point[1], point[2])
		var source: Array = entity.get("godot_position_xyz", point)
		var direction := Vector3(source[0] - point[0], 0.0, source[2] - point[2])
		if direction.length_squared() > 0.0001:
			_planning_fox.rotation.y = atan2(direction.x, direction.z)
		return


func set_view_mode(mode: String) -> void:
	if not ["superior", "aerea", "aproximacao"].has(mode):
		return
	_view_mode = mode
	_camera.projection = Camera3D.PROJECTION_ORTHOGONAL if mode == "superior" else Camera3D.PROJECTION_PERSPECTIVE
	for marker in _markers.values():
		var marker_sphere := (marker as Node3D).get_child(0) as MeshInstance3D
		marker_sphere.visible = mode != "aproximacao"
	match mode:
		"superior":
			_camera.position = Vector3(0.0, 330.0, 0.0)
			_camera.look_at(Vector3.ZERO, Vector3(0.0, 0.0, -1.0))
			_camera.size = 285.0
		"aerea":
			_camera.position = Vector3(205.0, 205.0, 205.0)
			_camera.look_at(Vector3(0.0, 0.0, 0.0), Vector3.UP)
		"aproximacao":
			_focus_selected()
	_update_status()


func set_category_filter(category: String) -> void:
	_filter = category
	if _category_selector != null:
		for index in range(_category_selector.item_count):
			if _category_selector.get_item_text(index) == category:
				_category_selector.select(index)
				break
	_refresh_list()


func set_markers_visible(value: bool) -> void:
	_markers_visible = value
	_refresh_list()


func set_connectivity_visible(value: bool) -> void:
	for layer in _connectivity_nodes:
		layer.visible = value


func set_diagnostics_visible(value: bool) -> void:
	if _diagnostics_layer != null:
		_diagnostics_layer.visible = value


func _load_proposal() -> void:
	var candidate_file := FileAccess.open(candidate_path, FileAccess.READ)
	assert(candidate_file != null, "Proposta candidata não encontrada")
	var parsed: Variant = JSON.parse_string(candidate_file.get_as_text())
	assert(parsed is Dictionary and parsed.get("status") == "proposal_only_not_for_backend")
	for entity in parsed.entities:
		_entities.append(entity)
	if FileAccess.file_exists(validation_path):
		var validation_file := FileAccess.open(validation_path, FileAccess.READ)
		var validation: Variant = JSON.parse_string(validation_file.get_as_text())
		if validation is Dictionary:
			for result in validation.get("results", []):
				_validation_by_id[result.id] = result


func _create_camera() -> void:
	_camera = Camera3D.new()
	_camera.name = "PlanningCamera"
	_camera.current = true
	_camera.fov = 55.0
	add_child(_camera)


func _create_ui() -> void:
	var layer := CanvasLayer.new()
	layer.name = "PlanningDiagnostics"
	add_child(layer)
	_diagnostics_layer = layer
	var panel := PanelContainer.new()
	panel.position = Vector2(18.0, 18.0)
	panel.custom_minimum_size = Vector2(320.0, 0.0)
	layer.add_child(panel)
	var column := VBoxContainer.new()
	column.add_theme_constant_override("separation", 6)
	panel.add_child(column)
	var title := Label.new()
	title.text = "Ecossistema v1 — proposta espacial"
	title.add_theme_font_size_override("font_size", 18)
	column.add_child(title)
	var warning := Label.new()
	warning.text = "Diagnóstico espacial; não são entidades do backend."
	warning.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(warning)
	var views := HBoxContainer.new()
	column.add_child(views)
	for pair in [["Superior", "superior"], ["Aérea", "aerea"], ["Aproximar", "aproximacao"]]:
		var button := Button.new()
		button.text = pair[0]
		button.pressed.connect(set_view_mode.bind(pair[1]))
		views.add_child(button)
	_category_selector = OptionButton.new()
	for category in ["todas", "water", "food", "investigable", "structure"]:
		_category_selector.add_item(category)
	_category_selector.item_selected.connect(_on_category_selected)
	column.add_child(_category_selector)
	_selector = OptionButton.new()
	for entity in _entities:
		_selector.add_item(entity.id)
		_selector.set_item_metadata(_selector.item_count - 1, entity.id)
	_selector.item_selected.connect(_on_entity_selected)
	column.add_child(_selector)
	var toggle := CheckButton.new()
	toggle.text = "Mostrar marcadores"
	toggle.button_pressed = true
	toggle.toggled.connect(set_markers_visible)
	column.add_child(toggle)
	var connectivity_toggle := CheckButton.new()
	connectivity_toggle.text = "Mostrar áreas sem conexão"
	connectivity_toggle.toggled.connect(set_connectivity_visible)
	column.add_child(connectivity_toggle)
	var connectivity_note := Label.new()
	connectivity_note.text = "Vermelho: margem leste isolada pelo rio. Laranja: componentes menores da grade."
	connectivity_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	column.add_child(connectivity_note)
	_status_label = Label.new()
	_status_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_status_label.custom_minimum_size = Vector2(290.0, 70.0)
	column.add_child(_status_label)
	var legend := Label.new()
	legend.text = "Azul: água • Verde: alimento • Amarelo: objeto • Roxo: estrutura • Vermelho: impedimento"
	legend.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	legend.custom_minimum_size.x = 290.0
	column.add_child(legend)
	var scroll := ScrollContainer.new()
	scroll.custom_minimum_size = Vector2(290.0, 220.0)
	column.add_child(scroll)
	var list := VBoxContainer.new()
	list.name = "EntityList"
	scroll.add_child(list)


func _create_markers() -> void:
	for entity in _entities:
		if entity.get("godot_position_xyz") == null:
			continue
		var id: String = entity.id
		var marker := Node3D.new()
		marker.name = "Candidate_" + id
		marker.position = Vector3(entity.godot_position_xyz[0], entity.godot_position_xyz[1] + 1.0, entity.godot_position_xyz[2])
		marker.set_meta("proposal_entity_id", id)
		var color: Color = _marker_color(entity)
		var sphere := MeshInstance3D.new()
		var sphere_mesh := SphereMesh.new()
		sphere_mesh.radius = 1.35
		sphere_mesh.height = 2.7
		sphere.mesh = sphere_mesh
		var material := StandardMaterial3D.new()
		material.albedo_color = color
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		material.emission_enabled = true
		material.emission = color * 0.35
		sphere.material_override = material
		marker.add_child(sphere)
		var label := Label3D.new()
		label.text = id
		label.position.y = 1.5
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		label.font_size = 48
		label.pixel_size = 0.006
		label.modulate = color
		marker.add_child(label)
		_world.add_child(marker)
		_markers[id] = marker


func _create_planning_instances() -> void:
	for entity in _entities:
		if not entity.get("planning_only_instance", false):
			continue
		var packed := load(entity.asset_reference) as PackedScene
		assert(packed != null, "Asset candidato ausente: " + str(entity.asset_reference))
		var representation := packed.instantiate() as Node3D
		representation.name = "Temporário_" + str(entity.id)
		representation.position = Vector3(entity.godot_position_xyz[0], entity.godot_position_xyz[1], entity.godot_position_xyz[2])
		representation.scale = Vector3.ONE * float(entity.get("candidate_scale", 1.0))
		representation.set_meta("planning_candidate_id", entity.id)
		_world.add_child(representation)
	_planning_fox = FOX_SCENE.instantiate() as Node3D
	_planning_fox.name = "RaposaTemporária"
	_planning_fox.set_meta("planning_only", true)
	_world.add_child(_planning_fox)
	var animation_controller := Node3D.new()
	animation_controller.name = "PlanningFoxAnimation"
	animation_controller.set_script(ANIMATION_CONTROLLER)
	animation_controller.set("fox_path", NodePath("../RaposaTemporária"))
	animation_controller.set("camera_path", NodePath("../../PlanningCamera"))
	animation_controller.set("show_controls", false)
	animation_controller.set("manage_camera", false)
	_world.add_child(animation_controller)


func _create_connectivity_overlay() -> void:
	var file := FileAccess.open("res://data/ecosystem_initial_v1a_connectivity.json", FileAccess.READ)
	assert(file != null, "Diagnóstico de conectividade 009E.1A ausente")
	var data: Variant = JSON.parse_string(file.get_as_text())
	assert(data is Dictionary and data.get("environment_id") == "rap-world-001-geography-v2")
	var manifest_file := FileAccess.open("res://data/world3d_vulpes_v2.json", FileAccess.READ)
	assert(manifest_file != null)
	var manifest: Dictionary = JSON.parse_string(manifest_file.get_as_text())
	var grid: Dictionary = manifest.height_grid
	var heights: Array = grid.heights
	for component in data.components:
		if component.is_spawn_component:
			continue
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		var box := BoxMesh.new()
		box.size = Vector3(0.82, 0.055, 0.82)
		mm.mesh = box
		var cells: Array = component.cells_row_col
		mm.instance_count = cells.size()
		for index in cells.size():
			var row: int = cells[index][0]
			var col: int = cells[index][1]
			var x: float = float(grid.origin_x) + col * float(grid.spacing_m)
			var z: float = float(grid.origin_z) + row * float(grid.spacing_m)
			var y: float = float(heights[row][col]) + 0.09
			mm.set_instance_transform(index, Transform3D(Basis.IDENTITY, Vector3(x, y, z)))
		mm.custom_aabb = AABB(Vector3(-130.0, -5.0, -130.0), Vector3(260.0, 45.0, 260.0))
		var layer := MultiMeshInstance3D.new()
		layer.name = "ComponenteDesconectada_%02d" % int(component.component_id)
		layer.multimesh = mm
		layer.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		var material := StandardMaterial3D.new()
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		material.albedo_color = Color("e64b4b", 0.62) if int(component.component_id) == 1 else Color("ef9b36", 0.52)
		material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		layer.material_override = material
		layer.visible = false
		_world.add_child(layer)
		_connectivity_nodes.append(layer)


func _marker_color(entity: Dictionary) -> Color:
	var validation: Dictionary = _validation_by_id.get(entity.id, {})
	if entity.get("godot_position_xyz") == null or validation.get("local_walkable") == false or validation.get("connected_to_spawn") == false:
		return Color("e64b4b")
	return CATEGORY_COLORS.get(entity.category, Color.WHITE)


func _refresh_list() -> void:
	var list := get_node_or_null("CanvasLayer/PanelContainer/VBoxContainer/ScrollContainer/EntityList")
	if list == null:
		list = _find_entity_list()
	for child in list.get_children():
		child.queue_free()
	for entity in _entities:
		var id: String = entity.id
		var visible_category: bool = _filter == "todas" or entity.category == _filter
		var available := entity.get("godot_position_xyz") != null
		var status_text := "localizado" if available else "sem instância/localização"
		var validation: Dictionary = _validation_by_id.get(id, {})
		if validation.get("connected_to_spawn") == false:
			status_text = "impedimento: sem conexão caminhável"
		var row := Button.new()
		row.text = "%s  |  %s  |  %s" % [id, entity.category, status_text]
		row.alignment = HORIZONTAL_ALIGNMENT_LEFT
		row.add_theme_color_override("font_color", _marker_color(entity))
		row.visible = visible_category
		row.pressed.connect(select_entity.bind(id))
		list.add_child(row)
		if _markers.has(id):
			(_markers[id] as Node3D).visible = _markers_visible and visible_category
	_update_status()


func _find_entity_list() -> Node:
	return get_tree().root.find_child("EntityList", true, false)


func _focus_selected() -> void:
	if not _markers.has(_selected_id):
		return
	var target := (_markers[_selected_id] as Node3D).global_position
	var entity: Dictionary = {}
	for item in _entities:
		if item.id == _selected_id:
			entity = item
			break
	var offset := Vector3(-12.0, 5.0, -10.0) if entity.get("logical_type_candidate") == "tree" else Vector3(3.0, 2.2, 3.8) if entity.get("logical_type_candidate") == "food" else Vector3(0.0, 4.0, 7.0)
	_camera.global_position = target + offset
	_camera.look_at(target, Vector3.UP)


func _update_status() -> void:
	if _status_label == null:
		return
	var entity: Dictionary = {}
	for item in _entities:
		if item.id == _selected_id:
			entity = item
			break
	if entity.is_empty():
		_status_label.text = "Selecione uma entidade."
		return
	var lines := ["%s — %s" % [entity.id, entity.get("selection_status", "")]]
	if entity.get("godot_position_xyz") == null:
		lines.append_array(entity.get("limitations", []))
	else:
		lines.append("Godot XYZ: %s" % str(entity.godot_position_xyz))
		lines.append("Python XY: %s  |  setor %s  |  spawn %.1f m" % [str(entity.python_position_xy), str(entity.sector), float(entity.distance_from_spawn_m)])
		lines.append("Interação: %s  |  sampler caminhável: %s" % [str(entity.interaction_position_godot_xyz), str(entity.walkable_by_godot_sampler)])
		var validation: Dictionary = _validation_by_id.get(entity.id, {})
		lines.append("Acesso local: %s | conexão da clareira: %s" % [str(entity.get("local_walkable", "não verificado")), str(entity.get("reachable_from_spawn_by_validated_grid_segments", "não verificado"))])
		lines.append("Alcance da interação: %.2f m" % float(entity.get("interaction_distance_m", 0.0)))
		if entity.has("vertical_delta_water_to_interaction_m"):
			lines.append("Água − ponto de interação: %.2f m" % float(entity.vertical_delta_water_to_interaction_m))
		if entity.has("nearest_authored_root_clearance_m"):
			lines.append("Folga até raiz: %.1f m (%s)" % [float(entity.nearest_authored_root_clearance_m), str(entity.nearest_authored_root_name)])
		var reference: Dictionary = entity.get("visual_reference", {})
		if reference.has("node_name"):
			lines.append("Referência estável: %s | bake: %s" % [str(reference.node_name), str(reference.get("optimized_bake_match", {}).get("match", false))])
		if entity.get("planning_only_instance", false):
			lines.append("Instância provisória desta bancada; não está no mundo de produção.")
		lines.append("Caminho backend da clareira: %s" % str(validation.get("reachable_from_spawn_by_validated_grid_segments", "não verificado")))
		lines.append_array(entity.get("limitations", []))
	_status_label.text = "\n".join(lines)


func _on_category_selected(index: int) -> void:
	_filter = _category_selector.get_item_text(index)
	_refresh_list()


func _on_entity_selected(index: int) -> void:
	select_entity(str(_selector.get_item_metadata(index)))
