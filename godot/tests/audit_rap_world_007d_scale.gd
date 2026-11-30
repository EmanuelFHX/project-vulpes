extends SceneTree

const WORLD_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const LIBRARY_ROOTS := [
	"res://scenes/natures/library/trees",
	"res://scenes/natures/library/bushes",
	"res://scenes/natures/library/grass",
	"res://scenes/natures/library/flowers",
	"res://scenes/natures/library/rocks",
	"res://scenes/natures/library/logs",
]

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var result := {"world": {}, "assets": []}
	result["authored_inventory"] = _inventory_authored_composition()
	var world := (load(WORLD_SCENE) as PackedScene).instantiate()
	root.add_child(world)
	await process_frame
	var counts := {"total_mesh_instances": 0, "multimesh_nodes": 0, "mesh_groups": {}}
	for node in world.find_children("*", "MultiMeshInstance3D", true, false):
		var mm_node := node as MultiMeshInstance3D
		if mm_node.multimesh == null:
			continue
		var count := mm_node.multimesh.instance_count
		counts.multimesh_nodes += 1
		counts.total_mesh_instances += count
		if mm_node.multimesh.mesh != null:
			var mesh := mm_node.multimesh.mesh
			var group_key := "%s|%.6f|%.6f|%.6f" % [mesh.resource_name, mesh.get_aabb().size.x, mesh.get_aabb().size.y, mesh.get_aabb().size.z]
			var group: Dictionary = counts.mesh_groups.get(group_key, {"mesh_name": mesh.resource_name, "count": 0, "mesh_size": mesh.get_aabb().size, "instance_y_scale_min": INF, "instance_y_scale_max": 0.0})
			group.count += count
			for instance_index in range(count):
				var instance_transform := mm_node.multimesh.get_instance_transform(instance_index)
				var scale_y := instance_transform.basis.get_scale().y
				group.instance_y_scale_min = minf(group.instance_y_scale_min, scale_y)
				group.instance_y_scale_max = maxf(group.instance_y_scale_max, scale_y)
			counts.mesh_groups[group_key] = group
	result.world = counts
	world.queue_free()
	for library_root in LIBRARY_ROOTS:
		await _scan_library(library_root, result.assets)
	var summary := _summarize_assets(result.assets)
	result["category_summary"] = summary
	var report := JSON.stringify(result, "  ")
	var output_dir := ProjectSettings.globalize_path("res://../docs/assets/rap-world-007d")
	DirAccess.make_dir_recursive_absolute(output_dir)
	var output := FileAccess.open(output_dir.path_join("scale-audit.json"), FileAccess.WRITE)
	assert(output != null, "Não foi possível salvar o inventário de escala")
	output.store_string(report)
	output.close()
	print(JSON.stringify({"world": result.world, "category_summary": summary, "asset_count": result.assets.size(), "report": "docs/assets/rap-world-007d/scale-audit.json"}, "  "))
	quit()

func _summarize_assets(assets: Array) -> Dictionary:
	var categories := {}
	for asset in assets:
		var category: String = asset.category
		if not categories.has(category):
			categories[category] = []
		categories[category].append(float(asset.dimensions_m[1]))
	var summary := {}
	for category in categories:
		var heights: Array = categories[category]
		heights.sort()
		summary[category] = {"models": heights.size(), "min_m": heights[0], "median_m": heights[heights.size() / 2], "max_m": heights[-1]}
	return summary

func _inventory_authored_composition() -> Dictionary:
	var source := FileAccess.get_file_as_string("res://scenes/WorldGeography3DDecorated.tscn")
	var asset_regex := RegEx.new()
	asset_regex.compile("metadata/vegetation_asset_path = \\\"([^\\\"]+)\\\"")
	var managed_regex := RegEx.new()
	managed_regex.compile("metadata/vegetation_painter_managed = true")
	var asset_counts := {}
	var category_counts := {}
	for match in asset_regex.search_all(source):
		var asset_path: String = match.get_string(1)
		var asset_name := asset_path.get_file()
		var category := asset_path.get_slice("/library/", 1).get_slice("/", 0) if asset_path.contains("/library/") else "external"
		asset_counts[asset_name] = int(asset_counts.get(asset_name, 0)) + 1
		category_counts[category] = int(category_counts.get(category, 0)) + 1
	return {"painted_managed_roots": managed_regex.search_all(source).size(), "instances_with_asset_path": asset_regex.search_all(source).size(), "unique_asset_files": asset_counts.size(), "counts_by_category": category_counts, "counts_by_asset_file": asset_counts, "note": "Contagens extraídas da cena de autoria existente; nenhum gerador foi executado. A cena otimizada mantém 10.009 peças de malha em 112 lotes MultiMesh, não IDs de raiz individuais."}

func _scan_library(path: String, output: Array) -> void:
	var dir := DirAccess.open(path)
	if dir == null:
		return
	dir.list_dir_begin()
	var file := dir.get_next()
	while not file.is_empty():
		if dir.current_is_dir():
			await _scan_library(path.path_join(file), output)
		elif file.ends_with(".tscn"):
			var resource_path := path.path_join(file)
			var packed := load(resource_path) as PackedScene
			if packed != null:
				var instance := packed.instantiate()
				root.add_child(instance)
				await process_frame
				var bounds := AABB()
				var has_bounds := false
				for mesh_node in instance.find_children("*", "MeshInstance3D", true, false):
					var mesh_instance := mesh_node as MeshInstance3D
					if mesh_instance.mesh == null:
						continue
					var aabb: AABB = mesh_instance.get_aabb()
					var mesh_bounds := AABB()
					var has_mesh_bounds := false
					for corner in _corners(aabb):
						var point: Vector3 = instance.global_transform.affine_inverse() * mesh_instance.global_transform * corner
						mesh_bounds = AABB(point, Vector3.ZERO) if not has_mesh_bounds else mesh_bounds.expand(point)
						has_mesh_bounds = true
					if has_mesh_bounds:
						bounds = mesh_bounds if not has_bounds else bounds.merge(mesh_bounds)
						has_bounds = true
				if has_bounds:
					var mesh_names: Array[String] = []
					for mesh_node in instance.find_children("*", "MeshInstance3D", true, false):
						var mesh_instance := mesh_node as MeshInstance3D
						if mesh_instance.mesh != null:
							mesh_names.append(mesh_instance.mesh.resource_name)
					output.append({"scene": resource_path, "category": _category(path), "dimensions_m": [bounds.size.x, bounds.size.y, bounds.size.z], "center_m": [bounds.position.x + bounds.size.x * 0.5, bounds.position.y + bounds.size.y * 0.5, bounds.position.z + bounds.size.z * 0.5], "mesh_names": mesh_names})
				instance.queue_free()
				await process_frame
		file = dir.get_next()
	dir.list_dir_end()

func _category(path: String) -> String:
	for category in ["trees", "bushes", "grass", "flowers", "rocks", "logs"]:
		if path.contains(category):
			return category
	return "unknown"

func _corners(aabb: AABB) -> Array[Vector3]:
	var p := aabb.position
	var e := aabb.end
	return [Vector3(p.x,p.y,p.z), Vector3(e.x,p.y,p.z), Vector3(p.x,e.y,p.z), Vector3(p.x,p.y,e.z), Vector3(e.x,e.y,p.z), Vector3(e.x,p.y,e.z), Vector3(p.x,e.y,e.z), e]
