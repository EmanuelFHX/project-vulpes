extends SceneTree

const PREVIEW := "res://scenes/EcosystemPlanningPreview3D.tscn"
const CANDIDATE := "res://data/ecosystem_initial_v1_candidate.json"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var packed := load(PREVIEW) as PackedScene
	assert(packed != null)
	var preview := packed.instantiate()
	root.add_child(preview)
	for frame in 40:
		await process_frame
	var world := preview.get_node("OptimizedWorld") as Node3D
	var batches := 0
	var instances := 0
	var structures := 0
	for node in world.find_children("*", "MultiMeshInstance3D", true, false):
		var batch := node as MultiMeshInstance3D
		if batch.has_meta("vegetation_multimesh_batch"):
			batches += 1
			instances += batch.multimesh.instance_count
	for node in world.find_children("*", "Node3D", true, false):
		if node.has_meta("natural_structure_id"):
			structures += 1
	assert(batches == 112, "Lotes MultiMesh alterados: %d" % batches)
	assert(instances == 10009, "Instâncias do bake alteradas: %d" % instances)
	assert(structures == 7, "Estruturas naturais alteradas: %d" % structures)
	var fox := world.find_child("RaposaTemporária", true, false) as Node3D
	assert(fox != null, "Raposa da bancada ausente")
	assert(fox.has_meta("planning_only"))
	var animation_controller := world.find_child("PlanningFoxAnimation", true, false)
	assert(animation_controller != null)
	var tree := animation_controller.get_node_or_null("AnimationTree") as AnimationTree
	assert(tree != null and tree.active, "AnimationTree de Idle não iniciou")
	var component_nodes: Array = preview.get("_connectivity_nodes")
	var component_count: int = component_nodes.size()
	assert(component_count == 19, "Componentes diagnósticas incompletas")
	preview.call("set_connectivity_visible", true)
	assert(component_nodes.all(func(layer): return layer.visible))
	var proposal: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(CANDIDATE))
	var ids: Dictionary = {}
	var temporary_berries := 0
	for entity in proposal.entities:
		assert(not ids.has(entity.id), "ID duplicado: " + entity.id)
		ids[entity.id] = true
		preview.call("select_entity", entity.id)
		if entity.get("planning_only_instance", false):
			temporary_berries += 1
		var interaction: Array = entity.get("interaction_position_godot_xyz", [])
		if interaction.size() == 3:
			assert(fox.position.distance_to(Vector3(interaction[0], interaction[1], interaction[2])) < 0.001, "Raposa fora do ponto selecionado: " + entity.id)
	assert(ids.size() == 20 and temporary_berries == 4)
	var water := world.find_child("WaterPreview3D", true, false)
	assert(water != null)
	var water_levels := []
	for id in ["water-river-01", "water-river-02", "water-lake-01"]:
		var entity: Dictionary = proposal.entities.filter(func(item): return item.id == id)[0]
		var source: Array = entity.godot_position_xyz
		var interaction: Array = entity.interaction_position_godot_xyz
		var surface: float
		if id == "water-lake-01":
			surface = float(water.get("lake_level_m")) + float(water.get("lake_surface_offset_m"))
		else:
			surface = float(water.call("_river_level_with_lake_transition", float(source[2]))) + float(water.get("river_surface_offset_m"))
		water_levels.append({"id": id, "surface_y_m": surface, "interaction_ground_y_m": interaction[1], "vertical_delta_surface_to_ground_m": surface - float(interaction[1]), "horizontal_reach_m": entity.interaction_distance_m})
	var output := FileAccess.open("res://data/ecosystem_initial_v1a_godot_validation.json", FileAccess.WRITE)
	assert(output != null)
	output.store_string(JSON.stringify({"world_scene": world.scene_file_path, "vegetation_batches": batches, "vegetation_instances": instances, "natural_structures": structures, "temporary_berry_instances": temporary_berries, "fox_animation_tree_active": tree.active, "connectivity_layers": component_count, "water_checks": water_levels}, "\t"))
	output.close()
	print("009E.1A preview structural validation: 112 batches, 10009 roots, 7 structures, 4 temporary berries, 20 IDs, 19 disconnected components")
	print(JSON.stringify(water_levels))
	quit()
