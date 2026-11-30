@tool
extends EditorPlugin

const DockScript = preload("res://addons/vegetation_painter/vegetation_painter_dock.gd")
const BakerScript = preload("res://addons/vegetation_painter/vegetation_multimesh_baker.gd")

var _dock: VBoxContainer
var _dock_scroll: ScrollContainer
var _brush_preview: MeshInstance3D
var _stroke_active := false
var _stroke_nodes: Array[Node3D] = []
var _stroke_erased: Array[Node3D] = []
var _last_stamp := Vector3.INF
var _rng := RandomNumberGenerator.new()
var _scene_cache: Dictionary[String, PackedScene] = {}
var _stroke_serial := 0
var _hover_point := Vector3.ZERO
var _has_hover := false
var _last_ray_diagnostic := "camera/terrain unavailable"
var _baker = BakerScript.new()
var _optimized_stale := true

const MAX_INSTANCES_PER_STROKE := 200
const MAX_PAINTED_INSTANCES := 12000
const STAMP_STEP_MIN_M := 1.25
const PAINTED_ROOT_NAME := "PaintedByVegetationPainter"

func _enter_tree() -> void:
	_dock = DockScript.new()
	_dock.name = "VegetationPainterDock"
	_dock.setup(self)
	_dock_scroll = ScrollContainer.new()
	_dock_scroll.name = "Vegetation Painter"
	_dock_scroll.custom_minimum_size.x = 315.0
	_dock_scroll.custom_minimum_size.y = 220.0
	_dock.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_dock_scroll.add_child(_dock)
	add_control_to_bottom_panel(_dock_scroll, "Vegetation Painter")
	make_bottom_panel_item_visible(_dock_scroll)
	set_input_event_forwarding_always_enabled()
	_ensure_preview()

func _exit_tree() -> void:
	if is_instance_valid(_brush_preview):
		_brush_preview.queue_free()
		_brush_preview = null
	if _dock_scroll != null:
		remove_control_from_bottom_panel(_dock_scroll)
		_dock_scroll.queue_free()
		_dock_scroll = null
		_dock = null


func generate_optimized_scene() -> void:
	var edited := get_editor_interface().get_edited_scene_root()
	if edited == null or not edited.scene_file_path.ends_with("WorldGeography3DDecorated.tscn"):
		_dock.set_status("Abra WorldGeography3DDecorated.tscn para gerar a cena otimizada.")
		return
	_dock.set_status("Salvando autoria e criando batches MultiMesh…")
	get_editor_interface().save_scene()
	var result: Dictionary = await _baker.bake_scene(edited.scene_file_path)
	if not result.get("ok", false):
		_dock.set_status(String(result.get("error", "Falha ao gerar cena otimizada.")))
		return
	var message := "Otimizada: %d instâncias em %d batches; %d nós na cena. Salva em %s" % [
		int(result.instances_processed), int(result.batch_count), int(result.node_count),
		String(result.output_path).get_file()
	]
	if not result.incompatible.is_empty():
		message += " | incompatíveis: %d" % result.incompatible.size()
	else:
		_optimized_stale = false
		message += " | estado: atualizada"
	get_editor_interface().get_resource_filesystem().scan()
	_dock.set_status(message)


func _mark_optimized_stale() -> void:
	_optimized_stale = true
	if is_instance_valid(_dock):
		_dock.set_status("Autoria alterada; gere novamente a cena MultiMesh otimizada antes de executar.")

