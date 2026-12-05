extends SceneTree

const WORLD := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const CANDIDATE := "res://data/ecosystem_initial_v1_candidate.json"
const OUTPUT := "res://data/ecosystem_initial_v1a_bake_validation.json"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var proposal: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(CANDIDATE))
	assert(proposal.get("status") == "proposal_only_not_for_backend")
	var packed := load(WORLD) as PackedScene
	assert(packed != null)
	var world := packed.instantiate()
	root.add_child(world)
	await process_frame
	var batches: Array[Dictionary] = []
	for node in world.find_children("*", "MultiMeshInstance3D", true, false):
		var batch := node as MultiMeshInstance3D
		if batch.multimesh != null:
			batches.append({"asset": str(batch.get_meta("asset_path", "")), "node": batch, "buffer": batch.multimesh.buffer, "count": batch.multimesh.instance_count})
	var results: Array[Dictionary] = []
	for entity in proposal.entities:
		var reference: Dictionary = entity.get("visual_reference", {})
		if reference.get("kind") != "vegetation_painter_authored_root":
			continue
		var expected := Vector3(entity.godot_position_xyz[0], entity.godot_position_xyz[1], entity.godot_position_xyz[2])
		var closest := INF
		var match_asset := ""
		for batch in batches:
			if batch.asset != reference.asset_path:
				continue
			var buffer: PackedFloat32Array = batch.buffer
			for index in batch.count:
				var offset: int = index * 12
				var origin := (batch.node as MultiMeshInstance3D).to_global(Vector3(buffer[offset + 3], buffer[offset + 7], buffer[offset + 11]))
				var distance := origin.distance_to(expected)
				if distance < closest:
					closest = distance
					match_asset = batch.asset
		assert(closest <= 0.002, "%s não corresponde ao bake (%.5fm)" % [entity.id, closest])
		results.append({"id": entity.id, "authored_node_name": reference.node_name, "asset_path": match_asset, "position_error_m": closest, "match": true, "association": "asset path plus exact position; no MultiMesh index used", "headless_readback": "serialized MultiMesh.buffer translation because get_instance_transform returns identity with dummy renderer"})
	assert(results.size() == 6)
	var output := FileAccess.open(OUTPUT, FileAccess.WRITE)
	assert(output != null)
	output.store_string(JSON.stringify({"world_scene": WORLD, "source_inventory": "docs/assets/rap-world-007d1/inventory-after.json", "method": "authored root name/asset/transform fingerprint from the 007D.1 inventory, matched to optimized MultiMesh asset and serialized instance translation", "results": results}, "\t"))
	output.close()
	print(JSON.stringify(results))
	quit()
