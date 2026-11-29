extends SceneTree

const WORLD_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const OUTPUT_DIR := "res://../docs/assets"

var _world: Node3D
var _camera: Camera3D


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load(WORLD_SCENE) as PackedScene
	assert(packed != null, "Decorated world must load")
	_world = packed.instantiate() as Node3D
	assert(_world != null, "Decorated world root must be Node3D")
	root.add_child(_world)
	await process_frame
	await process_frame
	await process_frame

	var base := _world.get_node("WorldGeography3D")
	var terrain := base.get_node("Terrain/TerrainMesh") as MeshInstance3D
	var water := base.get_node("Water/WaterPreview3D")
	var river := water.get_node("RiverSurface") as MeshInstance3D
	var light := base.get_node("Environment/DirectionalLight3D") as DirectionalLight3D
	var environment := (base.get_node("Environment/WorldEnvironment") as WorldEnvironment).environment
	var mesh_nodes := _world.find_children("*", "MeshInstance3D", true, false)
	print("RAP-WORLD-004C DEBUG | debug_collisions=%s" % str(debug_collisions_hint))
	var named_terrain_meshes := 0
	for node in mesh_nodes:
		if node.name.to_lower().contains("terrain"):
			named_terrain_meshes += 1
	assert(named_terrain_meshes == 1, "Decorated world should contain exactly one terrain render mesh")
	assert(base.get_node("Terrain/TerrainCollision/CollisionShape3D") != null,
		"The terrain collider remains present")

	var minimum_water_clearance := INF
	var maximum_water_clearance := -INF
	var maximum_clearance_z := 0
	var maximum_transform_delta := 0.0
	for z in range(-125, 126, 5):
		var x := float(terrain.call("river_center_x", float(z)))
		var surface_y := float(water.call("_river_level_with_lake_transition", float(z))) + float(water.get("river_surface_offset_m"))
		var ground_y := float(terrain.call("height_at", x, float(z)))
		var clearance := surface_y - ground_y
		minimum_water_clearance = minf(minimum_water_clearance, clearance)
		if clearance > maximum_water_clearance:
			maximum_water_clearance = clearance
			maximum_clearance_z = z
		var terrain_world_y := terrain.to_global(Vector3(x, ground_y, float(z))).y
		var water_world_y := river.to_global(Vector3(x, surface_y, float(z))).y
		maximum_transform_delta = maxf(maximum_transform_delta, absf(water_world_y - terrain_world_y - clearance))

	var managed_counts := _count_managed(_world)
	_audit_tree_scales(_world)
	print("RAP-WORLD-004C DIAGNOSTIC | nodes=%d mesh_nodes=%d terrain_meshes=%d managed=%d by_category=%s" % [
		_count_nodes(_world), mesh_nodes.size(), named_terrain_meshes, managed_counts.values().reduce(func(a, b): return a + b, 0), str(managed_counts)
	])
	print("RAP-WORLD-004C GEOMETRY | grid_spacing=%.2fm terrain_aabb=%s river_aabb=%s river_clearance_min=%.3fm max=%.3fm at_z=%d transform_error=%.6fm" % [
		float(terrain.get("grid_spacing_m")), str(terrain.mesh.get_aabb()), str(river.mesh.get_aabb()),
		minimum_water_clearance, maximum_water_clearance, maximum_clearance_z, maximum_transform_delta
	])
	for z in [-125, -100, -75, -50, -25, 0, 25, 50, 75, 100, 125]:
		var x := float(terrain.call("river_center_x", float(z)))
		var ground_y := float(terrain.call("height_at", x, float(z)))
		var water_y := float(water.call("_river_level_with_lake_transition", float(z))) + float(water.get("river_surface_offset_m"))
		print("RAP-WORLD-004C RIVER_SAMPLE | z=%d x=%.2f terrain=%.2f water=%.2f clearance=%.2f" % [z, x, ground_y, water_y, water_y - ground_y])
	var fox_eye := base.get_node("Cameras/FoxEyeCamera") as Camera3D
	var fox_local := terrain.to_local(fox_eye.global_position)
	var fox_ground := terrain.to_global(Vector3(fox_local.x, float(terrain.call("height_at", fox_local.x, fox_local.z)), fox_local.z))
	print("RAP-WORLD-004C FOX_CAMERA | camera_y=%.2f terrain_y=%.2f clearance=%.2f" % [
		fox_eye.global_position.y, fox_ground.y, fox_eye.global_position.y - fox_ground.y
	])
	print("RAP-WORLD-004C LIGHT | ambient_energy=%.3f ambient_color=%s sun_energy=%.3f sun_color=%s shadow=%s bias=%.4f normal_bias=%.4f far=%s" % [
		environment.ambient_light_energy, str(environment.ambient_light_color), light.light_energy,
		str(light.light_color), str(light.shadow_enabled), light.shadow_bias, light.shadow_normal_bias,
		str(base.get_node("Cameras/FoxEyeCamera").far)
	])
	if DisplayServer.get_name() != "headless":
		await create_timer(1.0).timeout
	print("RAP-WORLD-004C PERFORMANCE | static_memory_mb=%.1f objects=%d fps=%d draw_calls=%d" % [
		float(Performance.get_monitor(Performance.MEMORY_STATIC)) / 1048576.0,
		int(Performance.get_monitor(Performance.OBJECT_COUNT)),
		int(Performance.get_monitor(Performance.TIME_FPS)),
		int(Performance.get_monitor(Performance.RENDER_TOTAL_DRAW_CALLS_IN_FRAME))
	])

	if DisplayServer.get_name() != "headless":
		_camera = base.get_node("Cameras/InspectionCamera") as Camera3D
		_camera.far = 700.0
		_camera.near = 0.1
		_camera.global_position = Vector3(6.0, 58.0, 92.0)
		_camera.look_at(Vector3(15.0, 2.0, -18.0), Vector3.UP)
		_camera.make_current()
		await _capture("rap-world-004c-after-panorama.png")
		var saved_foliage_materials := _set_foliage_preview_colors(_world)
		await _capture("rap-world-004c-isolation-foliage-balanced.png")
		_restore_tree_materials(saved_foliage_materials)
		var visible_managed: Array[Node3D] = []
		for managed_node in _world.find_children("*", "Node3D", true, false):
			if managed_node.get_meta("vegetation_painter_managed", false):
				visible_managed.append(managed_node)
				managed_node.visible = false
		await _capture("rap-world-004c-isolation-vegetation-hidden.png")
		for managed_node in visible_managed:
			managed_node.visible = true
		var saved_tree_materials := _neutralize_vertex_color_materials(_world)
		await _capture("rap-world-004c-isolation-tree-albedo-neutral.png")
		_restore_tree_materials(saved_tree_materials)
		var old_ambient_color: Color = environment.ambient_light_color
		var old_day_fraction: float = float(light.get("day_fraction"))
		environment.ambient_light_color = Color(0.68, 0.72, 0.65)
		light.set("day_fraction", 0.5)
		await _capture("rap-world-004c-isolation-neutral-daylight.png")
		environment.ambient_light_color = old_ambient_color
		light.set("day_fraction", old_day_fraction)

		var eye_x := 0.0
		var eye_z := 20.0
		var eye_local_y := float(terrain.call("height_at", eye_x, eye_z)) + 1.65
		_camera.global_position = terrain.to_global(Vector3(eye_x, eye_local_y, eye_z))
		var target_z := -65.0
		var target_x := float(terrain.call("river_center_x", target_z))
		var target_y := float(water.call("_river_level_with_lake_transition", target_z)) + float(water.get("river_surface_offset_m"))
		_camera.look_at(river.to_global(Vector3(target_x, target_y, target_z)), Vector3.UP)
		await _capture("rap-world-004c-after-fox-eye.png")

		var bank_z := -20.0
		var bank_center_x := float(terrain.call("river_center_x", bank_z))
		var bank_x := bank_center_x - float(terrain.call("river_half_width_at", bank_z)) - 3.0
		var bank_y := float(terrain.call("height_at", bank_x, bank_z)) + 1.65
		_camera.global_position = terrain.to_global(Vector3(bank_x, bank_y, bank_z))
		var bank_water_y := float(water.call("_river_level_with_lake_transition", bank_z)) + float(water.get("river_surface_offset_m"))
		_camera.look_at(river.to_global(Vector3(bank_center_x, bank_water_y, bank_z)), Vector3.UP)
		await _capture("rap-world-004c-after-river-bank.png")

		var lake_edge_x := 44.0
		var lake_z := 88.0
		var lake_y := float(terrain.call("height_at", lake_edge_x, lake_z)) + 1.65
		_camera.global_position = terrain.to_global(Vector3(lake_edge_x, lake_y, lake_z))
		_camera.look_at(Vector3(78.0, 0.45, 88.0), Vector3.UP)
		await _capture("rap-world-004c-after-lake-bank.png")

		_camera.global_position = terrain.to_global(Vector3(24.0, float(terrain.call("height_at", 24.0, 74.0)) + 1.65, 74.0))
		_camera.look_at(river.to_global(Vector3(float(terrain.call("river_center_x", -55.0)), float(water.call("_river_level_with_lake_transition", -55.0)) + float(water.get("river_surface_offset_m")), -55.0)), Vector3.UP)
		await _capture("rap-world-004c-after-underbrush-eye.png")
		terrain.visible = false
		await _capture("rap-world-004c-isolation-terrain-hidden.png")
		terrain.visible = true
		_apply_smooth_heightfield_normals(terrain)
		await _capture("rap-world-004c-isolation-smooth-normals.png")
		_apply_uniform_terrain_normals(terrain)
		await _capture("rap-world-004c-isolation-up-normals.png")
		var terrain_material := terrain.material_override
		var original_terrain_shadow_mode := terrain.cast_shadow
		terrain.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		await _capture("rap-world-004c-isolation-terrain-no-shadow-cast.png")
		terrain.cast_shadow = original_terrain_shadow_mode
		var unshaded_vertex := StandardMaterial3D.new()
		unshaded_vertex.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		unshaded_vertex.vertex_color_use_as_albedo = true
		unshaded_vertex.cull_mode = BaseMaterial3D.CULL_DISABLED
		terrain.material_override = unshaded_vertex
		await _capture("rap-world-004c-isolation-unshaded-vertex-color.png")
		var unshaded_solid := StandardMaterial3D.new()
		unshaded_solid.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		unshaded_solid.albedo_color = Color.WHITE
		unshaded_solid.cull_mode = BaseMaterial3D.CULL_DISABLED
		terrain.material_override = unshaded_solid
		await _capture("rap-world-004c-isolation-unshaded-solid.png")
		terrain.material_override = terrain_material
		light.shadow_enabled = false
		await process_frame
		await process_frame
		await _capture("rap-world-004c-isolation-shadows-off.png")
		light.shadow_enabled = true
		light.shadow_bias = 0.18
		light.shadow_normal_bias = 2.0
		await process_frame
		await process_frame
		await _capture("rap-world-004c-isolation-shadow-bias.png")
		light.shadow_bias = 0.1
		light.shadow_normal_bias = 1.0
		await _capture("rap-world-004c-after-river-eye-restored.png")
	quit(0)


