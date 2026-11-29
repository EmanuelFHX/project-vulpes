extends Node3D

const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const OPTIMIZED_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const REPORT_PATH := "res://../docs/assets/rap-world-006a1/optimized-aabb-audit.json"


func _ready() -> void:
	call_deferred("_rebake_and_audit")


func _rebake_and_audit() -> void:
	var baker_script := load("res://addons/vegetation_painter/vegetation_multimesh_baker.gd")
	var result: Dictionary = await baker_script.new().bake_scene(AUTHOR_SCENE, OPTIMIZED_SCENE)
	if not result.get("ok", false):
		push_error("Full-world rebake failed: %s" % JSON.stringify(result))
		get_tree().quit(1)
		return
	var packed := ResourceLoader.load(OPTIMIZED_SCENE, "PackedScene", ResourceLoader.CACHE_MODE_REPLACE) as PackedScene
	if packed == null:
		push_error("Could not reload optimized world after rebake")
		get_tree().quit(1)
		return
	var world := packed.instantiate() as Node3D
	add_child(world)
	await get_tree().process_frame
	var audit := _audit_world(world)
	audit["bake_report"] = result
	audit["renderer"] = ProjectSettings.get_setting("rendering/renderer/rendering_method")
	var file := FileAccess.open(REPORT_PATH, FileAccess.WRITE)
	if file != null:
		file.store_string(JSON.stringify(audit, "\t"))
	print("MULTIMESH AABB REBAKE AUDIT | ", JSON.stringify(audit))
	if int(audit.get("bounds_mismatch_count", -1)) != 0:
		push_error("One or more MultiMesh bounds do not match transformed mesh bounds")
		get_tree().quit(1)
		return
	get_tree().quit()


func _audit_world(world: Node3D) -> Dictionary:
	var generated := world.get_node_or_null("VegetationMultiMeshBatches")
	var batch_count := 0
	var total_instances := 0
	var mismatches: Array[Dictionary] = []
	var maximum_extent := Vector3.ZERO
	var maximum_error := 0.0
	if generated == null:
		return {"error": "generated batches node missing", "bounds_mismatch_count": -1}
	for candidate in generated.get_children():
		if not candidate is MultiMeshInstance3D:
			continue
		var batch := candidate as MultiMeshInstance3D
		var multimesh := batch.multimesh
		if multimesh == null or multimesh.mesh == null:
			continue
		batch_count += 1
		total_instances += multimesh.instance_count
		var expected := _expected_aabb(multimesh)
		var actual := multimesh.custom_aabb
		var error := _aabb_error(expected, actual)
		maximum_error = maxf(maximum_error, error)
		maximum_extent = maximum_extent.max(actual.size)
		if error > 0.01:
			mismatches.append({
				"batch": batch.name,
				"asset_path": batch.get_meta("asset_path", ""),
				"cell": batch.get_meta("cell", Vector2i.ZERO),
				"instances": multimesh.instance_count,
				"actual": _aabb_report(actual),
				"expected": _aabb_report(expected),
				"error": error,
			})
	return {
		"batch_count": batch_count,
		"multimesh_instance_count": total_instances,
		"maximum_batch_aabb_extent": maximum_extent,
		"maximum_aabb_error_m": maximum_error,
		"bounds_mismatch_count": mismatches.size(),
		"mismatches": mismatches,
	}


func _expected_aabb(multimesh: MultiMesh) -> AABB:
	var mesh_aabb := multimesh.mesh.get_aabb()
	var minimum := Vector3(INF, INF, INF)
	var maximum := Vector3(-INF, -INF, -INF)
	for instance_index in range(multimesh.instance_count):
		var transform := multimesh.get_instance_transform(instance_index)
		for corner_index in range(8):
			var corner := mesh_aabb.position + Vector3(
				mesh_aabb.size.x if corner_index & 1 else 0.0,
				mesh_aabb.size.y if corner_index & 2 else 0.0,
				mesh_aabb.size.z if corner_index & 4 else 0.0
			)
			var point := transform * corner
			minimum = minimum.min(point)
			maximum = maximum.max(point)
	return AABB(minimum, maximum - minimum).grow(1.0)


func _aabb_error(first: AABB, second: AABB) -> float:
	var position_delta := (first.position - second.position).abs()
	var size_delta := (first.size - second.size).abs()
	return maxf(
		maxf(maxf(position_delta.x, position_delta.y), position_delta.z),
		maxf(maxf(size_delta.x, size_delta.y), size_delta.z)
	)


func _aabb_report(value: AABB) -> Dictionary:
	return {"position": value.position, "size": value.size}
