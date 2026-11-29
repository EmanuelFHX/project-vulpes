extends SceneTree

const SCENE := "res://scenes/VegetationStructureGallery3D.tscn"
const OUTPUT_DIR := "res://../docs/assets/rap-world-005c"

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
	var gallery := (load(SCENE) as PackedScene).instantiate() as Node3D
	_viewport.add_child(gallery)
	_camera = Camera3D.new()
	_camera.fov = 48.0
	_camera.far = 200.0
	_viewport.add_child(_camera)
	_camera.current = true
	await _settle()
	var rows := [
		{"name": "gallery-caverna", "target": Vector3(0.0, 1.3, -14.0)},
		{"name": "gallery-tocas", "target": Vector3(0.0, 0.8, -4.0)},
		{"name": "gallery-troncos", "target": Vector3(0.0, 0.75, 6.0)},
		{"name": "gallery-abrigos", "target": Vector3(0.0, 1.0, 16.0)},
	]
	for row in rows:
		var target: Vector3 = row.target
		await _capture(String(row.name) + ".png", target + Vector3(0.0, 4.4, -17.0), target)
	await _capture("gallery-overview.png", Vector3(0.0, 24.0, -32.0), Vector3(0.0, 0.0, 7.0))
	print("RAP-WORLD-005C GALLERY CAPTURES | four structure rows and overview")
	quit(0)

func _settle() -> void:
	for _frame in range(4):
		await process_frame

func _capture(filename: String, camera_position: Vector3, target: Vector3) -> void:
	_camera.global_position = camera_position
	_camera.look_at(target, Vector3.UP)
	await _settle()
	await RenderingServer.frame_post_draw
	var image := _viewport.get_texture().get_image()
	var path := ProjectSettings.globalize_path(OUTPUT_DIR + "/" + filename)
	assert(image.save_png(path) == OK, "Capture failed: " + filename)
	print("RAP-WORLD-005C GALLERY CAPTURE | " + filename)
