@tool
extends Node3D

## Visual-only water preview. Geometry is derived from the authoritative
## terrain profile, but this node adds no collision and changes no walkability.

@export_node_path("MeshInstance3D") var terrain_path: NodePath = NodePath("../../Terrain/TerrainMesh")

@export_group("Níveis e resolução")
@export_range(-5.0, 25.0, 0.05, "suffix:m") var lake_level_m := 0.15:
	set(value):
		lake_level_m = value
		_request_rebuild()
@export_range(0.0, 0.6, 0.005, "suffix:m") var lake_surface_offset_m := 0.3:
	set(value):
		lake_surface_offset_m = value
		_request_rebuild()
@export_range(0.0, 0.5, 0.01, "suffix:m") var lake_shore_overlap_m := 0.2:
	set(value):
		lake_shore_overlap_m = clampf(value, 0.0, 0.5)
		_request_rebuild()
@export_range(0.5, 4.0, 0.25, "suffix:m") var river_sample_spacing_m := 1.0:
	set(value):
		river_sample_spacing_m = clampf(value, 0.5, 4.0)
		_request_rebuild()
@export_range(0.0, 1.0, 0.01) var river_surface_offset_m := 0.025:
	set(value):
		river_surface_offset_m = value
		_request_rebuild()

@export_group("Cores da água", "water_")
@export var water_shallow_color := Color("70B6C3"):
	set(value):
		water_shallow_color = value
		_request_material_update()
@export var water_middle_color := Color("508FA4"):
	set(value):
		water_middle_color = value
		_request_material_update()
@export var water_deep_color := Color("366F86"):
	set(value):
		water_deep_color = value
		_request_material_update()
@export var water_foam_color := Color("DBEEF0"):
	set(value):
		water_foam_color = value
		_request_material_update()
@export_range(0.35, 1.0, 0.01) var water_transparency := 1.0:
	set(value):
		water_transparency = clampf(value, 0.35, 1.0)
		_request_material_update()

@export_group("Ondulações")
@export_range(0.0, 0.5, 0.01) var wave_intensity := 0.08:
	set(value):
		wave_intensity = clampf(value, 0.0, 0.5)
		_request_material_update()
@export_range(0.0, 2.0, 0.01) var wave_speed := 0.28:
	set(value):
		wave_speed = clampf(value, 0.0, 2.0)
		_request_material_update()
@export_range(0.0, 3.0, 0.01) var river_current_speed := 0.42:
	set(value):
		river_current_speed = clampf(value, 0.0, 3.0)
		_request_material_update()

@export_group("Reflexos e margens")
@export_range(0.0, 0.5, 0.01) var reflection_intensity := 0.12:
	set(value):
		reflection_intensity = clampf(value, 0.0, 0.5)
		_request_material_update()
@export_range(0.0, 0.5, 0.01) var fresnel_intensity := 0.16:
	set(value):
		fresnel_intensity = clampf(value, 0.0, 0.5)
		_request_material_update()
@export_range(0.0, 1.0, 0.01) var foam_intensity := 0.14:
	set(value):
		foam_intensity = clampf(value, 0.0, 1.0)
		_request_material_update()
@export_range(0.05, 1.0, 0.01) var depth_transition := 0.62:
	set(value):
		depth_transition = clampf(value, 0.05, 1.0)
		_request_material_update()

@export_tool_button("Regenerar superfícies de água") var regenerate_button: Callable = rebuild_water

const WATER_SHADER: Shader = preload("res://shaders/stylized_water.gdshader")
const MAP_HALF := 125.0
const RIVER_START_Z := -125.0
const RIVER_END_Z := 125.0
const LAKE_JOIN_BLEND_M := 9.0
const LAKE_CLIP_EPSILON_M := 0.20
const LAKE_OUTLINE_SEGMENTS := 128
const LAKE_RADIAL_RINGS := 6
const SHORE_SCAN_STEP := 0.025
const SHORE_SCAN_MAX := 1.4
const RIVER_UNDERLAP_DEPTH_M := 0.06
const RIVER_MAX_SURFACE_ABOVE_CHANNEL_M := 1.2

var _terrain: Node
var _river_mesh_instance: MeshInstance3D
var _lake_mesh_instance: MeshInstance3D
var _lake_outline := PackedVector2Array()
var _rebuild_queued := false
var _building := false