func _forward_3d_gui_input(camera: Camera3D, event: InputEvent) -> int:
	if _dock == null or not _dock.painting_enabled():
		return AFTER_GUI_INPUT_PASS
	if event is InputEventMouseMotion:
		_update_hover(camera, event.position)
		if _stroke_active and _has_hover:
			_apply_stamp(_hover_point)
		return AFTER_GUI_INPUT_PASS
	if event is InputEventMouseButton and event.button_index == MOUSE_BUTTON_LEFT:
		if event.pressed:
			_stroke_active = true
			_stroke_nodes.clear()
			_stroke_erased.clear()
			_last_stamp = Vector3.INF
			_update_hover(camera, event.position)
			if _has_hover:
				_apply_stamp(_hover_point)
			return AFTER_GUI_INPUT_STOP
		if _stroke_active:
			_finish_stroke()
			return AFTER_GUI_INPUT_STOP
	if event is InputEventKey and event.pressed and not event.echo and event.keycode == KEY_ESCAPE:
		_dock.disable_painting()
		_stroke_active = false
		_stroke_nodes.clear()
		_stroke_erased.clear()
		_brush_preview.visible = false
		return AFTER_GUI_INPUT_STOP
	return AFTER_GUI_INPUT_PASS

func _ensure_preview() -> void:
	if is_instance_valid(_brush_preview):
		var edited_root := get_editor_interface().get_edited_scene_root()
		if _brush_preview.get_parent() == null and edited_root != null:
			edited_root.add_child(_brush_preview)
		return
	_brush_preview = MeshInstance3D.new()
	_brush_preview.name = "VegetationPainterBrushPreview"
	_brush_preview.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_brush_preview.gi_mode = GeometryInstance3D.GI_MODE_DISABLED
	_brush_preview.mesh = _make_brush_mesh()
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.albedo_color = Color(0.82, 0.94, 0.48, 0.9)
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.no_depth_test = true
	_brush_preview.material_override = material
	_brush_preview.visible = false
	var root := get_editor_interface().get_edited_scene_root()
	if root != null:
		root.add_child(_brush_preview)

func _make_brush_mesh() -> ArrayMesh:
	var mesh := ArrayMesh.new()
	var points := PackedVector3Array()
	var colors := PackedColorArray()
	for i in range(65):
		var angle := TAU * float(i) / 64.0
		points.append(Vector3(cos(angle), 0.0, sin(angle)))
		colors.append(Color(0.82, 0.94, 0.48, 0.9))
	var arrays: Array = []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = points
	arrays[Mesh.ARRAY_COLOR] = colors
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_LINE_STRIP, arrays)
	return mesh

func _update_hover(camera: Camera3D, screen_position: Vector2) -> void:
	_ensure_preview()
	_has_hover = false
	var root := get_editor_interface().get_edited_scene_root()
	var terrain := _find_terrain(root)
	if camera == null or terrain == null:
		_brush_preview.visible = false
		return
	var origin := camera.project_ray_origin(screen_position)
	var direction := camera.project_ray_normal(screen_position)
	var query := PhysicsRayQueryParameters3D.create(origin, origin + direction * 10000.0)
	query.collide_with_areas = false
	query.collide_with_bodies = true
	var hit: Dictionary = {}
	var camera_world := camera.get_world_3d()
	if camera_world != null:
		hit = camera_world.direct_space_state.intersect_ray(query)
	var point: Vector3
	if hit.is_empty():
		var terrain_hit := _intersect_terrain_heightfield(camera, terrain, screen_position)
		if terrain_hit == null:
			_brush_preview.visible = false
			_dock.set_status("Ray diagnostic: %s" % _last_ray_diagnostic)
			return
		point = terrain_hit
	else:
		var collider: Object = hit.get("collider")
		var terrain_body := terrain.get_node_or_null("../TerrainCollision")
		if collider != terrain_body:
			_brush_preview.visible = false
			_dock.set_status("O cursor atingiu '%s', não o colisor do terreno." % (collider.name if collider is Node else "outro objeto"))
			return
		var local_hit: Vector3 = terrain.to_local(hit.position)
		point = terrain.to_global(Vector3(local_hit.x, float(terrain.call("height_at", local_hit.x, local_hit.z)), local_hit.z))
	_hover_point = point
	_has_hover = true
	_brush_preview.global_position = point + Vector3.UP * 0.08
	_brush_preview.scale = Vector3.ONE * _dock.get_brush_radius()
	_brush_preview.visible = true
	var allowed := _point_is_allowed(terrain, terrain.to_local(point).x, terrain.to_local(point).z)
	var brush_material := _brush_preview.material_override as StandardMaterial3D
	brush_material.albedo_color = Color(0.82, 0.94, 0.48, 0.9) if allowed else Color(1.0, 0.38, 0.26, 0.9)
	_dock.set_status("Terreno válido sob o pincel." if allowed else "Área protegida ou inclinada demais; mova o pincel para outra área.")

