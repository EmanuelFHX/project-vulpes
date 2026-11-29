extends SceneTree

const SCENE_PATH := "res://scenes/WorldGeography3D.tscn"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var packed := load(SCENE_PATH) as PackedScene
	assert(packed != null, "WorldGeography3D scene must load")
	var world := packed.instantiate()
	root.add_child(world)
	await process_frame
	await process_frame
	var terrain := world.get_node("Terrain/TerrainMesh")
	var water := world.get_node("Water/WaterPreview3D")
	var river := water.get_node("RiverSurface") as MeshInstance3D
	var lake := water.get_node("LakeSurface") as MeshInstance3D
	assert(river.mesh != null and river.mesh.get_surface_count() == 1, "River mesh generated")
	assert(lake.mesh != null and lake.mesh.get_surface_count() == 1, "Lake mesh generated")
	assert(river.material_override is ShaderMaterial and lake.material_override is ShaderMaterial, "Reusable stylized shader assigned")
	assert((river.material_override as ShaderMaterial).shader == load("res://shaders/stylized_water.gdshader"), "Shader resource loads")
	assert(river.get_child_count() == 0 and lake.get_child_count() == 0, "Water has no collision children")
	assert(not terrain.is_walkable_at(terrain.river_center_x(0.0), 0.0), "River remains non-walkable")
	assert(not terrain.is_walkable_at(terrain.LAKE_CENTER.x, terrain.LAKE_CENTER.y), "Lake remains non-walkable")
	_validate_upward_normals(river.mesh, "river")
	_validate_upward_normals(lake.mesh, "lake")
	_validate_river_lake_separation(river.mesh, terrain, water)
	_validate_river_channel_clearance(terrain, water)
	_validate_lake_shoreline(terrain, water)
	_validate_lake_coverage(terrain, water)
	var old_vertices: PackedVector3Array = river.mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	water.rebuild_water()
	var regenerated: PackedVector3Array = river.mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	assert(old_vertices == regenerated, "Water regeneration is deterministic")
	print("RAP-WORLD-002 OK: shader/resources, channel fit, upward normals, river/lake separation, determinism, walkability preserved")
	quit(0)

func _validate_upward_normals(mesh: ArrayMesh, label: String) -> void:
	var arrays: Array = mesh.surface_get_arrays(0)
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	assert(not vertices.is_empty() and not indices.is_empty(), label + " geometry is non-empty")
	for index in range(0, indices.size(), 3):
		var a: Vector3 = vertices[indices[index]]
		var b: Vector3 = vertices[indices[index + 1]]
		var c: Vector3 = vertices[indices[index + 2]]
		assert((b - a).cross(c - a).y > 0.0, label + " triangles face up")

func _validate_river_lake_separation(mesh: ArrayMesh, terrain: Node, water: Node) -> void:
	var arrays: Array = mesh.surface_get_arrays(0)
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	for index in range(0, indices.size(), 3):
		var a: Vector3 = vertices[indices[index]]
		var b: Vector3 = vertices[indices[index + 1]]
		var c: Vector3 = vertices[indices[index + 2]]
		var centroid := (a + b + c) / 3.0
		for vertex_index in [indices[index], indices[index + 1], indices[index + 2]]:
			var point: Vector3 = vertices[vertex_index]
			if water.water_contains_point(point.x, point.z):
				var lake_surface_y: float = water.lake_level_m + water.lake_surface_offset_m
				assert(point.y < lake_surface_y - 0.02, "River/lake underlap stays below the lake surface")

func _validate_river_channel_clearance(terrain: Node, water: Node) -> void:
	var maximum_clearance := -INF
	var minimum_clearance := INF
	for z in range(-125, 126, 1):
		var x := float(terrain.river_center_x(float(z)))
		if water.water_contains_point(x, float(z)):
			continue
		if water._distance_to_lake_outline(Vector2(x, float(z))) < 12.0:
			continue
		var surface_y := float(water._river_level_with_lake_transition(float(z))) + float(water.river_surface_offset_m)
		var clearance := surface_y - float(terrain.height_at(x, float(z)))
		minimum_clearance = minf(minimum_clearance, clearance)
		maximum_clearance = maxf(maximum_clearance, clearance)
		assert(clearance > 0.75 and clearance <= 1.25,
			"River surface must stay submerged in the carved channel: z=%.1f clearance=%.3f m" % [float(z), clearance])
	print("River channel clearance: %.3f..%.3f m from sampled terrain floor" % [minimum_clearance, maximum_clearance])

func _validate_lake_shoreline(terrain: Node, water: Node) -> void:
	var outline: PackedVector2Array = water._lake_outline
	assert(outline.size() == 128, "Lake shoreline is sampled consistently")
	var shoreline_y: float = water.lake_level_m + water.lake_surface_offset_m
	var max_land_above_water := -INF
	for point in outline:
		var ground_y: float = terrain.height_at(point.x, point.y)
		max_land_above_water = maxf(max_land_above_water, ground_y - shoreline_y)
	assert(max_land_above_water < 0.18, "Lake shoreline must not leave terrain protruding above the water surface")

func _validate_lake_coverage(terrain: Node, water: Node) -> void:
	var maximum_ground := -INF
	for z in range(60, 117, 1):
		for x in range(45, 111, 1):
			if water.water_contains_point(float(x), float(z)):
				maximum_ground = maxf(maximum_ground, terrain.height_at(float(x), float(z)))
	var surface_y: float = water.lake_level_m + water.lake_surface_offset_m
	print("Maximum terrain height under lake surface %.3f m (water %.3f m)" % [maximum_ground, surface_y])
	assert(maximum_ground <= surface_y + 0.1, "Lake surface must cover all terrain within its visual footprint")
