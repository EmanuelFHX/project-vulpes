@tool
extends VBoxContainer

const ASSET_ROOT := "res://scenes/natures/library"
const PRESET_DIRECTORY := "user://vegetation_painter_presets"
const CATEGORY_LABELS := ["Todos", "Coníferas", "Folhas largas", "Árvores secas", "Arbustos", "Gramíneas", "Flores", "Rochas", "Troncos", "Outros naturais"]
const BUILTIN_PRESETS := {
	"dense": {"title": "Floresta densa", "groups": ["Coníferas"], "radius": 7.0, "density": 0.22, "spacing": 4.0, "scale_min": 1.0, "scale_max": 3.8, "slope": 25.0},
	"open": {"title": "Floresta aberta", "groups": ["Coníferas", "Folhas largas"], "radius": 8.0, "density": 0.09, "spacing": 8.0, "scale_min": 0.75, "scale_max": 3.0, "slope": 25.0},
	"understory": {"title": "Vegetação rasteira", "groups": ["Arbustos", "Gramíneas", "Flores"], "radius": 5.0, "density": 0.28, "spacing": 1.0, "scale_min": 0.15, "scale_max": 0.65, "slope": 30.0},
	"riverbank": {"title": "Margens de rio", "groups": ["Arbustos", "Gramíneas", "Flores"], "radius": 4.0, "density": 0.08, "spacing": 2.0, "scale_min": 0.15, "scale_max": 0.65, "slope": 20.0},
	"rocks_logs": {"title": "Rochas e troncos", "groups": ["Rochas", "Troncos"], "radius": 6.0, "density": 0.07, "spacing": 3.0, "scale_min": 0.8, "scale_max": 1.2, "slope": 32.0}
}

var _plugin: EditorPlugin
var _mode_paint: Button
var _mode_erase: Button
var _category: OptionButton
var _search: LineEdit
var _catalog: ItemList
var _radius: SpinBox
var _density: SpinBox
var _spacing: SpinBox
var _scale_min: SpinBox
var _scale_max: SpinBox
var _slope: SpinBox
var _seed: SpinBox
var _protect_clearing: CheckBox
var _protect_water: CheckBox
var _preset_name: LineEdit
var _preset_list: OptionButton
var _status: Label
var _asset_paths: PackedStringArray = []

func setup(plugin: EditorPlugin) -> void:
	_plugin = plugin
	_build_ui()