func _intersect_terrain_heightfield(camera: Camera3D, terrain: Node3D, screen_position: Vector2) -> Variant:
	_last_ray_diagnostic = "camera/terrain unavailable"
	var world_origin := camera.project_ray_origin(screen_position)
	var world_direction := camera.project_ray_normal(screen_position)
	var origin := terrain.to_local(world_origin)
	var direction := terrain.to_local(world_origin + world_direction) - origin
	var half := float(terrain.get("map_size_m")) * 0.5
	if half <= 0.0:
		_last_ray_diagnostic = "invalid map_size_m=%.2f" % (half * 2.0)
		return null
	var terrain_mesh: Mesh = (terrain as MeshInstance3D).mesh
	if terrain_mesh == null:
		_last_ray_diagnostic = "terrain mesh unavailable"
		return null
	var mesh_bounds: AABB = terrain_mesh.get_aabb()
	var enter := 0.0
	var exit := INF
	for axis in [0, 1, 2]:
		var origin_axis: float = origin.x if axis == 0 else origin.z
		var direction_axis: float = direction.x if axis == 0 else direction.z
		var bound_min: float = -half if axis != 1 else mesh_bounds.position.y
		var bound_max: float = half if axis != 1 else mesh_bounds.end.y
		if axis == 1:
			origin_axis = origin.y
			direction_axis = direction.y
		if absf(direction_axis) < 0.000001:
			if origin_axis < bound_min or origin_axis > bound_max:
				_last_ray_diagnostic = "outside terrain bounds on axis %d: origin=%.1f, bounds=%.1f..%.1f" % [axis, origin_axis, bound_min, bound_max]
				return null
			continue
		var first: float = (bound_min - origin_axis) / direction_axis
		var second: float = (bound_max - origin_axis) / direction_axis
		enter = maxf(enter, minf(first, second))
		exit = minf(exit, maxf(first, second))
	if exit < enter:
		_last_ray_diagnostic = "ray misses bounds: origin=(%.1f, %.1f, %.1f), dir=(%.3f, %.3f, %.3f)" % [origin.x, origin.y, origin.z, direction.x, direction.y, direction.z]
		return null
	var spacing := maxf(0.5, float(terrain.get("grid_spacing_m")) * 0.5)
	var t := enter
	var previous_t := t
	var previous_delta := INF
	while t <= exit:
		var sample := origin + direction * t
		var delta := sample.y - float(terrain.call("height_at", sample.x, sample.z))
		if delta <= 0.0:
			if previous_delta == INF or previous_delta <= 0.0:
				return terrain.to_global(Vector3(sample.x, float(terrain.call("height_at", sample.x, sample.z)), sample.z))
			var low := previous_t
			var high := t
			for _iteration in range(18):
				var middle := (low + high) * 0.5
				var mid_point := origin + direction * middle
				var mid_delta := mid_point.y - float(terrain.call("height_at", mid_point.x, mid_point.z))
				if mid_delta > 0.0:
					low = middle
				else:
					high = middle
			var intersection := origin + direction * high
			return terrain.to_global(Vector3(intersection.x, float(terrain.call("height_at", intersection.x, intersection.z)), intersection.z))
		previous_t = t
		previous_delta = delta
		t += spacing
	var near := origin + direction * enter
	var far := origin + direction * exit
	_last_ray_diagnostic = "local XZ=(%.1f, %.1f)->(%.1f, %.1f), Y=%.1f->%.1f, dirY=%.3f, terrainY=%.1f->%.1f" % [near.x, near.z, far.x, far.z, near.y, far.y, direction.y, float(terrain.call("height_at", near.x, near.z)), float(terrain.call("height_at", far.x, far.z))]
	return null

