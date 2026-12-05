extends Node3D
class_name WaterContactDiagnostic3D

const MANIFEST_PATH := "res://data/ecosystem_initial_v1.json"
const OUTPUT_PATH := "res://screenshots/rap-world-009f-water-diagnosis"

class ProfilePlot extends Control:
	var points: Array[Dictionary] = []
	var source_name := ""

	func _draw() -> void:
		draw_rect(Rect2(Vector2.ZERO, size), Color(0.03, 0.06, 0.07, 0.88), true)
		draw_rect(Rect2(Vector2.ZERO, size), Color(0.75, 0.84, 0.86, 0.8), false, 1.0)
		if points.size() < 2:
			return
		var min_x := float(points.front().offset_m)
		var max_x := float(points.back().offset_m)
		var min_y := INF
		var max_y := -INF
		for point in points:
			min_y = minf(min_y, float(point.terrain_y))
			max_y = maxf(max_y, float(point.terrain_y))
			if point.water_y != null:
				min_y = minf(min_y, float(point.water_y))
				max_y = maxf(max_y, float(point.water_y))
		var margin := Vector2(42.0, 34.0)
		var plot_size := size - margin - Vector2(14.0, 24.0)
		var y_span := maxf(max_y - min_y, 0.25)
		var font := get_theme_default_font()
		draw_string(font, Vector2(12, 20), "%s | perfil transversal (m)" % source_name, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color.WHITE)
		for tick in 5:
			var y := margin.y + plot_size.y * float(tick) / 4.0
			draw_line(Vector2(margin.x, y), Vector2(margin.x + plot_size.x, y), Color(0.35, 0.42, 0.43, 0.5), 1.0)
			draw_string(font, Vector2(4, y + 4), "%.1f" % lerpf(max_y, min_y, float(tick) / 4.0), HORIZONTAL_ALIGNMENT_LEFT, -1, 10, Color.WHITE)
		for tick in 5:
			var x := margin.x + plot_size.x * float(tick) / 4.0
			draw_string(font, Vector2(x - 10, margin.y + plot_size.y + 17), "%.1f" % lerpf(min_x, max_x, float(tick) / 4.0), HORIZONTAL_ALIGNMENT_CENTER, 30, 10, Color.WHITE)
		for mark in [{"offset": 0.0, "color": Color("35c9e8"), "label": "fonte"}, {"offset": 1.5, "color": Color("ffe45e"), "label": "apoio"}]:
			var mark_x := margin.x + (float(mark.offset) - min_x) / maxf(max_x - min_x, 0.001) * plot_size.x
			draw_dashed_line(Vector2(mark_x, margin.y), Vector2(mark_x, margin.y + plot_size.y), mark.color, 1.5, 5.0)
			draw_string(font, Vector2(mark_x + 3, margin.y + 12), mark.label, HORIZONTAL_ALIGNMENT_LEFT, -1, 10, mark.color)
		var terrain_line := PackedVector2Array()
		var water_line := PackedVector2Array()
		for point in points:
			var x := margin.x + (float(point.offset_m) - min_x) / maxf(max_x - min_x, 0.001) * plot_size.x
			var y := margin.y + (max_y - float(point.terrain_y)) / y_span * plot_size.y
			terrain_line.append(Vector2(x, y))
			if point.water_y != null:
				var wy := margin.y + (max_y - float(point.water_y)) / y_span * plot_size.y
				water_line.append(Vector2(x, wy))
		if terrain_line.size() > 1:
			draw_polyline(terrain_line, Color("d5ae73"), 2.0, true)
		if water_line.size() > 1:
			draw_polyline(water_line, Color("64d3e7"), 3.0, true)
		draw_string(font, Vector2(12, size.y - 8), "Solo  |  Água (malha)  |  linha vertical = posição de interação", HORIZONTAL_ALIGNMENT_LEFT, -1, 12, Color.WHITE)

var world: SimulationWorld3D
var terrain: Node
var water: Node
var fox: Node3D
var movement: Node
var animation_controller: Node
var skeleton: Skeleton3D
var mouth_marker: Marker3D
var profile_plot: ProfilePlot
var info_label: Label
var _water_objects: Dictionary = {}
var _active_id := "water-river-01"
var _view := "perfil"
var _nose_mesh: MeshInstance3D
var _nose_surface := -1