func _build_ui() -> void:
	custom_minimum_size = Vector2(310, 0)
	var title := Label.new()
	title.text = "Vegetation Painter"
	title.add_theme_font_size_override("font_size", 18)
	add_child(title)
	var modes := HBoxContainer.new()
	add_child(modes)
	_mode_paint = Button.new()
	_mode_paint.text = "Pintar"
	_mode_paint.toggle_mode = true
	_mode_paint.toggled.connect(_on_paint_toggled)
	modes.add_child(_mode_paint)
	_mode_erase = Button.new()
	_mode_erase.text = "Apagar"
	_mode_erase.toggle_mode = true
	_mode_erase.toggled.connect(_on_erase_toggled)
	modes.add_child(_mode_erase)
	var safe_note := Label.new()
	safe_note.text = "Desativado por padrão. Só altera PaintedByVegetationPainter."
	safe_note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	add_child(safe_note)
	_status = Label.new()
	_status.text = "Pincel desativado. Selecione um ou mais modelos."
	_status.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_status.custom_minimum_size.y = 28.0
	add_child(_status)
	_add_separator()
	_add_section_label("Catálogo")
	_category = OptionButton.new()
	for i in range(CATEGORY_LABELS.size()):
		_category.add_item(CATEGORY_LABELS[i])
		_category.set_item_metadata(i, CATEGORY_LABELS[i])
	_category.item_selected.connect(_refresh_catalog)
	add_child(_category)
	_search = LineEdit.new()
	_search.placeholder_text = "Buscar por nome…"
	_search.text_changed.connect(_refresh_catalog)
	add_child(_search)
	_catalog = ItemList.new()
	_catalog.select_mode = ItemList.SELECT_MULTI
	_catalog.custom_minimum_size.y = 170
	_catalog.size_flags_vertical = Control.SIZE_EXPAND_FILL
	_catalog.item_selected.connect(func(_index: int) -> void: _update_selection_status())
	_catalog.multi_selected.connect(func(_index: int, _selected: bool) -> void: _update_selection_status())
	add_child(_catalog)
	_refresh_catalog()
	_add_separator()
	_add_section_label("Pincel")
	_radius = _add_spin("Raio (m)", 0.5, 30.0, 0.5, 5.0)
	_density = _add_spin("Tentativas/m²", 0.01, 2.0, 0.01, 0.12)
	_spacing = _add_spin("Distância mínima (m)", 0.0, 30.0, 0.25, 4.0)
	_scale_min = _add_spin("Escala mínima", 0.05, 8.0, 0.05, 0.8)
	_scale_max = _add_spin("Escala máxima", 0.05, 8.0, 0.05, 1.2)
	_slope = _add_spin("Inclinação máxima (°)", 0.0, 60.0, 1.0, 25.0)
	_seed = _add_spin("Seed", 0.0, 2147483000.0, 1.0, 2026.0)
	_protect_clearing = CheckBox.new()
	_protect_clearing.text = "Proteger clareira inicial"
	_protect_clearing.button_pressed = true
	add_child(_protect_clearing)
	_protect_water = CheckBox.new()
	_protect_water.text = "Proteger rio e lago"
	_protect_water.button_pressed = true
	add_child(_protect_water)
	var realign := Button.new()
	realign.text = "Realinhar vegetação pintada ao terreno"
	realign.pressed.connect(func() -> void: _plugin.realign_painted())
	add_child(realign)
	var optimize := Button.new()
	optimize.text = "Gerar/atualizar cena MultiMesh otimizada"
	optimize.tooltip_text = "Salva a autoria atual e gera uma cena de execução separada; a composição editável permanece intacta."
	optimize.pressed.connect(func() -> void: _plugin.generate_optimized_scene())
	add_child(optimize)
	_add_separator()
	_add_section_label("Presets")
	_preset_name = LineEdit.new()
	_preset_name.placeholder_text = "Nome do preset"
	add_child(_preset_name)
	var preset_row := HBoxContainer.new()
	_preset_list = OptionButton.new()
	_preset_list.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	preset_row.add_child(_preset_list)
	var load_button := Button.new()
	load_button.text = "Carregar"
	load_button.pressed.connect(_load_preset)
	preset_row.add_child(load_button)
	add_child(preset_row)
	var save_button := Button.new()
	save_button.text = "Salvar preset atual"
	save_button.pressed.connect(_save_preset)
	add_child(save_button)
	_refresh_presets()
	_add_separator()

func _add_separator() -> void:
	var separator := HSeparator.new()
	add_child(separator)

func _add_section_label(text_value: String) -> void:
	var label := Label.new()
	label.text = text_value
	label.add_theme_font_size_override("font_size", 14)
	add_child(label)

func _add_spin(label_text: String, minimum: float, maximum: float, step: float, initial: float) -> SpinBox:
	var row := HBoxContainer.new()
	var label := Label.new()
	label.text = label_text
	label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(label)
	var spin := SpinBox.new()
	spin.min_value = minimum
	spin.max_value = maximum
	spin.step = step
	spin.value = initial
	spin.custom_minimum_size.x = 90
	row.add_child(spin)
	add_child(row)
	return spin

func _on_paint_toggled(enabled: bool) -> void:
	if enabled:
		_mode_erase.set_pressed_no_signal(false)
	set_status("Modo pintar ativo. Clique ou arraste no terreno; Esc desativa." if enabled else "Modo pintar desativado.")

func _on_erase_toggled(enabled: bool) -> void:
	if enabled:
		_mode_paint.set_pressed_no_signal(false)
	set_status("Modo apagar ativo. Só remove instâncias gerenciadas pelo pincel." if enabled else "Modo apagar desativado.")

func painting_enabled() -> bool:
	return _mode_paint.button_pressed or _mode_erase.button_pressed

func disable_painting() -> void:
	_mode_paint.set_pressed_no_signal(false)
	_mode_erase.set_pressed_no_signal(false)
	set_status("Modo de edição desativado.")

func is_erase_mode() -> bool:
	return _mode_erase.button_pressed

func get_brush_radius() -> float:
	return _radius.value

