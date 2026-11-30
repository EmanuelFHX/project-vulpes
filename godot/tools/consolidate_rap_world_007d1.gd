extends SceneTree

const SOURCE := "res://scenes/WorldGeography3DDecorated.tscn"
const OPTIMIZED := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const MODEL_AUDIT := "res://../docs/assets/rap-world-007d/scale-audit.json"
const REPORT_DIR := "res://../docs/assets/rap-world-007d1"
const BAKER := preload("res://addons/vegetation_painter/vegetation_multimesh_baker.gd")
const TREE_RATIOS := [0.05, 0.20, 0.50, 0.20, 0.05]
const TREE_BANDS := [Vector2(0.5, 2.0), Vector2(2.0, 5.0), Vector2(5.0, 10.0), Vector2(10.0, 15.0), Vector2(15.0, 20.0)]
const GROUND_RATIOS := [0.50, 0.35, 0.12, 0.03]
const GROUND_BANDS := [Vector2(0.05, 0.15), Vector2(0.15, 0.30), Vector2(0.30, 0.60), Vector2(0.60, 1.00)]
const TREE_CANOPY_OVERLAP_FACTOR := 1.25
const WATER_MARGIN_M := 1.0

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	if DisplayServer.get_name() == "headless":
		push_error("A consolidação requer renderer gráfico para gerar o bake MultiMesh.")
		quit(1)
		return
	var audit_file := FileAccess.open(MODEL_AUDIT, FileAccess.READ)
	assert(audit_file != null, "Auditoria dimensional da 007D deve existir")
	var audit: Dictionary = JSON.parse_string(audit_file.get_as_text())
	var dimensions: Dictionary = {}
	for item_value in audit.assets:
		var item: Dictionary = item_value
		dimensions[String(item.scene)] = item.dimensions_m
	var packed_source := load(SOURCE) as PackedScene
	assert(packed_source != null, "Cena de autoria deve carregar")
	var world := packed_source.instantiate() as Node3D
	root.add_child(world)
	await process_frame
	var terrain := world.find_child("TerrainMesh", true, false) as Node3D
	assert(terrain != null and terrain.has_method("river_center_x") and terrain.has_method("lake_contains_point"), "Geografia e amostradores de água devem estar disponíveis")
	var managed := _managed_roots(world)
	assert(managed.size() == 10009, "Inventário anterior exige exatamente 10.009 raízes gerenciadas")
	var trees: Array[Dictionary] = []
	var groundcover: Array[Dictionary] = []
	var before: Dictionary = {}
	for instance in managed:
		var asset := _asset_path(instance)
		var row := {"node": instance, "name": String(instance.name), "key": asset + "|" + String(instance.name), "asset": asset, "position": instance.position, "rotation": instance.rotation, "scale": instance.scale}
		before[String(instance.get_path())] = row
		if asset.contains("/trees/"):
			trees.append(row)
		elif asset.contains("/grass/") or asset.contains("/flowers/"):
			groundcover.append(row)
	assert(trees.size() == 1345 and groundcover.size() == 7853, "Categorias precisam corresponder ao inventário auditado")
	var structure_bounds := _structure_bounds(world)
	var desired_tree := _assign_bands(trees, TREE_RATIOS, TREE_BANDS, "tree_height")
	var desired_ground := _assign_bands(groundcover, GROUND_RATIOS, GROUND_BANDS, "ground_height")
	var tree_positions: Array[Vector2] = []
	for item in trees:
		var point: Vector3 = item.node.global_position
		tree_positions.append(Vector2(point.x, point.z))
	var requested_histogram := {"mudas_0_5_2": 0, "jovens_2_5": 0, "adultas_5_10": 0, "grandes_10_15": 0, "dominantes_15_20": 0}
	var actual_histogram := {"mudas_0_5_2": 0, "jovens_2_5": 0, "adultas_5_10": 0, "grandes_10_15": 0, "dominantes_15_20": 0}
	var tree_results: Array[Dictionary] = []
	for index in range(trees.size()):
		var item: Dictionary = trees[index]
		var node := item.node as Node3D
		var asset_dimensions: Array = dimensions.get(item.asset, [])
		assert(asset_dimensions.size() == 3, "Dimensões auditadas ausentes para " + String(item.asset))
		var current_scale := maxf(node.scale.x, maxf(node.scale.y, node.scale.z))
		var nearest := INF
		for other_index in range(tree_positions.size()):
			if other_index == index:
				continue
			nearest = minf(nearest, tree_positions[index].distance_to(tree_positions[other_index]))
		var base_height: float = asset_dimensions[1]
		var width: float = maxf(float(asset_dimensions[0]), float(asset_dimensions[2]))
		var desired_height: float = desired_tree[String(item.key)].height
		var requested_class: int = desired_tree[String(item.key)].class_index
		requested_histogram[_tree_class_key(requested_class)] += 1
		var fitted_scale := minf(desired_height / base_height, nearest * TREE_CANOPY_OVERLAP_FACTOR / width)
		var current_safe := _footprint_safe(terrain, structure_bounds, tree_positions[index], width * current_scale * 0.5)
		if fitted_scale > current_scale and not current_safe:
			fitted_scale = current_scale
		else:
			fitted_scale = _largest_safe_scale(terrain, structure_bounds, tree_positions[index], width, current_scale, fitted_scale)
		var final_height := base_height * fitted_scale
		var actual_class := _tree_class_for_height(final_height)
		actual_histogram[_tree_class_key(actual_class)] += 1
		node.scale = Vector3.ONE * fitted_scale
		tree_results.append({"name": item.name, "asset": item.asset, "position_xz": [tree_positions[index].x, tree_positions[index].y], "nearest_tree_m": nearest, "requested_class": requested_class, "requested_height_m": desired_height, "final_height_m": final_height, "final_uniform_scale": fitted_scale, "scale_cap_reasons": _cap_reasons(desired_height / base_height, fitted_scale, current_scale, current_safe)})
	var ground_histogram := {"grama_baixa_0_05_0_15": 0, "grama_comum_0_15_0_30": 0, "grama_alta_0_30_0_60": 0, "muito_alta_0_60_1_00": 0}
	var ground_results: Array[Dictionary] = []
	for item in groundcover:
		var node := item.node as Node3D
		var dims: Array = dimensions.get(item.asset, [])
		assert(dims.size() == 3, "Dimensões auditadas ausentes para " + String(item.asset))
		var requested: Dictionary = desired_ground[String(item.key)]
		var target_height: float = requested.height
		var new_y_scale := target_height / float(dims[1])
		var old_y_scale := node.scale.y
		node.scale.y = new_y_scale
		ground_histogram[_ground_class_key(int(requested.class_index))] += 1
		ground_results.append({"name": item.name, "asset": item.asset, "target_height_m": target_height, "previous_height_m": float(dims[1]) * old_y_scale, "scale_y": new_y_scale, "scale_x": node.scale.x, "scale_z": node.scale.z, "class_index": requested.class_index})
	for path in before:
		var item: Dictionary = before[path]
		var node: Node3D = item.node
		assert(node.position.is_equal_approx(item.position), "Escala não pode mudar posição local: " + path)
		assert(node.rotation.is_equal_approx(item.rotation), "Escala não pode mudar rotação local: " + path)
	var packed_after := PackedScene.new()
	var pack_error := packed_after.pack(world)
	assert(pack_error == OK, "Cena de autoria deve empacotar após a alteração")
	var save_error := ResourceSaver.save(packed_after, SOURCE)
	assert(save_error == OK, "Cena de autoria deve salvar escala consolidada")
	var bake_report: Dictionary = await (BAKER.new() as VegetationMultiMeshBaker).bake_scene(SOURCE, OPTIMIZED)
	assert(bake_report.get("ok", false), "Baker existente precisa concluir: " + str(bake_report))
	assert(int(bake_report.instances_processed) == 10009 and int(bake_report.incompatible_roots) == 0, "Bake deve manter todas as raízes sem incompatibilidades")
	var report := {
		"date": "2026-11-30",
		"source": SOURCE,
		"backup_author_sha256": "bb0d1681c51cc274840aeda6b44d66e5c2033aa3fdc15e3e5a2c06d92e776f8a",
		"managed_roots_before_and_after": managed.size(),
		"tree_count": trees.size(),
		"groundcover_count": groundcover.size(),
		"positions_and_rotations_preserved": true,
		"tree_canopy_overlap_factor": TREE_CANOPY_OVERLAP_FACTOR,
		"requested_tree_class_counts": requested_histogram,
		"actual_tree_height_class_counts": actual_histogram,
		"groundcover_height_class_counts": ground_histogram,
		"bake": bake_report,
		"trees": tree_results,
		"groundcover": ground_results,
	}
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(REPORT_DIR))
	var file := FileAccess.open(REPORT_DIR.path_join("scale-consolidation.json"), FileAccess.WRITE)
	file.store_string(JSON.stringify(report, "  "))
	file.close()
	print("RAP-WORLD-007D.1 " + JSON.stringify({"trees": trees.size(), "groundcover": groundcover.size(), "requested_tree_classes": requested_histogram, "actual_tree_classes": actual_histogram, "groundcover_classes": ground_histogram, "bake": bake_report}))
	quit(0)

