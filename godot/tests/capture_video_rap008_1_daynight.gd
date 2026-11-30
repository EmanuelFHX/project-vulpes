extends SceneTree

const SCENE := "res://scenes/SimulationWorld3D.tscn"
const FRAMES := 1080
const FPS := 30

func _initialize() -> void:
	call_deferred("_capture")

func _capture() -> void:
	var world := (load(SCENE) as PackedScene).instantiate() as SimulationWorld3D
	root.add_child(world)
	await process_frame
	world.set_demo_enabled(false)
	world.set_interface_mode(&"imersivo")
	world.set_camera_mode(&"aerea")
	world.set_camera_height(88.0)
	world.set_aerial_camera_follow(false)
	var overlay := _make_overlay("CICLO VISUAL DIA E NOITE", "Floresta, montanhas, rio e lago · 24 horas em prévia visual")
	root.add_child(overlay)
	var clock := overlay.find_child("Clock", true, false) as Label
	for frame in FRAMES:
		var fraction := float(frame) / float(FRAMES)
		world.set_day_fraction(fraction)
		var minute_of_day := int(fraction * 1440.0)
		clock.text = "%02d:%02d" % [minute_of_day / 60, minute_of_day % 60]
		await process_frame
	print("VIDEO 1: ciclo visual completo, %d quadros a %d fps" % [FRAMES, FPS])
	quit()

func _make_overlay(title_text: String, subtitle_text: String) -> CanvasLayer:
	var layer := CanvasLayer.new()
	layer.layer = 30
	var panel := PanelContainer.new()
	panel.position = Vector2(34, 32)
	panel.custom_minimum_size = Vector2(560, 0)
	layer.add_child(panel)
	var column := VBoxContainer.new()
	panel.add_child(column)
	var title := Label.new()
	title.text = title_text
	title.add_theme_font_size_override("font_size", 24)
	column.add_child(title)
	var subtitle := Label.new()
	subtitle.text = subtitle_text
	subtitle.add_theme_font_size_override("font_size", 14)
	column.add_child(subtitle)
	var clock := Label.new()
	clock.name = "Clock"
	clock.text = "00:00"
	clock.add_theme_font_size_override("font_size", 36)
	column.add_child(clock)
	return layer
