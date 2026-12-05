extends SceneTree

const PREVIEW := preload("res://scenes/EcosystemPlanningPreview3D.tscn")
const OUTPUT := "res://../artifacts/social-media/ecosystem"

var _preview: Node3D
var _camera: Camera3D
var _fox: Node3D
var _world: Node3D
var _legend: CanvasLayer


func _initialize() -> void:
	call_deferred("_capture_all")


func _capture_all() -> void:
	DisplayServer.window_set_size(Vector2i(1920, 1080))
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(OUTPUT))
	_preview = PREVIEW.instantiate() as Node3D
	root.add_child(_preview)
	for _frame in 80:
		await process_frame
	_world = _preview.get_node("OptimizedWorld") as Node3D
	_camera = _preview.get_node("PlanningCamera") as Camera3D
	_fox = _preview.find_child("RaposaTemporária", true, false) as Node3D
	assert(_world != null and _camera != null and _fox != null)
	var sun := _preview.find_child("DayNightPreview3D", true, false)
	if sun != null:
		sun.call("set_preview_playing", false)
		sun.call("set_day_fraction", 0.5)
	_preview.call("set_diagnostics_visible", false)
	_preview.call("set_markers_visible", false)
	_fox.visible = false
	_camera.make_current()

	_set_camera(Vector3(180.0, 110.0, 250.0), Vector3(0.0, 8.0, 0.0), 42.0)
	await _save("01-visao-geral.png")

	_set_camera(Vector3(60.0, 1.8, -21.0), Vector3(66.0, 0.4, -15.0), 52.0)
	await _save("02-fonte-de-agua.png")

	var berry := _world.get_node_or_null("Temporário_food-berries-01") as Node3D
	assert(berry != null, "A moita experimental food-berries-01 não foi instanciada")
	_set_camera(berry.global_position + Vector3(2.7, 1.8, 3.4), berry.global_position + Vector3.UP * 0.65, 44.0)
	await _save("03-fonte-de-alimento.png")

	var cave_entrance := _world.get_node("NaturalStructuresRAP005/Cave01/Entrance") as Node3D
	_set_camera(cave_entrance.global_position + Vector3(0.0, 2.8, 10.0), cave_entrance.global_position + Vector3.UP * 1.1, 48.0)
	await _save("04-caverna.png")

	var shelter_entrance := _world.get_node("NaturalStructuresRAP005/RockShelter01/Entrance") as Node3D
	_set_camera(shelter_entrance.global_position + Vector3(4.0, 2.0, 4.5), shelter_entrance.global_position + Vector3.UP * 0.65, 42.0)
	await _save("05-abrigo-natural.png")

	var rock_position := Vector3(17.7292, 4.00523, -55.4331)
	_set_camera(rock_position + Vector3(2.4, 1.9, 3.1), rock_position + Vector3.UP * 0.45, 46.0)
	await _save("06-objeto-investigavel.png")

	var terrain := _world.find_child("TerrainMesh", true, false)
	assert(terrain != null and terrain.has_method("height_at"), "Terrain sampler não encontrado")
	var forest_camera_x := 5.0
	var forest_camera_z := 15.0
	var forest_camera := Vector3(forest_camera_x, float(terrain.call("height_at", forest_camera_x, forest_camera_z)) + 1.65, forest_camera_z)
	var forest_target_x := -10.0
	var forest_target_z := 35.0
	var forest_target := Vector3(forest_target_x, float(terrain.call("height_at", forest_target_x, forest_target_z)) + 2.0, forest_target_z)
	_set_camera(forest_camera, forest_target, 58.0)
	await _save("07-interior-floresta.png")

	_preview.call("set_markers_visible", true)
	_preview.call("set_view_mode", "superior")
	_camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	_camera.size = 270.0
	_camera.global_position = Vector3(0.0, 330.0, 0.0)
	_camera.look_at(Vector3.ZERO, Vector3.FORWARD)
	_add_legend()
	await _save("08-distribuicao-ecossistema.png")
	_legend.queue_free()
	_preview.call("set_markers_visible", false)

	var fox_x := 0.0
	var fox_z := 0.0
	_fox.global_position = Vector3(fox_x, float(terrain.call("height_at", fox_x, fox_z)), fox_z)
	_fox.visible = true
	var photo_camera := _fox.global_position + Vector3(8.0, 4.5, 11.0)
	_fox.rotation.y = atan2(photo_camera.x - _fox.global_position.x, photo_camera.z - _fox.global_position.z)
	_set_camera(photo_camera, _fox.global_position + Vector3.UP * 0.8, 19.0)
	await _save("09-raposa-no-ecossistema.png")
	print("Social ecosystem captures saved at 1920x1080")
	quit(0)


func _set_camera(position: Vector3, target: Vector3, field_of_view: float) -> void:
	_camera.projection = Camera3D.PROJECTION_PERSPECTIVE
	_camera.fov = field_of_view
	_camera.far = 1500.0
	_camera.global_position = position
	_camera.look_at(target, Vector3.UP)


func _save(file_name: String) -> void:
	for _frame in 8:
		await process_frame
	var image := root.get_texture().get_image()
	assert(image.get_width() >= 1920 and image.get_height() >= 1080, "Captura abaixo da resolução alvo: %s x %s" % [image.get_width(), image.get_height()])
	var path := ProjectSettings.globalize_path(OUTPUT.path_join(file_name))
	assert(image.save_png(path) == OK, "Falha ao salvar %s" % path)
	print("Saved %s (%sx%s)" % [path, image.get_width(), image.get_height()])


func _add_legend() -> void:
	_legend = CanvasLayer.new()
	_legend.layer = 20
	root.add_child(_legend)
	var panel := PanelContainer.new()
	panel.position = Vector2(32.0, 30.0)
	_legend.add_child(panel)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 22)
	panel.add_child(row)
	for item in [["318bdb", "Água"], ["55ad55", "Alimento candidato"], ["f0c833", "Objeto candidato"], ["9b63cf", "Estrutura"]]:
		var group := HBoxContainer.new()
		group.add_theme_constant_override("separation", 7)
		row.add_child(group)
		var swatch := ColorRect.new()
		swatch.color = Color(item[0])
		swatch.custom_minimum_size = Vector2(18.0, 18.0)
		group.add_child(swatch)
		var label := Label.new()
		label.text = item[1]
		group.add_child(label)
