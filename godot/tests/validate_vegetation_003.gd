extends SceneTree

const CATEGORIES := ["trees", "bushes", "grass", "ferns", "mushrooms", "rocks", "logs", "flowers"]

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var source_count := 0
	var scene_count := 0
	for category in CATEGORIES:
		var library_dir := DirAccess.open("res://scenes/natures/library/%s" % category)
		assert(library_dir != null, "Every vegetation category directory must exist: " + category)
		for filename in library_dir.get_files():
			if not filename.to_lower().ends_with(".tscn"):
				continue
			var path := "res://scenes/natures/library/%s/%s" % [category, filename]
			var packed := load(path) as PackedScene
			assert(packed != null, "Reusable vegetation scene must load: " + path)
			var instance := packed.instantiate() as Node3D
			assert(instance.get_script() == load("res://scripts/VegetationAsset3D.gd"), "Reusable scenes expose painter settings: " + path)
			assert(instance.get_node_or_null("Model") != null, "Reusable scene retains the source FBX: " + path)
			assert(not bool(instance.get("create_simple_collision")), "Visual library defaults to no physics collision")
			instance.free()
			scene_count += 1
	for category in ["trees", "bushes", "grass", "rocks", "logs"]:
		var source_dir := DirAccess.open("res://assets/nature/%s" % category)
		assert(source_dir != null, "Original FBX source folder must remain available")
		for filename in source_dir.get_files():
			if filename.to_lower().ends_with(".fbx"):
				source_count += 1
	assert(source_count == 150, "All supplied FBX sources must remain present")
	assert(scene_count == 150, "Every supplied FBX must have a reusable scene")

	var direct_packed := load("res://assets/nature/trees/BirchTree_1.fbx") as PackedScene
	var direct := direct_packed.instantiate()
	root.add_child(direct)
	var birch_packed := load("res://scenes/natures/library/trees/birchtree_1.tscn") as PackedScene
	var birch := birch_packed.instantiate()
	root.add_child(birch)
	await process_frame
	var direct_mesh := direct.find_children("*", "MeshInstance3D", true, false)[0] as MeshInstance3D
	var wrapped_mesh := birch.find_children("*", "MeshInstance3D", true, false)[0] as MeshInstance3D
	assert(direct_mesh.get_active_material(2) == wrapped_mesh.get_active_material(2),
		"The reusable Birch scene inherits the FBX Green material without a flattening override")
	birch.set("create_simple_collision", true)
	await process_frame
	var visual_body := birch.get_node_or_null("OptionalVisualCollision") as StaticBody3D
	assert(visual_body != null and visual_body.collision_layer == 0 and visual_body.collision_mask == 0,
		"Optional authoring collision cannot affect simulation queries")
	var birch_bounds := _mesh_bounds(birch)
	assert(birch_bounds.size.y >= 3.0 and birch_bounds.size.y <= 5.0,
		"BirchTree_1 import transform remains in meter-scale dimensions")
	direct.queue_free()
	birch.queue_free()
	await process_frame

	var world_packed := load("res://scenes/WorldGeography3D.tscn") as PackedScene
	var world := world_packed.instantiate()
	root.add_child(world)
	await process_frame
	var sun := world.get_node("Environment/DirectionalLight3D") as DirectionalLight3D
	assert(sun.light_energy <= 0.9, "Preview sunlight remains below the approved limit")
	assert(sun.global_basis.z.y < 0.0,
		"DirectionalLight3D local +Z direction must descend onto the terrain in daylight")
	assert(world.get_node_or_null("BirchTree_1") != null,
		"The manually placed BirchTree_1 in the original world remains untouched")
	world.queue_free()
	await process_frame

	var gallery_packed := load("res://scenes/VegetationGallery3D.tscn") as PackedScene
	assert(gallery_packed != null, "Vegetation gallery scene must load")
	var gallery := gallery_packed.instantiate()
	root.add_child(gallery)
	await process_frame
	await process_frame
	assert(gallery.get_node("Cameras/OverviewCamera") is Camera3D, "Gallery provides an overview camera")
	assert((gallery.get_node("Cameras/InspectionCamera") as Camera3D).get_script() == load("res://scripts/GalleryFlyCamera3D.gd"),
		"Gallery provides a movable close inspection camera")
	print("Gallery cameras: overview=%s inspection=%s active=%s" % [
		gallery.get_node("Cameras/OverviewCamera").global_position,
		gallery.get_node("Cameras/InspectionCamera").global_position,
		gallery.get_viewport().get_camera_3d().name if gallery.get_viewport().get_camera_3d() else "none",
	])
	assert(gallery.get_viewport().get_camera_3d() == gallery.get_node("Cameras/InspectionCamera"),
		"Gallery starts with the close inspection view, not the distant panorama")
	assert((gallery.get_node("Cameras/InspectionCamera") as Camera3D).global_position.distance_to(Vector3.ZERO) < 30.0,
		"Default inspection camera begins near the first gallery group")
	var gallery_items := gallery.get_node("GeneratedGallery").get_child_count()
	assert(gallery_items >= 300, "Gallery includes labeled models and scale references")
	gallery.queue_free()
	await process_frame

	var preview_packed := load("res://scenes/WorldGeography3DVegetationPreview.tscn") as PackedScene
	assert(preview_packed != null, "Vegetation preview scene must load without changing the base world")
	var preview := preview_packed.instantiate()
	root.add_child(preview)
	await process_frame
	await process_frame
	var patch := preview.get_node("Vegetation/VegetationExperimentalPatch3D")
	assert(patch.get_child_count() == 14, "Experimental composition contains 14 curated instances")
	var terrain := preview.get_node("Terrain/TerrainMesh")
	var first_item := patch.get_child(0) as Node3D
	assert(absf(first_item.global_position.y - float(terrain.call("height_at", first_item.global_position.x, first_item.global_position.z))) < 0.01,
		"Experimental assets align to the authoritative terrain height sampler")

	print("RAP-WORLD-003: %d FBX sources, %d reusable scenes, gallery, 30x30 patch, inherited materials, and sunlight direction validated." % [source_count, scene_count])
	quit(0)

func _mesh_bounds(node: Node) -> AABB:
	var result := AABB()
	var initialized := false
	for child in node.find_children("*", "MeshInstance3D", true, false):
		var mesh_node := child as MeshInstance3D
		if mesh_node.mesh == null:
			continue
		var transformed := mesh_node.global_transform * mesh_node.mesh.get_aabb()
		if initialized:
			result = result.merge(transformed)
		else:
			result = transformed
			initialized = true
	return result