func _find_terrain(root: Node) -> Node3D:
	if root == null:
		return null
	for node in root.find_children("*", "MeshInstance3D", true, false):
		if node.has_method("height_at") and node.has_method("is_walkable_at"):
			return node as Node3D
	return null

func _paint_stamp(center: Vector3) -> void:
	if _last_stamp != Vector3.INF and center.distance_to(_last_stamp) < maxf(STAMP_STEP_MIN_M, _dock.get_brush_radius() * 0.32):
		return
	_last_stamp = center
	var roots := get_editor_interface().get_edited_scene_root()
	var terrain := _find_terrain(roots)
	if terrain == null:
		return
	var parent := _get_painted_root(roots, false)
	if _count_painted(parent) >= MAX_PAINTED_INSTANCES:
		_dock.set_status("Limite de %d instâncias atingido." % MAX_PAINTED_INSTANCES)
		return
	var radius: float = _dock.get_brush_radius()
	var density: float = _dock.get_density()
	var attempts := mini(MAX_INSTANCES_PER_STROKE - _stroke_nodes.size(), maxi(1, int(ceil(PI * radius * radius * density))))
	if attempts <= 0:
		return
	_stroke_serial += 1
	_rng.seed = int(_dock.get_seed_value()) + _stroke_serial
	var selected: PackedStringArray = _dock.get_selected_asset_paths()
	if selected.is_empty():
		_dock.set_status("Selecione ao menos um modelo no catálogo.")
		return
	for i in range(attempts):
		if _stroke_nodes.size() >= MAX_INSTANCES_PER_STROKE:
			break
		if _count_painted(parent) + _stroke_nodes.size() >= MAX_PAINTED_INSTANCES:
			_dock.set_status("Limite de %d instâncias atingido." % MAX_PAINTED_INSTANCES)
			break
		var radial: float = radius * sqrt(_rng.randf())
		var angle := _rng.randf_range(0.0, TAU)
		var x: float = center.x + cos(angle) * radial
		var z: float = center.z + sin(angle) * radial
		if not _point_is_allowed(terrain, x, z):
			continue
		var y := float(terrain.call("height_at", x, z))
		var position := Vector3(x, y, z)
		if _too_close(parent, position, _dock.get_minimum_spacing()):
			continue
		var asset_path: String = selected[_rng.randi_range(0, selected.size() - 1)]
		var packed: PackedScene = _scene_cache.get(asset_path)
		if packed == null:
			packed = load(asset_path) as PackedScene
			if packed != null:
				_scene_cache[asset_path] = packed
		if packed == null:
			continue
		var instance := packed.instantiate() as Node3D
		if instance == null:
			continue
		instance.name = "%s_%05d" % [asset_path.get_file().get_basename(), _stroke_serial * 1000 + i]
		instance.position = position
		instance.rotation.y = _rng.randf_range(0.0, TAU)
		var asset_metadata := _find_asset_metadata(instance)
		var min_scale: float = _dock.get_scale_min()
		var max_scale: float = _dock.get_scale_max()
		if asset_metadata != null:
			var asset_min: float = float(asset_metadata.get("scale_min"))
			var asset_max: float = float(asset_metadata.get("scale_max"))
			var overlap_min := maxf(min_scale, asset_min)
			var overlap_max := minf(max_scale, asset_max)
			if overlap_min <= overlap_max:
				min_scale = overlap_min
				max_scale = overlap_max
			else:
				min_scale = asset_min
				max_scale = asset_max
		var uniform_scale := _rng.randf_range(min_scale, maxf(min_scale, max_scale))
		instance.scale = Vector3(1.0, uniform_scale, 1.0) if asset_metadata != null and int(asset_metadata.get("category")) == VegetationAsset3D.Category.GRASS else Vector3.ONE * uniform_scale
		instance.set_meta("vegetation_painter_managed", true)
		instance.set_meta("vegetation_asset_path", asset_path)
		_stroke_nodes.append(instance)
	_dock.set_status("Neste traçado: %d instâncias" % _stroke_nodes.size())