func _capture(file_name: String) -> void:
	await process_frame
	await process_frame
	var absolute_dir := ProjectSettings.globalize_path(OUTPUT_DIR)
	DirAccess.make_dir_recursive_absolute(absolute_dir)
	var image := root.get_texture().get_image()
	var path := absolute_dir.path_join(file_name)
	assert(image.save_png(path) == OK, "Could not save screenshot: " + path)
	print("RAP-WORLD-004C screenshot=%s size=%dx%d" % [path, image.get_width(), image.get_height()])


func _count_nodes(node: Node) -> int:
	var count := 1
	for child in node.get_children():
		count += _count_nodes(child)
	return count


func _count_managed(node: Node) -> Dictionary:
	var counts := {"trees": 0, "bushes": 0, "grass": 0, "rocks": 0, "logs": 0, "other": 0}
	for child in node.find_children("*", "Node3D", true, false):
		if not child.get_meta("vegetation_painter_managed", false):
			continue
		var key := String(child.name).to_lower()
		if key.begins_with("pine") or key.begins_with("fir") or key.begins_with("spruce") or key.begins_with("birch") or key.begins_with("commontree") or key.begins_with("drytree") or key.begins_with("tree"):
			counts["trees"] += 1
		elif key.begins_with("bush"):
			counts["bushes"] += 1
		elif key.begins_with("grass") or key.begins_with("plant") or key.begins_with("flower"):
			counts["grass"] += 1
		elif key.begins_with("rock"):
			counts["rocks"] += 1
		elif key.begins_with("log") or key.begins_with("wood"):
			counts["logs"] += 1
		else:
			counts["other"] += 1
	return counts