func get_density() -> float:
	return _density.value

func get_minimum_spacing() -> float:
	return _spacing.value

func get_scale_min() -> float:
	return _scale_min.value

func get_scale_max() -> float:
	return _scale_max.value

func get_maximum_slope() -> float:
	return _slope.value

func get_seed_value() -> int:
	return int(_seed.value)

func protect_clearing() -> bool:
	return _protect_clearing.button_pressed

func protect_water() -> bool:
	return _protect_water.button_pressed

func get_selected_asset_paths() -> PackedStringArray:
	var selected := PackedStringArray()
	for index in _catalog.get_selected_items():
		selected.append(String(_catalog.get_item_metadata(index)))
	return selected

func set_status(message: String) -> void:
	if is_instance_valid(_status):
		_status.text = message

func _refresh_catalog(_unused: Variant = null) -> void:
	if _catalog == null:
		return
	var previous := get_selected_asset_paths()
	_catalog.clear()
	_asset_paths.clear()
	for category_dir in DirAccess.get_directories_at(ASSET_ROOT):
		var folder := ASSET_ROOT.path_join(category_dir)
		for filename in DirAccess.get_files_at(folder):
			if not filename.to_lower().ends_with(".tscn"):
				continue
			var path := folder.path_join(filename)
			var search_text := filename.to_lower()
			if not _search.text.strip_edges().is_empty() and not search_text.contains(_search.text.strip_edges().to_lower()):
				continue
			var group := _catalog_group(category_dir, filename)
			var chosen_group := String(_category.get_item_metadata(_category.selected))
			if chosen_group != "Todos" and chosen_group != group:
				continue
			_asset_paths.append(path)
	_asset_paths.sort()
	for path in _asset_paths:
		var label := path.get_file().get_basename().replace("_", " ")
		var index := _catalog.add_item(label)
		_catalog.set_item_metadata(index, path)
		if previous.has(path):
			_catalog.select(index, false)
	set_status("%d modelos encontrados; %d selecionados." % [_asset_paths.size(), get_selected_asset_paths().size()])

func _catalog_group(category: String, filename: String) -> String:
	var name := filename.to_lower()
	if category == "trees":
		if name.contains("dead") or name.contains("dry") or name.contains("deadwood"):
			return "Árvores secas"
		if name.contains("pine") or name.contains("fir") or name.contains("spruce") or name.contains("conifer") or name.contains("christmas"):
			return "Coníferas"
		if name.contains("birch") or name.contains("oak") or name.contains("maple") or name.contains("broadleaf") or name.contains("leaf"):
			return "Folhas largas"
		return "Outros naturais"
	match category:
		"bushes": return "Arbustos"
		"grass": return "Gramíneas"
		"flowers": return "Flores"
		"rocks": return "Rochas"
		"logs": return "Troncos"
		_: return "Outros naturais"

func _save_preset() -> void:
	var preset_name := _preset_name.text.strip_edges()
	if preset_name.is_empty() and _preset_list.selected >= 0:
		var selected_id := String(_preset_list.get_item_metadata(_preset_list.selected))
		if selected_id.begins_with("builtin:"):
			var builtin_id := selected_id.trim_prefix("builtin:")
			if BUILTIN_PRESETS.has(builtin_id):
				preset_name = String(BUILTIN_PRESETS[builtin_id].title)
		else:
			preset_name = selected_id.get_basename()
		_preset_name.text = preset_name
	if preset_name.is_empty() or preset_name.contains("/") or preset_name.contains("\\"):
		set_status("Selecione um preset ou informe um nome válido.")
		return
	var config := ConfigFile.new()
	config.set_value("brush", "category", String(_category.get_item_metadata(_category.selected)))
	config.set_value("brush", "search", _search.text)
	config.set_value("brush", "assets", get_selected_asset_paths())
	config.set_value("brush", "radius", _radius.value)
	config.set_value("brush", "density", _density.value)
	config.set_value("brush", "spacing", _spacing.value)
	config.set_value("brush", "scale_min", _scale_min.value)
	config.set_value("brush", "scale_max", _scale_max.value)
	config.set_value("brush", "slope", _slope.value)
	config.set_value("brush", "seed", _seed.value)
	config.set_value("brush", "protect_clearing", _protect_clearing.button_pressed)
	config.set_value("brush", "protect_water", _protect_water.button_pressed)
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(PRESET_DIRECTORY))
	var filename := preset_name.validate_filename() + ".cfg"
	var path := PRESET_DIRECTORY.path_join(filename)
	var error := config.save(path)
	if error != OK:
		set_status("Falha ao salvar preset (%d)." % error)
		return
	_refresh_presets()
	for index in _preset_list.item_count:
		if String(_preset_list.get_item_metadata(index)) == filename:
			_preset_list.select(index)
			break
	set_status("Preset personalizado salvo e selecionado: %s." % filename.get_basename())

