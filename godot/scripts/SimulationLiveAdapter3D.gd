extends Node
class_name SimulationLiveAdapter3D

signal diagnostics_changed(state: Dictionary)
signal authoritative_snapshot_received(snapshot: Dictionary)
signal authoritative_event_received(event: Dictionary)

const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")
const Client := preload("res://scripts/LiveSocketClient.gd")
const ActionVisualAdapter := preload("res://scripts/SimulationActionVisualAdapter3D.gd")
const TimeVisualAdapter := preload("res://scripts/SimulationTimeVisualAdapter3D.gd")
const EntityRegistry := preload("res://scripts/SimulationEntityRegistry3D.gd")
const EcosystemVisuals := preload("res://scripts/SimulationEcosystemVisuals3D.gd")

@export var world_path := NodePath("..")
@export var expected_environment_id := Spatial.ENV_V2

var world: Node
var client: Node
var armed := false
var synchronized := false
var error_message := ""
var environment_id := ""
var convention := ""
var last_sequence := -1
var last_snapshot := ""
var authoritative_python := Vector2.ZERO
var authoritative_heading := 0.0
var authoritative_godot := Vector3.ZERO
var interpolated_godot := Vector3.ZERO
var visual_yaw := 0.0
var spatial_divergence := ""
var sync_state := "desconectado"
var protocol_version := 1
var session_id := ""
var action_visual: Node
var time_visual: Node
var entity_registry: Node
var ecosystem_visuals: Node

func _ready() -> void:
	world = get_node_or_null(world_path)
	client = Client.new()
	client.name = "LiveSocketClient"
	add_child(client)
	client.connection_changed.connect(_on_connection_changed)
	client.event_received.connect(_on_event)
	client.protocol_error.connect(_on_protocol_error)
	action_visual = ActionVisualAdapter.new()
	action_visual.name = "ActionVisualAdapter"
	add_child(action_visual)
	time_visual = TimeVisualAdapter.new()
	time_visual.name = "TimeVisualAdapter"
	add_child(time_visual)
	time_visual.presentation_fraction_changed.connect(_on_time_presentation_changed)
	entity_registry = EntityRegistry.new()
	entity_registry.name = "EntityRegistry"
	add_child(entity_registry)
	ecosystem_visuals = world.get_node_or_null("EcosystemVisuals") if world != null else null
	if world != null and world.has_signal("simulation_ready"):
		world.simulation_ready.connect(_on_world_ready)
	if world != null and world.get("_ready_emitted"):
		_on_world_ready()

func connect_session(value: String, port: int = 8000) -> bool:
	var clean := value.strip_edges()
	if armed:
		if clean == session_id and port == int(client.get("port")) and bool(client.get("auto_reconnect")):
			return true
		error_message = "Encerre a conexão atual antes de iniciar outra sessão."
		_emit_diagnostics()
		return false
	if clean.length() != 32 or not clean.is_valid_hex_number(false) or port < 1 or port > 65535:
		error_message = "Session ID (32 hex) ou porta inválida."
		_emit_diagnostics()
		return false
	if not Spatial.is_supported_environment(expected_environment_id):
		error_message = "Environment ID sem convenção espacial configurada."
		_emit_diagnostics()
		return false
	armed = true
	synchronized = false
	session_id = clean
	environment_id = ""
	convention = Spatial.convention_for_environment(expected_environment_id)
	error_message = ""
	time_visual.call("configure", clean, expected_environment_id)
	if not bool(entity_registry.call("configure", clean, expected_environment_id, convention, world)):
		armed = false
		_fail("Não foi possível configurar o registro de entidades para esta sessão/ambiente.")
		return false
	if world != null:
		world.call("set_integrated_mode", true)
	client.call("connect_to_session", clean, port)
	_emit_diagnostics()
	return true

func disconnect_session() -> void:
	if client != null:
		client.call("disconnect_from_session")
	if time_visual != null:
		time_visual.call("set_connection_state", false)
	synchronized = false
	sync_state = "desconectado"
	_emit_diagnostics()

func leave_integrated_mode() -> bool:
	if client != null and bool(client.get("auto_reconnect")):
		return false
	armed = false
	synchronized = false
	if world != null:
		world.call("set_integrated_mode", false)
	_emit_diagnostics()
	return true

func get_diagnostics() -> Dictionary:
	return {
		"connection": sync_state, "session_id": session_id, "environment_id": environment_id,
		"protocol_version": protocol_version, "coordinate_system": convention,
		"last_sequence": last_sequence, "last_snapshot": last_snapshot,
		"authoritative_python": authoritative_python, "authoritative_godot": authoritative_godot,
		"interpolated_godot": interpolated_godot, "authoritative_heading": authoritative_heading,
		"visual_yaw": visual_yaw, "sync_state": "sincronizado" if synchronized else "bloqueado" if not error_message.is_empty() else "aguardando snapshot",
		"spatial_divergence": spatial_divergence, "error": error_message,
		"action_visual": action_visual.call("get_diagnostics") if action_visual != null else {},
		"simulation_time": time_visual.call("get_diagnostics") if time_visual != null else {},
		"entities": entity_registry.call("get_diagnostics") if entity_registry != null else {},
	}