func _ready() -> void:
	_terrain = get_node_or_null(terrain_path)
	_river_mesh_instance = get_node_or_null("RiverSurface") as MeshInstance3D
	_lake_mesh_instance = get_node_or_null("LakeSurface") as MeshInstance3D
	if _terrain == null or _river_mesh_instance == null or _lake_mesh_instance == null:
		push_error("WaterPreview3D requer TerrainMesh, RiverSurface e LakeSurface.")
		return
	_apply_materials()
	rebuild_water()


func _request_material_update() -> void:
	if is_inside_tree():
		call_deferred("_apply_materials")


func _request_rebuild() -> void:
	if not is_inside_tree() or _building or _rebuild_queued:
		return
	_rebuild_queued = true
	call_deferred("_deferred_rebuild")


func _deferred_rebuild() -> void:
	_rebuild_queued = false
	rebuild_water()


func _apply_materials() -> void:
	if not is_instance_valid(_river_mesh_instance):
		_river_mesh_instance = get_node_or_null("RiverSurface") as MeshInstance3D
	if not is_instance_valid(_lake_mesh_instance):
		_lake_mesh_instance = get_node_or_null("LakeSurface") as MeshInstance3D
	if not is_instance_valid(_river_mesh_instance) or not is_instance_valid(_lake_mesh_instance):
		return
	var river_material := _make_material(true)
	var lake_material := _make_material(false)
	_river_mesh_instance.material_override = river_material
	_lake_mesh_instance.material_override = lake_material


func _make_material(is_flowing: bool) -> ShaderMaterial:
	var material := ShaderMaterial.new()
	material.shader = WATER_SHADER
	material.set_shader_parameter("atmosphere_tint", Color.WHITE)
	material.set_shader_parameter("atmosphere_brightness", 1.0)
	material.set_shader_parameter("shallow_color", water_shallow_color)
	material.set_shader_parameter("middle_color", water_middle_color)
	material.set_shader_parameter("deep_color", water_deep_color)
	material.set_shader_parameter("foam_color", water_foam_color)
	material.set_shader_parameter("water_opacity", water_transparency)
	material.set_shader_parameter("wave_strength", wave_intensity * (1.0 if is_flowing else 0.38))
	material.set_shader_parameter("wave_speed", wave_speed)
	material.set_shader_parameter("current_speed", river_current_speed)
	material.set_shader_parameter("reflection_intensity", reflection_intensity)
	material.set_shader_parameter("fresnel_intensity", fresnel_intensity)
	material.set_shader_parameter("foam_intensity", foam_intensity if is_flowing else foam_intensity * 0.35)
	material.set_shader_parameter("depth_transition", depth_transition)
	material.set_shader_parameter("flowing_water", is_flowing)
	return material


## Alters only the unshaded surface colors; river/lake geometry and levels are untouched.
func set_atmosphere_look(tint: Color, brightness: float) -> void:
	for surface_name in ["RiverSurface", "LakeSurface"]:
		var surface := get_node_or_null(surface_name) as MeshInstance3D
		if surface == null:
			continue
		var material := surface.material_override as ShaderMaterial
		if material == null:
			continue
		material.set_shader_parameter("atmosphere_tint", tint)
		material.set_shader_parameter("atmosphere_brightness", clampf(brightness, 0.35, 1.1))


func rebuild_water() -> void:
	if _building:
		return
	if not is_instance_valid(_terrain):
		_terrain = get_node_or_null(terrain_path)
	if not is_instance_valid(_terrain):
		push_error("Não foi possível localizar o terreno para gerar a água.")
		return
	if not is_instance_valid(_river_mesh_instance):
		_river_mesh_instance = get_node_or_null("RiverSurface") as MeshInstance3D
	if not is_instance_valid(_lake_mesh_instance):
		_lake_mesh_instance = get_node_or_null("LakeSurface") as MeshInstance3D
	if not is_instance_valid(_river_mesh_instance) or not is_instance_valid(_lake_mesh_instance):
		return
	_building = true
	_lake_outline = _build_lake_outline()
	_river_mesh_instance.mesh = _build_river_mesh()
	_lake_mesh_instance.mesh = _build_lake_mesh()
	_apply_materials()
	_building = false


