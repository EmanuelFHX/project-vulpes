extends SceneTree

const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const BASELINE := "res://../docs/assets/rap-world-005-vegetation-baseline.json"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var file := FileAccess.open(BASELINE, FileAccess.READ)
	assert(file != null, "Pre-change vegetation baseline opens")
	var baseline: Dictionary = JSON.parse_string(file.get_as_text())
	var remaining: Dictionary = {}
	for item_value in baseline["instances"]:
		var item: Dictionary = item_value
		var scene_path := String(item["scene"])
		if not remaining.has(scene_path):
			remaining[scene_path] = []
		remaining[scene_path].append(_values(String(item["transform"])))
	var world := (load(AUTHOR_SCENE) as PackedScene).instantiate() as Node3D
	root.add_child(world)
	await process_frame
	var checked := 0
	var extras: Array[String] = []
	for item in world.find_children("*", "Node3D", true, false):
		if not item.get_meta("vegetation_painter_managed", false):
			continue
		var parent := item.get_parent()
		if parent != null and parent.get_meta("vegetation_painter_managed", false):
			continue
		checked += 1
		var scene_path := String(item.get_meta("vegetation_asset_path", item.scene_file_path))
		var candidates: Array = remaining.get(scene_path, [])
		var actual := _transform_values(world.global_transform.affine_inverse() * item.global_transform)
		var found := -1
		for index in candidates.size():
			if _same_position_rotation(actual, candidates[index]):
				found = index
				break
		if found >= 0:
			candidates.remove_at(found)
		else:
			extras.append("%s | %s | %s" % [item.name, scene_path, str(item.global_position)])
	var missing: Array[String] = []
	for scene_path in remaining:
		for transform in remaining[scene_path]:
			missing.append("%s | %s" % [scene_path, str(transform)])
	print("RAP-WORLD-005C VEGETATION PRESERVATION | baseline=%d current=%d missing_or_changed=%d preexisting_extras=%d" % [baseline["managed_instance_count"], checked, missing.size(), extras.size()])
	for i in mini(extras.size(), 4):
		print("RAP-WORLD-005C PREEXISTING EXTRA | " + extras[i])
	assert(missing.is_empty(), "Every baseline vegetation model and transform remains unchanged")
	assert(checked == int(baseline["managed_instance_count"]) + 1, "Only the one pre-existing extra log beyond the baseline remains")
	assert(extras.size() == 1 and extras[0].begins_with("woodlog_699025 | "), "The sole extra managed log predates this map replacement and is preserved")
	quit(0)

func _values(value: String) -> PackedFloat64Array:
	var body := value.trim_prefix("Transform3D(").trim_suffix(")")
	var result := PackedFloat64Array()
	for piece in body.split(","):
		result.append(float(piece.strip_edges()))
	return result

func _transform_values(value: Transform3D) -> PackedFloat64Array:
	return PackedFloat64Array([
		value.basis.x.x, value.basis.y.x, value.basis.z.x,
		value.basis.x.y, value.basis.y.y, value.basis.z.y,
		value.basis.x.z, value.basis.y.z, value.basis.z.z,
		value.origin.x, value.origin.y, value.origin.z,
	])

func _same_position_rotation(a: PackedFloat64Array, b: PackedFloat64Array) -> bool:
	if a.size() != b.size():
		return false
	for index in range(9, 12):
		if absf(a[index] - b[index]) > 0.0001:
			return false
	var old_columns := [Vector3(a[0], a[3], a[6]), Vector3(a[1], a[4], a[7]), Vector3(a[2], a[5], a[8])]
	var new_columns := [Vector3(b[0], b[3], b[6]), Vector3(b[1], b[4], b[7]), Vector3(b[2], b[5], b[8])]
	for index in range(3):
		if old_columns[index].normalized().distance_to(new_columns[index].normalized()) > 0.0001:
			return false
	return true