func _managed_roots(world: Node) -> Array[Node3D]:
	var result: Array[Node3D] = []
	for candidate in world.find_children("*", "Node3D", true, false):
		if not candidate.get_meta("vegetation_painter_managed", false):
			continue
		var parent := candidate.get_parent()
		if parent != null and parent.get_meta("vegetation_painter_managed", false):
			continue
		result.append(candidate as Node3D)
	return result

func _asset_path(node: Node) -> String:
	var value := String(node.get_meta("vegetation_asset_path", ""))
	if value.is_empty():
		value = node.scene_file_path
	return value

func _hash_unit(value: String) -> float:
	return float(hash(value) & 0x7fffffff) / 2147483648.0

func _assign_bands(items: Array[Dictionary], ratios: Array, bands: Array, salt: String) -> Dictionary:
	var counts: Array[int] = []
	var remainders: Array[Dictionary] = []
	var allocated := 0
	for index in range(ratios.size()):
		var exact: float = items.size() * float(ratios[index])
		var count := floori(exact)
		counts.append(count)
		allocated += count
		remainders.append({"index": index, "fraction": exact - count})
	remainders.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a.fraction) > float(b.fraction))
	for index in range(items.size() - allocated):
		counts[int(remainders[index].index)] += 1
	var ordered := items.duplicate()
	ordered.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return hash(String(a.key) + "|" + salt) < hash(String(b.key) + "|" + salt))
	var result := {}
	var cursor := 0
	for class_index in range(counts.size()):
		for _count in range(counts[class_index]):
			var item: Dictionary = ordered[cursor]
			var band: Vector2 = bands[class_index]
			var height := lerpf(band.x, band.y, _hash_unit(String(item.key) + "|" + salt + "|range"))
			result[String(item.key)] = {"class_index": class_index, "height": height}
			cursor += 1
	return result

