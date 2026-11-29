extends SceneTree

const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const OPTIMIZED_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const OUTPUT_DIR := "res://../docs/assets/rap-world-005c"

var _world: Node3D
var _camera: Camera3D
var _viewport: SubViewport


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	_viewport = SubViewport.new()
	_viewport.name = "RAPWorld005CaptureViewport"
	_viewport.size = Vector2i(1440, 900)
	_viewport.own_world_3d = true
	_viewport.world_3d = World3D.new()
	_viewport.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	root.add_child(_viewport)
	_world = (load(AUTHOR_SCENE) as PackedScene).instantiate() as Node3D
	_viewport.add_child(_world)
	_camera = Camera3D.new()
	_camera.name = "RAP005CaptureCamera"
	_camera.fov = 62.0
	_camera.far = 700.0
	_viewport.add_child(_camera)
	_camera.current = true
	await _settle()
	var structures := _world.get_node("NaturalStructuresRAP005")
	var cave := structures.get_node("Cave01") as Node3D
	await _capture("rap-world-005c-caverna-entrada.png", cave.to_global(Vector3(0.0, 3.2, -7.5)), cave.to_global(Vector3(0.0, 1.2, 1.3)))
	await _capture("rap-world-005c-caverna-lateral.png", cave.to_global(Vector3(-8.0, 3.6, -2.5)), cave.to_global(Vector3(0.0, 1.6, 4.8)))
	var cave_rest := cave.get_node("Interior") as Marker3D
	await _capture("rap-world-005c-caverna-interior.png", cave.to_global(Vector3(0.0, cave_rest.position.y + 1.4, 8.7)), cave.to_global(Vector3(0.0, cave_rest.position.y + 0.8, 2.7)))
	await _capture("rap-world-005c-toca-01.png", _at(structures, "Burrow01", Vector3(0.0, 1.25, -2.6)), _at(structures, "Burrow01", Vector3(0.0, 0.4, 0.75)))
	await _capture("rap-world-005c-toca-02.png", _at(structures, "Burrow02", Vector3(0.0, 1.3, -2.7)), _at(structures, "Burrow02", Vector3(0.0, 0.45, 0.85)))
	await _capture("rap-world-005c-troncos-ocos.png", _at(structures, "HollowLog01", Vector3(3.2, 1.7, -5.4)), _at(structures, "HollowLog01", Vector3(0.0, 0.55, 1.4)))
	await _capture("rap-world-005c-tronco-oco-02.png", _at(structures, "HollowLog02", Vector3(0.0, 2.0, -7.5)), _at(structures, "HollowLog02", Vector3(0.0, 0.55, 1.0)))
	await _capture("rap-world-005c-abrigo-rochoso-01.png", _at(structures, "RockShelter01", Vector3(0.0, 1.25, -4.2)), _at(structures, "RockShelter01", Vector3(0.0, 0.65, 0.75)))
	await _capture("rap-world-005c-abrigo-rochoso-02.png", _at(structures, "RockShelter02", Vector3(0.0, 1.45, -4.6)), _at(structures, "RockShelter02", Vector3(0.0, 0.7, 0.85)))
	await _capture("rap-world-005c-altura-raposa.png", cave.to_global(Vector3(3.0, 1.25, -5.0)), cave.to_global(Vector3(0.0, 0.9, 0.6)))
	_camera.fov = 76.0
	await _capture("rap-world-005c-panorama-autoria.png", Vector3(0.0, 165.0, 180.0), Vector3(0.0, 0.0, 0.0))
	_world.free()
	await _settle()
	_viewport.world_3d = World3D.new()
	_world = (load(OPTIMIZED_SCENE) as PackedScene).instantiate() as Node3D
	_viewport.add_child(_world)
	await _settle()
	_camera.fov = 76.0
	await _capture("rap-world-005c-panorama-otimizada.png", Vector3(0.0, 165.0, 180.0), Vector3(0.0, 0.0, 0.0))
	print("RAP-WORLD-005C CAPTURES | authored structures, fox-height, and optimized panorama saved")
	quit(0)


func _at(parent: Node, child_name: String, offset: Vector3) -> Vector3:
	var structure := parent.get_node(child_name) as Node3D
	return structure.to_global(offset)


func _settle() -> void:
	for _frame in range(3):
		await process_frame


func _capture(filename: String, camera_position: Vector3, target: Vector3) -> void:
	_camera.current = true
	_camera.global_position = camera_position
	_camera.look_at(target, Vector3.UP)
	await _settle()
	await RenderingServer.frame_post_draw
	var image := _viewport.get_texture().get_image()
	var output_path := ProjectSettings.globalize_path(OUTPUT_DIR + "/" + filename)
	var error := image.save_png(output_path)
	assert(error == OK, "Could not save capture: " + filename)
	print("RAP-WORLD-005 CAPTURE | %s | %dx%d" % [filename, image.get_width(), image.get_height()])
