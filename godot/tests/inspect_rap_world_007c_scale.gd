extends SceneTree

const SCENES := {
	"fox": "res://scenes/animals/FoxVisual3D.tscn",
	"grass": "res://scenes/natures/library/grass/grass.tscn",
	"grass_short": "res://scenes/natures/library/grass/grass_short.tscn",
}

func _initialize() -> void:
	call_deferred("_inspect")

func _inspect() -> void:
	var report: Dictionary = {}
	for key in SCENES:
		var packed := load(SCENES[key]) as PackedScene
		assert(packed != null, "Cena ausente: " + SCENES[key])
		var instance := packed.instantiate()
		root.add_child(instance)
		await process_frame
		var bounds := AABB()
		var has_bounds := false
		var meshes: Array[Dictionary] = []
		for node in instance.find_children("*", "MeshInstance3D", true, false):
			var mesh_node := node as MeshInstance3D
			if mesh_node.mesh == null:
				continue
			var local_bounds := mesh_node.get_aabb()
			var world_bounds := AABB()
			for corner in [local_bounds.position, local_bounds.position + Vector3(local_bounds.size.x, 0, 0), local_bounds.position + Vector3(0, local_bounds.size.y, 0), local_bounds.position + Vector3(0, 0, local_bounds.size.z), local_bounds.position + Vector3(local_bounds.size.x, local_bounds.size.y, 0), local_bounds.position + Vector3(local_bounds.size.x, 0, local_bounds.size.z), local_bounds.position + Vector3(0, local_bounds.size.y, local_bounds.size.z), local_bounds.end]:
				var point: Vector3 = mesh_node.global_transform * corner
				world_bounds = AABB(point, Vector3.ZERO) if world_bounds.size == Vector3.ZERO and world_bounds.position == Vector3.ZERO else world_bounds.expand(point)
			bounds = world_bounds if not has_bounds else bounds.merge(world_bounds)
			has_bounds = true
			meshes.append({"node": str(instance.get_path_to(mesh_node)), "local_size": local_bounds.size, "global_scale": mesh_node.global_basis.get_scale(), "world_size": world_bounds.size})
		assert(has_bounds, "Nenhuma malha em " + SCENES[key])
		report[key] = {
			"scene": SCENES[key],
			"static_mesh_bounds_m": [bounds.size.x, bounds.size.y, bounds.size.z],
			"measurement_note": "Base MeshInstance AABB; for the skinned fox this excludes skeleton deformation and is not its final visible size.",
			"meshes": meshes,
		}
		instance.queue_free()
	await process_frame
	print(JSON.stringify(report, "  "))
	quit()