func _load_preset() -> void:
	if _preset_list.item_count == 0 or _preset_list.selected < 0:
		set_status("Selecione um preset para carregar.")
		return
	var preset_id := String(_preset_list.get_item_metadata(_preset_list.selected))
	if preset_id.begins_with("builtin:"):
		_apply_builtin_preset(preset_id.trim_prefix("builtin:"))
		return
	var path := PRESET_DIRECTORY.path_join(preset_id)
	var config := ConfigFile.new()
	var error := config.load(path)
	if error != OK:
		set_status("Falha ao carregar preset (%d)." % error)
		return
	var category_name: String = config.get_value("brush", "category", "Todos")
	for i in range(_category.item_count):
		if String(_category.get_item_metadata(i)) == category_name:
			_category.select(i)
	_search.text = config.get_value("brush", "search", "")
	_radius.value = config.get_value("brush", "radius", 5.0)
	_density.value = config.get_value("brush", "density", 0.12)
	_spacing.value = config.get_value("brush", "spacing", 4.0)
	_scale_min.value = config.get_value("brush", "scale_min", 0.8)
	_scale_max.value = config.get_value("brush", "scale_max", 1.2)
	_slope.value = config.get_value("brush", "slope", 25.0)
	_seed.value = config.get_value("brush", "seed", 2026.0)
	_protect_clearing.button_pressed = config.get_value("brush", "protect_clearing", true)
	_protect_water.button_pressed = config.get_value("brush", "protect_water", true)
	_catalog.deselect_all()
	_refresh_catalog()
	var selected_paths: PackedStringArray = config.get_value("brush", "assets", PackedStringArray())
	for i in range(_catalog.item_count):
		if selected_paths.has(String(_catalog.get_item_metadata(i))):
			_catalog.select(i, false)
	set_status("Preset carregado: %s." % String(_preset_list.get_item_text(_preset_list.selected)))

func _apply_builtin_preset(preset_id: String) -> void:
	if not BUILTIN_PRESETS.has(preset_id):
		return
	var preset: Dictionary = BUILTIN_PRESETS[preset_id]
	_radius.value = preset.radius
	_density.value = preset.density
	_spacing.value = preset.spacing
	_scale_min.value = preset.scale_min
	_scale_max.value = preset.scale_max
	_slope.value = preset.slope
	_category.select(0)
	_search.clear()
	_catalog.deselect_all()
	_refresh_catalog()
	var groups: Array = preset.groups
	for i in _catalog.item_count:
		var path := String(_catalog.get_item_metadata(i))
		if groups.has(_catalog_group(path.get_base_dir().get_file(), path.get_file())):
			_catalog.select(i, false)
	set_status("Preset aplicado. %d modelos selecionados." % get_selected_asset_paths().size())

func _refresh_presets() -> void:
	_preset_list.clear()
	for preset_id in BUILTIN_PRESETS:
		var preset: Dictionary = BUILTIN_PRESETS[preset_id]
		var builtin_index := _preset_list.item_count
		_preset_list.add_item("%s [Padrão]" % String(preset.title))
		_preset_list.set_item_metadata(builtin_index, "builtin:" + preset_id)
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(PRESET_DIRECTORY))
	for filename in DirAccess.get_files_at(PRESET_DIRECTORY):
		if filename.to_lower().ends_with(".cfg"):
			var index := _preset_list.item_count
			_preset_list.add_item("%s [Personalizado]" % filename.get_basename())
			_preset_list.set_item_metadata(index, filename)

func _update_selection_status() -> void:
	set_status("%d modelos selecionados." % get_selected_asset_paths().size())
