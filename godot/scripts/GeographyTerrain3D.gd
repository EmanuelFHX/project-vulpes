@tool
extends MeshInstance3D

## Deterministic low-poly landform. The generated terrain and sibling collider
## share local coordinates; hand-authored scene children are never regenerated.
@export_range(50.0, 500.0, 1.0, "or_greater") var map_size_m: float = 250.0:
	set(value):
		map_size_m = maxf(50.0, value)
		_request_rebuild()
@export_range(0.5, 5.0, 0.5) var grid_spacing_m: float = 2.0:
	set(value):
		grid_spacing_m = clampf(value, 0.5, 5.0)
		_request_rebuild()
@export_range(0, 2147483647, 1) var seed: int = 13001:
	set(value):
		seed = value
		_request_rebuild()
@export_range(0.25, 2.0, 0.05) var relief_scale: float = 1.0:
	set(value):
		relief_scale = clampf(value, 0.25, 2.0)
		_request_rebuild()

@export_group("Paleta geográfica")
@export var grass_color := Color("73964B"):
	set(value):
		grass_color = value
		_request_rebuild()
@export var clearing_color := Color("92A963"):
	set(value):
		clearing_color = value
		_request_rebuild()
@export var earth_color := Color("705440"):
	set(value):
		earth_color = value
		_request_rebuild()
@export var dry_soil_color := Color("A58B69"):
	set(value):
		dry_soil_color = value
		_request_rebuild()
@export var rock_color := Color("777E80"):
	set(value):
		rock_color = value
		_request_rebuild()
@export var dark_grass_color := Color("527344"):
	set(value):
		dark_grass_color = value
		_request_rebuild()
@export_group("Relevo")
@export_range(8.0, 35.0, 0.5) var mountain_height_m := 35.0:
	set(value):
		mountain_height_m = clampf(value, 8.0, 35.0)
		_request_rebuild()
@export_range(0.0, 1.0, 0.05) var color_variation := 0.06:
	set(value):
		color_variation = clampf(value, 0.0, 1.0)
		_request_rebuild()

@export_tool_button("Regenerar somente a malha do terreno") var regenerate_button: Callable = rebuild_terrain

const LAKE_CENTER := Vector2(78.0, 88.0)
const LAKE_RADII := Vector2(29.0, 23.0)
const CAVE_RESERVE := Vector2(-83.0, -78.0)
const MAX_TERRAIN_CELLS := 250000
const MOUNTAIN_PEAKS := [
	Vector4(-112.0, 0.84, 18.0, -4.0),
	Vector4(-76.0, 1.18, 14.0, 5.0),
	Vector4(-22.0, 0.76, 20.0, -8.0),
	Vector4(5.0, 1.30, 15.0, 2.0),
	Vector4(51.0, 0.92, 22.0, 7.0),
	Vector4(91.0, 0.72, 14.0, -4.0),
	Vector4(116.0, 1.10, 16.0, 4.0),
]

var _noise: FastNoiseLite
var _height_samples := PackedFloat32Array()
var _built_cells := 0
var _built_spacing := 0.0
var _built_half := 0.0
var _rebuild_queued := false
var _building := false

func _ready() -> void:
	rebuild_terrain()

func _request_rebuild() -> void:
	if not is_inside_tree() or _building or _rebuild_queued:
		return
	_rebuild_queued = true
	call_deferred("_deferred_rebuild")

func _deferred_rebuild() -> void:
	_rebuild_queued = false
	rebuild_terrain()

