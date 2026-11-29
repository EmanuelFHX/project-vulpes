extends SceneTree

const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const OPTIMIZED_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var authored := (load(AUTHOR_SCENE) as PackedScene).instantiate() as Node3D
	var optimized := (load(OPTIMIZED_SCENE) as PackedScene).instantiate() as Node3D
	root.add_child(authored)
	root.add_child(optimized)
	await process_frame
	var expected: Dictionary = {}
	var managed_count := 0
	var unsupported := 0
	for instance in authored.find_children("*", "Node3D", true, false):
		if not instance.get_meta("vegetation_painter_managed", false):
			continue
		var parent := instance.get_parent()
		if parent != null and parent.get_meta("vegetation_painter_managed", false):
			continue
		managed_count += 1
		var asset := String(instance.get_meta("vegetation_asset_path", instance.scene_file_path))
		var meshes: Array[MeshInstance3D] = []
		_collect_meshes(instance, meshes)
		if meshes.is_empty():
			unsupported += 1
		for mesh_node in meshes:
			var key := asset + "|" + str(instance.get_path_to(mesh_node))
			if not expected.has(key):
				expected[key] = []
			expected[key].append(authored.global_transform.affine_inverse() * mesh_node.global_transform)
	var actual: Dictionary = {}
	var generated := optimized.get_node_or_null("VegetationMultiMeshBatches")
	assert(generated != null, "Optimized scene has batch root")
	assert(String(generated.get_meta("source_sha256", "")) == FileAccess.get_sha256(ProjectSettings.globalize_path(AUTHOR_SCENE)),
		"Bake records the current author-scene digest")
	for node in generated.get_children():
		assert(node is MultiMeshInstance3D and node.multimesh != null, "All batches are valid MultiMesh instances")
		var key := String(node.get_meta("asset_path")) + "|" + String(node.get_meta("mesh_path"))
		if not actual.has(key):
			actual[key] = []
		for i in range(node.multimesh.instance_count):
			actual[key].append(node.multimesh.get_instance_transform(i))
	var expected_instances := 0
	var actual_instances := 0
	for key in expected:
		var wanted: Array = expected[key]
		var found: Array = actual.get(key, [])
		expected_instances += wanted.size()
		actual_instances += found.size()
		assert(wanted.size() == found.size(), "Mesh instance count mismatch: " + key)
		var used := {}
		for transform in wanted:
			var match_index := -1
			for i in range(found.size()):
				if used.has(i):
					continue
				if _transform_close(transform, found[i]):
					match_index = i
					break
			if match_index < 0:
				print("RAP-WORLD-004D TRANSFORM_MISMATCH | key=%s wanted=%s found_first=%s" % [key, str(transform), str(found[0]) if not found.is_empty() else "empty"])
			assert(match_index >= 0, "Transform mismatch: " + key)
			used[match_index] = true
	assert(expected.size() == actual.size(), "No optimized mesh groups may be missing or extra")
	assert(managed_count == int(generated.get_meta("instance_count")), "Managed source roots preserved by count")
	assert(authored.get_node("WorldGeography3D/BirchTree_1") != null, "Manually placed tree remains in source scene")
	assert(optimized.get_node("WorldGeography3D/BirchTree_1") != null, "Manually placed tree remains in optimized scene")
	assert(actual_instances == expected_instances, "Every render mesh transform is represented exactly once")
	print("RAP-WORLD-004D INTEGRITY | managed_roots=%d mesh_instances=%d batches=%d unsupported_roots=%d source_nodes=%d optimized_nodes=%d" % [managed_count, expected_instances, generated.get_child_count(), unsupported, _count_nodes(authored), _count_nodes(optimized)])
	optimized.free()
	authored.free()
	quit(0)

func _collect_meshes(node: Node, result: Array[MeshInstance3D]) -> void:
	if node is MeshInstance3D and node.mesh != null:
		result.append(node)
	for child in node.get_children():
		_collect_meshes(child, result)

func _transform_close(a: Transform3D, b: Transform3D) -> bool:
	return a.origin.distance_to(b.origin) < 0.0001 and a.basis.x.distance_to(b.basis.x) < 0.0001 and a.basis.y.distance_to(b.basis.y) < 0.0001 and a.basis.z.distance_to(b.basis.z) < 0.0001

func _count_nodes(node: Node) -> int:
	var count := 1
	for child in node.get_children():
		count += _count_nodes(child)
	return count
