extends SceneTree

const SCENE := preload("res://scenes/SimulationWorld3D.tscn")
const IDS := ["rock-01", "rock-02", "fallen-log-01", "fallen-log-02", "tree-01", "tree-02"]

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var world := SCENE.instantiate() as Node3D
	root.add_child(world)
	for _frame in 45:
		await process_frame
	var visuals := world.get_node("EcosystemVisuals")
	assert(bool(visuals.get("_valid")), "Cena original não validou as seis associações")
	var pending := {}
	for id in IDS:
		var entity: Dictionary = visuals.get("entities_by_id")[id]
		pending[id] = {"asset": entity.visual_reference.asset_path, "position": _vector(entity.position)}
	var batches := world.find_child("VegetationMultiMeshBatches", true, false)
	assert(batches != null)
	var originals: Array[Dictionary] = []
	for node in batches.get_children():
		if node is MultiMeshInstance3D and node.multimesh != null:
			var batch := node as MultiMeshInstance3D
			var original: PackedFloat32Array = batch.multimesh.buffer
			originals.append({"node": batch, "buffer": original})
			var stride := _stride(batch)
			var reordered := PackedFloat32Array()
			reordered.resize(original.size())
			for source_index in range(batch.multimesh.instance_count):
				var target_index := batch.multimesh.instance_count - source_index - 1
				for component in range(stride):
					reordered[target_index * stride + component] = original[source_index * stride + component]
			batch.multimesh.buffer = reordered
	assert(bool(visuals.call("_resolve_multimesh", world, pending)), "Reordenação temporária invalidou associação estável")
	print("BAKE_REORDER: seis associações permaneceram resolvíveis após reversão da ordem MultiMesh")

	_restore(originals)
	var target_id: String = IDS[0]
	var target: Dictionary = pending[target_id]
	var found := _find_instance(world, batches, str(target.asset), target.position)
	assert(not found.is_empty(), "Instância original não localizada para teste descartável")
	var target_batch := found.batch as MultiMeshInstance3D
	var moved: PackedFloat32Array = target_batch.multimesh.buffer
	var moved_offset := int(found.index) * _stride(target_batch)
	moved[moved_offset + 3] += 30.0
	target_batch.multimesh.buffer = moved
	visuals.get("references_by_id").clear()
	assert(not bool(visuals.call("_resolve_multimesh", world, pending)), "Instância deslocada foi associada silenciosamente")
	print("BAKE_MOVE: instância deslocada foi rejeitada")

	_restore(originals)
	found = _find_instance(world, batches, str(target.asset), target.position)
	target_batch = found.batch as MultiMeshInstance3D
	var duplicate_index := _other_instance_index(target_batch, int(found.index))
	assert(duplicate_index >= 0, "Lote sem instância alternativa para caso duplicado")
	var duplicate: PackedFloat32Array = target_batch.multimesh.buffer
	var duplicate_offset := duplicate_index * _stride(target_batch)
	var target_local: Vector3 = target_batch.global_transform.affine_inverse() * world.global_transform * (target.position as Vector3)
	duplicate[duplicate_offset + 3] = target_local.x
	duplicate[duplicate_offset + 7] = target_local.y
	duplicate[duplicate_offset + 11] = target_local.z
	target_batch.multimesh.buffer = duplicate
	visuals.get("references_by_id").clear()
	assert(not bool(visuals.call("_resolve_multimesh", world, pending)), "Duplicidade foi resolvida silenciosamente")
	print("BAKE_DUPLICATE: transform duplicado foi rejeitado como ambíguo")
	_restore(originals)

	var removed: PackedFloat32Array = target_batch.multimesh.buffer
	var removed_offset := int(found.index) * _stride(target_batch)
	removed[removed_offset + 3] += 30.0
	target_batch.multimesh.buffer = removed
	visuals.get("references_by_id").clear()
	assert(not bool(visuals.call("_resolve_multimesh", world, pending)), "Instância removida foi associada silenciosamente")
	print("BAKE_REMOVE: instância ausente foi rejeitada")
	_restore(originals)
	world.queue_free()
	await process_frame
	print("RAP-WORLD-009E.2: validação em cópia de cena/memória concluída; nenhuma cena ou bake foi salvo")
	quit(0)

func _stride(batch: MultiMeshInstance3D) -> int:
	return 12 + (4 if batch.multimesh.use_colors else 0) + (4 if batch.multimesh.use_custom_data else 0)

func _restore(originals: Array[Dictionary]) -> void:
	for item in originals:
		(item.node as MultiMeshInstance3D).multimesh.buffer = item.buffer

func _vector(value: Dictionary) -> Vector3:
	return Vector3(float(value.x), float(value.y), float(value.z))

func _find_instance(world: Node3D, batches: Node, asset: String, target: Vector3) -> Dictionary:
	for node in batches.get_children():
		if not node is MultiMeshInstance3D or str(node.get_meta("asset_path", "")) != asset:
			continue
		var batch := node as MultiMeshInstance3D
		var buffer: PackedFloat32Array = batch.multimesh.buffer
		for index in range(batch.multimesh.instance_count):
			var offset := index * _stride(batch)
			var local := Transform3D(Basis.IDENTITY, Vector3(buffer[offset + 3], buffer[offset + 7], buffer[offset + 11]))
			var global: Transform3D = world.global_transform.affine_inverse() * batch.global_transform * local
			if global.origin.is_equal_approx(target):
				return {"batch": batch, "index": index}
	return {}

func _other_instance_index(batch: MultiMeshInstance3D, exclude_index: int) -> int:
	for index in range(batch.multimesh.instance_count):
		if index != exclude_index:
			return index
	return -1
