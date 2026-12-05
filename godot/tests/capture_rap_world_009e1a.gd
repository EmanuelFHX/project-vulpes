extends SceneTree

const PREVIEW := "res://scenes/EcosystemPlanningPreview3D.tscn"
const CANDIDATE := "res://data/ecosystem_initial_v1_candidate.json"

func _initialize() -> void:
	call_deferred("_capture")

func _save(preview: Node, name: String) -> void:
	for frame in 8:
		await process_frame
	var path := ProjectSettings.globalize_path("res://screenshots/rap-world-009e1a-%s.png" % name)
	var result := get_root().get_texture().get_image().save_png(path)
	assert(result == OK, "Falha ao salvar captura " + path)
	print(path)

func _capture() -> void:
	DisplayServer.window_set_size(Vector2i(1600, 900))
	await process_frame
	var preview := (load(PREVIEW) as PackedScene).instantiate()
	root.add_child(preview)
	for frame in 50:
		await process_frame
	preview.call("set_view_mode", "superior")
	preview.call("set_category_filter", "todas")
	preview.call("set_connectivity_visible", true)
	preview.call("select_entity", "water-river-01")
	await _save(preview, "mapa-conectividade")
	preview.call("set_connectivity_visible", false)
	preview.call("set_category_filter", "todas")
	preview.call("set_diagnostics_visible", false)
	preview.call("set_view_mode", "superior")
	preview.call("select_entity", "water-river-01")
	await _save(preview, "mapa-geral")
	preview.call("set_view_mode", "aerea")
	await _save(preview, "mapa-aereo")
	var proposal: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(CANDIDATE))
	for entity in proposal.entities:
		preview.call("set_category_filter", str(entity.category))
		preview.call("select_entity", str(entity.id))
		preview.call("set_view_mode", "aproximacao")
		await _save(preview, "entidade-%s" % str(entity.id))
	preview.queue_free()
	await process_frame
	quit(0)
