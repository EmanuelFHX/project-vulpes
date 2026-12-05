extends Node3D

const SpatialConvention := preload("res://scripts/SimulationSpatialConvention3D.gd")
const FLOOR_SIZE := 22.0
var object_nodes: Dictionary = {}
var label_nodes: Dictionary = {}
var revealed: Dictionary = {}
var action_markers: Dictionary = {}
var live_objects: Dictionary = {}
var spatial_map_layer: CanvasLayer
var spatial_map_panel: PanelContainer
var spatial_map_content: Control
var spatial_map_title: Label

func build(objects: Array) -> void:
	var ground := _box("Clearing", Vector3(FLOOR_SIZE, 0.2, FLOOR_SIZE), Vector3(0, -0.12, 0), Color("486b43"))
	add_child(ground)
	_add_lighting()
	_build_spatial_map()
	for record in objects:
		var id: String = record.get("object_id", "")
		var kind: String = record.get("kind", "")
		var p: Dictionary = record.get("position", {}).get("godot_3d", {})
		var position := Vector3(float(p.get("x", 0)), 0, float(p.get("z", 0)))
		var visual := Node3D.new()
		visual.position = position
		add_child(visual)
		_build_object(visual, kind)
		object_nodes[id] = visual
		var marker := MeshInstance3D.new()
		var marker_mesh := TorusMesh.new()
		marker_mesh.inner_radius = 0.68
		marker_mesh.outer_radius = 0.78
		marker.mesh = marker_mesh
		marker.position = Vector3(0, 0.08, 0)
		marker.material_override = _material(Color("f2c66d"))
		marker.visible = false
		visual.add_child(marker)
		action_markers[id] = marker
		var label := Label3D.new()
		label.text = record.get("appearance", "")
		label.font_size = 40
		label.pixel_size = 0.009
		label.position = Vector3(0, 1.5, 0)
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		label.visible = false
		visual.add_child(label)
		label_nodes[id] = label

func _build_spatial_map() -> void:
	spatial_map_layer = CanvasLayer.new()
	add_child(spatial_map_layer)
	spatial_map_panel = PanelContainer.new()
	spatial_map_panel.position = Vector2(430, 18)
	spatial_map_panel.custom_minimum_size = Vector2(220, 220)
	spatial_map_panel.visible = false
	spatial_map_layer.add_child(spatial_map_panel)
	var column := VBoxContainer.new()
	spatial_map_panel.add_child(column)
	spatial_map_title = Label.new()
	spatial_map_title.text = "Mapa conhecido pela raposa"
	column.add_child(spatial_map_title)
	spatial_map_content = Control.new()
	spatial_map_content.custom_minimum_size = Vector2(200, 190)
	column.add_child(spatial_map_content)

func set_spatial_map_visible(value: bool) -> void:
	if is_instance_valid(spatial_map_panel):
		spatial_map_panel.visible = value