func get_entity_registry() -> Node:
	return entity_registry

func _process(_delta: float) -> void:
	if synchronized and world != null:
		var fox: Node3D = world.call("get_fox_visual")
		if fox != null:
			interpolated_godot = fox.global_position
			var forward: Vector3 = fox.global_basis * Vector3(0.0, 0.0, 1.0)
			visual_yaw = atan2(forward.x, forward.z)
	_emit_diagnostics()

func _on_world_ready() -> void:
	if armed and world != null:
		world.call("set_integrated_mode", true)

func _on_connection_changed(state: String) -> void:
	sync_state = state
	if state == "conectado":
		if time_visual != null:
			time_visual.call("set_connection_state", true)
		synchronized = false
		sync_state = "conectado; aguardando snapshot"
	elif state.begins_with("desconectado") or state.begins_with("falha ao conectar"):
		synchronized = false
		if entity_registry != null:
			entity_registry.call("invalidate")
		if time_visual != null:
			time_visual.call("set_connection_state", false)
		if action_visual != null:
			_apply_action_command(action_visual.call("disconnect_visual"))
	_emit_diagnostics()

func _on_protocol_error(message: String) -> void:
	error_message = message
	synchronized = false
	sync_state = "bloqueado por protocolo"
	if action_visual != null:
		_apply_action_command(action_visual.call("disconnect_visual"))
	_emit_diagnostics()

func _on_event(event: Dictionary) -> void:
	last_sequence = int(event.sequence)
	var kind: String = event.event_type
	var payload: Dictionary = event.payload
	if kind == "session.snapshot":
		var spatial_value: Variant = payload.get("spatial", {})
		if typeof(spatial_value) != TYPE_DICTIONARY:
			_fail("Snapshot sem metadados espaciais válidos.")
			return
		var spatial: Dictionary = spatial_value
		var incoming_id: String = str(spatial.get("environment_id", ""))
		var mapped := Spatial.convention_for_environment(incoming_id)
		if incoming_id != expected_environment_id or mapped.is_empty() or mapped != convention:
			_fail("Snapshot incompatível: ambiente/convenção não corresponde ao mundo carregado.")
			return
		if payload.has("simulation_time"):
			if not bool(time_visual.call("apply_state", payload.simulation_time, "snapshot", true)):
				_fail("Snapshot contém contrato temporal incompatível.")
				return
		else:
			time_visual.call("set_unavailable", "sessão histórica sem relógio autoritativo")
		var objects_value: Variant = payload.get("objects", [])
		var resources_value: Variant = payload.get("resources", [])
		if typeof(objects_value) != TYPE_ARRAY or typeof(resources_value) != TYPE_ARRAY:
			_fail("Snapshot contém listas de entidades/recursos inválidas.")
			return
		if not bool(entity_registry.call("configure", session_id, incoming_id, convention, world)):
			_fail("Snapshot não pôde associar o registro ao ambiente e à sessão.")
			return
		if not bool(entity_registry.call("apply_snapshot", objects_value, resources_value, last_sequence)):
			_fail("Snapshot contém entidades ou recursos inválidos; sincronização bloqueada.")
			return
		if Spatial.is_ecosystem_environment(incoming_id):
			var functional_entities: Variant = payload.get("functional_entities")
			if typeof(functional_entities) != TYPE_ARRAY or ecosystem_visuals == null or not bool(ecosystem_visuals.call("apply_authoritative_entities", functional_entities)):
				_fail("Snapshot do ecossistema ausente ou incompatível; ambiente não sincronizado.")
				return
		if not _apply_pose(payload.get("fox_position", {}), payload.get("fox_heading_degrees", null)):
			return
		if action_visual != null:
			_apply_action_command(action_visual.call("reset_from_snapshot"))
			if typeof(payload.get("biology", {})) == TYPE_DICTIONARY:
				_apply_action_command(action_visual.call("consume_life_state", payload.biology, "snapshot"))
		environment_id = incoming_id
		last_snapshot = str(event.timestamp)
		error_message = ""
		synchronized = true
		sync_state = "sincronizado"
		authoritative_snapshot_received.emit(payload)
	elif not synchronized:
		_fail("Evento recebido antes de um snapshot válido.")
		return
	elif kind == "cycle.started":
		var perception_value: Variant = payload.get("perception", {})
		if typeof(perception_value) != TYPE_DICTIONARY:
			_fail("Evento cycle.started sem percepção válida.")
			return
		var perception: Dictionary = perception_value
		if str(perception.get("environment_id", "")) != expected_environment_id:
			_fail("Percepção pertence a outro Environment ID.")
			return
		_apply_pose(perception.get("fox_position", {}), perception.get("fox_heading_degrees", null))
		if not bool(entity_registry.call("apply_incremental", perception.get("visible_objects", []), perception.get("resources", []), last_sequence)):
			_fail("Percepção contém entidades ou recursos inválidos; sincronização bloqueada.")
			return
	elif kind == "action.completed":
		if payload.has("simulation_time") and not bool(time_visual.call("apply_state", payload.simulation_time, "evento", false)):
			var time_diagnostics: Dictionary = time_visual.call("get_diagnostics")
			if str(time_diagnostics.get("status", "")).begins_with("contrato incompatível"):
				_fail("Evento contém contrato temporal incompatível.")
				return
		var perception_value: Variant = payload.get("result_perception", {})
		if perception_value != null and typeof(perception_value) != TYPE_DICTIONARY:
			_fail("Evento action.completed contém percepção de resultado inválida.")
			return
		var perception: Dictionary = perception_value if typeof(perception_value) == TYPE_DICTIONARY else {}
		if not perception.is_empty():
			if str(perception.get("environment_id", "")) != expected_environment_id:
				_fail("Resultado pertence a outro Environment ID.")
				return
			_apply_pose(perception.get("fox_position", {}), perception.get("fox_heading_degrees", null))
			if not bool(entity_registry.call("apply_incremental", perception.get("visible_objects", []), perception.get("resources", []), last_sequence)):
				_fail("Percepção de resultado contém entidades ou recursos inválidos; sincronização bloqueada.")
				return
	elif kind == "spatial.updated":
		var spatial_value: Variant = payload.get("spatial", {})
		if typeof(spatial_value) != TYPE_DICTIONARY:
			_fail("Evento spatial.updated sem payload espacial válido.")
			return
		var spatial: Dictionary = spatial_value
		if not spatial.has("environment_id") or str(spatial["environment_id"]) != expected_environment_id:
			_fail("Atualização espacial pertence a outro Environment ID.")
			return
		if spatial.has("current_position"):
			_apply_pose(spatial.current_position, null)
	elif kind in ["life.state_changed", "life.recovery.updated"]:
		if action_visual != null:
			_apply_action_command(action_visual.call("consume_life_state", payload.get("state", {}), str(event.get("event_id", kind))))
	if synchronized and action_visual != null and kind in ["decision.accepted", "action.started", "action.completed", "action.rejected"]:
		var action_command: Dictionary = action_visual.call("consume_event", event)
		if kind == "action.rejected" and action_command.get("state") != "rejected":
			action_command["visual_command"] = "neutral"
		_apply_action_command(action_command)
		if kind == "action.completed" and typeof(payload.get("result_perception", {})) == TYPE_DICTIONARY:
			var result_biology: Variant = payload.result_perception.get("biology", {})
			if typeof(result_biology) == TYPE_DICTIONARY and result_biology.has("life_status"):
				_apply_action_command(action_visual.call("consume_life_state", result_biology, str(payload.get("action_id", ""))))
	if synchronized and entity_registry != null:
		if kind == "environment.resource.consumed":
			if not bool(entity_registry.call("apply_environment_event", event)):
				_fail("Evento de consumo contém dados de recurso inválidos.")
				return
			if Spatial.is_ecosystem_environment(environment_id) and (
				ecosystem_visuals == null
				or not bool(ecosystem_visuals.call("apply_resource_event", event, environment_id, session_id))
			):
				_fail("Evento de consumo não corresponde a uma entidade visual do ecossistema.")
				return
		elif kind == "discovery.recorded":
			if not bool(entity_registry.call("apply_discovery", payload.get("discovery", {}), last_sequence)):
				_fail("Evento de descoberta contém referência inválida.")
				return
	authoritative_event_received.emit(event)
	_emit_diagnostics()