func rebuild_terrain() -> void:
	if _building:
		return
	_building = true
	# The triangulated heightfield self-shadowed into visible contour bands in
	# Godot 4.4 Compatibility. It still receives shadows from vegetation and
	# props; disabling only its shadow casting removes terrain-on-terrain acne.
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	# A previously saved editor offset displaced the render mesh from its collider.
	# Both are generated in the world-authoring origin, so reset only these nodes.
	position = Vector3.ZERO
	rotation = Vector3.ZERO
	scale = Vector3.ONE
	var collision_shape := get_node_or_null("../TerrainCollision/CollisionShape3D") as CollisionShape3D
	if collision_shape != null:
		collision_shape.position = Vector3.ZERO
		collision_shape.rotation = Vector3.ZERO
		collision_shape.scale = Vector3.ONE
	_noise = FastNoiseLite.new()
	_noise.seed = seed
	_noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	_noise.frequency = 0.012
	_noise.fractal_octaves = 4
	_noise.fractal_lacunarity = 2.0
	_noise.fractal_gain = 0.48
	var cells := maxi(1, int(ceil(map_size_m / grid_spacing_m)))
	if cells * cells > MAX_TERRAIN_CELLS:
		push_error("A resolução solicitada ultrapassa o limite de 250 mil células de terreno.")
		_building = false
		return
	var spacing := map_size_m / float(cells)
	var half := map_size_m * 0.5
	var heights := PackedFloat32Array()
	heights.resize((cells + 1) * (cells + 1))
	for z_index in range(cells + 1):
		var z := -half + float(z_index) * spacing
		for x_index in range(cells + 1):
			var x := -half + float(x_index) * spacing
			heights[z_index * (cells + 1) + x_index] = _formula_height_at(x, z)

	var vertex_list: Array[Vector3] = []
	var normal_list: Array[Vector3] = []
	var color_list: Array[Color] = []
	var index_list: Array[int] = []
	for z_index in range(cells):
		var z0 := -half + float(z_index) * spacing
		var z1 := z0 + spacing
		for x_index in range(cells):
			var x0 := -half + float(x_index) * spacing
			var x1 := x0 + spacing
			var i00 := z_index * (cells + 1) + x_index
			var i10 := i00 + 1
			var i01 := i00 + cells + 1
			var i11 := i01 + 1
			var a := Vector3(x0, heights[i00], z0)
			var b := Vector3(x0, heights[i01], z1)
			var c := Vector3(x1, heights[i10], z0)
			var d := Vector3(x1, heights[i11], z1)
			_append_triangle(a, b, c, vertex_list, normal_list, color_list, index_list)
			_append_triangle(c, b, d, vertex_list, normal_list, color_list, index_list)
	var vertices := PackedVector3Array(vertex_list)
	var normals := PackedVector3Array(normal_list)
	var colors := PackedColorArray(color_list)
	var indices := PackedInt32Array(index_list)
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_INDEX] = indices
	var generated_mesh := ArrayMesh.new()
	generated_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	var material := StandardMaterial3D.new()
	material.vertex_color_use_as_albedo = true
	material.roughness = 1.0
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	generated_mesh.surface_set_material(0, material)
	mesh = generated_mesh
	_update_collision(vertices, indices)
	_height_samples = heights
	_built_cells = cells
	_built_spacing = spacing
	_built_half = half
	_building = false
	if Engine.is_editor_hint():
		print("RAP-WORLD-001B: relevo regenerado (%d x %d células, %.1f m)." % [cells, cells, map_size_m])

func height_at(x: float, z: float) -> float:
	if _building or _built_cells <= 0:
		return _formula_height_at(x, z)
	var grid_x := clampf((x + _built_half) / _built_spacing, 0.0, float(_built_cells))
	var grid_z := clampf((z + _built_half) / _built_spacing, 0.0, float(_built_cells))
	var x0 := mini(int(floor(grid_x)), _built_cells - 1)
	var z0 := mini(int(floor(grid_z)), _built_cells - 1)
	var tx := grid_x - float(x0)
	var tz := grid_z - float(z0)
	var row := _built_cells + 1
	var h00 := _height_samples[z0 * row + x0]
	var h10 := _height_samples[z0 * row + x0 + 1]
	var h01 := _height_samples[(z0 + 1) * row + x0]
	var h11 := _height_samples[(z0 + 1) * row + x0 + 1]
	if tx + tz <= 1.0:
		return h00 + (h10 - h00) * tx + (h01 - h00) * tz
	return h11 + (h10 - h11) * (1.0 - tz) + (h01 - h11) * (1.0 - tx)

