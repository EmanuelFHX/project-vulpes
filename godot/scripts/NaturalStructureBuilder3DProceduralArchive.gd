@tool
extends Node3D

## Low-poly, editable natural shelters. Geometry is generated deterministically
## from this scene's exported configuration and remains outside the vegetation baker.
@export_enum("cave", "burrow", "hollow_log", "rock_shelter") var structure_kind := "cave"
@export var structure_id := "cave-01"
@export_range(1, 2, 1) var variant := 1

var _built := false
var _stone: StandardMaterial3D
var _inner_stone: StandardMaterial3D
var _soil: StandardMaterial3D
var _wood: StandardMaterial3D
var _inner_wood: StandardMaterial3D
static var _shared_materials: Dictionary = {}


func _ready() -> void:
	call_deferred("_build")


func _build() -> void:
	if _built:
		return
	_built = true
	for child in get_children():
		if child.get_meta("rap_world_005_generated_geometry", false):
			remove_child(child)
			child.free()
	_stone = _shared_material("stone", Color("73746d"))
	_inner_stone = _shared_material("inner_stone", Color("818078"))
	_soil = _shared_material("soil", Color("786650"))
	_wood = _shared_material("wood", Color("58432e"))
	_inner_wood = _shared_material("inner_wood", Color("30271f"))
	match structure_kind:
		"cave":
			_build_cave()
		"burrow":
			_build_burrow()
		"hollow_log":
			_build_hollow_log()
		"rock_shelter":
			_build_rock_shelter()
	_add_marker("Entrance", Vector3(0.0, _terrain_delta(0.0, 0.0) + 0.1, -0.15))
	_add_marker("Interior", _interior_point())
	_add_marker("RestPoint", _interior_point())
	_add_marker("Exit", Vector3(0.0, 0.0, 0.0 if structure_kind == "cave" else _exit_depth()))
	set_meta("natural_structure_id", structure_id)
	set_meta("natural_structure_kind", structure_kind)
	set_meta("functional_simulation_entity", false)


func _shared_material(key: String, color: Color) -> StandardMaterial3D:
	if _shared_materials.has(key):
		return _shared_materials[key] as StandardMaterial3D
	var result := StandardMaterial3D.new()
	result.albedo_color = color
	result.roughness = 1.0
	result.cull_mode = BaseMaterial3D.CULL_DISABLED
	_shared_materials[key] = result
	return result


func _interior_point() -> Vector3:
	match structure_kind:
		"cave": return Vector3(0.0, _terrain_delta(0.0, 9.2) + 0.15, 9.2)
		"burrow": return Vector3(0.0, _terrain_delta(0.0, 1.8) + 0.15, 1.8)
		"hollow_log": return Vector3(0.0, _terrain_delta(0.0, 2.0) + 0.15, 2.0)
		_: return Vector3(0.0, _terrain_delta(0.0, 0.8) + 0.15, 0.8)


func _exit_depth() -> float:
	return 4.6 if structure_kind == "hollow_log" else 2.5 if structure_kind == "burrow" else 1.6


func _add_marker(marker_name: String, marker_position: Vector3) -> void:
	var marker := Marker3D.new()
	marker.name = marker_name
	marker.position = marker_position
	marker.set_meta("visual_reference_only", true)
	marker.set_meta("rap_world_005_generated_geometry", true)
	add_child(marker)
	if owner != null:
		marker.owner = owner


func _mesh_instance(node_name: String, generated_mesh: Mesh, material: Material, at: Vector3 = Vector3.ZERO, rotation_value: Vector3 = Vector3.ZERO, scale_value: Vector3 = Vector3.ONE) -> MeshInstance3D:
	var instance := MeshInstance3D.new()
	instance.name = node_name
	instance.mesh = generated_mesh
	instance.material_override = material
	instance.position = at
	instance.rotation = rotation_value
	instance.scale = scale_value
	instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	instance.set_meta("rap_world_005_generated_geometry", true)
	add_child(instance)
	if owner != null:
		instance.owner = owner
	return instance


func _box(node_name: String, size: Vector3, at: Vector3, material: Material) -> void:
	var box := BoxMesh.new()
	box.size = size
	_mesh_instance(node_name, box, material, at)