func _tree_class_for_height(height: float) -> int:
	if height < 2.0: return 0
	if height < 5.0: return 1
	if height < 10.0: return 2
	if height < 15.0: return 3
	return 4

func _tree_class_key(index: int) -> String:
	return ["mudas_0_5_2", "jovens_2_5", "adultas_5_10", "grandes_10_15", "dominantes_15_20"][index]

func _ground_class_key(index: int) -> String:
	return ["grama_baixa_0_05_0_15", "grama_comum_0_15_0_30", "grama_alta_0_30_0_60", "muito_alta_0_60_1_00"][index]

func _structure_bounds(world: Node) -> Array[AABB]:
	var result: Array[AABB] = []
	for candidate in world.find_children("*", "Node3D", true, false):
		if not candidate.has_meta("natural_structure_id"):
			continue
		var has_bounds := false
		var bounds := AABB()
		for child in candidate.find_children("*", "MeshInstance3D", true, false):
			var mesh_node := child as MeshInstance3D
			if mesh_node.mesh == null:
				continue
			for corner in _aabb_corners(mesh_node.get_aabb()):
				var point: Vector3 = mesh_node.global_transform * corner
				bounds = AABB(point, Vector3.ZERO) if not has_bounds else bounds.expand(point)
				has_bounds = true
		if has_bounds:
			result.append(bounds)
	return result

func _aabb_corners(bounds: AABB) -> Array[Vector3]:
	var p := bounds.position
	var e := bounds.end
	return [Vector3(p.x,p.y,p.z), Vector3(e.x,p.y,p.z), Vector3(p.x,e.y,p.z), Vector3(p.x,p.y,e.z), Vector3(e.x,e.y,p.z), Vector3(e.x,p.y,e.z), Vector3(p.x,e.y,e.z), e]

func _footprint_safe(terrain: Node3D, structures: Array[AABB], center: Vector2, radius: float) -> bool:
	for bounds in structures:
		var dx := maxf(maxf(bounds.position.x - center.x, 0.0), center.x - bounds.end.x)
		var dz := maxf(maxf(bounds.position.z - center.y, 0.0), center.y - bounds.end.z)
		if Vector2(dx, dz).length() < radius + 0.5:
			return false
	for sample in range(16):
		var angle := TAU * float(sample) / 16.0
		var x := center.x + cos(angle) * radius
		var z := center.y + sin(angle) * radius
		if bool(terrain.call("lake_contains_point", x, z)):
			return false
		if absf(x - float(terrain.call("river_center_x", z))) < float(terrain.call("river_half_width_at", z)) + WATER_MARGIN_M:
			return false
	return true

func _largest_safe_scale(terrain: Node3D, structures: Array[AABB], center: Vector2, width: float, current: float, desired: float) -> float:
	if desired <= current or _footprint_safe(terrain, structures, center, width * desired * 0.5):
		return desired
	if not _footprint_safe(terrain, structures, center, width * current * 0.5):
		return current
	var low := current
	var high := desired
	for _iteration in range(14):
		var middle := (low + high) * 0.5
		if _footprint_safe(terrain, structures, center, width * middle * 0.5):
			low = middle
		else:
			high = middle
	return low

func _cap_reasons(requested_scale: float, final_scale: float, current_scale: float, current_safe: bool) -> Array[String]:
	var result: Array[String] = []
	if final_scale < requested_scale - 0.001:
		result.append("clearance/footprint")
	if not current_safe and final_scale <= current_scale + 0.001:
		result.append("existing_structure_or_water_clearance")
	return result
