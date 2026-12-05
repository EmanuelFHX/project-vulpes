extends SceneTree

const PREVIEW := "res://scenes/EcosystemPlanningPreview3D.tscn"


func _initialize() -> void:
	call_deferred("_capture")


func _save(preview: Node, name: String) -> void:
	for frame in 14:
		await process_frame
	var path := ProjectSettings.globalize_path("res://screenshots/rap-world-009e1-%s.png" % name)
	var result := get_root().get_texture().get_image().save_png(path)
	assert(result == OK, "Falha ao salvar captura " + path)
	print("009E.1 capture: ", path)


func _capture() -> void:
	DisplayServer.window_set_size(Vector2i(1600, 900))
	await process_frame
	var packed := load(PREVIEW) as PackedScene
	assert(packed != null)
	var preview := packed.instantiate()
	root.add_child(preview)
	for frame in 60:
		await process_frame
	preview.call("set_view_mode", "superior")
	preview.call("set_category_filter", "todas")
	preview.call("select_entity", "water-river-01")
	await _save(preview, "mapa-geral")
	for pair in [["water", "water-river-01"], ["food", "food-berries-01"], ["investigable", "rock-01"], ["structure", "cave-01"]]:
		var category: String = pair[0]
		preview.call("set_category_filter", category)
		preview.call("select_entity", pair[1])
		preview.call("set_view_mode", "superior")
		await _save(preview, "categoria-%s" % category)
	for pair in [["water", "water-river-01"], ["water", "water-river-02"], ["water", "water-lake-01"], ["investigable", "rock-01"], ["structure", "rock-shelter-02"]]:
		var category: String = pair[0]
		var id: String = pair[1]
		preview.call("set_category_filter", category)
		preview.call("select_entity", id)
		preview.call("set_view_mode", "aproximacao")
		await _save(preview, "proximo-%s" % id)
	preview.call("set_category_filter", "todas")
	preview.call("set_view_mode", "aerea")
	await _save(preview, "aerea")
	preview.queue_free()
	await process_frame
	quit(0)