func _formula_height_at(x: float, z: float) -> float:
	var broad := _noise.get_noise_2d(x, z) * 1.7
	var detail := _noise.get_noise_2d(x * 2.7 + 31.0, z * 2.7 - 17.0) * 0.55
	var height := 2.0 + (broad + detail) * relief_scale
	var clearing_weight := 1.0 - smoothstep(31.0, 43.0, Vector2(x, z).length())
	var clearing_noise := _noise.get_noise_2d(x + 71.0, z - 23.0) * 0.18 * relief_scale
	height = lerpf(height, 1.25 + clearing_noise, clearing_weight)

	# One connected, wandering north ridge. Width and crest amplitude vary slowly
	# along its length; asymmetric shoulders and a secondary spur break cone rhythm.
	var ridge_line := -91.0 + 13.0 * sin(x * 0.021) + _noise.get_noise_2d(x * 0.018 + 240.0, 7.0) * 13.0
	var ridge_delta := z - ridge_line
	var ridge_width := 13.0 + 8.0 * (_noise.get_noise_2d(x * 0.025 - 90.0, 5.0) + 1.0)
	var shoulder_width := ridge_width * (1.35 if ridge_delta > 0.0 else 0.82)
	var crest := exp(-pow(ridge_delta / shoulder_width, 2.0))
	var crest_variation := 0.62 + 0.55 * (_noise.get_noise_2d(x * 0.012 + 67.0, z * 0.009 - 19.0) + 1.0) * 0.5
	var north_mask := 1.0 - smoothstep(-111.0, -27.0, z)
	var secondary_ridge_line := -68.0 + 16.0 * sin(x * 0.031 + 1.1)
	var secondary := exp(-pow((z - secondary_ridge_line) / 13.0, 2.0)) * 0.32
	var rocky_relief := absf(_noise.get_noise_2d(x * 0.052, z * 0.044)) * 3.6
	var peak_height := 0.0
	for peak in MOUNTAIN_PEAKS:
		var center_x: float = peak.x + _noise.get_noise_2d(peak.x * 0.08 + 13.0, 51.0) * 12.0
		var center_z: float = ridge_line + peak.w + _noise.get_noise_2d(center_x * 0.04, 73.0) * 3.0
		var offset_x := x - center_x
		var x_width: float = peak.z * (1.28 if offset_x < 0.0 else 0.78)
		var peak_dx: float = offset_x / x_width
		var offset_z := z - center_z
		var z_width: float = 7.5 + peak.z * 0.14
		var peak_dz: float = offset_z / (z_width * (1.2 if offset_z < 0.0 else 0.82))
		peak_height = maxf(peak_height, peak.y * exp(-0.5 * (peak_dx * peak_dx + peak_dz * peak_dz)))
	var connected_spine := 0.27 * crest * crest_variation + secondary * 0.24
	var mountain_profile := connected_spine * 0.85 + peak_height * 0.88
	height += north_mask * (1.8 + mountain_height_m * mountain_profile + rocky_relief) * relief_scale

	# Lower western and southern hills, shallow secondary valleys and irregular saddles.
	var hill_region := maxf(1.0 - smoothstep(-112.0, -42.0, x), smoothstep(-56.0, 112.0, z))
	hill_region *= 1.0 - clearing_weight
	var rolling := _noise.get_noise_2d(x * 0.018 - 41.0, z * 0.018 + 27.0) * 4.1
	var hummocks := _noise.get_noise_2d(x * 0.047 + 13.0, z * 0.041 - 83.0) * 1.25
	var valley_axis := x * 0.42 + 35.0 * sin(z * 0.018 + 0.7)
	var secondary_valley := exp(-pow(valley_axis / 11.0, 2.0)) * 1.7
	height += hill_region * (rolling + hummocks - secondary_valley) * relief_scale

	# NW reserve is an open, broken horseshoe-shaped rock shoulder, not a crater.
	var cave_delta := Vector2(x - CAVE_RESERVE.x, z - CAVE_RESERVE.y)
	var cave_angle := atan2(cave_delta.y, cave_delta.x)
	var cave_radius := cave_delta.length()
	var opening := absf(wrapf(cave_angle - 0.18, -PI, PI)) < 0.67
	var cave_rim_radius := 20.0 + 3.0 * sin(cave_angle * 3.0) + _noise.get_noise_2d(x * 0.09, z * 0.09) * 2.5
	var cave_rim := exp(-pow((cave_radius - cave_rim_radius) / 5.0, 2.0))
	var cave_mask := north_mask * (1.0 if not opening else 0.22)
	height += cave_rim * 6.0 * cave_mask
	var cave_apron := (1.0 - smoothstep(9.0, 23.0, cave_radius)) * north_mask
	height = lerpf(height, height - 1.4, cave_apron)

	# Shared irregular shoreline profile is used by the depression and water preview.
	var lake_delta := Vector2((x - LAKE_CENTER.x) / LAKE_RADII.x, (z - LAKE_CENTER.y) / LAKE_RADII.y)
	var lake_radius := lake_delta.length() / maxf(lake_edge_factor(atan2(lake_delta.y, lake_delta.x)), 0.1)
	var lake_bowl := 1.0 - smoothstep(0.82, 1.18, lake_radius)
	height -= lake_bowl * 6.5

	var river_distance := absf(x - river_center_x(z))
	var half_width := river_half_width_at(z)
	var river_bed_weight := 1.0 - smoothstep(half_width + 1.0, half_width + 11.0, river_distance)
	var bed_target := minf(height - 2.8, river_level(z) - 1.2)
	height = lerpf(height, minf(height, bed_target), river_bed_weight)
	return height

