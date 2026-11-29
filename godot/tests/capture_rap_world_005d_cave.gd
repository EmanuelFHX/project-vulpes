extends SceneTree

const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const OUTPUT_DIR := "res://../docs/assets/rap-world-005d"

var _viewport: SubViewport
var _world: Node3D
var _camera: Camera3D


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_viewport = SubViewport.new()
	_viewport.name = "RAPWorld005DCaveViewport"
	_viewport.size = Vector2i(1440, 900)
	_viewport.own_world_3d = true
	_viewport.world_3d = World3D.new()
	_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(_viewport)
	_world = (load(AUTHOR_SCENE) as PackedScene).instantiate() as Node3D
	_viewport.add_child(_world)
	_camera = Camera3D.new()
	_camera.name = "RAP005DCaveCamera"
	_camera.fov = 58.0
	_camera.far = 700.0
	_viewport.add_child(_camera)
	_camera.current = true
	await _settle()
	var cave := _world.get_node("NaturalStructuresRAP005/Cave01") as Node3D
	assert(cave.get_node_or_null("UserCaveAsset/Model") != null, "TRELLIS.2 GLB is active through the reusable scene")
	assert((cave.get_node("UserCaveAsset") as Node3D).scale.is_equal_approx(Vector3.ONE * 8.0), "Cave starts at uniform scale 8")
	assert((cave.get_node("Entrance") as Marker3D).position.z > 3.0, "Placed entrance faces downhill world +Z")
	assert((cave.get_node("Interior") as Marker3D).position.z < (cave.get_node("Entrance") as Marker3D).position.z, "Interior reference is behind the entrance; traversal is not implied")
	assert((cave.get_node("UserCaveAsset") as Node3D).get_meta("optimized_triangle_count", 0) == 40000, "Active cave is the 40k optimized copy")
	var terrain := _world.get_node("WorldGeography3D/Terrain/TerrainMesh")
	print("CAVE ROOT | global=", cave.global_position, " entrance=", (cave.get_node("Entrance") as Marker3D).global_position, " interior=", (cave.get_node("Interior") as Marker3D).global_position)
	for dz in [-12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0]:
		var samples: Array[float] = []
		for dx in [-12.0, -8.0, -4.0, 0.0, 4.0, 8.0, 12.0]:
			samples.append(float(terrain.call("height_at", cave.position.x + dx, cave.position.z + dz)))
		print("TERRAIN GRID dz=%.1f | %s" % [dz, str(samples)])
	var nearby_managed := 0
	for node in _world.find_children("*", "Node3D", true, false):
		if node.get_meta("vegetation_painter_managed", false) and Vector2(node.global_position.x - cave.global_position.x, node.global_position.z - cave.global_position.z).length() < 15.0:
			nearby_managed += 1
	print("VEGETATION WITHIN 15M | ", nearby_managed)
	var output_path := ProjectSettings.globalize_path(OUTPUT_DIR)
	DirAccess.make_dir_recursive_absolute(output_path)
	await _capture("trellis-map-front.png", cave.to_global(Vector3(0.0, 3.0, 11.0)), cave.to_global(Vector3(0.0, 2.0, 0.0)))
	await _capture("trellis-map-side.png", cave.to_global(Vector3(11.0, 4.0, 0.0)), cave.to_global(Vector3.ZERO))
	await _capture("trellis-map-panorama.png", cave.to_global(Vector3(19.0, 12.0, 24.0)), cave.to_global(Vector3(0.0, 0.0, 0.0)))
	await _capture("trellis-map-interior-depth.png", cave.to_global(Vector3(0.0, 1.35, 4.0)), cave.to_global(Vector3(0.0, 1.25, -0.8)))
	var fox_eye := _fox_eye(cave, terrain)
	await _capture("trellis-map-fox-height.png", fox_eye, cave.to_global(Vector3(0.0, 1.3, 0.0)))
	_world.free()
	await _settle()
	_viewport.world_3d = World3D.new()
	_world = (load("res://scenes/WorldGeography3DDecoratedOptimized.tscn") as PackedScene).instantiate() as Node3D
	_viewport.add_child(_world)
	await _settle()
	cave = _world.get_node("NaturalStructuresRAP005/Cave01") as Node3D
	terrain = _world.get_node("WorldGeography3D/Terrain/TerrainMesh")
	assert(cave.get_node_or_null("UserCaveAsset/Model") != null, "TRELLIS.2 GLB is active in optimized Cave01")
	await _capture("trellis-optimized-front.png", cave.to_global(Vector3(0.0, 3.0, 11.0)), cave.to_global(Vector3(0.0, 2.0, 0.0)))
	fox_eye = _fox_eye(cave, terrain)
	await _capture("trellis-optimized-fox-height.png", fox_eye, cave.to_global(Vector3(0.0, 1.3, 0.0)))
	print("RAP-WORLD-005D CAVE CAPTURES | authored and optimized cave")
	quit(0)


func _settle() -> void:
	for _frame in range(4):
		await process_frame


func _capture(filename: String, camera_position: Vector3, target: Vector3) -> void:
	_camera.current = true
	_camera.global_position = camera_position
	_camera.look_at(target, Vector3.UP)
	await _settle()
	await RenderingServer.frame_post_draw
	var image := _viewport.get_texture().get_image()
	var output_path := ProjectSettings.globalize_path(OUTPUT_DIR + "/" + filename)
	assert(image.save_png(output_path) == OK, "Could not save capture: " + filename)
	print("RAP-WORLD-005D CAPTURE | %s | %dx%d" % [filename, image.get_width(), image.get_height()])


func _fox_eye(cave: Node3D, terrain: Node) -> Vector3:
	var world_x := cave.global_position.x
	var world_z := cave.global_position.z + 8.0
	var terrain_local: Vector3 = terrain.to_local(Vector3(world_x, 0.0, world_z))
	terrain_local.y = float(terrain.call("height_at", terrain_local.x, terrain_local.z)) + 1.05
	return terrain.to_global(terrain_local)