func _audit_tree_scales(world: Node) -> void:
	var by_source := {}
	var suffix := RegEx.new()
	suffix.compile("_[0-9]{3,}$")
	for item in world.find_children("*", "Node3D", true, false):
		if not item.get_meta("vegetation_painter_managed", false):
			continue
		var item_name := String(item.name).to_lower()
		if not (item_name.begins_with("pine") or item_name.begins_with("fir") or item_name.begins_with("spruce") or item_name.begins_with("birch") or item_name.begins_with("commontree") or item_name.begins_with("drytree") or item_name.begins_with("tree")):
			continue
		var source := String(item.scene_file_path)
		var key := source if not source.is_empty() else suffix.sub(item_name, "", true)
		var min_y := INF
		var max_y := -INF
		for mesh_node in item.find_children("*", "MeshInstance3D", true, false):
			if mesh_node.mesh == null:
				continue
			var aabb: AABB = mesh_node.mesh.get_aabb()
			for ix in 2:
				for iy in 2:
					for iz in 2:
						var local_point := aabb.position + Vector3(
							aabb.size.x * ix, aabb.size.y * iy, aabb.size.z * iz
						)
						var world_y: float = mesh_node.to_global(local_point).y
						min_y = minf(min_y, world_y)
						max_y = maxf(max_y, world_y)
		var height := max_y - min_y
		if height > 0.0:
			if not by_source.has(key):
				by_source[key] = {"count": 0, "min_height": INF, "max_height": -INF, "min_scale": INF, "max_scale": -INF}
			var stats: Dictionary = by_source[key]
			var instance_scale: float = item.global_basis.get_scale().x
			stats["count"] += 1
			stats["min_height"] = minf(stats["min_height"], height)
			stats["max_height"] = maxf(stats["max_height"], height)
			stats["min_scale"] = minf(stats["min_scale"], instance_scale)
			stats["max_scale"] = maxf(stats["max_scale"], instance_scale)
			if stats["count"] == 1:
				for mesh_node in item.find_children("*", "MeshInstance3D", true, false):
					if mesh_node.mesh == null:
						continue
					for surface in mini(mesh_node.mesh.get_surface_count(), 4):
						var material: Material = mesh_node.get_surface_override_material(surface)
						if material == null:
							material = mesh_node.mesh.surface_get_material(surface)
						if material is BaseMaterial3D:
							print("RAP-WORLD-004C TREE_MATERIAL | model=%s surface=%d albedo=%s vertex_as_albedo=%s vertex_srgb=%s emission=%s energy=%.3f" % [
								key, surface, str(material.albedo_color), str(material.vertex_color_use_as_albedo),
								str(material.vertex_color_is_srgb), str(material.emission_enabled), material.emission_energy_multiplier
							])
	for source in by_source:
		var stats: Dictionary = by_source[source]
		print("RAP-WORLD-004C TREE_SCALE | model=%s count=%d height_m=%.2f..%.2f instance_scale=%.2f..%.2f" % [
			source, stats["count"], stats["min_height"], stats["max_height"], stats["min_scale"], stats["max_scale"]
		])


