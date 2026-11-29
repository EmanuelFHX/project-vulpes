extends SceneTree

const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const OPTIMIZED_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const EXPECTED_IDS := [
	"cave-01", "burrow-01", "burrow-02", "hollow-log-01", "hollow-log-02",
	"rock-shelter-01", "rock-shelter-02",
]


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	for scene_path in [AUTHOR_SCENE, OPTIMIZED_SCENE]:
		var packed := load(scene_path) as PackedScene
		assert(packed != null, "Scene loads: " + scene_path)
		var world := packed.instantiate() as Node3D
		root.add_child(world)
		await process_frame
		await process_frame
		var group := world.get_node_or_null("NaturalStructuresRAP005") as Node3D
		assert(group != null, "RAP-WORLD-005 group exists: " + scene_path)
		assert(group.get_child_count() == 7, "Exactly seven separate structure instances: " + scene_path)
		var terrain := world.get_node("WorldGeography3D/Terrain/TerrainMesh")
		var seen: Array[String] = []
		for item in group.get_children():
			assert(item is Node3D, "Each structure is a Node3D scene instance")
			var structure := item as Node3D
			var structure_id := String(structure.get("structure_id"))
			seen.append(structure_id)
			assert(structure_id in EXPECTED_IDS, "Stable visual ID: " + structure_id)
			assert(structure.get_node_or_null("Entrance") is Marker3D, "Entrance marker: " + structure_id)
			assert(structure.get_node_or_null("Interior") is Marker3D, "Interior marker: " + structure_id)
			assert(structure.get_node_or_null("RestPoint") is Marker3D, "Rest marker: " + structure_id)
			assert(structure.get_node_or_null("Exit") is Marker3D, "Exit marker: " + structure_id)
			var meshes := structure.find_children("*", "MeshInstance3D", true, false)
			assert(not meshes.is_empty(), "Real mesh geometry exists: " + structure_id)
			for mesh_node in meshes:
				assert((mesh_node as MeshInstance3D).mesh != null, "Mesh resource exists: " + structure_id)
				assert((mesh_node as MeshInstance3D).mesh.get_surface_count() > 0, "Mesh has surfaces: " + structure_id)
			var terrain_y := float(terrain.call("height_at", structure.position.x, structure.position.z))
			assert(absf(structure.position.y - terrain_y - 0.1) < 0.03, "Structure floor follows existing terrain: " + structure_id)
			assert(absf(structure.position.x) < 125.0 and absf(structure.position.z) < 125.0, "Within world bounds: " + structure_id)
			if scene_path == AUTHOR_SCENE:
				print("RAP-WORLD-005 POSITION | %s | %.3f, %.3f, %.3f" % [structure_id, structure.position.x, structure.position.y, structure.position.z])
		assert(seen.size() == EXPECTED_IDS.size(), "Seven unique structure IDs")
		assert(world.get_node_or_null("WorldGeography3D/Water/WaterPreview3D/RiverSurface") != null, "River remains in " + scene_path)
		assert(world.get_node_or_null("WorldGeography3D/Water/WaterPreview3D/LakeSurface") != null, "Lake remains in " + scene_path)
		world.free()
		await process_frame
	print("RAP-WORLD-005 STRUCTURES PASS | authored+optimized=7 each | real mesh surfaces, markers, terrain alignment, bounds, river and lake preserved")
	quit(0)
