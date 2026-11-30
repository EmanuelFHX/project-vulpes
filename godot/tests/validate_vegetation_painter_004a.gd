extends SceneTree

const DockScript = preload("res://addons/vegetation_painter/vegetation_painter_dock.gd")
const PluginScript = preload("res://addons/vegetation_painter/vegetation_painter_plugin.gd")

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var dock := DockScript.new() as Control
	dock.setup(null)
	root.add_child(dock)
	await process_frame
	var paths: PackedStringArray = dock.get("_asset_paths")
	assert(paths.size() == 150, "Expected the 150 reusable nature scenes")
	var builtin_preset_list := dock.get("_preset_list") as OptionButton
	assert(builtin_preset_list.item_count >= 5, "Expected five built-in presets")
	dock.call("_apply_builtin_preset", "dense")
	assert(is_equal_approx(float(dock.call("get_scale_min")), 1.0) and is_equal_approx(float(dock.call("get_scale_max")), 3.8), "Dense tree preset must expose its mature size range")
	var selected: PackedStringArray = dock.call("get_selected_asset_paths")
	assert(not selected.is_empty(), "Dense preset must select available conifers")
	for path in selected:
		var asset := ResourceLoader.load(path, "", ResourceLoader.CACHE_MODE_IGNORE)
		assert(asset is PackedScene, "Selected scene failed to load: " + path)
		asset = null
	var preset_file: String = "Floresta densa.cfg"
	var preset_path: String = "user://vegetation_painter_presets/" + preset_file
	var preset_name_field := dock.get("_preset_name") as LineEdit
	var preset_list := dock.get("_preset_list") as OptionButton
	var catalog := dock.get("_catalog") as ItemList
	var radius := dock.get("_radius") as SpinBox
	var density := dock.get("_density") as SpinBox
	var spacing := dock.get("_spacing") as SpinBox
	var scale_min := dock.get("_scale_min") as SpinBox
	var scale_max := dock.get("_scale_max") as SpinBox
	var slope := dock.get("_slope") as SpinBox
	var seed := dock.get("_seed") as SpinBox
	var clearing := dock.get("_protect_clearing") as CheckBox
	var water := dock.get("_protect_water") as CheckBox
	var category := dock.get("_category") as OptionButton
	var search := dock.get("_search") as LineEdit
	var dense_builtin_index := -1
	for index in builtin_preset_list.item_count:
		if String(builtin_preset_list.get_item_metadata(index)) == "builtin:dense":
			dense_builtin_index = index
			break
	assert(dense_builtin_index >= 0, "Dense built-in preset must be available")
	builtin_preset_list.select(dense_builtin_index)
	category.select(0)
	search.clear()
	dock.call("_refresh_catalog")
	catalog.deselect_all()
	catalog.select(0, false)
	catalog.select(5, false)
	var saved_assets: PackedStringArray = dock.call("get_selected_asset_paths")
	radius.value = 13.5
	density.value = 0.37
	spacing.value = 6.25
	scale_min.value = 0.95
	scale_max.value = 1.65
	slope.value = 33.0
	seed.value = 98765.0
	clearing.button_pressed = false
	water.button_pressed = true
	preset_name_field.clear()
	dock.call("_save_preset")
	assert(FileAccess.file_exists(preset_path), "Saving a custom preset must create its ConfigFile")
	assert(String(preset_list.get_item_metadata(preset_list.selected)) == preset_file,
		"The newly saved preset must become selected, not leave the previous preset selected")
	assert(String(preset_list.get_item_text(preset_list.selected)).ends_with("[Personalizado]"),
		"Custom presets must be visually distinct from built-in presets with the same name")
	radius.value = 4.0
	density.value = 0.08
	spacing.value = 2.0
	scale_min.value = 0.8
	scale_max.value = 1.2
	slope.value = 20.0
	seed.value = 2026.0
	clearing.button_pressed = true
	water.button_pressed = false
	catalog.deselect_all()
	catalog.select(10, false)
	dock.call("_load_preset")
	assert(is_equal_approx(radius.value, 13.5) and is_equal_approx(density.value, 0.37),
		"Loading the saved preset must restore brush radius and density")
	assert(is_equal_approx(spacing.value, 6.25) and is_equal_approx(scale_min.value, 0.95)
		and is_equal_approx(scale_max.value, 1.65) and is_equal_approx(slope.value, 33.0),
		"Loading the saved preset must restore spacing, scale and slope")
	assert(is_equal_approx(seed.value, 98765.0) and not clearing.button_pressed and water.button_pressed,
		"Loading the saved preset must restore seed and protection flags")
	assert(dock.call("get_selected_asset_paths") == saved_assets,
		"Loading a preset must restore exactly its saved model selection")
	DirAccess.remove_absolute(ProjectSettings.globalize_path(preset_path))
	var plugin_source := FileAccess.get_file_as_string("res://addons/vegetation_painter/vegetation_painter_plugin.gd")
	assert(PluginScript != null, "EditorPlugin script must parse in Godot 4.4")
	assert(plugin_source.contains("func _forward_3d_gui_input("), "EditorPlugin must implement the Godot 4.4 3D input callback")
	assert(plugin_source.contains("child.get_meta(\"vegetation_painter_managed\", false)"), "Erase and realign must filter to plugin-managed instances")
	assert(plugin_source.contains("_apply_stamp(_hover_point)"), "Mouse drag must dispatch stamps through the selected paint/erase mode")
	assert(plugin_source.contains("func _apply_stamp(center: Vector3)"), "Paint and erase modes must share one explicit stamp dispatcher")
	assert(plugin_source.contains("func _intersect_terrain_heightfield("), "Viewport input must have an editor-safe terrain intersection fallback")
	assert(plugin_source.contains("func generate_optimized_scene()"), "Painter must expose reversible optimized-scene generation")
	assert(plugin_source.contains("Vector3(1.0, uniform_scale, 1.0)"), "Grass painting must preserve its horizontal footprint while setting height")
	assert(plugin_source.contains("if overlap_min <= overlap_max"), "Brush and asset scale ranges must combine without invalid inverted intervals")
	assert(plugin_source.contains("_mark_optimized_stale()"), "Painter edits must mark the optimized scene stale")
	assert(plugin_source.contains("Ray diagnostic: %s"), "Failed raycasts must show local ray coordinates and direction")
	assert(plugin_source.contains("terrain_mesh.get_aabb()"), "Ray marching must be clipped to the generated terrain mesh bounds")
	assert(not plugin_source.contains("var exit := 1500.0"), "A fixed ray distance must not truncate the editor camera ray")
	var dock_source := FileAccess.get_file_as_string("res://addons/vegetation_painter/vegetation_painter_dock.gd")
	assert(dock_source.contains("Modo pintar ativo."), "Brush activation status must be available in the dock")
	assert(dock_source.contains("Gerar/atualizar cena MultiMesh otimizada"), "Dock must expose the explicit MultiMesh update action")
	var erase_root := Node3D.new()
	erase_root.name = "EraseTestRoot"
	root.add_child(erase_root)
	var painted_group := Node3D.new()
	painted_group.position = Vector3(100.0, 0.0, 0.0)
	erase_root.add_child(painted_group)
	var painted_tree := Node3D.new()
	painted_tree.position = Vector3(2.0, 0.0, 0.0)
	painted_tree.set_meta("vegetation_painter_managed", true)
	painted_group.add_child(painted_tree)
	var nested_part := Node3D.new()
	nested_part.set_meta("vegetation_painter_managed", true)
	painted_tree.add_child(nested_part)
	var manually_placed_tree := Node3D.new()
	manually_placed_tree.position = Vector3(101.0, 0.0, 0.0)
	erase_root.add_child(manually_placed_tree)
	var candidates: Array[Node3D] = PluginScript._get_erasable_instances(erase_root, Vector3(102.0, 0.0, 0.0), 1.0)
	assert(candidates.size() == 1 and candidates[0] == painted_tree,
		"Erase must find managed trees across organized scene groups by global position, preserve manual trees, and avoid nested duplicates")
	assert(PluginScript._get_erasable_instances(erase_root, Vector3.ZERO, 0.5).is_empty(),
		"Erase must not use local coordinates when the managed group is transformed")
	erase_root.free()
	print("RAP-WORLD-004A: preset save/load, paint/erase drag dispatch, managed-tree selection, manual-tree protection and input callback PASS")
	dock.free()
	await process_frame
	quit(0)