func _apply_smooth_heightfield_normals(terrain: MeshInstance3D) -> void:
	var arrays: Array = (terrain.mesh as ArrayMesh).surface_get_arrays(0)
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var normals := PackedVector3Array()
	normals.resize(vertices.size())
	for index in vertices.size():
		var vertex := vertices[index]
		var dx := (float(terrain.call("height_at", vertex.x + 1.0, vertex.z)) - float(terrain.call("height_at", vertex.x - 1.0, vertex.z))) * 0.5
		var dz := (float(terrain.call("height_at", vertex.x, vertex.z + 1.0)) - float(terrain.call("height_at", vertex.x, vertex.z - 1.0))) * 0.5
		normals[index] = Vector3(-dx, 1.0, -dz).normalized()
	arrays[Mesh.ARRAY_NORMAL] = normals
	var test_mesh := ArrayMesh.new()
	test_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	test_mesh.surface_set_material(0, (terrain.mesh as ArrayMesh).surface_get_material(0))
	terrain.mesh = test_mesh


func _apply_uniform_terrain_normals(terrain: MeshInstance3D) -> void:
	var arrays: Array = (terrain.mesh as ArrayMesh).surface_get_arrays(0)
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var normals := PackedVector3Array()
	normals.resize(vertices.size())
	for index in vertices.size():
		normals[index] = Vector3.UP
	arrays[Mesh.ARRAY_NORMAL] = normals
	var test_mesh := ArrayMesh.new()
	test_mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	test_mesh.surface_set_material(0, (terrain.mesh as ArrayMesh).surface_get_material(0))
	terrain.mesh = test_mesh


