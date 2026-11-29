@tool
extends MeshInstance3D

## Optional non-interactive scenery outside the 250 m simulation boundary.
## It is deliberately absent from terrain sampling, collision, and manifests.
@export var enabled: bool = true:
	set(value):
		enabled = value
		_rebuild()
@export_range(250.0, 800.0, 10.0) var outer_extent_m: float = 420.0:
	set(value):
		outer_extent_m = value
		_rebuild()
@export_range(0, 2147483647, 1) var seed: int = 13001:
	set(value):
		seed = value
		_rebuild()
@export_group("Paleta distante")
@export var terrain_edge_color := Color("73964B"):
	set(value):
		terrain_edge_color = value
		_rebuild()
@export var distant_color := Color("627D59"):
	set(value):
		distant_color = value
		_rebuild()

var _queued := false

func _ready() -> void:
	_rebuild()

func _rebuild() -> void:
	if not is_inside_tree() or _queued:
		return
	_queued = true
	call_deferred("_build")

func _build() -> void:
	_queued = false
	if not enabled:
		mesh = null
		return
	var noise := FastNoiseLite.new()
	noise.seed = seed + 3007
	noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	noise.frequency = 0.018
	noise.fractal_octaves = 3
	var terrain := get_node_or_null("../Terrain/TerrainMesh")
	var vertices := PackedVector3Array()
	var colors := PackedColorArray()
	var indices := PackedInt32Array()
	var steps := 144
	var bands := 18
	var inner := 125.0
	var outer := outer_extent_m
	for side in range(4):
		for step in range(steps):
			var t0 := float(step) / float(steps)
			var t1 := float(step + 1) / float(steps)
			for band in range(bands):
				var r0 := float(band) / float(bands)
				var r1 := float(band + 1) / float(bands)
				var p00 := _ring_point(side, t0, lerpf(inner, outer, r0))
				var p01 := _ring_point(side, t1, lerpf(inner, outer, r0))
				var p10 := _ring_point(side, t0, lerpf(inner, outer, r1))
				var p11 := _ring_point(side, t1, lerpf(inner, outer, r1))
				var y00 := _backdrop_height(p00, r0, noise, terrain)
				var y01 := _backdrop_height(p01, r0, noise, terrain)
				var y10 := _backdrop_height(p10, r1, noise, terrain)
				var y11 := _backdrop_height(p11, r1, noise, terrain)
				_append_quad(Vector3(p00.x, y00, p00.y), Vector3(p01.x, y01, p01.y),
					Vector3(p10.x, y10, p10.y), Vector3(p11.x, y11, p11.y),
					r0, r1, vertices, colors, indices, noise)
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_INDEX] = indices
	var generated := ArrayMesh.new()
	generated.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	var material := StandardMaterial3D.new()
	material.vertex_color_use_as_albedo = true
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.roughness = 1.0
	generated.surface_set_material(0, material)
	mesh = generated
	cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

func _ring_point(side: int, t: float, extent: float) -> Vector2:
	var along := lerpf(-extent, extent, t)
	match side:
		0: return Vector2(along, -extent)
		1: return Vector2(extent, along)
		2: return Vector2(-along, extent)
		_: return Vector2(-extent, -along)

func _backdrop_height(point: Vector2, radial: float, noise: FastNoiseLite, terrain: Node) -> float:
	var n := noise.get_noise_2d(point.x, point.y)
	var distant_ridge := maxf(0.0, noise.get_noise_2d(point.x * 0.55 + 90.0, point.y * 0.55 - 20.0))
	var edge_height: float = float(terrain.call("height_at", point.x, point.y)) if terrain != null else 0.0
	var distant_height := 2.0 + n * 7.0 + distant_ridge * 17.0
	var blend := smoothstep(0.005, 0.34, radial)
	var outer_fall := smoothstep(0.84, 1.0, radial)
	var blended_height := lerpf(edge_height, distant_height, blend)
	return lerpf(blended_height, -14.0, outer_fall) + n * 1.2 * blend * (1.0 - outer_fall)

func _append_quad(a: Vector3, b: Vector3, c: Vector3, d: Vector3, inner_radius: float, outer_radius: float,
		vertices: PackedVector3Array, colors: PackedColorArray,
		indices: PackedInt32Array, noise: FastNoiseLite) -> void:
	var base := vertices.size()
	vertices.append_array(PackedVector3Array([a, b, c, b, d, c]))
	var points := [a, b, c, b, d, c]
	var radii := [inner_radius, inner_radius, outer_radius, inner_radius, outer_radius, outer_radius]
	for index in range(points.size()):
		var point: Vector3 = points[index]
		var radial_blend := smoothstep(0.0, 0.26, float(radii[index]))
		var color := terrain_edge_color.lerp(distant_color, radial_blend)
		var ridge_weight := smoothstep(8.0, 24.0, point.y) * radial_blend * 0.30
		color = color.lerp(Color("89957A"), ridge_weight)
		var broad_variation := noise.get_noise_2d(point.x * 0.018 + 73.0, point.z * 0.018 - 41.0)
		var radial_lift := radial_blend * 0.16
		var tint := 1.0 + radial_lift + broad_variation * radial_blend * 0.09
		colors.append(Color(color.r * tint, color.g * tint, color.b * tint, 1.0).srgb_to_linear())
	indices.append_array(PackedInt32Array([base, base + 1, base + 2, base + 3, base + 4, base + 5]))