func _ready() -> void:
	var projected_check := _closest_point_triangle_3d(Vector3(0.25, 1.0, 0.25),
		Vector3.ZERO, Vector3(1.0, 1.0, 0.0), Vector3(0.0, 0.0, 1.0))
	assert(projected_check.distance_to(Vector3(0.625, 0.625, 0.25)) < 0.00001,
		"Self-check: 3D closest point must differ from horizontal projection on a sloped triangle")
	var packed_manifest: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(MANIFEST_PATH))
	for item in packed_manifest.objects:
		if item.get("category") == "water":
			_water_objects[item.object_id] = item
	world = get_node("SimulationWorld") as SimulationWorld3D
	await get_tree().process_frame
	world.call("set_interface_mode", &"imersivo")
	world.call("set_camera_mode", &"livre")
	terrain = world.find_child("TerrainMesh", true, false)
	water = world.find_child("WaterPreview3D", true, false)
	fox = world.call("get_fox_visual") as Node3D
	movement = world.get_node("IntegratedPreview/MovementRoot")
	animation_controller = movement.get_node("AnimationController")
	var skeletons := fox.find_children("*", "Skeleton3D", true, false)
	assert(terrain != null and water != null and not skeletons.is_empty())
	skeleton = skeletons[0] as Skeleton3D
	await _create_mouth_marker()
	_create_source_markers()
	_create_overlay()
	select_source(_active_id)
	set_view("perfil")

func _unhandled_key_input(event: InputEvent) -> void:
	if not event is InputEventKey or not event.pressed or event.echo:
		return
	match event.keycode:
		KEY_1: select_source("water-river-01")
		KEY_2: select_source("water-river-02")
		KEY_3: select_source("water-lake-01")
		KEY_F1: set_view("perfil")
		KEY_F2: set_view("altura-raposa")
		KEY_F3: set_view("superior")
		KEY_M: mouth_marker.visible = not mouth_marker.visible

func _process(_delta: float) -> void:
	if is_instance_valid(mouth_marker) and is_instance_valid(_nose_mesh) and _nose_surface >= 0:
		mouth_marker.global_position = _nearest_nose_point(_nose_mesh, _nose_surface)

func select_source(object_id: String) -> void:
	if not _water_objects.has(object_id):
		return
	_active_id = object_id
	var item: Dictionary = _water_objects[object_id]
	var anchor: Dictionary = item.interaction_position
	var source: Dictionary = item.position
	var anchor_xz := Vector3(float(anchor.x), 0.0, float(anchor.z))
	var direction := Vector2(float(source.x) - float(anchor.x), float(source.z) - float(anchor.z)).normalized()
	assert(bool(world.call("set_authorized_position", anchor_xz)), "Âncora de bancada inválido: %s" % object_id)
	movement.call("set_direction", direction)
	profile_plot.source_name = object_id
	profile_plot.points = _profile_samples(item, anchor)
	profile_plot.queue_redraw()
	var surface_y := _water_height_at(float(source.x), float(source.z))
	var ground_y := float(terrain.call("height_at", float(anchor.x), float(anchor.z)))
	info_label.text = "%s\nFonte Godot: (%.3f, %.3f, %.3f)\nApoio: (%.3f, %.3f, %.3f) | água−solo: %.3f m\nAlcance lógico: 1,5 m | máscara caminhável: %s\nF1 perfil · F2 altura da raposa · F3 superior · M focinho" % [object_id,
		float(source.x), float(source.y), float(source.z), float(anchor.x), ground_y, float(anchor.z), surface_y - ground_y,
		str(terrain.call("is_walkable_at", float(anchor.x), float(anchor.z), movement.get("max_slope_degrees")))]
	_apply_view()

func set_view(view_name: String) -> void:
	_view = view_name
	_apply_view()

func play_pose(animation_name: StringName, loop: bool = true) -> bool:
	return bool(animation_controller.call("play_visual_animation", animation_name, loop, 1.0))

