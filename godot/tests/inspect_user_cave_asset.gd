extends SceneTree

const ORIGINAL_SCENE := "res://scenes/natures/structures/caves/cave_entrance_trellis.tscn"
const OPTIMIZED_SCENE := "res://scenes/natures/structures/caves/cave_entrance_trellis_optimized.tscn"
const OUTPUT_DIR := "res://../docs/assets/rap-world-005d"

var _viewport: SubViewport
var _camera: Camera3D


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_viewport = SubViewport.new()
	_viewport.size = Vector2i(1440, 900)
	_viewport.own_world_3d = true
	_viewport.world_3d = World3D.new()
	_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(_viewport)
	var world := Node3D.new()
	_viewport.add_child(world)
	var env := WorldEnvironment.new()
	var environment := Environment.new()
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = Color(0.42, 0.58, 0.66)
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color(0.58, 0.6, 0.62)
	environment.ambient_light_energy = 0.8
	env.environment = environment
	world.add_child(env)
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-43.0, -28.0, 0.0)
	sun.light_energy = 1.2
	world.add_child(sun)
	var floor := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(24.0, 24.0)
	floor.mesh = plane
	var floor_material := StandardMaterial3D.new()
	floor_material.albedo_color = Color(0.39, 0.42, 0.38)
	floor_material.roughness = 1.0
	floor.material_override = floor_material
	floor.position.y = -0.02
	world.add_child(floor)
	var original := (load(ORIGINAL_SCENE) as PackedScene).instantiate() as Node3D
	var optimized := (load(OPTIMIZED_SCENE) as PackedScene).instantiate() as Node3D
	assert(original != null and optimized != null, "Original and optimized cave scenes import as PackedScene")
	original.name = "OriginalTRELLIS"
	optimized.name = "OptimizedTRELLIS"
	original.scale = Vector3.ONE * 8.0
	optimized.scale = Vector3.ONE * 8.0
	original.position.y = 2.595
	optimized.position.y = 2.595
	original.position.x = -5.0
	optimized.position.x = 5.0
	world.add_child(original)
	world.add_child(optimized)
	for asset in [original, optimized]:
		for node in asset.find_children("*", "MeshInstance3D", true, false):
			var mesh_node := node as MeshInstance3D
			var triangles := 0
			for surface in mesh_node.mesh.get_surface_count():
				triangles += mesh_node.mesh.surface_get_arrays(surface)[Mesh.ARRAY_INDEX].size() / 3
				var material := mesh_node.get_active_material(surface)
				if material is StandardMaterial3D:
					print("TRELLIS MATERIAL | asset=", asset.name, " surface=", surface, " albedo=", material.albedo_texture, " metallic_map=", material.metallic_texture, " metallic=", material.metallic, " roughness=", material.roughness, " cull=", material.cull_mode)
			print("TRELLIS MESH | asset=", asset.name, " aabb=", mesh_node.get_aabb(), " surfaces=", mesh_node.mesh.get_surface_count(), " triangles=", triangles)
	var scale_mark := MeshInstance3D.new()
	var capsule := CapsuleMesh.new()
	capsule.height = 0.65
	capsule.radius = 0.13
	scale_mark.mesh = capsule
	var marker_material := StandardMaterial3D.new()
	marker_material.albedo_color = Color(0.9, 0.78, 0.52)
	scale_mark.material_override = marker_material
	scale_mark.position = Vector3(-10.0, 0.325, 0.0)
	world.add_child(scale_mark)
	_camera = Camera3D.new()
	_camera.fov = 55.0
	_camera.far = 100.0
	_viewport.add_child(_camera)
	_camera.current = true
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUTPUT_DIR))
	await _capture("trellis-original-vs-optimized-front.png", Vector3(0.0, 5.2, 20.0), Vector3(0.0, 1.7, 0.0))
	await _capture("trellis-original-vs-optimized-quarter.png", Vector3(11.0, 6.0, 18.0), Vector3(0.0, 1.7, 0.0))
	quit(0)


func _capture(filename: String, camera_position: Vector3, target: Vector3) -> void:
	_camera.global_position = camera_position
	_camera.look_at(target, Vector3.UP)
	for _frame in range(4):
		await process_frame
	await RenderingServer.frame_post_draw
	var image := _viewport.get_texture().get_image()
	assert(image.save_png(ProjectSettings.globalize_path(OUTPUT_DIR + "/" + filename)) == OK)
	print("USER CAVE PREVIEW | ", filename)
