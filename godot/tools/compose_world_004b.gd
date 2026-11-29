extends SceneTree

const BASE_SCENE: String = "res://scenes/WorldGeography3D.tscn"
const OUTPUT_SCENE: String = "res://scenes/WorldGeography3DDecorated.tscn"
const SEED: int = 40804
const TREE_STEP_M: float = 7.5
const SHRUB_STEP_M: float = 8.5
const GROUND_STEP_M: float = 7.0

const FOREST_ZONES: Array[Dictionary] = [
	{"name": "WestDense", "center": Vector2(-82.0, 12.0), "radii": Vector2(43.0, 64.0), "weight": 0.72},
	{"name": "Southwest", "center": Vector2(-66.0, 83.0), "radii": Vector2(48.0, 39.0), "weight": 0.68},
	{"name": "South", "center": Vector2(12.0, 101.0), "radii": Vector2(42.0, 31.0), "weight": 0.48},
	{"name": "Foothills", "center": Vector2(-34.0, -38.0), "radii": Vector2(43.0, 22.0), "weight": 0.38},
	{"name": "EastRidge", "center": Vector2(105.0, 16.0), "radii": Vector2(17.0, 43.0), "weight": 0.32},
	{"name": "CaveShoulder", "center": Vector2(-101.0, -67.0), "radii": Vector2(23.0, 28.0), "weight": 0.30},
]

const PINE_SCENES: Array[String] = [
	"res://scenes/natures/library/trees/pinetree_1.tscn",
	"res://scenes/natures/library/trees/pinetree_2.tscn",
	"res://scenes/natures/library/trees/pinetree_3.tscn",
	"res://scenes/natures/library/trees/pinetree_4.tscn",
	"res://scenes/natures/library/trees/pinetree_5.tscn",
]
const BROADLEAF_SCENES: Array[String] = [
	"res://scenes/natures/library/trees/commontree_1.tscn",
	"res://scenes/natures/library/trees/commontree_3.tscn",
	"res://scenes/natures/library/trees/birchtree_2.tscn",
	"res://scenes/natures/library/trees/birchtree_4.tscn",
]
const SHRUB_SCENES: Array[String] = [
	"res://scenes/natures/library/bushes/bush_1.tscn",
	"res://scenes/natures/library/bushes/bush_2.tscn",
	"res://scenes/natures/library/bushes/bushberries_1.tscn",
	"res://scenes/natures/library/bushes/bushberries_2.tscn",
]
const GROUND_SCENES: Array[String] = [
	"res://scenes/natures/library/grass/grass_short.tscn",
	"res://scenes/natures/library/grass/grass.tscn",
	"res://scenes/natures/library/grass/grass_2.tscn",
	"res://scenes/natures/library/grass/plant_1.tscn",
	"res://scenes/natures/library/grass/plant_3.tscn",
	"res://scenes/natures/library/grass/plant_5.tscn",
]
const ROCK_SCENES: Array[String] = [
	"res://scenes/natures/library/rocks/rock_1.tscn",
	"res://scenes/natures/library/rocks/rock_3.tscn",
	"res://scenes/natures/library/rocks/rock_moss_2.tscn",
	"res://scenes/natures/library/rocks/rock_moss_5.tscn",
]
const LOG_SCENES: Array[String] = [
	"res://scenes/natures/library/logs/woodlog.tscn",
	"res://scenes/natures/library/logs/woodlog_moss.tscn",
	"res://scenes/natures/library/logs/treestump_moss.tscn",
]

var _rng := RandomNumberGenerator.new()
var _scene_cache: Dictionary[String, PackedScene] = {}
var _scale_cache: Dictionary[String, Vector2] = {}
var _instance_serial: int = 0
var _counts: Dictionary[String, int] = {}
var _decorated_root: Node3D


func _initialize() -> void:
	call_deferred("_build")