func river_center_x(z: float) -> float:
	return 68.0 + 10.0 * sin((z + 32.0) * 0.031) + 4.5 * sin(z * 0.071) + _noise.get_noise_2d(33.0, z * 0.024) * 6.0

func river_half_width_at(z: float) -> float:
	return 4.2 + 1.35 * (0.5 + 0.5 * sin(z * 0.047 + 1.4)) + absf(_noise.get_noise_2d(17.0, z * 0.031)) * 1.3

func river_level(z: float) -> float:
	if z < 60.0:
		return lerpf(17.0, 0.15, clampf((z + 125.0) / 185.0, 0.0, 1.0))
	return 0.15 - 0.35 * clampf((z - 60.0) / 65.0, 0.0, 1.0)

func lake_edge_factor(angle: float) -> float:
	var direction := Vector2(cos(angle), sin(angle))
	return 1.0 + 0.045 * sin(angle * 3.0 + 0.4) + 0.035 * cos(angle * 5.0 - 0.8) + _noise.get_noise_2d(direction.x * 28.0 + 400.0, direction.y * 28.0 - 200.0) * 0.035

func lake_edge_point(angle: float) -> Vector2:
	var factor := lake_edge_factor(angle)
	return LAKE_CENTER + Vector2(cos(angle) * LAKE_RADII.x, sin(angle) * LAKE_RADII.y) * factor

func lake_contains_point(x: float, z: float) -> bool:
	var normalized := Vector2((x - LAKE_CENTER.x) / LAKE_RADII.x, (z - LAKE_CENTER.y) / LAKE_RADII.y)
	var angle := atan2(normalized.y, normalized.x)
	return normalized.length() <= lake_edge_factor(angle)

func is_walkable_at(x: float, z: float, max_slope_degrees: float = 38.0) -> bool:
	var half := map_size_m * 0.5
	if absf(x) > half - 1.0 or absf(z) > half - 1.0:
		return false
	if absf(x - river_center_x(z)) < river_half_width_at(z) + 1.2:
		return false
	var normalized := Vector2((x - LAKE_CENTER.x) / LAKE_RADII.x, (z - LAKE_CENTER.y) / LAKE_RADII.y)
	if normalized.length() / maxf(lake_edge_factor(atan2(normalized.y, normalized.x)), 0.1) < 0.94:
		return false
	var slope_x := (height_at(x + 1.0, z) - height_at(x - 1.0, z)) * 0.5
	var slope_z := (height_at(x, z + 1.0) - height_at(x, z - 1.0)) * 0.5
	var slope := rad_to_deg(atan(sqrt(slope_x * slope_x + slope_z * slope_z)))
	return slope <= max_slope_degrees

