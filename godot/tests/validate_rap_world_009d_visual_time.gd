extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var packed: PackedScene = load("res://scenes/SimulationWorld3D.tscn")
	assert(packed != null)
	var world: Node = packed.instantiate()
	root.add_child(world)
	for _frame in range(3):
		await process_frame
	assert(not String(world.call("_time_label")).contains("sem sincronização"))
	world.call("set_integrated_mode", true)
	var integrated_label := String(world.call("_time_label"))
	assert(integrated_label.contains("sem contrato temporal"))
	var atmosphere_panel: Node = world.find_child("AtmospherePanel", true, false)
	assert(atmosphere_panel != null)
	atmosphere_panel.call("set_inspection_visible", true)
	var explicit_note := false
	for label in atmosphere_panel.find_children("*", "Label", true, false):
		if String(label.get("text")).contains("sem sincronização"):
			explicit_note = true
	assert(explicit_note)
	var atmosphere: Node = world.get_node("IntegratedPreview/World/WorldEnvironment/DirectionalLight3D") if world.has_node("IntegratedPreview/World/WorldEnvironment/DirectionalLight3D") else world.find_child("DirectionalLight3D", true, false)
	assert(atmosphere != null)
	assert(float(atmosphere.get("day_fraction")) >= 0.0 and float(atmosphere.get("day_fraction")) <= 1.0)
	world.queue_free()
	await process_frame
	print("RAP-WORLD-009D VISUAL TIME | integrated_clock=explicitly_unsynchronized | backend_contract=absent")
	quit(0)