func _rock(node_name: String, at: Vector3, size: Vector3, material: Material, seed_value: int) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	var rotation_value := Vector3(rng.randf_range(-0.12, 0.12), rng.randf_range(-0.5, 0.5), rng.randf_range(-0.12, 0.12))
	var faceted_rock := _faceted_rock_mesh(seed_value)
	var rock_material := (material as StandardMaterial3D).duplicate() as StandardMaterial3D
	var shade := rng.randf_range(0.91, 1.08)
	rock_material.albedo_color = Color(
		minf(1.0, rock_material.albedo_color.r * shade),
		minf(1.0, rock_material.albedo_color.g * shade),
		minf(1.0, rock_material.albedo_color.b * shade),
		rock_material.albedo_color.a
	)
	var grounded_at := at
	if at.y <= size.y * 0.5 + 0.15:
		grounded_at.y = _terrain_delta(at.x, at.z) + size.y * 0.43
	var rock_instance := _mesh_instance(node_name, faceted_rock, rock_material, grounded_at, rotation_value, size * 0.5)
	# Small overlapping facets self-shadow badly at this world scale; keep their faces readable.
	rock_instance.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF


func _faceted_rock_mesh(seed_value: int) -> ArrayMesh:
	var points: Array[Vector3] = [
		Vector3.UP, Vector3.DOWN, Vector3.RIGHT, Vector3.FORWARD,
		Vector3.LEFT, Vector3.BACK,
	]
	var faces: Array[Vector3i] = [
		Vector3i(0, 3, 2), Vector3i(0, 2, 5), Vector3i(0, 5, 4), Vector3i(0, 4, 3),
		Vector3i(1, 2, 3), Vector3i(1, 5, 2), Vector3i(1, 4, 5), Vector3i(1, 3, 4),
	]
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	for face in faces:
		var a: Vector3 = points[face.x]
		# Godot's FORWARD axis is -Z; reverse each template face to face normals outwards.
		var b: Vector3 = points[face.z]
		var c: Vector3 = points[face.y]
		var ab := (a + b).normalized()
		var bc := (b + c).normalized()
		var ca := (c + a).normalized()
		_add_rock_face(tool, _rock_vertex(a, seed_value), _rock_vertex(ab, seed_value), _rock_vertex(ca, seed_value))
		_add_rock_face(tool, _rock_vertex(ab, seed_value), _rock_vertex(b, seed_value), _rock_vertex(bc, seed_value))
		_add_rock_face(tool, _rock_vertex(ca, seed_value), _rock_vertex(bc, seed_value), _rock_vertex(c, seed_value))
		_add_rock_face(tool, _rock_vertex(ab, seed_value), _rock_vertex(bc, seed_value), _rock_vertex(ca, seed_value))
	return tool.commit()


func _add_rock_face(tool: SurfaceTool, a: Vector3, b: Vector3, c: Vector3) -> void:
	if (b - a).cross(c - a).dot(a + b + c) < 0.0:
		var swap := b
		b = c
		c = swap
	var face_normal := (b - a).cross(c - a).normalized()
	tool.set_normal(face_normal)
	tool.add_vertex(a)
	tool.set_normal(face_normal)
	tool.add_vertex(b)
	tool.set_normal(face_normal)
	tool.add_vertex(c)


func _rock_vertex(vertex: Vector3, seed_value: int) -> Vector3:
	var phase := float(seed_value % 997) * 0.017
	var wobble := 1.0 + 0.09 * sin(vertex.x * 7.3 + phase) * cos(vertex.y * 8.1 - phase) * sin(vertex.z * 6.7 + phase * 0.7)
	return vertex * wobble


func _terrain_delta(local_x: float, local_z: float) -> float:
	var terrain := get_node_or_null("../../WorldGeography3D/Terrain/TerrainMesh")
	if terrain == null or not terrain.has_method("height_at"):
		return 0.0
	var sample_world := global_transform * Vector3(local_x, 0.0, local_z)
	var sample_local: Vector3 = terrain.to_local(sample_world)
	return float(terrain.call("height_at", sample_local.x, sample_local.z)) + terrain.global_position.y - global_position.y


func _terrain_floor_mesh(width: float, length: float, z_offset: float, x_steps: int = 4, z_steps: int = 12) -> ArrayMesh:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	for zi in range(z_steps):
		var z0 := z_offset + length * float(zi) / float(z_steps)
		var z1 := z_offset + length * float(zi + 1) / float(z_steps)
		for xi in range(x_steps):
			var x0 := -width * 0.5 + width * float(xi) / float(x_steps)
			var x1 := -width * 0.5 + width * float(xi + 1) / float(x_steps)
			var p00 := Vector3(x0, _terrain_delta(x0, z0) + 0.04, z0)
			var p01 := Vector3(x0, _terrain_delta(x0, z1) + 0.04, z1)
			var p10 := Vector3(x1, _terrain_delta(x1, z0) + 0.04, z0)
			var p11 := Vector3(x1, _terrain_delta(x1, z1) + 0.04, z1)
			_add_triangle(tool, p00, p01, p10)
			_add_triangle(tool, p10, p01, p11)
	tool.generate_normals()
	return tool.commit()


