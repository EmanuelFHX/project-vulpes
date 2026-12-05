extends SceneTree

const ASSETS := [
	"res://scenes/natures/library/bushes/bushberries_1.tscn",
	"res://scenes/natures/library/bushes/bushberries_2.tscn",
	"res://scenes/natures/library/trees/pinetree_1.tscn",
	"res://scenes/natures/library/trees/birchtree_1.tscn",
]

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var report: Array[Dictionary] = []
	for path in ASSETS:
		var packed := load(path) as PackedScene
		assert(packed != null, "Missing vegetation scene: " + path)
		var instance := packed.instantiate() as Node3D
		root.add_child(instance)
		await process_frame
		var bounds := AABB()
		var has_bounds := false
		var meshes: Array[Dictionary] = []
		for node in instance.find_children("*", "MeshInstance3D", true, false):
			var mesh_node := node as MeshInstance3D
			if mesh_node.mesh == null:
				continue
			var local_transform := instance.global_transform.affine_inverse() * mesh_node.global_transform
			var transformed := _transformed_aabb(mesh_node.mesh.get_aabb(), local_transform)
			bounds = transformed if not has_bounds else bounds.merge(transformed)
			has_bounds = true
			var surfaces: Array[Dictionary] = []
			for surface_index in mesh_node.mesh.get_surface_count():
				var material := mesh_node.get_active_material(surface_index)
				surfaces.append({
					"surface": surface_index,
					"material": material.resource_name if material != null else "",
					"material_class": material.get_class() if material != null else "none",
					"albedo": (material.albedo_color.to_html(true) if material is BaseMaterial3D else "n/a"),
				})
			meshes.append({
				"node_path": str(instance.get_path_to(mesh_node)),
				"mesh_name": mesh_node.mesh.resource_name,
				"surfaces": surfaces,
				"triangle_count": mesh_node.mesh.get_faces().size() / 3,
			})
		report.append({
			"scene": path,
			"asset_id": instance.get("asset_id"),
			"scale_range": [instance.get("scale_min"), instance.get("scale_max")],
			"asset_bounds_m": [bounds.size.x, bounds.size.y, bounds.size.z] if has_bounds else [],
			"mesh_parts": meshes,
		})
		instance.free()
	var output := "res://data/rap_world_009e1a_asset_inspection.json"
	var file := FileAccess.open(output, FileAccess.WRITE)
	assert(file != null)
	file.store_string(JSON.stringify(report, "\t"))
	file.close()
	print(JSON.stringify(report))
	quit()

func _transformed_aabb(source: AABB, transform: Transform3D) -> AABB:
	var minimum := Vector3(INF, INF, INF)
	var maximum := Vector3(-INF, -INF, -INF)
	for index in 8:
		var corner := source.position + Vector3(
			source.size.x if index & 1 else 0.0,
			source.size.y if index & 2 else 0.0,
		source.size.z if index & 4 else 0.0
		)
		var point := transform * corner
		minimum = minimum.min(point)
		maximum = maximum.max(point)
	return AABB(minimum, maximum - minimum)
