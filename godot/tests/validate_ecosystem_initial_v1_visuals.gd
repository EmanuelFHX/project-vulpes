extends SceneTree

const WORLD_SCENE := preload("res://scenes/WorldGeography3DDecoratedOptimized.tscn")
const SIMULATION_SCENE := preload("res://scenes/SimulationWorld3D.tscn")
const VISUALS_SCRIPT := preload("res://scripts/SimulationEcosystemVisuals3D.gd")
const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var world := WORLD_SCENE.instantiate() as Node3D
	root.add_child(world)
	await process_frame
	var batches := world.find_children("*", "MultiMeshInstance3D", true, false)
	var instance_count := 0
	for item in batches:
		var batch := item as MultiMeshInstance3D
		if batch.multimesh != null:
			instance_count += batch.multimesh.instance_count
	assert(batches.size() == 112, "Esperados 112 lotes; recebidos %d" % batches.size())
	assert(instance_count == 10009, "Esperadas 10.009 instâncias; recebidas %d" % instance_count)

	var visuals := VISUALS_SCRIPT.new() as Node3D
	world.add_child(visuals)
	assert(visuals.manifest.size() > 0, "Manifesto funcional futuro não foi carregado")
	assert(visuals.berry_nodes.size() == 4)
	assert(visuals.references_by_id.size() == 6)
	assert(visuals.structures_by_id.size() == 7)
	var bush: Node3D = visuals.berry_nodes["food-berries-01"]
	var original_child_count := bush.get_child_count()
	assert(bush.get_meta("quantity") == 5)
	var snapshot: Array = visuals.manifest.objects.duplicate(true)
	assert(visuals.apply_authoritative_entities(snapshot), "Snapshot completo de 20 entidades deve ser aceito")
	var python_snapshot: Array = snapshot.duplicate(true)
	for entity in python_snapshot:
		for key in ["position", "interaction_position"]:
			var godot_position: Dictionary = entity[key]
			entity[key] = {"x": godot_position.x, "y": -godot_position.z}
	assert(visuals.apply_authoritative_entities(python_snapshot), "Snapshot backend XY v2 deve corresponder às posições visuais XZ")
	var duplicate_snapshot: Array = snapshot.duplicate(true)
	duplicate_snapshot[1] = duplicate_snapshot[0].duplicate(true)
	assert(not visuals.apply_authoritative_entities(duplicate_snapshot), "Snapshot com ID duplicado deve ser rejeitado")
	assert(visuals.apply_resource_event({
		"event_type": "environment.resource.consumed",
		"payload": {"event": {
			"kind": "resource.consumed",
			"object_ref": {"object_id": "food-berries-01"},
			"data": {"resource_type": "food", "remaining": 0.0},
		}},
		"session_id": "0123456789abcdef0123456789abcdef",
	}, "rap-world-001-geography-v2-ecosystem-v1", "0123456789abcdef0123456789abcdef"), "Evento de consumo deve atualizar somente o estado visual do recurso")
	assert(is_instance_valid(bush) and bush.get_child_count() == original_child_count, "O arbusto deve permanecer na cena")
	assert(bush.get_meta("quantity") == 0 and not bush.get_meta("available"))
	assert(bush.find_children("*", "MeshInstance3D", true, false).size() > 0, "Superfície da planta deve permanecer")
	var hidden_fruit_surfaces := 0
	for mesh_node in bush.find_children("*", "MeshInstance3D", true, false):
		var mesh_instance := mesh_node as MeshInstance3D
		if mesh_instance.mesh == null:
			continue
		for surface in mesh_instance.mesh.get_surface_count():
			var material := mesh_instance.get_active_material(surface)
			if material != null and (material.resource_name.to_lower().contains("berry") or material.resource_name.to_lower().contains("fruit")):
				assert(material is BaseMaterial3D and is_zero_approx((material as BaseMaterial3D).albedo_color.a), "Frutos esgotados devem ficar invisíveis")
				hidden_fruit_surfaces += 1
	assert(hidden_fruit_surfaces > 0, "O asset precisa expor ao menos uma superfície identificável de frutos")
	assert(visuals.apply_resource_event({
		"event_type": "environment.resource.consumed",
		"payload": {"event": {
			"kind": "resource.consumed",
			"object_ref": {"object_id": "food-berries-01"},
			"data": {"resource_type": "food", "remaining": 4.0},
		}},
		"session_id": "0123456789abcdef0123456789abcdef",
	}, Spatial.ENV_CONTINUOUS_LIFE_V1, "0123456789abcdef0123456789abcdef"), "Evento de consumo deve preservar a identidade do ecossistema com fisiologia contínua")
	assert(bush.get_meta("quantity") == 4.0 and bush.get_meta("available"))
	print("RAP-WORLD-009E.2 visuals: batches=112 instances=10009 berries=4 references=6 structures=7 depletion=preserves_bush_hides_fruit_surfaces=%d" % hidden_fruit_surfaces)
	world.queue_free()
	await process_frame
	var simulation := SIMULATION_SCENE.instantiate() as Node3D
	root.add_child(simulation)
	await process_frame
	var integrated_visuals := simulation.get_node("EcosystemVisuals")
	assert(bool(integrated_visuals.get("_valid")), "Cena SimulationWorld3D deve carregar as entidades funcionais")
	assert(integrated_visuals.get("berry_nodes").size() == 4)
	assert(integrated_visuals.get("references_by_id").size() == 6)
	assert(integrated_visuals.get("structures_by_id").size() == 7)
	assert(simulation.get_node("LiveAdapter").get("expected_environment_id") == "rap-world-001-geography-v2-ecosystem-v1")
	print("RAP-WORLD-009E.2 scene: functional_environment=ecosystem-v1 berries=4 references=6 structures=7")
	quit()