func update_spatial(spatial: Dictionary) -> void:
	if not is_instance_valid(spatial_map_content):
		return
	spatial_map_title.text = "Mapa conhecido · %s" % str(spatial.get("environment_id", "ambiente"))
	for child in spatial_map_content.get_children():
		child.queue_free()
	var points: Array[Dictionary] = []
	var visited: Variant = spatial.get("visited_positions", [])
	if visited is Array:
		for item in visited:
			if item is Dictionary and _has_xy(item):
				points.append({"x": float(item["x"]), "y": float(item["y"]), "label": "•", "color": Color("77b8d4")})
	var places: Variant = spatial.get("known_places", [])
	if places is Array:
		for place in places:
			if place is Dictionary and _has_xy(place):
				var stale := bool(place.get("stale", false))
				var available: Variant = place.get("availability", null)
				var availability_text := "disponível" if available == true else "indisponível" if available == false else "desconhecida"
				var color := Color("81858a") if stale else Color("d0b26f") if available == false else Color("72bd83") if available == true else Color("8b91a1")
				var object_id := str(place.get("object_id", ""))
				var short_id := object_id.left(14)
				var detail := "%s · %s%s" % [str(place.get("kind", "?")), short_id, " · antigo" if stale else ""]
				if stale:
					availability_text = "desatualizado; última observação: " + availability_text
				var tooltip_detail := "%s · %s · %s · observado no tick %s%s" % [
					str(place.get("kind", "?")), object_id, availability_text,
					str(place.get("last_observed_tick", "?")),
					" · coordenadas lembradas" if place.get("stale", false) else "",
				]
				points.append({"x": float(place["x"]), "y": float(place["y"]), "label": detail, "tooltip": tooltip_detail, "color": color})
	var current: Variant = spatial.get("current_position", null)
	if current is Dictionary and _has_xy(current):
		points.append({"x": float(current["x"]), "y": float(current["y"]), "label": "Raposa", "color": Color("f28b65"), "current": true})
	if points.is_empty():
		var empty := Label.new()
		empty.text = "Sem posições conhecidas"
		spatial_map_content.add_child(empty)
		return
	var min_x: float = float(points[0]["x"])
	var max_x := min_x
	var min_y: float = float(points[0]["y"])
	var max_y := min_y
	for point in points:
		min_x = minf(min_x, float(point["x"]))
		max_x = maxf(max_x, float(point["x"]))
		min_y = minf(min_y, float(point["y"]))
		max_y = maxf(max_y, float(point["y"]))
	var span_x: float = maxf(max_x - min_x, 1.0)
	var span_y: float = maxf(max_y - min_y, 1.0)
	for point in points:
		var marker := Label.new()
		marker.text = "●" if point.get("current", false) else "• " + str(point["label"])
		marker.add_theme_color_override("font_color", point["color"])
		var point_x: float = float(point["x"])
		var point_y: float = float(point["y"])
		marker.position = Vector2(8.0 + (point_x - min_x) / span_x * 170.0, 8.0 + (max_y - point_y) / span_y * 155.0)
		marker.tooltip_text = "%s · (%.2f, %.2f)" % [str(point.get("tooltip", point["label"])), point_x, point_y]
		spatial_map_content.add_child(marker)

func _has_xy(value: Dictionary) -> bool:
	return typeof(value.get("x")) in [TYPE_INT, TYPE_FLOAT] and typeof(value.get("y")) in [TYPE_INT, TYPE_FLOAT]

func _build_object(root: Node3D, kind: String) -> void:
	match kind:
		"stone":
			var mesh := SphereMesh.new()
			mesh.radius = 0.65
			mesh.height = 0.9
			_add_mesh(root, mesh, Vector3(0, 0.45, 0), Color("858a83"), Vector3(1.0, 0.72, 0.85))
		"tree":
			_add_mesh(root, CylinderMesh.new(), Vector3(0, 1.0, 0), Color("76543a"), Vector3(0.48, 2.0, 0.48))
			var crown := SphereMesh.new()
			crown.radius = 1.15
			crown.height = 2.2
			_add_mesh(root, crown, Vector3(0, 2.6, 0), Color("39744a"), Vector3(1.0, 0.9, 1.0))
		"bush":
			var bush := SphereMesh.new()
			bush.radius = 0.85
			bush.height = 1.1
			_add_mesh(root, bush, Vector3(0, 0.48, 0), Color("3e7546"), Vector3(1.4, 0.72, 0.9))
		"structure":
			_add_mesh(root, BoxMesh.new(), Vector3(0, 1.15, 0), Color("805b3d"), Vector3(2.8, 2.3, 1.8))
			_add_mesh(root, BoxMesh.new(), Vector3(0, 0.65, 0.92), Color("211d19"), Vector3(0.8, 1.3, 0.08))
			# Visual-only massing: no door mechanics or discovered material are implied.

func update_visibility(visible_objects: Array) -> void:
	var seen: Dictionary = {}
	for item in visible_objects:
		var id: String = item.get("object_id", "")
		seen[id] = true
		if label_nodes.has(id):
			var text := str(item.get("appearance", ""))
			for prop in item.get("discovered_properties", []):
				text += "\n" + str(prop.get("description", ""))
			label_nodes[id].text = text
			label_nodes[id].visible = true
	for id in label_nodes:
		if not seen.has(id):
			label_nodes[id].visible = false

func apply_discoveries(discoveries: Array) -> void:
	for discovery in discoveries:
		var id: String = discovery.get("object_id", "")
		if not revealed.has(id):
			revealed[id] = []
		revealed[id].append(discovery.get("property", {}).get("description", ""))