func get_measurements() -> Dictionary:
	mouth_marker.global_position = _nearest_nose_point(_nose_mesh, _nose_surface)
	var item: Dictionary = _water_objects[_active_id]
	var anchor: Dictionary = item.interaction_position
	var source: Dictionary = item.position
	var mouth := mouth_marker.global_position
	var water_sample := _nearest_water_sample(mouth, str(item.object_id))
	var support := _foot_support()
	return {
		"entity_id": _active_id,
		"source_godot_xyz": item.position,
		"interaction_godot_xyz": item.interaction_position,
		"source_python_xy_v2": [float(source.x), -float(source.z)],
		"anchor_python_xy_v2": [float(anchor.x), -float(anchor.z)],
		"mouth_contact_point_world": mouth,
		"fox_local_mouth_contact_point": fox.to_local(mouth),
		"fox_global_basis": fox.global_basis,
		"mouth_to_nearest_rendered_water_horizontal_m": water_sample.horizontal_m,
		"mouth_to_nearest_rendered_water_vertical_m": water_sample.vertical_m,
		"mouth_to_nearest_rendered_water_3d_m": water_sample.distance_3d_m,
		"mouth_to_water_edge_horizontal_m": water_sample.edge_horizontal_m,
		"mouth_projection_inside_water_mesh": water_sample.projection_inside_mesh,
		"nearest_water_point_world": water_sample.point,
		"terrain_support": support,
		"feet_local": _foot_local_points(),
		"terrain_slope_degrees": _terrain_slope_at(float(anchor.x), float(anchor.z)),
		"source_surface_y": _water_height_at(float(source.x), float(source.z)),
		"water_mesh_has_sample_at_source": water_sample.found,
		"fox_world_origin": fox.global_position
	}

func _create_mouth_marker() -> void:
	_nose_mesh = fox.find_child("Fox", true, false) as MeshInstance3D
	assert(_nose_mesh != null and _nose_mesh.skin != null, "Fox skinned mesh/skin ausente")
	for surface in _nose_mesh.mesh.get_surface_count():
		var material := _nose_mesh.mesh.surface_get_material(surface)
		if material != null and material.resource_name == "Black":
			_nose_surface = surface
	assert(_nose_surface >= 0, "Material Black do focinho não encontrado")
	var rest_points := _skinned_points(_nose_mesh, _nose_surface, true)
	assert(not rest_points.is_empty(), "Vértices skinned do focinho ausentes")
	var max_z := -INF
	for point in rest_points:
		max_z = maxf(max_z, fox.to_local(point).z)
	var nose_tip := Vector3.ZERO
	var tip_count := 0
	for point in rest_points:
		if max_z - fox.to_local(point).z <= 0.0015:
			nose_tip += skeleton.to_local(point)
			tip_count += 1
	nose_tip /= float(maxi(tip_count, 1))
	var head := skeleton.find_bone("Head")
	assert(head >= 0)
	var head_rest := skeleton.get_bone_global_rest(head)
	var attachment := BoneAttachment3D.new()
	attachment.name = "HeadBoneAttachment"
	attachment.bone_name = "Head"
	skeleton.add_child(attachment)
	var bone_estimate := Marker3D.new()
	bone_estimate.name = "BoneAttachmentNoseEstimate"
	bone_estimate.position = head_rest.affine_inverse() * nose_tip
	attachment.add_child(bone_estimate)
	_add_marker_sphere(bone_estimate, Color("3f8cff"), 0.014)
	mouth_marker = Marker3D.new()
	mouth_marker.name = "MouthContactPoint"
	add_child(mouth_marker)
	var nose_visual := MeshInstance3D.new()
	nose_visual.name = "MouthContactPointVisual"
	var sphere := SphereMesh.new()
	sphere.radius = 0.018
	sphere.height = 0.036
	nose_visual.mesh = sphere
	var material := _marker_material(Color("ff3b30"))
	nose_visual.material_override = material
	mouth_marker.add_child(nose_visual)
	await get_tree().process_frame
	mouth_marker.global_position = _nearest_nose_point(_nose_mesh, _nose_surface)
	var marker_error := mouth_marker.global_position.distance_to(_nearest_nose_point(_nose_mesh, _nose_surface))
	assert(marker_error < 0.001, "Marker geométrico não coincide com o focinho: %.4f m" % marker_error)

func _add_marker_sphere(parent: Node3D, color: Color, radius: float) -> void:
	var visual := MeshInstance3D.new()
	var sphere := SphereMesh.new()
	sphere.radius = radius
	sphere.height = radius * 2.0
	visual.mesh = sphere
	visual.material_override = _marker_material(color)
	parent.add_child(visual)

func _marker_material(color: Color) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.albedo_color = color
	material.emission_enabled = true
	material.emission = color
	return material

