@tool
extends RefCounted
class_name VegetationMultiMeshBaker

const OUTPUT_PATH := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const DEFAULT_CELL_SIZE_M := 50.0
const GRASS_CELL_SIZE_M := 25.0


func bake_scene(source_path: String, output_path: String = OUTPUT_PATH) -> Dictionary:
	if DisplayServer.get_name() == "headless":
		return {"ok": false, "error": "Geração MultiMesh exige renderer gráfico; o renderer dummy headless não conserva transforms de instância."}
	var packed_source := ResourceLoader.load(source_path, "PackedScene", ResourceLoader.CACHE_MODE_REPLACE) as PackedScene
	if packed_source == null:
		return {"ok": false, "error": "Não foi possível carregar a cena de autoria."}
	var world := packed_source.instantiate() as Node3D
	if world == null:
		return {"ok": false, "error": "A raiz da cena de autoria precisa ser Node3D."}
	var staging := Node3D.new()
	staging.name = "VegetationBakeStaging"
	Engine.get_main_loop().root.add_child(staging)
	staging.add_child(world)
	await await_process_frame()
	var managed := _managed_roots(world)
	var groups: Dictionary = {}
	var incompatible: Array[String] = []
	var keep_original: Dictionary = {}
	var processed := 0
	var instances_by_asset: Dictionary = {}
	for instance in managed:
		var asset_path := String(instance.get_meta("vegetation_asset_path", ""))
		if asset_path.is_empty():
			asset_path = _infer_asset_path(instance)
		instances_by_asset[asset_path] = int(instances_by_asset.get(asset_path, 0)) + 1
		var local_origin := world.to_local(instance.global_position)
		var cell_size := GRASS_CELL_SIZE_M if _is_groundcover(asset_path) else DEFAULT_CELL_SIZE_M
		var cell := Vector2i(floori((local_origin.x + 125.0) / cell_size), floori((local_origin.z + 125.0) / cell_size))
		var mesh_nodes: Array[MeshInstance3D] = []
		_collect_meshes(instance, mesh_nodes)
		if mesh_nodes.is_empty():
			incompatible.append("%s: cena sem malha" % instance.name)
			keep_original[instance] = true
			continue
		var meshes_by_node: Array[Mesh] = []
		var compatible := true
		for mesh_node in mesh_nodes:
			var resolved_mesh := _mesh_with_overrides(mesh_node)
			meshes_by_node.append(resolved_mesh)
			if resolved_mesh == null:
				compatible = false
				incompatible.append("%s/%s: malha/material incompatível" % [instance.name, mesh_node.name])
		if not compatible:
			keep_original[instance] = true
			continue
		var instance_group_count := 0
		for mesh_index in range(mesh_nodes.size()):
			var mesh_node := mesh_nodes[mesh_index]
			var baked_mesh := meshes_by_node[mesh_index]
			var relative_transform := world.global_transform.affine_inverse() * mesh_node.global_transform
			var mesh_relative_path := str(instance.get_path_to(mesh_node))
			var key := "%s|%s|%d|%s|%s|%s|%s|%d" % [
				asset_path, mesh_relative_path, mesh_node.mesh.get_instance_id(), _material_signature(mesh_node), str(cell),
				str(mesh_node.cast_shadow), str(mesh_node.layers), int(mesh_node.gi_mode)
			]
			if not groups.has(key):
				groups[key] = {
					"mesh": baked_mesh,
					"transforms": [],
					"asset_path": asset_path,
					"mesh_path": mesh_relative_path,
					"cell": cell,
					"cast_shadow": mesh_node.cast_shadow,
					"layers": mesh_node.layers,
					"gi_mode": mesh_node.gi_mode,
					"bounds": _transform_aabb_corners(baked_mesh.get_aabb(), relative_transform),
				}
			else:
				groups[key].bounds = groups[key].bounds.merge(_transform_aabb_corners(baked_mesh.get_aabb(), relative_transform))
			groups[key].transforms.append(relative_transform)
			instance_group_count += 1
		if instance_group_count == mesh_nodes.size():
			processed += 1
	var generated := Node3D.new()
	generated.name = "VegetationMultiMeshBatches"
	generated.set_meta("vegetation_multimesh_generated", true)
	generated.set_meta("source_scene", source_path)
	generated.set_meta("source_sha256", FileAccess.get_sha256(ProjectSettings.globalize_path(source_path)))
	generated.set_meta("instance_count", processed)
	generated.set_meta("cell_size_m", DEFAULT_CELL_SIZE_M)
	generated.set_meta("groundcover_cell_size_m", GRASS_CELL_SIZE_M)
	world.add_child(generated)
	generated.owner = world
	var batch_index := 0
	for key in groups:
		var data: Dictionary = groups[key]
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = data.mesh
		mm.instance_count = data.transforms.size()
		for i in range(data.transforms.size()):
			mm.set_instance_transform(i, data.transforms[i])
		mm.custom_aabb = data.bounds.grow(1.0)
		var batch := MultiMeshInstance3D.new()
		batch.name = "Batch_%04d" % batch_index
		batch.multimesh = mm
		batch.cast_shadow = data.cast_shadow
		batch.layers = data.layers
		batch.gi_mode = data.gi_mode
		batch.lod_bias = 100.0 if _requires_individual_tree_lod(data.asset_path) else 1.0
		batch.set_meta("vegetation_multimesh_batch", true)
		batch.set_meta("asset_path", data.asset_path)
		batch.set_meta("mesh_path", data.mesh_path)
		batch.set_meta("cell", data.cell)
		generated.add_child(batch)
		batch.owner = world
		batch_index += 1
	for instance in managed:
		if keep_original.has(instance):
			continue
		if instance.get_parent() != null:
			instance.get_parent().remove_child(instance)
			instance.free()
	var packed_result := PackedScene.new()
	var pack_error := packed_result.pack(world)
	if pack_error != OK:
		staging.free()
		return {"ok": false, "error": "Falha ao empacotar cena (%d)." % pack_error}
	var save_error := ResourceSaver.save(packed_result, output_path)
	var node_count := _count_nodes(world)
	staging.free()
	if save_error != OK:
		return {"ok": false, "error": "Falha ao salvar cena (%d)." % save_error}
	return {
		"ok": true,
		"source_path": source_path,
		"output_path": output_path,
		"instances_processed": processed,
		"batch_count": groups.size(),
		"incompatible": incompatible,
		"incompatible_roots": keep_original.size(),
		"instances_by_asset": instances_by_asset,
		"node_count": node_count,
		"cell_size_m": DEFAULT_CELL_SIZE_M,
		"groundcover_cell_size_m": GRASS_CELL_SIZE_M,
	}