func _neutralize_vertex_color_materials(world: Node) -> Array[Dictionary]:
	var saved: Array[Dictionary] = []
	var changed := 0
	for vegetation_root in world.find_children("*", "Node3D", true, false):
		if not vegetation_root.get_meta("vegetation_painter_managed", false):
			continue
		for mesh_node in vegetation_root.find_children("*", "MeshInstance3D", true, false):
			if mesh_node.mesh == null:
				continue
			for surface in mesh_node.mesh.get_surface_count():
				var source: Material = mesh_node.get_surface_override_material(surface)
				if source == null:
					source = mesh_node.mesh.surface_get_material(surface)
				if not (source is BaseMaterial3D) or not source.vertex_color_use_as_albedo:
					continue
				var neutral := source.duplicate() as BaseMaterial3D
				neutral.albedo_color = Color.WHITE
				saved.append({"mesh": mesh_node, "surface": surface, "original": mesh_node.get_surface_override_material(surface)})
				mesh_node.set_surface_override_material(surface, neutral)
				changed += 1
	print("RAP-WORLD-004C TREE_MATERIAL_ISOLATION | vertex_albedo_surfaces=%d" % changed)
	return saved


func _restore_tree_materials(saved: Array[Dictionary]) -> void:
	for entry in saved:
		(entry["mesh"] as MeshInstance3D).set_surface_override_material(entry["surface"], entry["original"])


func _set_foliage_preview_colors(world: Node) -> Array[Dictionary]:
	var saved: Array[Dictionary] = []
	for vegetation_root in world.find_children("*", "Node3D", true, false):
		if not vegetation_root.get_meta("vegetation_painter_managed", false):
			continue
		var source := String(vegetation_root.scene_file_path).to_lower()
		for mesh_node in vegetation_root.find_children("*", "MeshInstance3D", true, false):
			if mesh_node.mesh == null:
				continue
			for surface in mesh_node.mesh.get_surface_count():
				var target_color := Color.TRANSPARENT
				if source.ends_with("pinetree_1.tscn") and surface == 1:
					target_color = Color("527344")
				elif source.ends_with("birchtree_1.tscn") and surface == 2:
					target_color = Color("73964B")
				elif source.ends_with("birchtree_1.tscn") and surface == 3:
					target_color = Color("527344")
				if target_color == Color.TRANSPARENT:
					continue
				var original: Material = mesh_node.get_surface_override_material(surface)
				var source_material: Material = original if original != null else mesh_node.mesh.surface_get_material(surface)
				if not (source_material is BaseMaterial3D):
					continue
				var balanced := source_material.duplicate() as BaseMaterial3D
				balanced.albedo_color = target_color
				saved.append({"mesh": mesh_node, "surface": surface, "original": original})
				mesh_node.set_surface_override_material(surface, balanced)
	print("RAP-WORLD-004C FOLIAGE_PREVIEW | surfaces=%d" % saved.size())
	return saved