func show_action(kind: String, target_id: String) -> void:
	for id in action_markers:
		action_markers[id].visible = id == target_id and kind in ["inspect", "observe"]
		if id == target_id and kind == "inspect":
			action_markers[id].material_override.albedo_color = Color("8fd3ff")
		elif id == target_id and kind == "observe":
			action_markers[id].material_override.albedo_color = Color("f2c66d")

func reset_visibility() -> void:
	revealed.clear()
	for id in label_nodes:
		label_nodes[id].visible = false
		label_nodes[id].text = ""

func clear_live_objects() -> void:
	for node in live_objects.values():
		node.queue_free()
	live_objects.clear()

func update_live_observation(objects: Array, fox_position: Dictionary, heading_degrees: float) -> void:
	var fox_x := float(fox_position.get("x", 0.0))
	var fox_y := float(fox_position.get("y", 0.0))
	var fox_ground := SpatialConvention.python_to_godot(Vector2(fox_x, fox_y), SpatialConvention.V2)
	var visible_ids: Dictionary = {}
	for item in objects:
		if typeof(item) != TYPE_DICTIONARY:
			continue
		var id := str(item.get("object_id", ""))
		if id.is_empty():
			continue
		visible_ids[id] = true
		var marker: Node3D
		if live_objects.has(id):
			marker = live_objects[id]
		else:
			marker = Node3D.new()
			var mesh := MeshInstance3D.new()
			var sphere := SphereMesh.new()
			sphere.radius = 0.42
			sphere.height = 0.7
			mesh.mesh = sphere
			mesh.material_override = _material(Color("a88c63"))
			marker.add_child(mesh)
			var label := Label3D.new()
			label.font_size = 34
			label.pixel_size = 0.009
			label.position.y = 0.8
			label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
			marker.add_child(label)
			add_child(marker)
			live_objects[id] = marker
		var angle := deg_to_rad(heading_degrees + float(item.get("bearing_degrees", 0.0)))
		var distance := float(item.get("distance_m", 0.0))
		var offset := SpatialConvention.python_to_godot(
			Vector2(distance * cos(angle), distance * sin(angle)), SpatialConvention.V2,
		)
		marker.position = Vector3(fox_ground.x + offset.x, 0.35, fox_ground.z + offset.z)
		marker.visible = true
		var text := str(item.get("appearance", "objeto percebido"))
		for discovered in item.get("discovered_properties", []):
			text += "\n" + str(discovered.get("description", ""))
		(marker.get_child(1) as Label3D).text = text
	for id in live_objects:
		live_objects[id].visible = visible_ids.has(id)

func reveal_live_discovery(object_id: String, description: String) -> void:
	if not live_objects.has(object_id):
		return
	var label := live_objects[object_id].get_child(1) as Label3D
	if not label.text.contains(description):
		label.text += "\n" + description

func add_camera() -> void:
	var camera := Camera3D.new()
	camera.position = Vector3(12, 11, 14)
	camera.fov = 60.0
	add_child(camera)
	camera.look_at(Vector3(0.3, 0.0, -0.2), Vector3.UP)
	camera.make_current()

func _add_lighting() -> void:
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-48, -32, 0)
	sun.light_energy = 1.25
	add_child(sun)
	var environment := WorldEnvironment.new()
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color("263b32")
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color("b9c8ad")
	env.ambient_light_energy = 0.5
	environment.environment = env
	add_child(environment)

func _box(node_name: String, size: Vector3, position: Vector3, color: Color) -> MeshInstance3D:
	var mesh := BoxMesh.new()
	mesh.size = size
	var instance := MeshInstance3D.new()
	instance.name = node_name
	instance.mesh = mesh
	instance.position = position
	instance.material_override = _material(color)
	return instance

func _add_mesh(root: Node3D, mesh: Mesh, position: Vector3, color: Color, scale_value := Vector3.ONE) -> void:
	var instance := MeshInstance3D.new()
	instance.mesh = mesh
	instance.position = position
	instance.scale = scale_value
	instance.material_override = _material(color)
	root.add_child(instance)

func _material(color: Color) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.roughness = 0.92
	return material