func _append_triangle(a: Vector3, b: Vector3, c: Vector3,
		vertices: Array[Vector3], normals: Array[Vector3],
		colors: Array[Color], indices: Array[int]) -> void:
	var face_normal := (b - a).cross(c - a).normalized()
	if face_normal.y < 0.0:
		face_normal = -face_normal
	var face_color := _surface_color((a + b + c) / 3.0, face_normal)
	var start := vertices.size()
	vertices.append(a)
	vertices.append(b)
	vertices.append(c)
	for _i in range(3):
		normals.append(face_normal)
		colors.append(face_color)
	indices.append(start)
	indices.append(start + 1)
	indices.append(start + 2)

func _surface_color(point: Vector3, face_normal: Vector3) -> Color:
	var slope_rock := smoothstep(0.70, 0.90, 1.0 - face_normal.y)
	var altitude_rock := smoothstep(16.0, 29.0, point.y) * 0.9
	var rock_weight := maxf(slope_rock, altitude_rock)
	var water_distance := absf(point.x - river_center_x(point.z)) - river_half_width_at(point.z)
	var bank_weight := 1.0 - smoothstep(2.0, 12.0, water_distance)
	var lake_delta := Vector2((point.x - LAKE_CENTER.x) / LAKE_RADII.x, (point.z - LAKE_CENTER.y) / LAKE_RADII.y)
	var lake_radial := lake_delta.length() / maxf(lake_edge_factor(atan2(lake_delta.y, lake_delta.x)), 0.1)
	var lake_bank_weight := 1.0 - smoothstep(1.0, 1.28, absf(lake_radial - 1.0) + 1.0)
	bank_weight = maxf(bank_weight, lake_bank_weight * 0.72)
	var clearing_weight := 1.0 - smoothstep(24.0, 70.0, Vector2(point.x, point.z).length())
	var broad_shade := maxf(0.0, _noise.get_noise_2d(point.x * 0.012 - 31.0, point.z * 0.012 + 77.0)) * 0.13
	var color := grass_color.lerp(dark_grass_color, broad_shade)
	color = color.lerp(clearing_color, clearing_weight * 0.16)
	var low_altitude_soil := smoothstep(-0.7, 0.8, 2.0 - point.y) * 0.18
	low_altitude_soil *= 1.0 - clearing_weight * 0.96
	var soil_weight := clampf(low_altitude_soil + bank_weight * 0.38, 0.0, 0.68)
	color = color.lerp(earth_color, soil_weight)
	var dry_weight := smoothstep(0.66, 0.9, face_normal.y) * bank_weight * 0.35
	color = color.lerp(dry_soil_color, dry_weight)
	color = color.lerp(rock_color, rock_weight)
	var variation := 1.0 + _noise.get_noise_2d(point.x * 0.045 + 120.0, point.z * 0.045 - 55.0) * color_variation
	# Hexadecimal Inspector colors are sRGB; vertex COLOR is consumed in linear
	# space by StandardMaterial3D. Convert exactly once after palette blending.
	return _vertex_color_from_srgb(Color(color.r * variation, color.g * variation, color.b * variation, 1.0))

func _vertex_color_from_srgb(color: Color) -> Color:
	return color.srgb_to_linear()

func _update_collision(vertices: PackedVector3Array, indices: PackedInt32Array) -> void:
	var collision_shape := get_node_or_null("../TerrainCollision/CollisionShape3D") as CollisionShape3D
	if collision_shape == null:
		return
	var collision := ConcavePolygonShape3D.new()
	var faces := PackedVector3Array()
	faces.resize(indices.size())
	for triangle_start in range(0, indices.size(), 3):
		faces[triangle_start] = vertices[indices[triangle_start + 2]]
		faces[triangle_start + 1] = vertices[indices[triangle_start + 1]]
		faces[triangle_start + 2] = vertices[indices[triangle_start]]
	collision.set_faces(faces)
	collision_shape.shape = collision