func _apply_action_command(command: Dictionary) -> void:
	if world != null and world.has_method("apply_action_visual_command"):
		world.call("apply_action_visual_command", command)

func _on_time_presentation_changed(fraction: float) -> void:
	if world != null and world.has_method("apply_authoritative_time_visual"):
		world.call("apply_authoritative_time_visual", fraction)

func _apply_pose(position: Variant, heading: Variant) -> bool:
	if typeof(position) != TYPE_DICTIONARY or not position.has("x") or not position.has("y"):
		_fail("Pose autoritativa sem posição XY válida.")
		return false
	var px := float(position.x)
	var py := float(position.y)
	if not is_finite(px) or not is_finite(py):
		_fail("Pose contém coordenadas não finitas.")
		return false
	if heading != null:
		if typeof(heading) not in [TYPE_INT, TYPE_FLOAT] or not is_finite(float(heading)):
			_fail("Heading autoritativo inválido.")
			return false
		authoritative_heading = float(heading)
	authoritative_python = Vector2(px, py)
	authoritative_godot = Spatial.python_to_godot(authoritative_python, convention)
	if world != null:
		spatial_divergence = str(world.call("apply_authoritative_pose", authoritative_godot, Spatial.heading_to_yaw(authoritative_heading, convention)))
	return true

func _fail(message: String) -> void:
	error_message = message
	synchronized = false
	sync_state = "bloqueado"
	if entity_registry != null:
		entity_registry.call("invalidate")
	_emit_diagnostics()

func _emit_diagnostics() -> void:
	if world != null and world.has_method("set_temporal_diagnostics") and time_visual != null:
		world.call("set_temporal_diagnostics", time_visual.call("get_diagnostics"))
	diagnostics_changed.emit(get_diagnostics())