func _organic_floor_mesh(radius_x: float, radius_z: float, center_z: float, seed_value: float = 0.0) -> ArrayMesh:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	var rings := 4
	var segments := 13
	for ring in range(rings):
		var inner_radius := float(ring) / float(rings)
		var outer_radius := float(ring + 1) / float(rings)
		for side in range(segments):
			var a0 := TAU * float(side) / float(segments)
			var a1 := TAU * float(side + 1) / float(segments)
			var inner_a := _floor_point(inner_radius, a0, radius_x, radius_z, center_z, seed_value)
			var inner_b := _floor_point(inner_radius, a1, radius_x, radius_z, center_z, seed_value)
			var outer_a := _floor_point(outer_radius, a0, radius_x, radius_z, center_z, seed_value)
			var outer_b := _floor_point(outer_radius, a1, radius_x, radius_z, center_z, seed_value)
			_add_triangle(tool, inner_a, inner_b, outer_a)
			_add_triangle(tool, inner_b, outer_b, outer_a)
	tool.generate_normals()
	return tool.commit()


func _floor_point(radius: float, angle: float, radius_x: float, radius_z: float, center_z: float, seed_value: float) -> Vector3:
	var edge_noise := 1.0 + 0.09 * sin(angle * 3.0 + seed_value) + 0.045 * cos(angle * 5.0 - seed_value * 0.7)
	var x := cos(angle) * radius_x * radius * edge_noise
	var z := center_z + sin(angle) * radius_z * radius * edge_noise
	return Vector3(x, _terrain_delta(x, z) + 0.045, z)


func _arch_surface(radius_x: float, radius_y: float, length: float, segments: int, divisions: int, inward: bool, follow_ground: bool = false) -> ArrayMesh:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	var radius_adjust := -minf(0.28, radius_x * 0.12) if inward else 0.0
	var rx := maxf(0.2, radius_x + radius_adjust)
	var ry := maxf(0.2, radius_y + radius_adjust)
	for z_step in range(divisions):
		var z0 := length * float(z_step) / float(divisions)
		var z1 := length * float(z_step + 1) / float(divisions)
		for side in range(segments):
			var a0 := PI * float(side) / float(segments)
			var a1 := PI * float(side + 1) / float(segments)
			var p00 := Vector3(rx * cos(a0), ry * sin(a0), z0)
			var p01 := Vector3(rx * cos(a1), ry * sin(a1), z0)
			var p10 := Vector3(rx * cos(a0), ry * sin(a0), z1)
			var p11 := Vector3(rx * cos(a1), ry * sin(a1), z1)
			if follow_ground:
				p00.y += _terrain_delta(p00.x, p00.z)
				p01.y += _terrain_delta(p01.x, p01.z)
				p10.y += _terrain_delta(p10.x, p10.z)
				p11.y += _terrain_delta(p11.x, p11.z)
			if inward:
				_add_triangle(tool, p00, p10, p01)
				_add_triangle(tool, p10, p11, p01)
			else:
				_add_triangle(tool, p00, p01, p10)
				_add_triangle(tool, p10, p01, p11)
	tool.generate_normals()
	return tool.commit()


func _tube_surface(radius: float, length: float, segments: int, divisions: int, inward: bool, follow_ground: bool = false) -> ArrayMesh:
	var tool := SurfaceTool.new()
	tool.begin(Mesh.PRIMITIVE_TRIANGLES)
	var r := maxf(0.12, radius - (0.14 if inward else 0.0))
	for z_step in range(divisions):
		var z0 := length * float(z_step) / float(divisions)
		var z1 := length * float(z_step + 1) / float(divisions)
		for side in range(segments):
			var a0 := TAU * float(side) / float(segments)
			var a1 := TAU * float(side + 1) / float(segments)
			var p00 := Vector3(r * cos(a0), r * sin(a0), z0)
			var p01 := Vector3(r * cos(a1), r * sin(a1), z0)
			var p10 := Vector3(r * cos(a0), r * sin(a0), z1)
			var p11 := Vector3(r * cos(a1), r * sin(a1), z1)
			if follow_ground:
				p00.y += _terrain_delta(p00.x, p00.z)
				p01.y += _terrain_delta(p01.x, p01.z)
				p10.y += _terrain_delta(p10.x, p10.z)
				p11.y += _terrain_delta(p11.x, p11.z)
			if inward:
				_add_triangle(tool, p00, p01, p10)
				_add_triangle(tool, p10, p01, p11)
			else:
				_add_triangle(tool, p00, p10, p01)
				_add_triangle(tool, p10, p11, p01)
	tool.generate_normals()
	return tool.commit()


func _add_triangle(tool: SurfaceTool, a: Vector3, b: Vector3, c: Vector3) -> void:
	tool.add_vertex(a)
	tool.add_vertex(b)
	tool.add_vertex(c)


func _build_cave() -> void:
	var passage := _arch_surface(1.7, 2.45, 5.2, 13, 9, false, true)
	var chamber := _arch_surface(2.85, 2.8, 6.1, 15, 10, false, true)
	var passage_inner := _arch_surface(1.38, 2.12, 5.2, 13, 9, true, true)
	var chamber_inner := _arch_surface(2.48, 2.42, 6.1, 15, 10, true, true)
	_mesh_instance("PassageRockShell", passage, _stone, Vector3(0.0, 0.0, 0.0))
	_mesh_instance("PassageShadowedInterior", passage_inner, _inner_stone, Vector3(0.0, 0.0, 0.0))
	_mesh_instance("MainChamberRockShell", chamber, _stone, Vector3(0.0, 0.0, 5.0))
	_mesh_instance("MainChamberShadowedInterior", chamber_inner, _inner_stone, Vector3(0.0, 0.0, 5.0))
	_mesh_instance("ContinuousStoneFloorPassage", _organic_floor_mesh(1.55, 2.85, 2.55, 0.4), _soil)
	_mesh_instance("ContinuousStoneFloorChamber", _organic_floor_mesh(2.72, 3.25, 8.0, 1.8), _soil)
	# Uneven, overlapping shoulders replace the old paired, evenly spaced ledges.
	_rock("EntranceShoulderWest", Vector3(-1.48, 0.1, 0.65), Vector3(1.05, 0.72, 1.32), _stone, 5101)
	_rock("EntranceShoulderNorthwest", Vector3(-1.76, 0.48, 1.55), Vector3(0.92, 0.88, 1.18), _stone, 5102)
	_rock("EntranceShoulderEast", Vector3(1.54, 0.08, 1.15), Vector3(0.94, 0.72, 1.4), _stone, 5201)
	_rock("EntranceShoulderNortheast", Vector3(1.84, 0.38, 2.0), Vector3(0.9, 0.82, 1.25), _stone, 5202)
	_rock("BrokenCrownWest", Vector3(-1.02, 1.65, 2.0), Vector3(1.25, 0.72, 1.55), _stone, 5211)
	_rock("BrokenCrownEast", Vector3(0.74, 2.02, 3.2), Vector3(1.5, 0.66, 1.45), _stone, 5212)
	_rock("CrownRidge", Vector3(-0.18, 2.38, 5.4), Vector3(2.4, 0.72, 2.6), _stone, 5213)
	for i in range(6):
		var z := 6.5 + float(i % 3) * 1.45
		var side := -1.0 if i % 3 != 1 else 1.0
		_rock("ChamberRubble_%02d" % i, Vector3(side * (2.15 + float(i % 3) * 0.21), 0.04, z), Vector3(0.8, 0.48, 0.82), _stone, 5300 + i)
	# A rough back wall closes the chamber while leaving the passage open.
	_rock("ChamberBackWallLeft", Vector3(-1.7, 1.1, 10.55), Vector3(1.75, 2.1, 0.9), _inner_stone, 5401)
	_rock("ChamberBackWallCenter", Vector3(0.0, 1.0, 10.85), Vector3(2.1, 1.95, 0.82), _inner_stone, 5402)
	_rock("ChamberBackWallRight", Vector3(1.75, 1.28, 10.4), Vector3(1.45, 2.3, 1.0), _stone, 5403)


