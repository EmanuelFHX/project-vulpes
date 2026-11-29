extends SceneTree

const BASE_SCENE := "res://scenes/WorldGeography3D.tscn"
const BASELINE := "res://../docs/assets/rap-world-005-vegetation-baseline.json"

var _terrain: Node
var _tree_points: Array[Vector2] = []


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var base := (load(BASE_SCENE) as PackedScene).instantiate() as Node3D
	root.add_child(base)
	await process_frame
	_terrain = base.get_node("Terrain/TerrainMesh")
	var file := FileAccess.open(BASELINE, FileAccess.READ)
	assert(file != null, "Vegetation baseline must be readable")
	var parsed: Dictionary = JSON.parse_string(file.get_as_text())
	for item_value in parsed["instances"]:
		var item: Dictionary = item_value
		if not String(item["scene"]).contains("/trees/"):
			continue
		var values := String(item["transform"]).trim_prefix("Transform3D(").trim_suffix(")").split(",")
		_tree_points.append(Vector2(float(values[9]), float(values[11])))
	var regions := {
		"burrow_west": Rect2i(-122, -4, 72, 88),
		"burrow_southwest": Rect2i(-100, 70, 90, 52),
		"log_west": Rect2i(-122, 0, 72, 112),
		"log_south": Rect2i(-25, 72, 80, 48),
		"shelter_foothill": Rect2i(-55, -112, 115, 70),
		"shelter_east": Rect2i(88, -20, 32, 84),
	}
	for region_name in regions:
		var region: Rect2i = regions[region_name]
		var candidates: Array[Dictionary] = []
		for x in range(region.position.x, region.end.x, 2):
			for z in range(region.position.y, region.end.y, 2):
				var point := Vector2(float(x), float(z))
				if not _valid_land(point):
					continue
				var nearest_tree := 999.0
				for tree_point in _tree_points:
					nearest_tree = minf(nearest_tree, point.distance_to(tree_point))
				var roughness := _height_range(point, 3.0)
				candidates.append({"score": roughness + maxf(0.0, 5.0 - nearest_tree) * 0.04, "roughness": roughness, "clearance": nearest_tree, "x": x, "z": z})
		candidates.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["score"]) < float(b["score"]))
		var top: Array[String] = []
		for i in range(mini(5, candidates.size())):
			var candidate: Dictionary = candidates[i]
			top.append("(%d,%d) range=%.2fm tree=%.1fm" % [candidate["x"], candidate["z"], candidate["roughness"], candidate["clearance"]])
		print("RAP-WORLD-005 SITE | %s | %s" % [region_name, "; ".join(top)])
	var reserve_candidates: Array[Dictionary] = []
	for x in range(-96, -70, 1):
		for z in range(-91, -65, 1):
			var point := Vector2(float(x), float(z))
			if point.distance_to(Vector2(-83.0, -78.0)) > 13.0:
				continue
			var clearance := 999.0
			for tree_point in _tree_points:
				clearance = minf(clearance, point.distance_to(tree_point))
			var roughness := _height_range(point, 4.0)
			reserve_candidates.append({"score": roughness + maxf(0.0, 5.0 - clearance) * 0.2, "roughness": roughness, "clearance": clearance, "x": x, "z": z})
	reserve_candidates.sort_custom(func(a: Dictionary, b: Dictionary) -> bool: return float(a["score"]) < float(b["score"]))
	var reserve_top: Array[String] = []
	for i in range(mini(8, reserve_candidates.size())):
		var candidate: Dictionary = reserve_candidates[i]
		reserve_top.append("(%d,%d) range=%.2fm tree=%.1fm" % [candidate["x"], candidate["z"], candidate["roughness"], candidate["clearance"]])
	var cave := Vector2(-83.0, -78.0)
	print("RAP-WORLD-005 CAVE RESERVE | center=%.2f range=%.2fm downhill=%s | sites=%s" % [float(_terrain.call("height_at", cave.x, cave.y)), _height_range(cave, 4.0), str(_downhill(cave)), "; ".join(reserve_top)])
	quit(0)


func _height_range(point: Vector2, radius: float) -> float:
	var minimum := INF
	var maximum := -INF
	for offset in [Vector2.ZERO, Vector2(radius, 0.0), Vector2(-radius, 0.0), Vector2(0.0, radius), Vector2(0.0, -radius), Vector2(radius, radius), Vector2(-radius, radius), Vector2(radius, -radius), Vector2(-radius, -radius)]:
		var height := float(_terrain.call("height_at", point.x + offset.x, point.y + offset.y))
		minimum = minf(minimum, height)
		maximum = maxf(maximum, height)
	return maximum - minimum


func _downhill(point: Vector2) -> Vector2:
	var dx := float(_terrain.call("height_at", point.x + 4.0, point.y)) - float(_terrain.call("height_at", point.x - 4.0, point.y))
	var dz := float(_terrain.call("height_at", point.x, point.y + 4.0)) - float(_terrain.call("height_at", point.x, point.y - 4.0))
	return Vector2(-dx, -dz).normalized()


func _valid_land(point: Vector2) -> bool:
	if absf(point.x) > 119.0 or absf(point.y) > 119.0:
		return false
	if point.length() < 43.0 or point.distance_to(Vector2(-83.0, -78.0)) < 23.0:
		return false
	if Vector2((point.x - 78.0) / 29.0, (point.y - 88.0) / 23.0).length() < 1.25:
		return false
	return bool(_terrain.call("is_walkable_at", point.x, point.y, 45.0))
