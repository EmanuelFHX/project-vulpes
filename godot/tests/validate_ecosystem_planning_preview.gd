extends SceneTree


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load("res://scenes/EcosystemPlanningPreview3D.tscn") as PackedScene
	assert(packed != null)
	var preview := packed.instantiate()
	root.add_child(preview)
	for _frame in 60:
		await process_frame
	var markers := preview.get_node("OptimizedWorld").find_children("Candidate_*", "Node3D", true, false)
	assert(markers.size() == 14, "Only fourteen candidates have persistent spatial references")
	var shelter := preview.get_node("OptimizedWorld/Candidate_rock-shelter-02") as Node3D
	assert(shelter != null and shelter.get_child(0).material_override.albedo_color.to_html(false) == Color("e64b4b").to_html(false))
	var inherited_atmosphere := preview.get_node("OptimizedWorld").find_child("AtmospherePanel", true, false)
	assert(inherited_atmosphere == null or not inherited_atmosphere.visible)
	preview.call("set_category_filter", "water")
	var category_selector: OptionButton = preview.get("_category_selector")
	assert(category_selector.get_item_text(category_selector.selected) == "water")
	preview.call("set_markers_visible", false)
	assert(not shelter.visible)
	preview.queue_free()
	await process_frame
	print("RAP-WORLD-009E.1 preview: optimized scene, 14 persistent candidate markers, unreachable shelter warning, atmosphere panel hidden")
	quit(0)