func _build() -> void:
	if FileAccess.file_exists(OUTPUT_SCENE):
		push_error("Decorated scene already exists; refusing to overwrite hand edits: " + OUTPUT_SCENE)
		quit(1)
		return
	_rng.seed = SEED
	var base_packed := load(BASE_SCENE) as PackedScene
	if base_packed == null:
		push_error("Could not load base geography scene.")
		quit(1)
		return
	var decorated := Node3D.new()
	decorated.name = "WorldGeography3DDecorated"
	_decorated_root = decorated
	var world_base := base_packed.instantiate() as Node3D
	if world_base == null:
		push_error("Base geography root is not a Node3D.")
		quit(1)
		return
	world_base.name = "WorldGeography3D"
	decorated.add_child(world_base)
	world_base.owner = decorated
	root.add_child(decorated)
	await process_frame
	await process_frame
	var terrain := world_base.get_node_or_null("Terrain/TerrainMesh") as Node3D
	if terrain == null or not world_base.has_node("Vegetation") or not terrain.has_method("height_at"):
		push_error("Base scene does not expose Terrain/TerrainMesh and Vegetation.")
		quit(1)
		return
	var composition := _new_group("ForestCompositionRAP004B", decorated)
	composition.set_meta("composition_id", "RAP-WORLD-004B")
	composition.set_meta("seed", SEED)
	var canopy := _new_group("Canopy", composition)
	var understory := _new_group("Understory", composition)
	var details := _new_group("NaturalDetails", composition)
	var canopy_zones: Dictionary[String, Node3D] = {}
	for zone_data in FOREST_ZONES:
		var zone_name: String = zone_data["name"]
		canopy_zones[zone_name] = _new_group(zone_name, canopy)
	var shrub_group := _new_group("ShrubsAndBerries", understory)
	var ground_group := _new_group("Groundcover", understory)
	var rock_group := _new_group("Rocks", details)
	var log_group := _new_group("LogsAndStumps", details)

	_generate_canopy(terrain, canopy_zones)
	_generate_understory(terrain, shrub_group, ground_group)
	_generate_details(terrain, rock_group, log_group)

	if _count_tree_instances(composition) < 70:
		push_error("Composition yielded too few canopy trees; refusing to save an incomplete scene.")
		quit(1)
		return
	var packed := PackedScene.new()
	var pack_error := packed.pack(decorated)
	if pack_error != OK:
		push_error("PackedScene.pack failed: %s" % error_string(pack_error))
		quit(1)
		return
	var save_error := ResourceSaver.save(packed, OUTPUT_SCENE)
	if save_error != OK:
		push_error("Could not save decorated scene: %s" % error_string(save_error))
		quit(1)
		return
	print("RAP-WORLD-004B composition saved: ", OUTPUT_SCENE)
	print("Seed: ", SEED, " | counts: ", JSON.stringify(_counts))
	print("Manual and prior painter instances from the base scene were retained.")
	quit(0)


func _new_group(node_name: String, parent: Node) -> Node3D:
	var group := Node3D.new()
	group.name = node_name
	parent.add_child(group)
	group.owner = _decorated_root
	return group


func _forest_weight(x: float, z: float) -> float:
	var point := Vector2(x, z)
	var weight: float = 0.0
	for zone_data in FOREST_ZONES:
		var center: Vector2 = zone_data["center"]
		var radii: Vector2 = zone_data["radii"]
		var distance := Vector2((x - center.x) / radii.x, (z - center.y) / radii.y).length()
		if distance < 1.0:
			var zone_weight: float = float(zone_data["weight"]) * (1.0 - smoothstep(0.35, 1.0, distance))
			if zone_weight > weight:
				weight = zone_weight
	if point.length() < 42.0:
		return 0.0
	if Vector2(x + 83.0, z + 78.0).length() < 23.0:
		weight = minf(weight, 0.08)
	var river_distance := absf(x - float(_current_terrain.call("river_center_x", z)))
	var river_clearance := float(_current_terrain.call("river_half_width_at", z)) + 7.0
	if river_distance < river_clearance:
		weight *= 0.16
	# Keep a readable approach and a view corridor from the clearing toward the lake.
	if _distance_to_segment(point, Vector2(8.0, 34.0), Vector2(78.0, 82.0)) < 8.5:
		weight *= 0.22
	return weight


var _current_terrain: Node3D