func _find_asset_metadata(root: Node) -> Node:
	if root is VegetationAsset3D:
		return root
	for node in root.find_children("*", "Node3D", true, false):
		if node is VegetationAsset3D:
			return node
	return null

func _point_is_allowed(terrain: Node3D, x: float, z: float) -> bool:
	var half := float(terrain.get("map_size_m")) * 0.5
	if absf(x) > half or absf(z) > half:
		return false
	if _dock.protect_water():
		if absf(x - float(terrain.call("river_center_x", z))) <= float(terrain.call("river_half_width_at", z)) + 2.0:
			return false
		if bool(terrain.call("lake_contains_point", x, z)):
			return false
	var slope := _slope_at(terrain, x, z)
	if slope > _dock.get_maximum_slope():
		return false
	if _dock.protect_clearing() and Vector2(x, z).length() <= 40.0:
		return false
	var marker := get_editor_interface().get_edited_scene_root().find_child("CaveEntranceReserve", true, false)
	if marker is Node3D and Vector2(x - marker.global_position.x, z - marker.global_position.z).length() <= 12.0:
		return false
	return bool(terrain.call("is_walkable_at", x, z, _dock.get_maximum_slope()))

func _slope_at(terrain: Node3D, x: float, z: float) -> float:
	var dx := (float(terrain.call("height_at", x + 0.5, z)) - float(terrain.call("height_at", x - 0.5, z)))
	var dz := (float(terrain.call("height_at", x, z + 0.5)) - float(terrain.call("height_at", x, z - 0.5)))
	return rad_to_deg(atan(sqrt(dx * dx + dz * dz)))

func _get_painted_root(scene_root: Node, create: bool) -> Node3D:
	var vegetation := scene_root.get_node_or_null("Vegetation")
	if vegetation == null and create:
		vegetation = Node3D.new()
		vegetation.name = "Vegetation"
		scene_root.add_child(vegetation)
		vegetation.owner = scene_root
	var painted := vegetation.get_node_or_null(PAINTED_ROOT_NAME) if vegetation != null else null
	if painted == null and create:
		painted = Node3D.new()
		painted.name = PAINTED_ROOT_NAME
		vegetation.add_child(painted)
		painted.owner = scene_root
	return painted as Node3D

func _count_painted(root: Node) -> int:
	if root == null:
		return 0
	var count := 0
	for child in root.get_children():
		if child.get_meta("vegetation_painter_managed", false):
			count += 1
	return count

func _too_close(root: Node, position: Vector3, spacing: float) -> bool:
	if root == null or spacing <= 0.0:
		return false
	for child in root.get_children():
		if child is Node3D and child.get_meta("vegetation_painter_managed", false) and Vector2(child.position.x - position.x, child.position.z - position.z).length() < spacing:
			return true
	for child in _stroke_nodes:
		if Vector2(child.position.x - position.x, child.position.z - position.z).length() < spacing:
			return true
	return false

func _apply_stamp(center: Vector3) -> void:
	if _dock.is_erase_mode():
		_erase_stamp(center)
	else:
		_paint_stamp(center)

func _erase_stamp(center: Vector3) -> void:
	var scene_root := get_editor_interface().get_edited_scene_root()
	if scene_root == null:
		return
	var radius: float = _dock.get_brush_radius()
	for child in _get_erasable_instances(scene_root, center, radius):
		if not _stroke_erased.has(child):
			_stroke_erased.append(child)
	_dock.set_status("Selecionadas para apagar: %d" % _stroke_erased.size())

