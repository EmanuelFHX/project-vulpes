extends SceneTree

const FlyCamera := preload("res://scripts/FlyCamera3D.gd")
const CameraController := preload("res://scripts/SimulationCameraController3D.gd")


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var fly_camera := FlyCamera.new()
	root.add_child(fly_camera)
	await process_frame
	assert(Input.mouse_mode == Input.MOUSE_MODE_VISIBLE, "cursor deve iniciar visível")
	var left := InputEventMouseButton.new()
	left.button_index = MOUSE_BUTTON_LEFT
	left.pressed = true
	fly_camera.call("_unhandled_input", left)
	assert(Input.mouse_mode == Input.MOUSE_MODE_VISIBLE and not fly_camera.get("_mouse_look"),
		"clique esquerdo não pode capturar o cursor")
	var right := InputEventMouseButton.new()
	right.button_index = MOUSE_BUTTON_RIGHT
	right.pressed = true
	fly_camera.call("_unhandled_input", right)
	assert(fly_camera.get("_mouse_look"), "botão direito no cenário deve iniciar controle de câmera")
	right.pressed = false
	fly_camera.call("_unhandled_input", right)
	assert(Input.mouse_mode == Input.MOUSE_MODE_VISIBLE and not fly_camera.get("_mouse_look"),
		"soltar botão direito deve liberar o cursor")
	var escape := InputEventKey.new()
	escape.keycode = KEY_ESCAPE
	escape.pressed = true
	fly_camera.call("_unhandled_input", escape)
	assert(Input.mouse_mode == Input.MOUSE_MODE_VISIBLE, "Escape deve liberar o cursor")
	fly_camera.queue_free()
	await process_frame

	var scene := Node3D.new()
	root.add_child(scene)
	var preview := Node3D.new()
	preview.name = "IntegratedPreview"
	scene.add_child(preview)
	var target := Node3D.new()
	target.name = "MovementRoot"
	preview.add_child(target)
	var camera := Camera3D.new()
	camera.name = "PreviewCamera"
	preview.add_child(camera)
	var world := Node3D.new()
	world.name = "World"
	preview.add_child(world)
	var geography := Node3D.new()
	geography.name = "WorldGeography3D"
	world.add_child(geography)
	var terrain := Node3D.new()
	terrain.name = "TerrainMesh"
	geography.add_child(terrain)
	var terrain_container := Node3D.new()
	terrain_container.name = "Terrain"
	geography.add_child(terrain_container)
	terrain.name = "TerrainMesh"
	terrain.reparent(terrain_container)
	var controller := CameraController.new()
	controller.name = "CameraController"
	scene.add_child(controller)
	await process_frame
	assert(Input.mouse_mode == Input.MOUSE_MODE_VISIBLE, "câmera integrada deve manter cursor visível")
	controller.call("_unhandled_input", left)
	assert(Input.mouse_mode == Input.MOUSE_MODE_VISIBLE and not controller.get("_free_mouse_look"),
		"clique esquerdo da interface não pode iniciar olhar de câmera")
	right.pressed = true
	controller.call("_unhandled_input", right)
	assert(controller.get("_free_mouse_look"), "botão direito deve controlar câmera integrada")
	controller.call("set_mode", &"orbital")
	assert(Input.mouse_mode == Input.MOUSE_MODE_VISIBLE and not controller.get("_free_mouse_look"),
		"trocar modo de câmera deve liberar o cursor")
	controller.call("_unhandled_input", escape)
	assert(Input.mouse_mode == Input.MOUSE_MODE_VISIBLE, "Escape deve liberar cursor na câmera integrada")
	quit()