func _build_river_mesh() -> ArrayMesh:
	var mesh := ArrayMesh.new()
	var vertices := PackedVector3Array()
	var normals := PackedVector3Array()
	var uvs := PackedVector2Array()
	var colors := PackedColorArray()
	var indices := PackedInt32Array()
	var spacing := maxf(river_sample_spacing_m, 0.5)
	var row_count := int(ceil((RIVER_END_Z - RIVER_START_Z) / spacing))
	var arc_distance := 0.0
	var previous_center := Vector2.ZERO
	var rows: Array[Dictionary] = []
	rows.resize(row_count + 1)
	for row in range(row_count + 1):
		var z := RIVER_START_Z + minf(float(row) * spacing, RIVER_END_Z - RIVER_START_Z)
		var center_x: float = _terrain.river_center_x(z)
		var center := Vector2(center_x, z)
		if row > 0:
			arc_distance += center.distance_to(previous_center)
		previous_center = center
		var half_width: float = _terrain.river_half_width_at(z)
		var left_x := center_x - half_width
		var right_x := center_x + half_width
		var center_in_lake: bool = water_contains_point(center_x, z)
		if not center_in_lake:
			left_x = _clip_river_bank_to_lake(center_x, z, left_x)
			right_x = _clip_river_bank_to_lake(center_x, z, right_x)
		var y := _river_level_with_lake_transition(z) + river_surface_offset_m
		var all_in_lake := water_contains_point(left_x, z) and water_contains_point(center_x, z) and water_contains_point(right_x, z)
		rows[row] = {"z": z, "center_x": center_x, "left_x": left_x, "right_x": right_x,
			"distance": arc_distance, "y": y, "in_lake": center_in_lake, "all_in_lake": all_in_lake}
	for row in range(row_count):
		var a: Dictionary = rows[row]
		var b: Dictionary = rows[row + 1]
		if a.all_in_lake and b.all_in_lake:
			continue
		var start := vertices.size()
		var a_left_y: float = a.y - (RIVER_UNDERLAP_DEPTH_M if water_contains_point(a.left_x, a.z) else 0.0)
		var a_center_y: float = a.y - (RIVER_UNDERLAP_DEPTH_M if water_contains_point(a.center_x, a.z) else 0.0)
		var a_right_y: float = a.y - (RIVER_UNDERLAP_DEPTH_M if water_contains_point(a.right_x, a.z) else 0.0)
		var b_left_y: float = b.y - (RIVER_UNDERLAP_DEPTH_M if water_contains_point(b.left_x, b.z) else 0.0)
		var b_center_y: float = b.y - (RIVER_UNDERLAP_DEPTH_M if water_contains_point(b.center_x, b.z) else 0.0)
		var b_right_y: float = b.y - (RIVER_UNDERLAP_DEPTH_M if water_contains_point(b.right_x, b.z) else 0.0)
		_append_river_vertex(Vector3(a.left_x, a_left_y, a.z), Vector2(0.0, a.distance), 1.0, vertices, normals, uvs, colors)
		_append_river_vertex(Vector3(a.center_x, a_center_y, a.z), Vector2(0.5, a.distance), 0.0, vertices, normals, uvs, colors)
		_append_river_vertex(Vector3(a.right_x, a_right_y, a.z), Vector2(1.0, a.distance), 1.0, vertices, normals, uvs, colors)
		_append_river_vertex(Vector3(b.left_x, b_left_y, b.z), Vector2(0.0, b.distance), 1.0, vertices, normals, uvs, colors)
		_append_river_vertex(Vector3(b.center_x, b_center_y, b.z), Vector2(0.5, b.distance), 0.0, vertices, normals, uvs, colors)
		_append_river_vertex(Vector3(b.right_x, b_right_y, b.z), Vector2(1.0, b.distance), 1.0, vertices, normals, uvs, colors)
		# Vertex order is chosen for upward-facing normals in Godot's X/Y/Z space.
		indices.append_array(PackedInt32Array([
			start, start + 3, start + 1, start + 1, start + 3, start + 4,
			start + 1, start + 4, start + 2, start + 2, start + 4, start + 5,
		]))
	if not indices.is_empty():
		var arrays := []
		arrays.resize(Mesh.ARRAY_MAX)
		arrays[Mesh.ARRAY_VERTEX] = vertices
		arrays[Mesh.ARRAY_NORMAL] = normals
		arrays[Mesh.ARRAY_TEX_UV] = uvs
		arrays[Mesh.ARRAY_COLOR] = colors
		arrays[Mesh.ARRAY_INDEX] = indices
		mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh


func _append_river_vertex(point: Vector3, uv: Vector2, shore: float,
		vertices: PackedVector3Array, normals: PackedVector3Array,
		uvs: PackedVector2Array, colors: PackedColorArray) -> void:
	vertices.append(point)
	normals.append(Vector3.UP)
	uvs.append(uv)
	colors.append(Color(shore, 0.0, 0.0, 1.0))


func water_contains_point(x: float, z: float) -> bool:
	return not _lake_outline.is_empty() and Geometry2D.is_point_in_polygon(Vector2(x, z), _lake_outline)


func _clip_river_bank_to_lake(center_x: float, z: float, bank_x: float) -> float:
	if not water_contains_point(bank_x, z):
		return bank_x
	var outside_x := center_x
	var inside_x := bank_x
	for _iteration in range(14):
		var middle_x := (outside_x + inside_x) * 0.5
		if water_contains_point(middle_x, z):
			inside_x = middle_x
		else:
			outside_x = middle_x
	return outside_x + signf(bank_x - center_x) * LAKE_CLIP_EPSILON_M


func _river_level_with_lake_transition(z: float) -> float:
	var base_level: float = _terrain.river_level(z)
	var center_x: float = _terrain.river_center_x(z)
	var river_join_level := lake_level_m + lake_surface_offset_m - river_surface_offset_m
	if water_contains_point(center_x, z):
		return river_join_level
	var shore_distance := _distance_to_lake_outline(Vector2(center_x, z))
	if shore_distance < LAKE_JOIN_BLEND_M:
		var blend := 1.0 - smoothstep(0.0, LAKE_JOIN_BLEND_M, shore_distance)
		return lerpf(base_level, river_join_level, blend)
	# The nominal profile can be above the uncarved ground in the north/east
	# lowlands. The terrain generator then cuts a channel below that ground, but
	# cannot raise its banks; clamp the visible surface to the generated channel
	# floor instead of drawing a suspended ribbon. Keep the lake join untouched.
	var channel_floor := float(_terrain.height_at(center_x, z))
	var channel_surface_limit := channel_floor + RIVER_MAX_SURFACE_ABOVE_CHANNEL_M - river_surface_offset_m
	return minf(base_level, channel_surface_limit)


func _distance_to_lake_outline(point: Vector2) -> float:
	var nearest_squared := INF
	for index in range(_lake_outline.size()):
		var a := _lake_outline[index]
		var b := _lake_outline[(index + 1) % _lake_outline.size()]
		var segment := b - a
		var t := clampf((point - a).dot(segment) / maxf(segment.length_squared(), 0.0001), 0.0, 1.0)
		nearest_squared = minf(nearest_squared, point.distance_squared_to(a + segment * t))
	return sqrt(nearest_squared)