static func _get_erasable_instances(scene_root: Node, center: Vector3, radius: float) -> Array[Node3D]:
	var result: Array[Node3D] = []
	if scene_root == null or radius < 0.0:
		return result
	for candidate in scene_root.find_children("*", "Node3D", true, false):
		if not candidate.get_meta("vegetation_painter_managed", false):
			continue
		var parent := candidate.get_parent()
		if parent != null and parent.get_meta("vegetation_painter_managed", false):
			continue
		var position := (candidate as Node3D).global_position
		if Vector2(position.x - center.x, position.z - center.z).length() <= radius:
			result.append(candidate as Node3D)
	return result

func _finish_stroke() -> void:
	_stroke_active = false
	if _stroke_nodes.is_empty() and _stroke_erased.is_empty():
		if _dock.is_erase_mode():
			_dock.set_status("Nenhuma instância gerenciada no raio do pincel.")
		else:
			_dock.set_status("Nenhuma instância criada. Confira seleção, proteções, inclinação e espaçamento.")
		return
	var scene_root := get_editor_interface().get_edited_scene_root()
	var painted_root := _get_painted_root(scene_root, true)
	var undo := get_undo_redo()
	undo.create_action("Pintar vegetação" if not _stroke_nodes.is_empty() else "Apagar vegetação")
	for instance in _stroke_nodes:
		undo.add_do_method(self, "_attach_painted", painted_root, instance, scene_root)
		undo.add_undo_method(self, "_detach_painted", painted_root, instance)
		undo.add_do_reference(instance)
	for instance in _stroke_erased:
		var original_parent := instance.get_parent()
		if original_parent == null:
			continue
		undo.add_do_method(self, "_detach_managed_node", instance)
		undo.add_undo_method(self, "_restore_managed_node", original_parent, instance, scene_root)
		undo.add_do_reference(instance)
	undo.commit_action()
	_mark_optimized_stale()
	_dock.set_status("Pintadas: %d | Total: %d" % [_stroke_nodes.size(), _count_painted(painted_root)])
	_stroke_nodes.clear()
	_stroke_erased.clear()
	_last_stamp = Vector3.INF

func _attach_painted(parent: Node, instance: Node, scene_root: Node) -> void:
	if not is_instance_valid(parent) or not is_instance_valid(instance):
		return
	if instance.get_parent() != parent:
		parent.add_child(instance)
	instance.owner = scene_root
	instance.set_meta("vegetation_painter_managed", true)

func _detach_painted(parent: Node, instance: Node) -> void:
	if is_instance_valid(parent) and is_instance_valid(instance) and instance.get_parent() == parent:
		parent.remove_child(instance)

func _detach_managed_node(instance: Node) -> void:
	if is_instance_valid(instance) and instance.get_parent() != null:
		instance.get_parent().remove_child(instance)

func _restore_managed_node(parent: Node, instance: Node, scene_root: Node) -> void:
	if not is_instance_valid(parent) or not is_instance_valid(instance):
		return
	if instance.get_parent() != parent:
		parent.add_child(instance)
	instance.owner = scene_root

func realign_painted() -> void:
	var scene_root := get_editor_interface().get_edited_scene_root()
	var terrain := _find_terrain(scene_root)
	var parent := _get_painted_root(scene_root, false)
	if terrain == null or parent == null:
		return
	var old_positions: Array[Vector3] = []
	var new_positions: Array[Vector3] = []
	for child in parent.get_children():
		if child is Node3D and child.get_meta("vegetation_painter_managed", false):
			old_positions.append(child.position)
			new_positions.append(Vector3(child.position.x, float(terrain.call("height_at", child.position.x, child.position.z)), child.position.z))
	var undo := get_undo_redo()
	undo.create_action("Realinhar vegetação ao terreno")
	var i := 0
	for child in parent.get_children():
		if child is Node3D and child.get_meta("vegetation_painter_managed", false):
			undo.add_do_property(child, "position", new_positions[i])
			undo.add_undo_property(child, "position", old_positions[i])
			i += 1
	undo.commit_action()
	_mark_optimized_stale()
	_dock.set_status("Vegetação realinhada: %d instâncias." % new_positions.size())
