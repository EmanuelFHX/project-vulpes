extends SceneTree

const WORLD_PATH := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"

func _initialize() -> void:
	call_deferred("_inspect")

func _inspect() -> void:
	var packed := load(WORLD_PATH) as PackedScene
	assert(packed != null)
	var world := packed.instantiate()
	root.add_child(world)
	await process_frame
	var terrain := world.find_child("TerrainMesh", true, false)
	print("WORLD ", world.scene_file_path, " terrain=", terrain)
	for node in world.find_children("*", "Node3D", true, false):
		if node.has_meta("natural_structure_id"):
			var entrance := node.get_node_or_null("Entrance") as Node3D
			var exit_marker := node.get_node_or_null("Exit") as Node3D
			print("STRUCT ", node.get_meta("natural_structure_id"), " path=", node.get_path(), " pos=", node.global_position, " rot=", node.global_rotation.y, " entrance=", entrance.global_position if entrance else Vector3.INF, " exit=", exit_marker.global_position if exit_marker else Vector3.INF)
		if node is MultiMeshInstance3D:
			var batch := node as MultiMeshInstance3D
			var mesh := batch.multimesh.mesh if batch.multimesh else null
			var mesh_path := mesh.resource_path if mesh else ""
			if mesh != null and mesh.resource_name.to_lower().contains("berry"):
				print("BERRY_BATCH ", node.get_path(), " n=", batch.multimesh.instance_count if batch.multimesh else -1, " mesh=", mesh_path, " name=", mesh.resource_name)
		if node.name == "QuaterniusRockMesh" or node.name == "ExistingQuaterniusWoodLog":
			print("COMPONENT ", node.get_path(), " pos=", node.global_position, " parent=", node.get_parent().get_path())
	if terrain:
		for component_path in [
			"NaturalStructuresRAP005/Burrow01/BurrowMoundWest/QuaterniusRockMesh",
			"NaturalStructuresRAP005/Burrow02/BurrowMoundWest/QuaterniusRockMesh",
			"NaturalStructuresRAP005/HollowLog01/ExistingQuaterniusWoodLog",
			"NaturalStructuresRAP005/HollowLog02/ExistingQuaterniusWoodLog",
		]:
			var component := world.get_node(component_path) as Node3D
			var found_access := Vector3.INF
			for radius in [0.5, 1.0, 1.5]:
				for sample in range(16):
					var angle := TAU * float(sample) / 16.0
					var access_x: float = component.global_position.x + cos(angle) * radius
					var access_z: float = component.global_position.z + sin(angle) * radius
					if terrain.is_walkable_at(access_x, access_z):
						found_access = Vector3(access_x, terrain.height_at(access_x, access_z), access_z)
						break
				if found_access != Vector3.INF:
					break
			print("OBJECT_CANDIDATE path=", component_path, " pos=", component.global_position, " access=", found_access, " terrain_h=", terrain.height_at(component.global_position.x, component.global_position.z))
		var water := world.find_child("WaterPreview3D", true, false)
		print("WATER ", water, " lake_level=", water.lake_level_m + water.lake_surface_offset_m)
		for z in [-50.0, 50.0]:
			var x: float = terrain.river_center_x(z)
			var w: float = terrain.river_half_width_at(z)
			var edge_x: float = x + w
			var access_x: float = x + w + 1.5
			print("RIVER_CANDIDATE z=", z, " edge=", edge_x, " level=", water.call("_river_level_with_lake_transition", z) + water.river_surface_offset_m, " interaction=", access_x, " walk=", terrain.is_walkable_at(access_x, z), " access_h=", terrain.height_at(access_x, z), " reach=", access_x - edge_x)
		var shore_samples: Array[Dictionary] = []
		for z_sample in range(-100, 76, 5):
			var z: float = float(z_sample)
			var center_x: float = terrain.river_center_x(z)
			if terrain.lake_contains_point(center_x, z):
				continue
			var half_width: float = terrain.river_half_width_at(z)
			for side in [-1.0, 1.0]:
				var edge_x: float = center_x + half_width * side
				var access_x: float = edge_x + 1.5 * side
				if terrain.is_walkable_at(access_x, z):
					var source_y: float = water.call("_river_level_with_lake_transition", z) + water.river_surface_offset_m
					var access_y: float = terrain.height_at(access_x, z)
					shore_samples.append({"source_xyz": [edge_x, source_y, z], "interaction_xyz": [access_x, access_y, z], "godot_walkable": true, "distance_m": 1.5})
		var survey_file := FileAccess.open("res://data/rap_world_009e1_river_shore_survey.json", FileAccess.WRITE)
		survey_file.store_string(JSON.stringify({"source_scene": "res://scenes/WorldGeography3DDecoratedOptimized.tscn", "environment_id": "rap-world-001-geography-v2", "z_samples_m": 5, "samples": shore_samples}, "\t"))
		survey_file.close()
		var lake_edge: Vector2 = terrain.lake_edge_point(0.0)
		for distance in [1.5, 1.75, 2.0]:
			var shore_x: float = lake_edge.x + distance
			print("LAKE_CANDIDATE edge=", lake_edge, " level=", water.lake_level_m + water.lake_surface_offset_m, " interaction=", Vector2(shore_x, lake_edge.y), " walk=", terrain.is_walkable_at(shore_x, lake_edge.y), " access_h=", terrain.height_at(shore_x, lake_edge.y), " reach=", distance)
		for sample in range(128):
			var angle := TAU * float(sample) / 128.0
			var edge: Vector2 = terrain.lake_edge_point(angle)
			var access := edge + Vector2(cos(angle), sin(angle)) * 1.5
			if terrain.is_walkable_at(access.x, access.y):
				print("LAKE_REACHABLE angle=", angle, " edge=", edge, " access=", access, " height=", terrain.height_at(access.x, access.y))
		for node in world.find_children("*", "Node3D", true, false):
			if not node.has_meta("natural_structure_id"):
				continue
			var entrance := node.get_node_or_null("Entrance") as Node3D
			var exit_marker := node.get_node_or_null("Exit") as Node3D
			var outward := entrance.global_position - exit_marker.global_position
			outward.y = 0.0
			outward = outward.normalized()
			var interaction := entrance.global_position + outward * 1.5
			print("STRUCT_ACCESS id=", node.get_meta("natural_structure_id"), " point=", interaction, " walk=", terrain.is_walkable_at(interaction.x, interaction.z), " sampled_h=", terrain.height_at(interaction.x, interaction.z), " structure_h=", node.global_position.y)
		for z in [-80.0, -50.0, -20.0, 20.0, 50.0, 80.0]:
			var x: float = terrain.river_center_x(z)
			var w: float = terrain.river_half_width_at(z)
			print("RIVER z=", z, " x=", x, " width=", w)
			for distance in [1.2, 1.5, 2.0, 3.0]:
				var bank_x: float = x + w + distance
				print("  BANK ", bank_x, " walk=", terrain.is_walkable_at(bank_x, z), " h=", terrain.height_at(bank_x, z))
		for angle in [0.0, 0.8, 1.6, 2.4, 3.2, 4.0, 4.8, 5.6]:
			var point: Vector2 = terrain.lake_edge_point(angle)
			print("LAKE angle=", angle, " edge=", point, " height=", terrain.height_at(point.x, point.y))
			for distance in [1.0, 2.0, 3.0]:
				var x: float = point.x + cos(angle) * distance
				var z: float = point.y + sin(angle) * distance
				print("  SHORE ", x, ",", z, " walk=", terrain.is_walkable_at(x, z))
	quit()
