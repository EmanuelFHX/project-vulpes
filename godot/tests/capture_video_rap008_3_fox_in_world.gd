extends SceneTree

const SCENE := "res://scenes/SimulationWorld3D.tscn"
const ROUTE := [Vector2(3, 0), Vector2(3, 3), Vector2(0, 3), Vector2.ZERO]

func _initialize() -> void:
	call_deferred("_capture")

func _capture() -> void:
	var world := (load(SCENE) as PackedScene).instantiate() as SimulationWorld3D
	root.add_child(world)
	await process_frame
	world.set_demo_enabled(false)
	world.set_interface_mode(&"imersivo")
	world.set_day_fraction(0.39)
	world.set_camera_mode(&"terceira_pessoa")
	world.set_camera_distance(4.5)
	world.set_camera_height(120.0)
	world.set_visual_speed(0.30)
	if not world.set_authorized_position(Vector3.ZERO):
		push_error("Posição inicial da clareira não foi aceita pelo sampler do terreno")
		quit(1)
		return
	var overlay := _make_overlay()
	root.add_child(overlay)
	var status := overlay.find_child("Status", true, false) as Label
	status.text = "Parada · comando visual explícito"
	for _frame in 75:
		await process_frame
	for target in ROUTE:
		status.text = "Caminhando · destino visual autorizado"
		if not world.request_action(&"approach", target):
			push_error("Trecho recusado pelo sampler: %s" % target)
			quit(1)
			return
		var timeout_frames := 0
		while world.get_visual_state().estado != "parado" and timeout_frames < 3000:
			await process_frame
			timeout_frames += 1
		if timeout_frames >= 3000:
			push_error("Tempo esgotado aguardando trecho visual")
			quit(1)
			return
		for _frame in 12:
			await process_frame
	status.text = "Raposa integrada · movimento visual concluído"
	for _frame in 90:
		await process_frame
	print("VIDEO 3: percurso explícito concluído; backend não conectado")
	quit()

func _make_overlay() -> CanvasLayer:
	var layer := CanvasLayer.new()
	layer.layer = 30
	var panel := PanelContainer.new()
	panel.position = Vector2(34, 32)
	panel.custom_minimum_size = Vector2(560, 0)
	layer.add_child(panel)
	var column := VBoxContainer.new()
	panel.add_child(column)
	var title := Label.new()
	title.text = "RAPOSA NO MUNDO"
	title.add_theme_font_size_override("font_size", 24)
	column.add_child(title)
	var status := Label.new()
	status.name = "Status"
	status.add_theme_font_size_override("font_size", 16)
	column.add_child(status)
	var subtitle := Label.new()
	subtitle.text = "Demonstração visual · terceira pessoa · clareira inicial"
	subtitle.add_theme_font_size_override("font_size", 13)
	column.add_child(subtitle)
	return layer