func _build_lake_outline() -> PackedVector2Array:
	var outline := PackedVector2Array()
	var radial_fractions := PackedFloat32Array()
	var center: Vector2 = _terrain.LAKE_CENTER
	# Trace the geographic waterline at the configured level. The rendered
	# surface then sits slightly above it to keep the two meshes from z-fighting.
	var surface_y := lake_level_m
	for segment in range(LAKE_OUTLINE_SEGMENTS):
		var angle := TAU * float(segment) / float(LAKE_OUTLINE_SEGMENTS)
		var basin_edge: Vector2 = _terrain.lake_edge_point(angle)
		var radial_vector := basin_edge - center
		var previous_t := 0.0
		var previous_underwater := float(_terrain.height_at(center.x, center.y)) <= surface_y
		var shoreline_t := 1.0
		var found_shoreline := false
		var sample_count := int(ceil(SHORE_SCAN_MAX / SHORE_SCAN_STEP))
		for sample in range(1, sample_count + 1):
			var t := minf(float(sample) * SHORE_SCAN_STEP, SHORE_SCAN_MAX)
			var point := center + radial_vector * t
			var underwater := float(_terrain.height_at(point.x, point.y)) <= surface_y
			if previous_underwater and not underwater:
				var low := previous_t
				var high := t
				for _iteration in range(12):
					var middle := (low + high) * 0.5
					var probe := center + radial_vector * middle
					if float(_terrain.height_at(probe.x, probe.y)) <= surface_y:
						low = middle
					else:
						high = middle
				shoreline_t = (low + high) * 0.5
				found_shoreline = true
				break
			previous_t = t
			previous_underwater = underwater
		if not found_shoreline:
			# Keep the shared basin boundary as a safe fallback for unusually high water settings.
			shoreline_t = 1.0
		radial_fractions.append(shoreline_t)
	# Smooth isolated angular changes, then clamp inward wherever the terrain
	# would otherwise protrude through the waterline.
	var smoothed := radial_fractions.duplicate()
	for index in range(radial_fractions.size()):
		var sum := 0.0
		for neighbor_offset in range(-2, 3):
			var neighbor_index := posmod(index + neighbor_offset, radial_fractions.size())
			sum += radial_fractions[neighbor_index]
		smoothed[index] = lerpf(radial_fractions[index], sum / 5.0, 0.55)
	for index in range(smoothed.size()):
		var angle := TAU * float(index) / float(LAKE_OUTLINE_SEGMENTS)
		var basin_edge: Vector2 = _terrain.lake_edge_point(angle)
		var radial_vector := basin_edge - center
		var t := clampf(smoothed[index], 0.9, 1.0)
		var point := _shore_point(center, radial_vector, t)
		for _iteration in range(60):
			if float(_terrain.height_at(point.x, point.y)) <= lake_level_m + lake_surface_offset_m + 0.025:
				break
			t = maxf(0.0, t - 0.01)
			point = _shore_point(center, radial_vector, t)
		outline.append(point)
	return outline


func _shore_point(center: Vector2, radial_vector: Vector2, radius: float) -> Vector2:
	var point := center + radial_vector * radius
	return point + (point - center).normalized() * lake_shore_overlap_m


func _build_lake_mesh() -> ArrayMesh:
	var mesh := ArrayMesh.new()
	var lake_center: Vector2 = _terrain.LAKE_CENTER
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	var vertices := PackedVector3Array()
	var normals := PackedVector3Array()
	var uvs := PackedVector2Array()
	var colors := PackedColorArray()
	var indices := PackedInt32Array()
	var lake_surface_y := lake_level_m + lake_surface_offset_m
	vertices.append(Vector3(lake_center.x, lake_surface_y, lake_center.y))
	normals.append(Vector3.UP)
	uvs.append(Vector2(0.5, 0.5))
	colors.append(Color(0.0, 0.0, 0.0, 1.0))
	for ring in range(1, LAKE_RADIAL_RINGS + 1):
		var radius := float(ring) / float(LAKE_RADIAL_RINGS)
		for edge in _lake_outline:
			var point := lake_center.lerp(edge, radius)
			vertices.append(Vector3(point.x, lake_surface_y, point.y))
			normals.append(Vector3.UP)
			var normalized := Vector2((point.x - lake_center.x) / _terrain.LAKE_RADII.x,
				(point.y - lake_center.y) / _terrain.LAKE_RADII.y)
			uvs.append(Vector2(0.5 + normalized.x * 0.5, 0.5 + normalized.y * 0.5))
			colors.append(Color(radius, 0.0, 0.0, 1.0))
	var segment_count := _lake_outline.size()
	for segment in range(segment_count):
		var next := (segment + 1) % segment_count
		var first_ring_start := 1
		indices.append_array(PackedInt32Array([0, first_ring_start + next, first_ring_start + segment]))
	for ring in range(1, LAKE_RADIAL_RINGS):
		var inner_start := 1 + (ring - 1) * segment_count
		var outer_start := 1 + ring * segment_count
		for segment in range(segment_count):
			var next := (segment + 1) % segment_count
			var inner_a := inner_start + segment
			var inner_b := inner_start + next
			var outer_a := outer_start + segment
			var outer_b := outer_start + next
			indices.append_array(PackedInt32Array([
				inner_a, outer_b, outer_a, inner_a, inner_b, outer_b,
			]))
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_INDEX] = indices
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh
