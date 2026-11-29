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
const CAVE_ENTRANCE_ASSET := "res://scenes/natures/structures/external/cave_entrance_asset.tscn"
const CAVE_STONE_ASSET := "res://assets/external/natural_structures/imported/cave_stone.glb"
const VINISH_CAVE_ASSEMBLY := "res://assets/external/cave_candidates/imported/VinishCaveModularAssembly.tscn"
const USER_CAVE_ASSET := "res://scenes/natures/structures/caves/cave_entrance_trellis_optimized.tscn"
const ROCK_ASSETS := [
	"res://assets/external/natural_structures/imported/quaternius/Rock_Medium_1.gltf",
	"res://assets/external/natural_structures/imported/quaternius/Rock_Medium_2.gltf",
	"res://assets/external/natural_structures/imported/quaternius/Rock_Medium_3.gltf",
]


func _ready() -> void:
	call_deferred("_build")


func _build() -> void:
	if _built:
		return
	# Authored world scenes serialize the generated structure children (including
	# editable descendants of imported PackedScenes). Treat those saved nodes as
	# authoritative in the editor instead of removing and recreating them during
	# _ready; doing so collides with the nested instance paths while the scene is
	# being opened. Standalone structure templates have no serialized geometry,
	# so they still build themselves on first entry.
	var has_serialized_generated_geometry := false
	for child in get_children():
		if child.get_meta("rap_world_005_generated_geometry", false):
			has_serialized_generated_geometry = true
			break
	if has_serialized_generated_geometry:
		if structure_kind != "cave" or get_node_or_null("UserCaveAsset") != null:
			_built = true
			return
		# The saved RAP-WORLD-005 cave predates the supplied TRELLIS entrance.
		# Remove only its generated children so the current cave recipe can rebuild
		# in place while keeping the Cave01 transform and all neighboring structures.
		for child in get_children().duplicate():
			if child.get_meta("rap_world_005_generated_geometry", false):
				remove_child(child)
				child.free()
	_built = true
	for child in get_children():
		if structure_kind == "cave" and child.name == "VinishCaveModularAssembly":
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
	var entrance_position := Vector3(0.0, _terrain_delta(0.0, 3.2) + 0.12, 3.2) if structure_kind == "cave" else Vector3(0.0, _terrain_delta(0.0, 0.0) + 0.1, -0.15)
	_add_marker("Entrance", entrance_position)
	_add_marker("Interior", _interior_point())
	_add_marker("RestPoint", _interior_point())
	var exit_position := Vector3(0.0, _terrain_delta(0.0, 0.0) + 0.3, 0.0) if structure_kind == "cave" else Vector3(0.0, 0.0, _exit_depth())
	_add_marker("Exit", exit_position)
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
		"cave": return Vector3(0.0, _terrain_delta(0.0, 1.2) + 0.24, 1.2)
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
	var packed := load(USER_CAVE_ASSET) as PackedScene
	if packed == null:
		push_error("User cave GLB could not be loaded: " + USER_CAVE_ASSET)
		return
	var cave_asset := packed.instantiate() as Node3D
	cave_asset.name = "UserCaveAsset"
	# The source opens toward local -Z; turn it toward downhill world +Z at this reserve.
	# At the requested trial scale of 8, lift its centered 0.648 m bounds to
	# contact the sampled heightfield without changing the terrain itself.
	cave_asset.scale = Vector3.ONE * 8.0
	cave_asset.rotation.y = PI
	cave_asset.position = Vector3(0.0, _terrain_delta(0.0, 0.0) + 2.595, 0.0)
	cave_asset.set_meta("external_asset_id", "user-created-trellis-cave-2026-11-28")
	cave_asset.set_meta("source_author", "project owner")
	cave_asset.set_meta("source_format", "GLB 2.0")
	cave_asset.set_meta("optimized_triangle_count", 40000)
	cave_asset.set_meta("rap_world_005_external_asset", true)
	_add_instance(cave_asset)


func _build_burrow() -> void:
	var scale_value := 0.115 if variant == 1 else 0.13
	var skew := -0.12 if variant == 1 else 0.14
	_add_cave_entrance(Vector3(skew, 0.0, 0.04), scale_value, Vector3(0.0, -0.16 if variant == 1 else 0.22, 0.0), "BurrowEntranceAsset")
	var offset := 0.08 if variant == 1 else 0.27
	var earth_tone := Color("80684f") if variant == 1 else Color("705b47")
	_add_rock_asset(1, "BurrowMoundWest", Vector3(-0.48 - offset, 0.26, 0.4), Vector3(0.95, 0.62, 0.9), Vector3(-0.1, -0.2, 0.12), earth_tone)
	_add_rock_asset(2, "BurrowMoundNorth", Vector3(-0.08 + offset, 0.42, 0.78), Vector3(0.98, 0.68, 1.0), Vector3(0.18, 0.4, 0.08), earth_tone.lightened(0.035))
	_add_rock_asset(0, "BurrowMoundEast", Vector3(0.56 + offset, 0.24, 0.32), Vector3(0.88, 0.58, 0.92), Vector3(0.12, 0.1, -0.08), earth_tone.darkened(0.045))
	_add_rock_asset(1 if variant == 1 else 2, "BurrowMouthStone", Vector3(-0.35 + skew, 0.14, -0.12), Vector3(0.34, 0.25, 0.32), Vector3(0.05, 0.3, 0.02), Color("777267"))
	_add_rock_asset(2 if variant == 1 else 0, "BurrowRearRootStone", Vector3(0.25 if variant == 1 else -0.42, 0.32, 1.02), Vector3(0.7, 0.52, 0.78), Vector3(0.2, -0.3, 0.08), earth_tone)


func _build_hollow_log() -> void:
	var packed := load("res://scenes/natures/library/logs/woodlog_moss.tscn" if variant == 2 else "res://scenes/natures/library/logs/woodlog.tscn") as PackedScene
	if packed != null:
		var log_root := packed.instantiate() as Node3D
		log_root.name = "ExistingQuaterniusWoodLog"
		log_root.position = Vector3(0.0, _terrain_delta(0.0, 0.0) + 0.03, 0.0)
		log_root.rotation.y = -0.08 if variant == 1 else 0.14
		log_root.scale = Vector3(0.92, 0.92, 0.96 if variant == 1 else 1.06)
		_clear_vegetation_painter_metadata(log_root)
		_add_instance(log_root)
	else:
		push_error("Existing licensed wood log model could not be loaded.")
	_add_rock_asset(1, "LogContactStoneA", Vector3(-0.58, 0.0, 1.1), Vector3(0.35, 0.24, 0.38), Vector3(0.0, 0.2, 0.0))
	_add_rock_asset(2, "LogContactStoneB", Vector3(0.6, 0.0, 3.4), Vector3(0.32, 0.22, 0.4), Vector3(0.0, -0.2, 0.0))


func _build_rock_shelter() -> void:
	var spread := 1.28 if variant == 1 else 1.48
	# The cap overlaps substantial shoulder area so it reads as supported and rooted.
	_add_rock_asset(variant - 1, "LeftSupportingBoulder", Vector3(-spread, 0.64, 0.58), Vector3(2.05, 1.32, 1.78), Vector3(0.04, -0.24, -0.08))
	_add_rock_asset(variant % 3, "RightSupportingBoulder", Vector3(spread, 0.66, 0.62), Vector3(2.05, 1.34, 1.82), Vector3(-0.08, 0.32, 0.06))
	var roof_y := 1.34 if variant == 1 else 1.42
	_add_rock_asset((variant + 1) % 3, "NaturalOverhangingRoof", Vector3(0.0, roof_y, 0.58), Vector3(spread * 2.25, 1.35, 2.25), Vector3(0.12, 0.05, -0.04))
	_add_rock_asset(1, "ShadowedRearWall", Vector3(0.0, 0.62, 1.52), Vector3(spread * 1.45, 1.1, 0.72), Vector3(0.0, 0.1, 0.0))
	_mesh_instance("AccessibleShelterFloor", _organic_floor_mesh(spread * 0.72, 1.0, 0.73, float(variant) * 1.4), _soil)
	_add_rock_asset(0, "RoofFragmentWest", Vector3(-0.86, roof_y + 0.28, 0.5), Vector3(0.82, 0.42, 0.74), Vector3(-0.12, 0.4, 0.05))
	_add_rock_asset(2, "RoofFragmentEast", Vector3(0.72, roof_y + 0.24, 0.9), Vector3(0.8, 0.4, 0.76), Vector3(0.08, -0.2, -0.04))


func _add_cave_entrance(at: Vector3, scale_value: float, rotation_value: Vector3 = Vector3.ZERO, node_name: String = "OpenGameArtCaveEntrance") -> void:
	var packed := load(CAVE_ENTRANCE_ASSET) as PackedScene
	if packed == null:
		push_error("OpenGameArt cave GLB could not be loaded.")
		return
	var entrance := packed.instantiate() as Node3D
	entrance.name = node_name
	entrance.position = at
	entrance.rotation = rotation_value
	entrance.scale = Vector3.ONE * scale_value
	entrance.set_meta("external_asset", "zisongbr / OrbitStudios / Fernando Ferreira")
	_add_instance(entrance)


func _add_rock_asset(asset_index: int, node_name: String, at: Vector3, target_size: Vector3, rotation_value: Vector3 = Vector3.ZERO, tint: Color = Color(1.0, 1.0, 1.0)) -> void:
	var path: String = ROCK_ASSETS[posmod(asset_index, ROCK_ASSETS.size())]
	var packed := load(path) as PackedScene
	if packed == null:
		push_error("Quaternius rock glTF could not be loaded: " + path)
		return
	var dimensions := [
		{"size": Vector3(3.225, 2.260, 2.990), "center": Vector3(-0.115, 0.859, 0.345)},
		{"size": Vector3(3.049, 1.899, 2.479), "center": Vector3(-0.189, 0.899, 0.080)},
		{"size": Vector3(3.420, 2.316, 3.476), "center": Vector3(-0.114, 0.842, 0.847)},
	]
	var bounds: Dictionary = dimensions[posmod(asset_index, dimensions.size())]
	var scale_value: Vector3 = target_size / bounds.size
	var holder := Node3D.new()
	holder.name = node_name
	holder.position = at
	holder.rotation = rotation_value
	var instance := packed.instantiate() as Node3D
	instance.name = "QuaterniusRockMesh"
	instance.scale = scale_value
	instance.position = -Vector3(bounds.center) * scale_value
	var rock_material := StandardMaterial3D.new()
	rock_material.albedo_color = tint if tint != Color(1.0, 1.0, 1.0) else [Color("777a7b"), Color("85837d"), Color("6f7475")][posmod(asset_index, 3)]
	rock_material.roughness = 1.0
	rock_material.cull_mode = BaseMaterial3D.CULL_DISABLED
	_apply_material_override(instance, rock_material)
	holder.add_child(instance)
	_add_instance(holder)


func _add_cave_stone(node_name: String, at: Vector3, rotation_value: Vector3, scale_value: float) -> void:
	var packed := load(CAVE_STONE_ASSET) as PackedScene
	if packed == null:
		push_warning("OpenGameArt cave stone OBJ could not be imported: " + CAVE_STONE_ASSET)
		return
	var formation := packed.instantiate() as Node3D
	formation.name = node_name
	formation.position = at
	formation.rotation = rotation_value
	formation.scale = Vector3.ONE * scale_value
	var material := StandardMaterial3D.new()
	material.albedo_color = Color("77736d")
	material.roughness = 1.0
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	_apply_material_override(formation, material)
	_add_instance(formation)


func _apply_material_override(node: Node, material: Material) -> void:
	if node is MeshInstance3D:
		(node as MeshInstance3D).material_override = material
	for child in node.get_children():
		_apply_material_override(child, material)


func _clear_vegetation_painter_metadata(node: Node) -> void:
	# A library log used as structure dressing must not become a new painted plant.
	for key in ["vegetation_painter_managed", "vegetation_asset_path"]:
		if node.has_meta(key):
			node.remove_meta(key)
	for child in node.get_children():
		_clear_vegetation_painter_metadata(child)


func _add_instance(instance: Node3D) -> void:
	instance.set_meta("rap_world_005_generated_geometry", true)
	add_child(instance)
	_set_owner_recursive(instance)


func _set_owner_recursive(node: Node) -> void:
	if owner != null:
		node.owner = owner
	# Keep imported/PackedScene instances as resource boundaries. Reassigning the
	# owner of their internal nodes serializes duplicate child paths in the parent
	# world and causes name conflicts when that world is loaded again.
	if not node.scene_file_path.is_empty():
		return
	for child in node.get_children():
		_set_owner_recursive(child)
