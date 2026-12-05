extends SceneTree

const Registry := preload("res://scripts/SimulationEntityRegistry3D.gd")
const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")

class TerrainStub extends Node3D:
	func height_at(_x: float, _z: float) -> float:
		return 12.5

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var world := Node3D.new()
	var terrain := TerrainStub.new()
	terrain.name = "TerrainMesh"
	world.add_child(terrain)
	root.add_child(world)
	var registry := Registry.new()
	root.add_child(registry)
	var session := "0123456789abcdef0123456789abcdef"
	assert(registry.call("configure", session, Spatial.ENV_V2, Spatial.V2, world))
	var objects := [{"object_id": "log-mock", "appearance": "Tronco fixture", "apparent_properties": {}, "apparent_state": {}, "discovered_properties": []}]
	var resources := [{"object_id": "water-mock", "type": "water", "position": {"x": 12.0, "y": 7.0}, "available": true, "quantity": 2.0, "unit_size": 1.0, "interaction_reach_m": 1.5}]
	assert(registry.call("apply_snapshot", objects, resources))
	var water: Dictionary = registry.call("get_entity", "water-mock")
	assert(water.position_python == Vector2(12.0, 7.0))
	assert(water.position_godot == Vector3(12.0, 0.0, -7.0))
	assert(water.position_visual == Vector3(12.0, 12.5, -7.0))
	assert(water.quantity == 2.0 and water.available and water.unit_size == 1.0)
	assert(water.association.environment_id == Spatial.ENV_V2)
	var marker := registry.get_node("ResourceMarker_water-mock") as Node3D
	assert(not marker.visible)
	registry.call("set_markers_visible", true)
	assert(marker.visible)
	var duplicate := [{"object_id": "dup"}, {"object_id": "dup"}]
	assert(not registry.call("apply_incremental", duplicate, []))
	assert(registry.call("get_entity_ids").size() == 2)
	var consumed := {"event_type": "environment.resource.consumed", "event_id": "consume-1", "payload": {"event": {"kind": "resource.consumed", "object_ref": {"object_id": "water-mock"}, "data": {"resource_type": "water", "units_consumed": 2.0, "remaining": 0.0}}}}
	assert(registry.call("apply_environment_event", consumed))
	assert(registry.call("apply_environment_event", consumed))
	water = registry.call("get_entity", "water-mock")
	assert(water.quantity == 0.0 and not water.available)
	assert(not registry.call("apply_environment_event", {"event_type": "environment.resource.consumed", "payload": {}}))
	assert(registry.call("apply_discovery", {"object_ref": {"object_id": "unmapped-mock"}, "property": {"description": "confirmado"}}))
	var discovery: Dictionary = registry.call("get_entity", "unmapped-mock")
	assert(discovery.discoveries.size() == 1 and discovery.position_visual == "desconhecida")
	assert(not registry.call("configure", session, Spatial.ENV_V1, Spatial.V1, world))
	assert(registry.call("get_diagnostics").get("environment_id") == Spatial.ENV_V2)
	assert(registry.call("apply_snapshot", [], []))
	assert(registry.call("get_entity_ids").has("water-mock"))
	water = registry.call("get_entity", "water-mock")
	assert(water.stale and not water.perceived and not marker.visible)
	var new_session := "fedcba9876543210fedcba9876543210"
	assert(registry.call("configure", new_session, Spatial.ENV_V2, Spatial.V2, world))
	assert(registry.call("get_entity_ids").is_empty())
	registry.call("free")
	world.free()
	var packed: PackedScene = load("res://scenes/SimulationWorld3D.tscn")
	assert(packed != null)
	var simulation := packed.instantiate()
	root.add_child(simulation)
	for frame in 30:
		await process_frame
	var live: Node = simulation.get_node("LiveAdapter")
	live.set("session_id", session)
	live.set("convention", Spatial.V2)
	simulation.call("set_integrated_mode", true)
	live.call("_on_event", {"sequence": 0, "event_id": "invalid-snapshot-mock", "event_type": "session.snapshot", "timestamp": "mock", "payload": {
		"spatial": {"environment_id": Spatial.ENV_ECOSYSTEM_V1}, "fox_position": {"x": 5.0, "y": 5.0}, "fox_heading_degrees": 0.0,
		"objects": ["registro inválido"], "resources": [],
	}})
	assert(not live.get("synchronized") and live.get("error_message").contains("Snapshot contém"))
	live.call("_on_event", {"sequence": 0, "event_id": "snapshot-mock", "event_type": "session.snapshot", "timestamp": "mock", "payload": {
		"spatial": {"environment_id": Spatial.ENV_ECOSYSTEM_V1}, "fox_position": {"x": 0.0, "y": 0.0}, "fox_heading_degrees": 0.0,
		"objects": objects, "resources": resources,
		"functional_entities": _functional_entities(),
	}})
	var integrated_registry: Node = live.call("get_entity_registry")
	assert(live.get("synchronized") and integrated_registry.call("get_entity_ids").has("water-mock"))
	simulation.call("set_interface_mode", &"pesquisador")
	simulation.call("_refresh_entity_diagnostics", integrated_registry.call("get_diagnostics"))
	var entity_picker: OptionButton = simulation.get("_entity_picker")
	for index in entity_picker.item_count:
		if entity_picker.get_item_metadata(index) == "water-mock":
			entity_picker.select(index)
			break
	simulation.call("_on_entity_selected", entity_picker.selected)
	assert(simulation.get("_entity_details").text.contains("water-mock"))
	assert(simulation.get("_entity_picker").item_count == 2)
	live.call("_on_event", {"sequence": 1, "event_id": "rejected-drink-mock", "event_type": "action.rejected", "timestamp": "mock", "payload": {"action_id": "drink-mock", "kind": "drink", "reason": "not available", "error_code": "action_not_available"}})
	assert(integrated_registry.call("get_entity", "water-mock").quantity == 2.0)
	live.call("_on_event", {"sequence": 2, "event_id": "failed-drink-mock", "event_type": "action.completed", "timestamp": "mock", "payload": {"action_id": "drink-mock", "kind": "drink", "status": "failed", "result_perception": null}})
	assert(integrated_registry.call("get_entity", "water-mock").quantity == 2.0)
	var integrated_payload: Dictionary = consumed.payload.duplicate(true)
	integrated_payload.event.object_ref.object_id = "water-river-01"
	assert(integrated_registry.call("apply_incremental", [], [{"object_id": "water-river-01", "type": "water", "position": {"x": 65.856262, "y": 15.0}, "available": true, "quantity": 2.0, "unit_size": 1.0}]))
	live.call("_on_event", {"sequence": 3, "event_id": "consume-mock", "session_id": session, "event_type": "environment.resource.consumed", "timestamp": "mock", "payload": integrated_payload})
	var integrated_water: Dictionary = integrated_registry.call("get_entity", "water-river-01")
	assert(integrated_water.quantity == 0.0 and not integrated_water.available)
	simulation.call("_toggle_entity_markers")
	var integrated_marker: Node3D = integrated_registry.get_node("ResourceMarker_water-river-01")
	assert(integrated_marker.visible)
	simulation.call("set_interface_mode", &"imersivo")
	assert(not integrated_marker.visible)
	live.call("_on_connection_changed", "desconectado; tentando reconectar")
	assert(integrated_water.quantity == 0.0 and integrated_registry.call("get_entity", "water-mock").stale)
	simulation.queue_free()
	await process_frame
	print("RAP-WORLD-009E MOCK | snapshot parcial | IDs | v2 | altura | consumo autoritativo idempotente | stale | sessão isolada | marcadores ocultáveis")
	quit(0)

func _functional_entities() -> Array:
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string("res://data/ecosystem_initial_v1.json"))
	var result: Array = []
	for entity in parsed.objects:
		result.append({"object_id": entity.object_id, "category": entity.category, "position": entity.position,
			"interaction_position": entity.interaction_position, "resource_type": entity.get("resource_type"),
			"quantity": entity.get("quantity"), "available": true if entity.get("quantity") != null else null})
	return result