func _create_source_markers() -> void:
	for object_id in _water_objects:
		var item: Dictionary = _water_objects[object_id]
		for field in ["position", "interaction_position"]:
			var p: Dictionary = item[field]
			var marker := MeshInstance3D.new()
			marker.name = "%s_%s" % [object_id, field]
			var ball := SphereMesh.new()
			ball.radius = 0.09 if field == "position" else 0.055
			ball.height = ball.radius * 2.0
			marker.mesh = ball
			var material := StandardMaterial3D.new()
			material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
			material.albedo_color = Color("35c9e8") if field == "position" else Color("ffe45e")
			material.emission_enabled = true
			material.emission = material.albedo_color
			marker.material_override = material
			world.add_child(marker)
			marker.global_position = Vector3(float(p.x), float(p.y), float(p.z))

func _create_overlay() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var panel := PanelContainer.new()
	panel.position = Vector2(14, 14)
	panel.size = Vector2(430, 140)
	layer.add_child(panel)
	info_label = Label.new()
	info_label.add_theme_font_size_override("font_size", 14)
	panel.add_child(info_label)
	profile_plot = ProfilePlot.new()
	profile_plot.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	profile_plot.offset_left = -530
	profile_plot.offset_top = 14
	profile_plot.offset_right = -14
	profile_plot.offset_bottom = 284
	layer.add_child(profile_plot)

func _apply_view() -> void:
	if world == null or terrain == null:
		return
	var item: Dictionary = _water_objects[_active_id]
	var source: Dictionary = item.position
	var anchor: Dictionary = item.interaction_position
	var source_xz := Vector2(float(source.x), float(source.z))
	var anchor_xz := Vector2(float(anchor.x), float(anchor.z))
	var axis := (source_xz - anchor_xz).normalized()
	var midpoint := (source_xz + anchor_xz) * 0.5
	var surface_y := _water_height_at(float(source.x), float(source.z))
	var focus := Vector3(midpoint.x, (float(anchor.y) + surface_y) * 0.5, midpoint.y)
	var camera := world.get_node("IntegratedPreview/PreviewCamera") as Camera3D
	camera.current = true
	if _view == "superior":
		camera.projection = Camera3D.PROJECTION_ORTHOGONAL
		camera.size = 6.0
		camera.global_position = focus + Vector3.UP * 7.0
		camera.look_at(focus, Vector3.FORWARD)
	else:
		camera.projection = Camera3D.PROJECTION_PERSPECTIVE
		camera.fov = 46.0 if _view == "perfil" else 38.0
		var side := Vector3(-axis.y, 0.0, axis.x)
		var distance := 5.0 if _view == "perfil" else 2.6
		var height := 1.8 if _view == "perfil" else 0.75
		camera.global_position = focus + side * distance + Vector3.UP * height
		camera.look_at(focus + Vector3.UP * 0.1, Vector3.UP)

func _profile_samples(item: Dictionary, anchor: Dictionary) -> Array[Dictionary]:
	var source: Dictionary = item.position
	var a := Vector2(float(anchor.x), float(anchor.z))
	var s := Vector2(float(source.x), float(source.z))
	var axis := (a - s).normalized()
	var samples: Array[Dictionary] = []
	for index in range(-24, 25):
		var offset := float(index) * 0.25
		var p := s + axis * offset
		var ground := float(terrain.call("height_at", p.x, p.y))
		var surface := _water_height_at(p.x, p.y)
		samples.append({"offset_m": offset, "terrain_y": ground,
			"water_y": surface if _has_water_sample(p.x, p.y) else null})
	return samples

func _water_height_at(x: float, z: float) -> float:
	if _active_id == "water-lake-01":
		return float(water.get("lake_level_m")) + float(water.get("lake_surface_offset_m"))
	return float(water.call("_river_level_with_lake_transition", z)) + float(water.get("river_surface_offset_m"))

func _has_water_sample(x: float, z: float) -> bool:
	var lake_mesh := water.get_node("LakeSurface") as MeshInstance3D
	var river_mesh := water.get_node("RiverSurface") as MeshInstance3D
	return _mesh_has_xz(lake_mesh, x, z) or _mesh_has_xz(river_mesh, x, z)

func _mesh_has_xz(instance: MeshInstance3D, x: float, z: float) -> bool:
	if instance.mesh == null:
		return false
	for surface in instance.mesh.get_surface_count():
		var arrays := instance.mesh.surface_get_arrays(surface)
		var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
		for i in range(0, indices.size(), 3):
			var a := instance.to_global(vertices[indices[i]])
			var b := instance.to_global(vertices[indices[i + 1]])
			var c := instance.to_global(vertices[indices[i + 2]])
			if _point_in_triangle_xz(Vector2(x, z), Vector2(a.x, a.z), Vector2(b.x, b.z), Vector2(c.x, c.z)):
				return true
	return false

