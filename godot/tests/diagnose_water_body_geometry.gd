extends SceneTree

const FOX := preload("res://scenes/animals/FoxVisual3D.tscn")

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var fox := FOX.instantiate() as Node3D
	root.add_child(fox)
	for _i in 3:
		await process_frame
	var records: Array[Dictionary] = []
	var stack: Array[Node] = [fox]
	while not stack.is_empty():
		var node: Node = stack.pop_back()
		var item: Dictionary = {"path": str(fox.get_path_to(node)), "type": node.get_class()}
		if node is Node3D:
			item["position"] = (node as Node3D).position
			item["rotation"] = (node as Node3D).rotation
			item["scale"] = (node as Node3D).scale
		if node is MeshInstance3D:
			var mi := node as MeshInstance3D
			item["aabb"] = mi.get_aabb()
			item["surface_count"] = mi.mesh.get_surface_count() if mi.mesh else 0
			item["skin"] = str(mi.skin)
			item["skeleton_path"] = str(mi.skeleton)
			item["mesh_transform"] = mi.global_transform
			item["surface_materials"] = _surface_materials(mi)
			item["skin_binds"] = _skin_binds(mi)
			item["surface_bounds"] = _surface_bounds(mi, fox)
		if node is Skeleton3D:
			var sk := node as Skeleton3D
			var head := sk.find_bone("Head")
			item["head_index"] = head
			item["head_rest"] = sk.get_bone_global_rest(head)
			item["head_pose"] = sk.get_bone_global_pose(head)
			item["head_world"] = sk.to_global(sk.get_bone_global_pose(head).origin)
		if node is AnimationPlayer:
			item["animations"] = (node as AnimationPlayer).get_animation_list()
		records.append(item)
		for child in node.get_children():
			stack.append(child)
	var f := FileAccess.open("user://water_body_inspection.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(records, "  "))
	f.close()
	print(JSON.stringify(records))
	quit(0)

func _surface_bounds(mesh_instance: MeshInstance3D, fox: Node3D) -> Array[Dictionary]:
	var output: Array[Dictionary] = []
	if mesh_instance.mesh == null:
		return output
	for surface in mesh_instance.mesh.get_surface_count():
		var arrays := mesh_instance.mesh.surface_get_arrays(surface)
		var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		var aabb := AABB()
		if vertices.is_empty():
			continue
		aabb = AABB(vertices[0], Vector3.ZERO)
		for vertex in vertices:
			aabb = aabb.expand(vertex)
		var deformed_vertices: Array[Vector3] = []
		var bones: PackedInt32Array = arrays[Mesh.ARRAY_BONES]
		var weights: PackedFloat32Array = arrays[Mesh.ARRAY_WEIGHTS]
		if not bones.is_empty() and not weights.is_empty() and mesh_instance.skin != null:
			var skeleton := mesh_instance.get_node(mesh_instance.skeleton) as Skeleton3D
			for vertex_index in vertices.size():
				var deformed := Vector3.ZERO
				for influence in 4:
					var slot := vertex_index * 4 + influence
					var bind_index := bones[slot]
					var weight := weights[slot]
					if weight <= 0.0:
						continue
					var bone_index := skeleton.find_bone(String(mesh_instance.skin.get_bind_name(bind_index)))
					if bone_index >= 0:
						deformed += (skeleton.get_bone_global_pose(bone_index) * mesh_instance.skin.get_bind_pose(bind_index) * vertices[vertex_index]) * weight
				if not deformed.is_zero_approx():
					deformed_vertices.append(fox.to_local(skeleton.to_global(deformed)))
		var deformed_bounds := AABB()
		if not deformed_vertices.is_empty():
			deformed_bounds = AABB(deformed_vertices[0], Vector3.ZERO)
			for vertex in deformed_vertices:
				deformed_bounds = deformed_bounds.expand(vertex)
		var max_forward := -INF
		for vertex in deformed_vertices:
			max_forward = maxf(max_forward, vertex.z)
		output.append({"surface": surface, "vertex_count": vertices.size(), "aabb": aabb,
			"material": mesh_instance.mesh.surface_get_material(surface).resource_name,
			"skinned_vertex_count": deformed_vertices.size(), "deformed_aabb_fox_local": deformed_bounds,
			"max_forward_fox_local_z": max_forward})
	return output

func _surface_materials(mesh_instance: MeshInstance3D) -> Array[String]:
	var output: Array[String] = []
	for surface in mesh_instance.mesh.get_surface_count():
		var material := mesh_instance.mesh.surface_get_material(surface)
		output.append(material.resource_name if material != null else "")
	return output

func _skin_binds(mesh_instance: MeshInstance3D) -> Array[Dictionary]:
	var output: Array[Dictionary] = []
	if mesh_instance.skin == null:
		return output
	for bind_index in mesh_instance.skin.get_bind_count():
		output.append({"index": bind_index, "bone": mesh_instance.skin.get_bind_bone(bind_index),
			"name": mesh_instance.skin.get_bind_name(bind_index), "pose": mesh_instance.skin.get_bind_pose(bind_index)})
	return output
