extends SceneTree

const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")
const SCENE := preload("res://scenes/SimulationWorld3D.tscn")
const SESSION := "0123456789abcdef0123456789abcdef"

func _initialize() -> void:
	call_deferred("_capture")

func _save(name: String) -> void:
	for _frame in 18:
		await process_frame
	var path := ProjectSettings.globalize_path("res://screenshots/rap-world-009e2-%s.png" % name)
	assert(get_root().get_texture().get_image().save_png(path) == OK, "Falha ao salvar %s" % path)
	print(path)

func _capture() -> void:
	DisplayServer.window_set_size(Vector2i(1600, 900))
	await process_frame
	var world := SCENE.instantiate() as Node3D
	root.add_child(world)
	for _frame in 55:
		await process_frame
	world.call("set_integrated_mode", true)
	world.call("set_camera_mode", &"aerea")
	world.call("set_camera_height", 115.0)
	var live := world.get_node("LiveAdapter")
	live.set("session_id", SESSION)
	live.set("expected_environment_id", Spatial.ENV_ECOSYSTEM_V1)
	live.set("convention", Spatial.V2)
	live.set("armed", true)
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/ecosystem_initial_v1.json"))
	var entities: Array = data.objects.duplicate(true)
	for item in entities:
		item["available"] = float(item.get("quantity", 0.0)) > 0.0 if item.get("resource_type") != null else null
	var payload := {
		"spatial": {"environment_id": Spatial.ENV_ECOSYSTEM_V1},
		"fox_position": {"x": 0.0, "y": 0.0},
		"fox_heading_degrees": 0.0,
		"objects": [],
		"resources": [],
		"functional_entities": entities,
	}
	live.call("_on_event", {
		"sequence": 0, "event_id": "mock-ecosystem-snapshot", "session_id": SESSION,
		"event_type": "session.snapshot", "timestamp": "mock", "payload": payload,
	})
	assert(live.get("synchronized"), str(live.get("error_message")))
	assert(world.get_node("EcosystemVisuals").get("berry_nodes").size() == 4)
	world.call("set_interface_mode", &"imersivo")
	await _save("mapa-mock-integrado")
	var visuals := world.get_node("EcosystemVisuals")
	var bush: Node3D = visuals.get("berry_nodes")["food-berries-01"]
	world.call("set_camera_mode", &"livre")
	var camera: Camera3D = world.get_node("CameraController").call("get_camera")
	camera.global_position = bush.global_position + Vector3(2.4, 1.8, 3.2)
	camera.look_at(bush.global_position + Vector3.UP * 0.55, Vector3.UP)
	await _save("arbusto-disponivel-mock")
	assert(visuals.call("apply_resource_event", {
		"event_type": "environment.resource.consumed",
		"session_id": SESSION,
		"sequence": 1,
		"payload": {"event": {
			"kind": "resource.consumed",
			"object_ref": {"object_id": "food-berries-01"},
			"data": {"resource_type": "food", "units_consumed": 5.0, "remaining": 0.0},
		}},
	}, Spatial.ENV_ECOSYSTEM_V1, SESSION))
	await _save("arbusto-esgotado-mock")
	world.queue_free()
	await process_frame
	quit(0)