func _generate_canopy(terrain: Node3D, zone_groups: Dictionary[String, Node3D]) -> void:
	_current_terrain = terrain
	var row_step: float = TREE_STEP_M * 0.8660254
	var row_index: int = 0
	for z_index in range(2, 33):
		var base_z := -119.0 + float(z_index) * row_step
		var stagger := fmod(float(row_index), 2.0) * TREE_STEP_M * 0.5
		for x_index in range(33):
			var x := -118.0 + float(x_index) * TREE_STEP_M + stagger + _rng.randf_range(-2.6, 2.6)
			var z := base_z + _rng.randf_range(-2.6, 2.6)
			var weight := _forest_weight(x, z)
			if weight < 0.05 or _rng.randf() > weight * 0.91:
				continue
			if not _point_allowed(terrain, x, z, 29.0, 6.0):
				continue
			var zone_name := _closest_forest_zone(x, z)
			var group := zone_groups.get(zone_name) as Node3D
			if group == null:
				continue
			var source_pool: Array[String] = PINE_SCENES
			if _rng.randf() > 0.88:
				source_pool = BROADLEAF_SCENES
			var scene_path := source_pool[_rng.randi_range(0, source_pool.size() - 1)]
			var scale_bounds := _asset_scale_bounds(scene_path)
			var scale_value := _rng.randf_range(maxf(0.84, scale_bounds.x), minf(1.22, scale_bounds.y))
			_add_asset(scene_path, group, Vector3(x, float(terrain.call("height_at", x, z)), z), scale_value, _rng.randf_range(0.0, TAU), zone_name)
		row_index += 1


func _generate_understory(terrain: Node3D, shrub_group: Node3D, ground_group: Node3D) -> void:
	var row_step := SHRUB_STEP_M * 0.8660254
	var row_index := 0
	for z_index in range(2, 32):
		var base_z := -117.0 + float(z_index) * row_step
		var stagger := fmod(float(row_index), 2.0) * SHRUB_STEP_M * 0.5
		for x_index in range(30):
			var x := -117.0 + float(x_index) * SHRUB_STEP_M + stagger + _rng.randf_range(-3.0, 3.0)
			var z := base_z + _rng.randf_range(-3.0, 3.0)
			var weight := _forest_weight(x, z)
			if weight > 0.30 and _rng.randf() < weight * 0.44 and _point_allowed(terrain, x, z, 33.0, 4.0):
				var shrub_path: String = SHRUB_SCENES[_rng.randi_range(0, SHRUB_SCENES.size() - 1)]
				_add_asset(shrub_path, shrub_group, Vector3(x, float(terrain.call("height_at", x, z)), z), _rng.randf_range(0.76, 1.08), _rng.randf_range(0.0, TAU), _closest_forest_zone(x, z))
			if weight > 0.36 and _rng.randf() < weight * 0.18 and _point_allowed(terrain, x, z, 35.0, 3.0):
				var ground_path: String = GROUND_SCENES[_rng.randi_range(0, GROUND_SCENES.size() - 1)]
				_add_asset(ground_path, ground_group, Vector3(x, float(terrain.call("height_at", x, z)), z), _rng.randf_range(0.62, 0.94), _rng.randf_range(0.0, TAU), "Groundcover")
		row_index += 1

	# A sparse ring of small plants softens the clearing edge without filling its center.
	var edge_placed: int = 0
	for attempt in range(200):
		if edge_placed >= 14:
			break
		var angle := _rng.randf_range(0.0, TAU)
		var radius := _rng.randf_range(41.0, 54.0)
		var x := cos(angle) * radius
		var z := sin(angle) * radius
		if _point_allowed(terrain, x, z, 35.0, 3.0):
			var path: String = GROUND_SCENES[_rng.randi_range(0, GROUND_SCENES.size() - 1)]
			_add_asset(path, ground_group, Vector3(x, float(terrain.call("height_at", x, z)), z), _rng.randf_range(0.62, 0.88), _rng.randf_range(0.0, TAU), "ClearingEdge")
			edge_placed += 1


func _generate_details(terrain: Node3D, rock_group: Node3D, log_group: Node3D) -> void:
	var rock_placed: int = 0
	var log_placed: int = 0
	for attempt in range(2600):
		if rock_placed >= 30 and log_placed >= 12:
			break
		var x := _rng.randf_range(-117.0, 117.0)
		var z := _rng.randf_range(-117.0, 117.0)
		var weight := _forest_weight(x, z)
		if weight < 0.16 or not _point_allowed(terrain, x, z, 37.0, 5.0):
			continue
		if rock_placed < 30 and (weight < 0.35 or _rng.randf() < 0.52):
			var rock_path: String = ROCK_SCENES[_rng.randi_range(0, ROCK_SCENES.size() - 1)]
			_add_asset(rock_path, rock_group, Vector3(x, float(terrain.call("height_at", x, z)), z), _rng.randf_range(0.72, 1.12), _rng.randf_range(0.0, TAU), _closest_forest_zone(x, z))
			rock_placed += 1
		elif log_placed < 12 and weight > 0.28 and _rng.randf() < 0.28:
			var log_path: String = LOG_SCENES[_rng.randi_range(0, LOG_SCENES.size() - 1)]
			_add_asset(log_path, log_group, Vector3(x, float(terrain.call("height_at", x, z)), z), _rng.randf_range(0.78, 1.05), _rng.randf_range(0.0, TAU), _closest_forest_zone(x, z))
			log_placed += 1
	_counts["rocks"] = rock_placed
	_counts["logs_and_stumps"] = log_placed


