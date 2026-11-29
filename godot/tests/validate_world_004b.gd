extends SceneTree

const SCENE_PATH := "res://scenes/WorldGeography3DDecorated.tscn"

var _generated: Array[Node3D] = []
var _managed: Array[Node3D] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load(SCENE_PATH) as PackedScene
	assert(packed != null, "Decorated world scene must load")
	var world := packed.instantiate() as Node3D
	assert(world != null, "Decorated world root must be Node3D")
	root.add_child(world)
	await process_frame
	await physics_frame
	var base := world.get_node_or_null("WorldGeography3D")
	assert(base != null, "Decorated scene must instance the original base geography")
	assert(base.get_node_or_null("BirchTree_1") != null,
		"Original manually placed BirchTree_1 must remain in the base scene")
	var terrain := base.get_node("Terrain/TerrainMesh") as Node3D
	assert(terrain != null and terrain.has_method("height_at"), "Original terrain query API must remain available")
	var composition := world.get_node_or_null("ForestCompositionRAP004B")
	assert(composition != null, "Managed forest composition group must exist")
	assert(composition.get_meta("seed", -1) == 40804, "Composition seed must be recorded")
	_walk(world)
	assert(_managed.size() >= 150, "Expected a composed world with managed natural elements")
	var trees := 0
	var shrubs := 0
	var groundcover := 0
	var rocks_and_logs := 0
	var cave := base.get_node("NaturalStructures/CaveEntranceReserve") as Node3D
	for item in _managed:
		var position := terrain.to_local(item.global_position)
		if absf(position.x) > 124.5 or absf(position.z) > 124.5:
			print("RAP-WORLD-004B INVALID_EDGE | %s pos=%s" % [item.name, str(position)])
			quit(1)
			return
		assert(absf(position.x) <= 124.5 and absf(position.z) <= 124.5, "Managed item must remain within the 250 m world boundary")
		assert(absf(position.y - float(terrain.call("height_at", position.x, position.z))) < 0.03,
			"Managed item must align to terrain height: " + item.name)
		if item.get_meta("rap_world_004b_generated", false):
			assert(bool(terrain.call("is_walkable_at", position.x, position.z, 38.0)),
				"Original generated plants must respect terrain slope/water walkability: " + item.name)
			assert(Vector2(position.x, position.z).length() >= 39.5, "Original generated plants must preserve clearing")
			var cave_local := terrain.to_local(cave.global_position)
			assert(Vector2(position.x - cave_local.x, position.z - cave_local.z).length() >= 22.0, "Original generated plants must preserve cave reserve")
			var river_gap := float(terrain.call("river_half_width_at", position.z)) + 3.0
			assert(absf(position.x - float(terrain.call("river_center_x", position.z))) > river_gap,
				"Original generated plants must preserve river corridor")
		var asset_path := String(item.get_meta("vegetation_asset_path", ""))
		if asset_path.is_empty():
			asset_path = item.scene_file_path
		if asset_path.contains("/trees/"):
			trees += 1
		elif asset_path.contains("/bushes/"):
			shrubs += 1
		elif asset_path.contains("/grass/") or asset_path.contains("/flowers/"):
			groundcover += 1
		elif asset_path.contains("/rocks/") or asset_path.contains("/logs/"):
			rocks_and_logs += 1
		if item.get_meta("rap_world_004b_generated", false):
			assert(item.has_meta("forest_zone"), "Original generated items retain their zone metadata")
	assert(trees >= 70, "Canopy needs a legible forest structure")
	assert(shrubs > 0 and groundcover > 0 and rocks_and_logs > 0, "All composition layers must be represented")
	assert(base.get_node("Water/WaterPreview3D/RiverSurface") != null, "Original river surface must remain")
	assert(base.get_node("Water/WaterPreview3D/LakeSurface") != null, "Original lake surface must remain")
	assert(base.get_node("Terrain/TerrainCollision/CollisionShape3D") != null, "Original terrain collision must remain")
	print("RAP-WORLD-004B COMPAT PASS | painter_managed=%d original_generator_marked=%d trees=%d shrubs=%d groundcover=%d details=%d preserved_manual_tree=%d" % [
		_managed.size(), _generated.size(), trees, shrubs, groundcover, rocks_and_logs, 1
	])
	quit(0)


func _walk(node: Node) -> void:
	for child in node.get_children():
		if child is Node3D and child.get_meta("vegetation_painter_managed", false):
			var parent := child.get_parent()
			if parent == null or not parent.get_meta("vegetation_painter_managed", false):
				_managed.append(child as Node3D)
		if child is Node3D and child.get_meta("rap_world_004b_generated", false):
			_generated.append(child as Node3D)
		_walk(child)