func _build_burrow() -> void:
	var rx := 0.4 if variant == 1 else 0.48
	var ry := 0.48 if variant == 1 else 0.56
	var tunnel := _arch_surface(rx, ry, 2.55, 10, 7, false, true)
	var lining := _arch_surface(rx, ry, 2.55, 10, 7, true, true)
	_mesh_instance("EarthenEntranceArch", tunnel, _soil)
	_mesh_instance("RealShadowedBurrowLining", lining, _inner_stone)
	_mesh_instance("BurrowFloor", _organic_floor_mesh(rx * 0.92, 1.28, 1.25, float(variant)), _soil)
	var offset := 0.0 if variant == 1 else 0.22
	_rock("BurrowEarthWestFoot", Vector3(-0.63 - offset, 0.02, 0.02), Vector3(0.54, 0.38, 0.68), _soil, 6101 + variant)
	_rock("BurrowEarthWestShoulder", Vector3(-0.66 - offset, 0.34, 0.62), Vector3(0.66, 0.55, 0.86), _soil, 6102 + variant)
	_rock("BurrowEarthEastFoot", Vector3(0.7 + offset, 0.0, 0.1), Vector3(0.54, 0.36, 0.62), _soil, 6103 + variant)
	_rock("BurrowEarthEastShoulder", Vector3(0.68 + offset, 0.3, 0.68), Vector3(0.64, 0.54, 0.88), _soil, 6104 + variant)
	_rock("BurrowUnevenCrown", Vector3(-0.22 + offset, 0.66, 1.05), Vector3(0.92, 0.46, 0.82), _soil, 6105 + variant)
	_rock("BurrowMouthStone", Vector3(-0.36 - offset, 0.02, -0.2), Vector3(0.28, 0.23, 0.28), _stone, 6106 + variant)
	if variant == 1:
		_rock("RootedEarthShoulder", Vector3(-0.55, 0.48, 0.44), Vector3(0.66, 0.36, 0.7), _soil, 6150)
	else:
		_rock("BuriedStoneShoulder", Vector3(0.48, 0.32, 0.4), Vector3(0.66, 0.42, 0.72), _stone, 6250)


func _build_hollow_log() -> void:
	var radius := 0.66 if variant == 1 else 0.78
	var length := 4.5 if variant == 1 else 5.1
	var outer := _tube_surface(radius, length, 12, 8, false, true)
	var inner := _tube_surface(radius, length, 12, 8, true, true)
	_mesh_instance("OpenLowPolyBarkShell", outer, _wood, Vector3(0.0, radius * 0.78, 0.0))
	_mesh_instance("VisibleHollowWoodInterior", inner, _inner_wood, Vector3(0.0, radius * 0.78, 0.0))
	for side in [-1.0, 1.0]:
		_rock("BrokenBarkRim_%.0f" % side, Vector3(side * radius * 0.78, radius * 0.78, 0.05), Vector3(0.42, 0.22, 0.48), _wood, 7100 + variant + int(side * 2.0))
		_rock("BarkRoot_%.0f" % side, Vector3(side * radius * 0.68, radius * 0.28, length * 0.72), Vector3(0.34, 0.22, 1.15), _soil, 7200 + variant + int(side * 2.0))
	_mesh_instance("LogInteriorFloor", _organic_floor_mesh(radius * 0.68, length * 0.48, length * 0.5, float(variant) * 1.2), _inner_wood)


func _build_rock_shelter() -> void:
	var spread := 1.45 if variant == 1 else 1.85
	# The overhang overlaps both supports so its weight reads as resting on rock.
	var roof_y := 1.28 if variant == 1 else 1.48
	_rock("LeftSupportingBoulder", Vector3(-spread, 0.56, 0.38), Vector3(1.35, 1.24, 1.55), _stone, 8100 + variant)
	_rock("RightSupportingBoulder", Vector3(spread, 0.62, 0.55), Vector3(1.45, 1.3, 1.7), _stone, 8200 + variant)
	_rock("NaturalOverhangingRoof", Vector3(0.0, roof_y, 0.72), Vector3(spread * 2.45, 0.92, 2.1), _stone, 8300 + variant)
	_rock("ShadowedRearWall", Vector3(0.0, 0.55, 1.48), Vector3(spread * 1.7, 1.15, 0.52), _inner_stone, 8400 + variant)
	_mesh_instance("AccessibleShelterFloor", _organic_floor_mesh(spread * 0.72, 1.0, 0.73, float(variant) * 1.4), _soil)
	for i in range(3):
		_rock("RoofRubble_%02d" % i, Vector3(-0.55 + float(i) * 0.55, roof_y + 0.28, 0.7), Vector3(0.5, 0.36, 0.58), _stone, 8500 + variant * 10 + i)
