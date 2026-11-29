extends SceneTree

const SCENE_PATH := "res://scenes/WorldGeography3D.tscn"
const MANIFEST_PATH := "res://.rap-world-001b-validation.json"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var packed := load(SCENE_PATH) as PackedScene
	assert(packed != null, "WorldGeography3D scene must load")
	var world := packed.instantiate()
	root.add_child(world)
	await process_frame
	await physics_frame
	await physics_frame

	var terrain := world.get_node("Terrain/TerrainMesh") as MeshInstance3D
	var sample_color := Color("73964B")
	var linear_sample: Color = terrain.call("_vertex_color_from_srgb", sample_color)
	assert(absf(linear_sample.r - 0.1714) < 0.001 and absf(linear_sample.g - 0.305) < 0.001,
		"sRGB palette colors must be converted once before becoming vertex COLOR")
	assert(terrain.get("clearing_color") == Color("92A963"), "Clearing palette must be the restrained grass green")
	print("Color pipeline: sRGB #73964B %s -> linear vertex color %s" % [sample_color, linear_sample])
	var collision_shape := world.get_node("Terrain/TerrainCollision/CollisionShape3D") as CollisionShape3D
	var water := world.get_node("Water/WaterPreview3D")
	assert(terrain.mesh is ArrayMesh, "Terrain mesh must be generated")
	assert(terrain.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF,
		"Heightfield must not self-shadow into visible contour artifacts")
	assert(collision_shape.shape is ConcavePolygonShape3D, "Terrain collider must exist")
	assert(terrain.position == Vector3.ZERO, "Terrain render must align to world origin")
	assert(collision_shape.position == Vector3.ZERO, "Terrain collider must align to world origin")
	var bounds: AABB = terrain.mesh.get_aabb()
	assert(absf(bounds.size.x - 250.0) < 0.01 and absf(bounds.size.z - 250.0) < 0.01,
		"Terrain extent must remain 250 by 250 m")
	var surface_arrays: Array = terrain.mesh.surface_get_arrays(0)
	var vertices: PackedVector3Array = surface_arrays[Mesh.ARRAY_VERTEX]
	var collider_faces: PackedVector3Array = (collision_shape.shape as ConcavePolygonShape3D).get_faces()
	assert(vertices.size() == collider_faces.size(), "Collider and render must use matching triangle positions")
	assert(terrain.call("is_walkable_at", 0.0, 0.0), "Central clearing must remain walkable")
	assert(not terrain.call("is_walkable_at", float(terrain.call("river_center_x", 0.0)), 0.0), "River bed must not be walkable")
	assert(not terrain.call("is_walkable_at", 78.0, 88.0), "Lake basin must not be walkable")
	assert(not terrain.call("is_walkable_at", 126.0, 0.0), "Outside map bounds must not be walkable")
	assert(water.get_node("RiverSurface").mesh.get_surface_count() == 1, "River preview mesh must exist")
	assert(water.get_node("LakeSurface").mesh.get_surface_count() == 1, "Lake preview mesh must exist")
	assert(world.get_node("ScenicBackdrop").mesh != null, "Optional distant scenery must be generated")
	assert(world.get_node("Cameras/AerialCamera") is Camera3D, "Aerial inspection view must be available")
	assert(world.get_node("Cameras/InspectionCamera") is Camera3D, "Panoramic inspection view must be available")
	assert(world.get_node("Cameras/FoxEyeCamera") is Camera3D, "Fox-eye inspection view must be available")
	var environment := (world.get_node("Environment/WorldEnvironment") as WorldEnvironment).environment
	assert(is_equal_approx(environment.ambient_light_energy, 1.06),
		"Ambient illumination must match the calibrated 1.06 value saved for the scene")
	var sunlight := world.get_node("Environment/DirectionalLight3D") as DirectionalLight3D
	assert(sunlight.light_energy <= 0.9,
		"Daylight direct illumination must not be overexposed")
	assert(sunlight.global_basis.z.y < 0.0,
		"DirectionalLight3D local +Z direction must descend onto the terrain")
	var north_min := INF
	var north_max := -INF
	for z in range(-120, -29, 10):
		for x in range(-120, 121, 10):
			var elevation := float(terrain.call("height_at", float(x), float(z)))
			north_min = minf(north_min, elevation)
			north_max = maxf(north_max, elevation)
	assert(north_max - north_min > 20.0, "Mountain region must include meaningful elevation variation")
	print("North elevation bounds: %.2f..%.2f m" % [north_min, north_max])
	assert(north_max >= 25.0 and north_max <= 45.0, "Mountain peaks must fit the planned 25–45 m scale")
	var clearing_samples := 0
	var clearing_walkable := 0
	for z in range(-30, 31, 5):
		for x in range(-30, 31, 5):
			if Vector2(x, z).length() <= 30.0:
				clearing_samples += 1
				if terrain.call("is_walkable_at", float(x), float(z)):
					clearing_walkable += 1
	assert(float(clearing_walkable) / float(clearing_samples) >= 0.8,
		"At least 80 percent of the central clearing sample must remain walkable")
	var width_min := INF
	var width_max := -INF
	for z in range(-120, 121, 10):
		var width := float(terrain.call("river_half_width_at", float(z)))
		width_min = minf(width_min, width)
		width_max = maxf(width_max, width)
	assert(width_max - width_min > 1.0, "River width must vary along its course")
	var lake_edge_min := INF
	var lake_edge_max := -INF
	for index in range(32):
		var edge := float(terrain.call("lake_edge_factor", TAU * float(index) / 32.0))
		lake_edge_min = minf(lake_edge_min, edge)
		lake_edge_max = maxf(lake_edge_max, edge)
	assert(lake_edge_max - lake_edge_min > 0.04, "Lake shoreline must have organic variation")
	print("Relief samples: north %.2f..%.2f m; clearing walkability %.1f%%; river half-width %.2f..%.2f m; lake edge factor %.3f..%.3f" % [north_min, north_max, 100.0 * clearing_walkable / clearing_samples, width_min, width_max, lake_edge_min, lake_edge_max])

	var test_points := [Vector2(0, 0), Vector2(-80, -90), Vector2(18, -87), Vector2(78, 88), Vector2(40, 40)]
	var first_heights: Array[float] = []
	for point in test_points:
		first_heights.append(float(terrain.call("height_at", point.x, point.y)))
	terrain.call("rebuild_terrain")
	for index in range(test_points.size()):
		var point: Vector2 = test_points[index]
		assert(is_equal_approx(first_heights[index], float(terrain.call("height_at", point.x, point.y))),
			"Identical seeds must regenerate identical terrain")
	terrain.set("seed", int(terrain.get("seed")) + 1)
	await process_frame
	var changed := false
	for index in range(test_points.size()):
		var point: Vector2 = test_points[index]
		if absf(first_heights[index] - float(terrain.call("height_at", point.x, point.y))) > 0.001:
			changed = true
	assert(changed, "Changing seed must change the terrain")
	terrain.set("seed", 13001)
	await process_frame
	await physics_frame

	var space: PhysicsDirectSpaceState3D = world.get_world_3d().direct_space_state
	var query := PhysicsRayQueryParameters3D.create(Vector3(0, 100.0, 0), Vector3(0, -100.0, 0), 4)
	var hit: Dictionary = space.intersect_ray(query)
	assert(not hit.is_empty(), "Terrain collider must be raycastable on collision layer 3")
	assert(absf(float(hit.position.y) - float(terrain.call("height_at", 0.0, 0.0))) < 0.15,
		"Raycast and height sampling must agree")

	world.set("manifest_path", MANIFEST_PATH)
	world.call("export_manifest")
	await process_frame
	assert(FileAccess.file_exists(MANIFEST_PATH), "World manifest must export")
	var parsed := JSON.parse_string(FileAccess.get_file_as_string(MANIFEST_PATH)) as Dictionary
	assert(parsed.get("bounds", {}).get("max_x") == 125.0, "Manifest must retain 250 m bounds")
	assert(parsed.get("height_grid", {}).get("heights", []).size() > 100, "Manifest must contain the terrain grid")
	if OS.get_environment("RAP_WORLD_KEEP_MANIFEST") != "1":
		DirAccess.remove_absolute(ProjectSettings.globalize_path(MANIFEST_PATH))
	world.queue_free()
	print("RAP-WORLD-001B validation passed: 250m bounds, deterministic mesh, collision, walkability, water, backdrop, and export.")
	quit(0)