func _point_in_triangle_xz(p: Vector2, a: Vector2, b: Vector2, c: Vector2) -> bool:
	var d := (b.y - c.y) * (a.x - c.x) + (c.x - b.x) * (a.y - c.y)
	if absf(d) < 0.000001:
		return false
	var u := ((b.y - c.y) * (p.x - c.x) + (c.x - b.x) * (p.y - c.y)) / d
	var v := ((c.y - a.y) * (p.x - c.x) + (a.x - c.x) * (p.y - c.y)) / d
	return u >= -0.00001 and v >= -0.00001 and u + v <= 1.00001

func _nearest_water_sample(point: Vector3, object_id: String) -> Dictionary:
	var best := {"found": false, "distance_3d_m": INF, "horizontal_m": INF, "vertical_m": INF,
		"edge_horizontal_m": INF, "projection_inside_mesh": false, "point": Vector3.ZERO}
	var names := ["LakeSurface"] if object_id == "water-lake-01" else ["RiverSurface", "LakeSurface"]
	for mesh_name in names:
		var instance := water.get_node(mesh_name) as MeshInstance3D
		if instance.mesh == null:
			continue
		for surface in instance.mesh.get_surface_count():
			var arrays := instance.mesh.surface_get_arrays(surface)
			var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
			for i in range(0, indices.size(), 3):
				var a := instance.to_global(vertices[indices[i]])
				var b := instance.to_global(vertices[indices[i + 1]])
				var c := instance.to_global(vertices[indices[i + 2]])
				var candidate := _closest_point_triangle_3d(point, a, b, c)
				var distance := point.distance_to(candidate)
				if distance < float(best.distance_3d_m):
					var p_xz := Vector2(point.x, point.z)
					var inside := _point_in_triangle_xz(p_xz, Vector2(a.x, a.z), Vector2(b.x, b.z), Vector2(c.x, c.z))
					var edge := _closest_point_triangle_xz(p_xz, a, b, c)
					best = {"found": true, "distance_3d_m": distance,
						"horizontal_m": Vector2(point.x - candidate.x, point.z - candidate.z).length(),
						"vertical_m": point.y - candidate.y,
						"edge_horizontal_m": p_xz.distance_to(edge),
						"projection_inside_mesh": inside, "point": candidate}
	return best

func _closest_point_triangle_3d(p: Vector3, a: Vector3, b: Vector3, c: Vector3) -> Vector3:
	var ab := b - a
	var ac := c - a
	var ap := p - a
	var d1 := ab.dot(ap)
	var d2 := ac.dot(ap)
	if d1 <= 0.0 and d2 <= 0.0:
		return a
	var bp := p - b
	var d3 := ab.dot(bp)
	var d4 := ac.dot(bp)
	if d3 >= 0.0 and d4 <= d3:
		return b
	var vc := d1 * d4 - d3 * d2
	if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
		return a + ab * (d1 / (d1 - d3))
	var cp := p - c
	var d5 := ab.dot(cp)
	var d6 := ac.dot(cp)
	if d6 >= 0.0 and d5 <= d6:
		return c
	var vb := d5 * d2 - d1 * d6
	if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
		return a + ac * (d2 / (d2 - d6))
	var va := d3 * d6 - d5 * d4
	if va <= 0.0 and d4 - d3 >= 0.0 and d5 - d6 >= 0.0:
		return b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))
	var denominator := 1.0 / (va + vb + vc)
	var v := vb * denominator
	var w := vc * denominator
	return a + ab * v + ac * w

func _closest_point_triangle_xz(p: Vector2, a3: Vector3, b3: Vector3, c3: Vector3) -> Vector2:
	var a := Vector2(a3.x, a3.z)
	var b := Vector2(b3.x, b3.z)
	var c := Vector2(c3.x, c3.z)
	if _point_in_triangle_xz(p, a, b, c):
		return p
	var ab := _closest_point_segment(p, a, b)
	var bc := _closest_point_segment(p, b, c)
	var ca := _closest_point_segment(p, c, a)
	return ab if p.distance_squared_to(ab) <= minf(p.distance_squared_to(bc), p.distance_squared_to(ca)) else bc if p.distance_squared_to(bc) <= p.distance_squared_to(ca) else ca