func _await_process_frame() -> void:
	var tree := Engine.get_main_loop() as SceneTree
	await tree.process_frame


func await_process_frame() -> void:
	await _await_process_frame()


func _material_signature(source: MeshInstance3D) -> String:
	var pieces: PackedStringArray = []
	for surface in range(source.mesh.get_surface_count()):
		var material: Material = source.material_override
		if material == null:
			material = source.get_surface_override_material(surface)
		if material == null:
			material = source.mesh.surface_get_material(surface)
		pieces.append(str(material.get_instance_id()) if material != null else "none")
	return ",".join(pieces)


func _managed_roots(root: Node) -> Array[Node3D]:
	var result: Array[Node3D] = []
	for candidate in root.find_children("*", "Node3D", true, false):
		if not candidate.get_meta("vegetation_painter_managed", false):
			continue
		var parent := candidate.get_parent()
		if parent != null and parent.get_meta("vegetation_painter_managed", false):
			continue
		result.append(candidate as Node3D)
	return result


func _collect_meshes(node: Node, result: Array[MeshInstance3D]) -> void:
	if node is MeshInstance3D and node.mesh != null:
		result.append(node as MeshInstance3D)
	for child in node.get_children():
		_collect_meshes(child, result)


func _mesh_with_overrides(source: MeshInstance3D) -> Mesh:
	var has_override := source.material_override != null
	for surface in range(source.mesh.get_surface_count()):
		if source.get_surface_override_material(surface) != null:
			has_override = true
	if not has_override:
		return source.mesh
	if not source.mesh is ArrayMesh:
		return null
	var duplicate := source.mesh.duplicate(true) as ArrayMesh
	if duplicate == null:
		return null
	for surface in range(duplicate.get_surface_count()):
		var material := source.material_override
		if material == null:
			material = source.get_surface_override_material(surface)
		if material != null:
			duplicate.surface_set_material(surface, material)
	return duplicate


func _transform_aabb_corners(local_aabb: AABB, transform: Transform3D) -> AABB:
	var minimum := Vector3(INF, INF, INF)
	var maximum := Vector3(-INF, -INF, -INF)
	for corner_index in range(8):
		var corner := local_aabb.position + Vector3(
			local_aabb.size.x if corner_index & 1 else 0.0,
			local_aabb.size.y if corner_index & 2 else 0.0,
			local_aabb.size.z if corner_index & 4 else 0.0
		)
		var point := transform * corner
		minimum = minimum.min(point)
		maximum = maximum.max(point)
	return AABB(minimum, maximum - minimum)


func _infer_asset_path(instance: Node) -> String:
	if instance.scene_file_path.begins_with("res://"):
		return instance.scene_file_path
	return "unknown://" + instance.name.get_basename()


func _is_groundcover(path: String) -> bool:
	return path.contains("/grass/") or path.contains("/flowers/")


func _requires_individual_tree_lod(path: String) -> bool:
	return path.contains("/trees/") or path.contains("/bushes/")


func _count_nodes(node: Node) -> int:
	var count := 1
	for child in node.get_children():
		count += _count_nodes(child)
	return count