func _point_allowed(terrain: Node3D, x: float, z: float, max_slope: float, water_margin: float) -> bool:
	if absf(x) > 119.0 or absf(z) > 119.0:
		return false
	if not bool(terrain.call("is_walkable_at", x, z, max_slope)):
		return false
	var river_gap := float(terrain.call("river_half_width_at", z)) + water_margin
	if absf(x - float(terrain.call("river_center_x", z))) <= river_gap:
		return false
	var lake_center := Vector2(78.0, 88.0)
	var lake_dist := Vector2((x - lake_center.x) / 29.0, (z - lake_center.y) / 23.0).length()
	if lake_dist <= 1.20:
		return false
	if Vector2(x, z).length() < 39.5:
		return false
	if Vector2(x + 83.0, z + 78.0).length() < 22.0:
		return false
	if _distance_to_segment(Vector2(x, z), Vector2(8.0, 34.0), Vector2(78.0, 82.0)) < 6.0:
		return false
	return true


func _closest_forest_zone(x: float, z: float) -> String:
	var point := Vector2(x, z)
	var best_name: String = "South"
	var best_distance: float = INF
	for zone_data in FOREST_ZONES:
		var center: Vector2 = zone_data["center"]
		var radii: Vector2 = zone_data["radii"]
		var distance := Vector2((x - center.x) / radii.x, (z - center.y) / radii.y).length()
		if distance < best_distance:
			best_distance = distance
			best_name = zone_data["name"]
	return best_name


func _distance_to_segment(point: Vector2, start: Vector2, finish: Vector2) -> float:
	var segment := finish - start
	var denominator := segment.length_squared()
	if denominator <= 0.0001:
		return point.distance_to(start)
	var t := clampf((point - start).dot(segment) / denominator, 0.0, 1.0)
	return point.distance_to(start + segment * t)


func _add_asset(scene_path: String, parent: Node3D, position: Vector3, uniform_scale: float, yaw: float, zone: String) -> void:
	var packed: PackedScene = _scene_cache.get(scene_path)
	if packed == null:
		packed = load(scene_path) as PackedScene
		if packed == null:
			push_error("Missing vegetation scene: " + scene_path)
			return
		_scene_cache[scene_path] = packed
	var instance := packed.instantiate() as Node3D
	if instance == null:
		return
	_instance_serial += 1
	instance.name = "%s_004B_%04d" % [scene_path.get_file().get_basename(), _instance_serial]
	instance.transform = Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3.ONE * uniform_scale), position)
	instance.set_meta("vegetation_painter_managed", true)
	instance.set_meta("rap_world_004b_generated", true)
	instance.set_meta("forest_zone", zone)
	parent.add_child(instance)
	instance.owner = _decorated_root
	var key := scene_path.get_file().get_basename().split("_")[0]
	_counts[key] = int(_counts.get(key, 0)) + 1


func _asset_scale_bounds(scene_path: String) -> Vector2:
	if _scale_cache.has(scene_path):
		return _scale_cache[scene_path]
	var packed: PackedScene = _scene_cache.get(scene_path)
	if packed == null:
		packed = load(scene_path) as PackedScene
		if packed == null:
			return Vector2(0.8, 1.2)
		_scene_cache[scene_path] = packed
	var instance := packed.instantiate()
	var asset := instance as VegetationAsset3D
	var bounds := Vector2(0.8, 1.2)
	if asset != null:
		bounds = Vector2(float(asset.get("scale_min")), float(asset.get("scale_max")))
	instance.free()
	_scale_cache[scene_path] = bounds
	return bounds


func _count_tree_instances(node: Node) -> int:
	var count: int = 0
	for child in node.get_children():
		if child.get_meta("rap_world_004b_generated", false) and (child.name.begins_with("pinetree") or child.name.begins_with("commontree") or child.name.begins_with("birchtree")):
			count += 1
		count += _count_tree_instances(child)
	return count
