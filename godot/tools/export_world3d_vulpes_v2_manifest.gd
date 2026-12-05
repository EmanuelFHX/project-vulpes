extends SceneTree

const SOURCE := "res://scenes/WorldGeography3D.tscn"
const OUTPUT := "res://data/world3d_vulpes_v2.json"
const ENVIRONMENT := "rap-world-001-geography-v2"

func _initialize() -> void:
	call_deferred("_export")

func _export() -> void:
	if FileAccess.file_exists(OUTPUT):
		push_error("Refusing to overwrite existing v2 manifest: " + OUTPUT)
		quit(1)
		return
	var geography := (load(SOURCE) as PackedScene).instantiate() as Node3D
	root.add_child(geography)
	await process_frame
	var terrain := geography.get_node("Terrain/TerrainMesh")
	assert(terrain != null and terrain.has_method("height_at") and terrain.has_method("is_walkable_at"))
	geography.set("environment_id", ENVIRONMENT)
	geography.set("world_bounds_xz", Vector4(-125.0, -125.0, 125.0, 125.0))
	geography.set("export_sample_spacing_m", 1.0)
	geography.set("max_step_height_m", 0.45)
	geography.set("max_slope_degrees", 38.0)
	geography.set("manifest_path", OUTPUT)
	geography.call("export_manifest")
	await process_frame
	var parsed = JSON.parse_string(FileAccess.get_file_as_string(OUTPUT))
	assert(typeof(parsed) == TYPE_DICTIONARY and parsed.environment_id == ENVIRONMENT)
	parsed.coordinate_system = SpatialConvention.V2
	var output_file := FileAccess.open(OUTPUT, FileAccess.WRITE)
	assert(output_file != null, "Could not finalize v2 coordinate metadata")
	output_file.store_string(JSON.stringify(parsed, "\t"))
	output_file.close()
	parsed = JSON.parse_string(FileAccess.get_file_as_string(OUTPUT))
	assert(parsed.schema_version == 1 and parsed.coordinate_system == SpatialConvention.V2)
	assert(parsed.height_grid.heights.size() == 251 and parsed.height_grid.heights[0].size() == 251)
	for row in range(251):
		for col in range(251):
			var x := -125.0 + col
			var z := -125.0 + row
			assert(absf(float(parsed.height_grid.heights[row][col]) - float(terrain.call("height_at", x, z))) < 0.001)
			assert(bool(parsed.height_grid.walkable_mask[row][col]) == bool(terrain.call("is_walkable_at", x, z, 38.0)))
	print("RAP-WORLD-009B v2 manifest exported; 63,001 native-order cells verified.")
	quit(0)

const SpatialConvention = preload("res://scripts/SimulationSpatialConvention3D.gd")
