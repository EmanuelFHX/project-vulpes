extends SceneTree

const SCENE_PATH := "res://scenes/WorldGeography3D.tscn"
const OUTPUT_PATH := "res://data/world3d_vulpes.json"
const ENVIRONMENT_ID := "rap-world-001-geography-v1"
const BOUNDS := Vector4(-125.0, -125.0, 125.0, 125.0)
const SAMPLE_SPACING_M := 1.0

func _initialize() -> void:
	call_deferred("_export")

func _export() -> void:
	if FileAccess.file_exists(OUTPUT_PATH):
		push_error("Refusing to overwrite existing manifest: " + OUTPUT_PATH)
		quit(1)
		return
	var packed := load(SCENE_PATH) as PackedScene
	assert(packed != null, "Official geography scene failed to load")
	var geography := packed.instantiate() as Node3D
	root.add_child(geography)
	await process_frame
	var terrain := geography.get_node("Terrain/TerrainMesh") as Node3D
	assert(terrain != null and terrain.has_method("height_at") and terrain.has_method("is_walkable_at"),
		"Manifest export requires the official elevation and walkability sampler")
	assert(is_equal_approx(float(terrain.get("map_size_m")), 250.0), "Expected the 250 m official terrain")
	assert(is_equal_approx(float(terrain.get("seed")), 13001.0), "Unexpected geography seed")
	geography.set("environment_id", ENVIRONMENT_ID)
	geography.set("world_bounds_xz", BOUNDS)
	geography.set("export_sample_spacing_m", SAMPLE_SPACING_M)
	geography.set("max_step_height_m", 0.45)
	geography.set("max_slope_degrees", 38.0)
	geography.set("manifest_path", OUTPUT_PATH)

	var river_x := float(terrain.call("river_center_x", 0.0))
	assert(bool(terrain.call("is_walkable_at", 0.0, 0.0, 38.0)), "Clearing origin must be walkable")
	assert(not bool(terrain.call("is_walkable_at", river_x, 0.0, 38.0)), "River center must be excluded")
	assert(not bool(terrain.call("is_walkable_at", 78.0, 88.0, 38.0)), "Lake center must be excluded")
	assert(not bool(terrain.call("is_walkable_at", 125.0, 0.0, 38.0)), "World boundary must be excluded")
	print("Geography probes: clearing=(0,0); river_center=(%.3f,0); lake=(78,88); boundary=(125,0)" % river_x)
	var export_started := Time.get_ticks_msec()
	geography.call("export_manifest")
	var export_elapsed_ms := Time.get_ticks_msec() - export_started
	await process_frame
	assert(FileAccess.file_exists(OUTPUT_PATH), "Exporter did not create the requested manifest")
	var parsed = JSON.parse_string(FileAccess.get_file_as_string(OUTPUT_PATH))
	assert(typeof(parsed) == TYPE_DICTIONARY, "Exported manifest is not a JSON object")
	assert(parsed.environment_id == ENVIRONMENT_ID, "Wrong environment_id")
	assert(parsed.coordinate_system == "godot_xz_to_python_xy_v1", "Wrong coordinate contract")
	assert(parsed.height_grid.heights.size() == 251, "Expected 251 elevation rows at 1 m spacing")
	assert(parsed.height_grid.heights[0].size() == 251, "Expected 251 elevation columns at 1 m spacing")
	assert(parsed.fox_spawn_markers.size() == 1, "Expected one official fox spawn")
	var rows: Array = parsed.height_grid.heights
	var mask: Array = parsed.height_grid.walkable_mask
	for zi in range(251):
		for xi in range(251):
			var x := BOUNDS.x + float(xi)
			var z := BOUNDS.y + float(zi)
			var expected_height := float(terrain.call("height_at", x, z))
			var expected_walkable := bool(terrain.call("is_walkable_at", x, z, 38.0))
			assert(absf(float(rows[zi][xi]) - expected_height) < 0.001,
				"Exported height diverges from official sampler at (%s,%s)" % [x, z])
			assert(bool(mask[zi][xi]) == expected_walkable,
				"Exported walkability diverges from official sampler at (%s,%s)" % [x, z])
	var spawn: Dictionary = parsed.fox_spawn_markers[0]
	assert(is_equal_approx(float(spawn.x), 0.0) and is_equal_approx(float(spawn.z), 0.0),
		"Official spawn must remain at the clearing origin")
	print("Manifest exported and matched all 63,001 source samples in %d ms: %s" % [export_elapsed_ms, OUTPUT_PATH])
	print("Spawn: (%.3f, %.3f, %.3f); functional objects=%d; obstacles=%d; walkable regions=%d" % [
		float(spawn.x), float(spawn.y), float(spawn.z), parsed.objects.size(),
		parsed.obstacles.size(), parsed.walkable_regions.size()])
	quit(0)