func _closest_point_segment(p: Vector2, a: Vector2, b: Vector2) -> Vector2:
	var t := clampf((p - a).dot(b - a) / maxf((b - a).length_squared(), 0.000001), 0.0, 1.0)
	return a + (b - a) * t

func _barycentric_y(p: Vector2, a: Vector3, b: Vector3, c: Vector3) -> float:
	var av := Vector2(a.x, a.z)
	var bv := Vector2(b.x, b.z)
	var cv := Vector2(c.x, c.z)
	var d := (bv.y - cv.y) * (av.x - cv.x) + (cv.x - bv.x) * (av.y - cv.y)
	if absf(d) < 0.000001:
		return (a.y + b.y + c.y) / 3.0
	var u := ((bv.y - cv.y) * (p.x - cv.x) + (cv.x - bv.x) * (p.y - cv.y)) / d
	var v := ((cv.y - av.y) * (p.x - cv.x) + (av.x - cv.x) * (p.y - cv.y)) / d
	return u * a.y + v * b.y + (1.0 - u - v) * c.y

func _skinned_points(mesh_instance: MeshInstance3D, surface: int, use_rest: bool) -> Array[Vector3]:
	var points: Array[Vector3] = []
	var skeleton_node := mesh_instance.get_node(mesh_instance.skeleton) as Skeleton3D
	var arrays := mesh_instance.mesh.surface_get_arrays(surface)
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var bones: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
	var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
	for vertex_index in vertices.size():
		var transformed := Vector3.ZERO
		var total_weight := 0.0
		for influence in 4:
			var slot := vertex_index * 4 + influence
			var weight := weights[slot]
			if weight <= 0.0:
				continue
			var bind_index := bones[slot]
			var bone := skeleton_node.find_bone(String(mesh_instance.skin.get_bind_name(bind_index)))
			if bone < 0:
				continue
			var pose := skeleton_node.get_bone_global_rest(bone) if use_rest else skeleton_node.get_bone_global_pose(bone)
			transformed += (pose * mesh_instance.skin.get_bind_pose(bind_index) * vertices[vertex_index]) * weight
			total_weight += weight
		if total_weight > 0.0:
			points.append(skeleton_node.to_global(transformed / total_weight))
		else:
			points.append(mesh_instance.to_global(vertices[vertex_index]))
	return points

func _nearest_nose_point(mesh_instance: MeshInstance3D, nose_surface: int) -> Vector3:
	var points := _skinned_points(mesh_instance, nose_surface, false)
	var max_z := -INF
	for point in points:
		max_z = maxf(max_z, fox.to_local(point).z)
	var result := Vector3.ZERO
	var count := 0
	for point in points:
		if max_z - fox.to_local(point).z <= 0.0015:
			result += point
			count += 1
	return result / float(maxi(count, 1))

func _foot_support() -> Dictionary:
	var names := ["FF.L", "FF.R", "FFB.L", "FFB.R"]
	var values: Dictionary = {}
	for bone_name in names:
		var index := skeleton.find_bone(bone_name)
		if index < 0:
			continue
		var point := skeleton.to_global(skeleton.get_bone_global_pose(index).origin)
		var local: Vector3 = terrain.to_local(point)
		var ground: float = terrain.to_global(Vector3(local.x, float(terrain.call("height_at", local.x, local.z)), local.z)).y
		values[bone_name] = {"world": point, "ground_clearance_m": point.y - ground}
	return values

func _foot_local_points() -> Dictionary:
	var names := ["FF.L", "FF.R", "FFB.L", "FFB.R"]
	var values: Dictionary = {}
	for bone_name in names:
		var index := skeleton.find_bone(bone_name)
		if index >= 0:
			var point := skeleton.to_global(skeleton.get_bone_global_pose(index).origin)
			values[bone_name] = fox.to_local(point)
	return values

func _terrain_slope_at(x: float, z: float) -> float:
	var slope_x := (float(terrain.call("height_at", x + 1.0, z)) - float(terrain.call("height_at", x - 1.0, z)))*0.5
	var slope_z := (float(terrain.call("height_at", x, z + 1.0)) - float(terrain.call("height_at", x, z - 1.0)))*0.5
	return rad_to_deg(atan(sqrt(slope_x * slope_x + slope_z * slope_z)))
