extends SceneTree

const Adapter := preload("res://scripts/SimulationLiveAdapter3D.gd")
const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")

class FakeRegistry:
	extends Node
	var resource_events := 0
	var discoveries := 0
	func apply_incremental(_objects: Array, _resources: Array, _sequence: int) -> bool: return true
	func apply_environment_event(_event: Dictionary) -> bool:
		resource_events += 1
		return true
	func apply_discovery(_discovery: Dictionary, _sequence: int) -> bool:
		discoveries += 1
		return true
	func invalidate() -> void: pass
	func get_diagnostics() -> Dictionary: return {}

class FakeEcosystem:
	extends Node
	var resource_events := 0
	func apply_resource_event(_event: Dictionary, _environment: String, _session: String) -> bool:
		resource_events += 1
		return true

class FakeWorld:
	extends Node
	var reconciled := false
	var queued_path: Array = []
	func apply_authoritative_pose(_position: Vector3, _yaw: float) -> String: return "applied"
	func reconcile_authoritative_pose(_position: Vector3, _yaw: float) -> String:
		reconciled = true
		return "reconciled"
	func enqueue_authoritative_action(_action: String, _animation: StringName, _loop: bool,
		_status: String, path: Array, _duration_us: int) -> bool:
		queued_path = path
		return true
	func apply_action_visual_command(_command: Dictionary) -> void: pass
	func get_fox_visual() -> Node3D: return null
	func get_visual_playback_diagnostics() -> Dictionary: return {}

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var adapter := Adapter.new()
	root.add_child(adapter)
	await process_frame
	adapter.world = null
	var registry := FakeRegistry.new()
	var ecosystem := FakeEcosystem.new()
	root.add_child(registry)
	root.add_child(ecosystem)
	adapter.entity_registry = registry
	adapter.ecosystem_visuals = ecosystem
	adapter.environment_id = "rap-world-001-geography-v2-ecosystem-v1"
	adapter.expected_environment_id = adapter.environment_id
	adapter.convention = Spatial.convention_for_environment(adapter.environment_id)
	adapter.session_id = "0123456789abcdef0123456789abcdef"
	adapter.synchronized = true
	var common_event := {
		"sequence": 1, "event_id": "event-1", "event_type": "cycle.started",
		"payload": {"perception": {
			"environment_id": adapter.environment_id,
			"fox_position": {"x": 0.0, "y": 0.0},
			"fox_heading_degrees": 0.0,
			"visible_objects": [], "resources": [],
		}},
	}
	adapter.call("_on_event", common_event)
	assert(adapter.synchronized, "ciclo comum nÃ£o deve bloquear a sincronizaÃ§Ã£o")
	assert(ecosystem.resource_events == 0, "evento comum nÃ£o deve chamar handler de consumo")
	var resource_event := {
		"sequence": 2, "event_id": "event-2", "event_type": "environment.resource.consumed",
		"session_id": adapter.session_id, "payload": {},
	}
	adapter.call("_on_event", resource_event)
	assert(adapter.synchronized)
	assert(registry.resource_events == 1 and ecosystem.resource_events == 1)
	var discovery_event := {
		"sequence": 3, "event_id": "event-3", "event_type": "discovery.recorded",
		"payload": {"discovery": {}},
	}
	adapter.call("_on_event", discovery_event)
	assert(adapter.synchronized)
	assert(registry.discoveries == 1)
	assert(ecosystem.resource_events == 1, "descoberta não deve ser interpretada como consumo")
	var legacy_world := FakeWorld.new()
	root.add_child(legacy_world)
	adapter.world = legacy_world
	adapter.call("_on_event", {
		"sequence": 4, "event_id": "legacy-approach", "event_type": "action.completed",
		"payload": {
			"action_id": "legacy-action", "kind": "approach", "status": "succeeded",
			"result_perception": {
				"environment_id": adapter.environment_id,
				"fox_position": {"x": 2.0, "y": 1.0},
				"fox_heading_degrees": 90.0, "visible_objects": [], "resources": [],
			},
		},
	})
	assert(adapter.synchronized, "evento legado sem rota deve manter sincronização")
	assert(legacy_world.reconciled, "evento sem waypoints não pode deixar a pose fora da autoridade")
	assert(legacy_world.queued_path.is_empty(), "não sintetizar rota reta para evento legado")
	print("PASS: eventos comuns, consumo e descoberta roteados sem bloquear sync")
	quit(0)
