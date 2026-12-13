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
var _started_visual_commands: Dictionary = {}
var _playback_report_elapsed := 0.0
var virtual_seconds_per_real_second := 12.0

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
		"visual_playback": world.call("get_visual_playback_diagnostics") if world != null and world.has_method("get_visual_playback_diagnostics") else {},
		"simulation_time": time_visual.call("get_diagnostics") if time_visual != null else {},
		"entities": entity_registry.call("get_diagnostics") if entity_registry != null else {},
	}

func get_entity_registry() -> Node:
	return entity_registry

func _process(delta: float) -> void:
	if synchronized and world != null:
		_playback_report_elapsed += delta
		if _playback_report_elapsed >= 0.25:
			_playback_report_elapsed = 0.0
			var playback: Dictionary = world.call("get_visual_playback_diagnostics") if world.has_method("get_visual_playback_diagnostics") else {}
			var temporal: Dictionary = time_visual.call("get_diagnostics") if time_visual != null else {}
			var time_pending := bool(temporal.get("presentation_pending", false))
			var pending_actions := maxi(int(playback.get("pending_actions", 0)), 1 if time_pending else 0)
			var time_pending_us := int(float(temporal.get("presentation_remaining_seconds", 0.0))
				* virtual_seconds_per_real_second * 1000000.0) if time_pending else 0
			var pending_virtual_us := maxi(int(playback.get("pending_virtual_microseconds", 0)), time_pending_us)
			client.call("send_playback_status", pending_actions, pending_virtual_us)
			if time_visual != null:
				time_visual.call("set_presentation_paused", bool(playback.get("paused", false)))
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
		_started_visual_commands.clear()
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
		_started_visual_commands.clear()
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
		if world != null and world.has_method("set_virtual_time_scale"):
			virtual_seconds_per_real_second = float(payload.get("virtual_seconds_per_real_second", 12.0))
			world.call("set_virtual_time_scale", virtual_seconds_per_real_second)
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
		if not _apply_pose(payload.get("fox_position", {}), payload.get("fox_heading_degrees", null), true):
			return
		if action_visual != null:
			_apply_action_command(action_visual.call("reset_from_snapshot"))
			if payload.has("biology") and typeof(payload.get("biology")) == TYPE_DICTIONARY:
				_apply_action_command(action_visual.call("consume_life_state", payload.biology, "snapshot"))
			if typeof(payload.get("active_activity")) == TYPE_DICTIONARY and not payload.active_activity.is_empty():
				_apply_action_command(action_visual.call("consume_activity_snapshot", payload.active_activity))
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
	elif kind == "presentation.time_scale":
		virtual_seconds_per_real_second = float(payload.get("virtual_seconds_per_real_second", 12.0))
		if world != null and world.has_method("set_virtual_time_scale"):
			world.call("set_virtual_time_scale", virtual_seconds_per_real_second)
	elif kind in ["life.state_changed", "life.recovery.updated", "activity.progress"]:
		var temporal: Variant = payload.get("simulation_time", {})
		if temporal is Dictionary and not temporal.is_empty():
			var duration_us := int(payload.get("duration_us", 0))
			var transition_seconds := float(duration_us) / 1000000.0 / virtual_seconds_per_real_second
			if not bool(time_visual.call("apply_state", temporal, "evento", false, transition_seconds)):
				_fail("Evento de ciclo de vida contém contrato temporal incompatível.")
				return
		if action_visual != null and kind != "activity.progress":
			_apply_action_command(action_visual.call("consume_life_state", payload.get("state", {}), str(event.get("event_id", kind))))
	elif kind == "action.completed":
		var temporal: Variant = payload.get("simulation_time", {})
		var duration_us := int(temporal.get("last_action_duration_microseconds", 0)) if temporal is Dictionary else 0
		var transition_seconds := float(duration_us) / 1000000.0 / virtual_seconds_per_real_second
		if payload.has("simulation_time") and not bool(time_visual.call(
			"apply_state", payload.simulation_time, "evento", false, transition_seconds)):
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
	if synchronized and action_visual != null and kind in ["decision.accepted", "action.started", "action.completed", "action.rejected", "activity.progress", "activity.completed", "activity.interrupted"]:
		var action_command: Dictionary = action_visual.call("consume_event", event)
		if kind == "action.rejected" and action_command.get("state") != "rejected":
			action_command["visual_command"] = "neutral"
		if kind == "action.started":
			_started_visual_commands[str(payload.get("action_id", ""))] = action_command.duplicate(true)
		elif kind == "action.completed":
			var action_id := str(payload.get("action_id", ""))
			var started: Dictionary = _started_visual_commands.get(action_id, action_command)
			_started_visual_commands.erase(action_id)
			var path_value: Variant = payload.get("movement_path", [])
			if typeof(path_value) != TYPE_ARRAY:
				_fail("Evento de movimento contém trajetória inválida.")
				return
			var path: Array[Dictionary] = []
			for segment_value in path_value:
				if typeof(segment_value) != TYPE_DICTIONARY:
					_fail("Evento de movimento contém segmento inválido.")
					return
				var segment: Dictionary = segment_value
				if typeof(segment.get("from")) != TYPE_DICTIONARY or typeof(segment.get("to")) != TYPE_DICTIONARY:
					_fail("Evento de movimento contém coordenadas ausentes.")
					return
				var from_position: Dictionary = segment.from
				var to_position: Dictionary = segment.to
				path.append({
					"from": Spatial.python_to_godot(Vector2(float(from_position.x), float(from_position.y)), convention),
					"to": Spatial.python_to_godot(Vector2(float(to_position.x), float(to_position.y)), convention),
				})
			if str(payload.get("status", "")) != "succeeded":
				if world != null and not bool(world.call("is_visual_playback_pending")):
					world.call("apply_action_visual_command", {"visual_command": "neutral", "action": str(payload.get("kind", "")), "result": str(payload.get("status", ""))})
			elif world != null and world.has_method("enqueue_authoritative_action") and not (
				str(payload.get("kind", started.get("action", ""))) == "rest"
				and bool(payload.get("activity_continues", false))
			):
				if not payload.has("movement_path") and str(payload.get("kind", started.get("action", ""))) == "approach":
					# Legacy events lack A* segments; reconcile instead of inventing a straight path.
					var legacy_perception: Variant = payload.get("result_perception", {})
					if legacy_perception is Dictionary and not legacy_perception.is_empty() and not _apply_pose(
						legacy_perception.get("fox_position", {}), legacy_perception.get("fox_heading_degrees", null), true):
						return
				var temporal: Variant = payload.get("simulation_time", {})
				var duration_us := int(temporal.get("last_action_duration_microseconds", 0)) if temporal is Dictionary else 0
				if not bool(world.call("enqueue_authoritative_action", str(payload.get("kind", started.get("action", ""))),
					StringName(str(started.get("animation", "Idle"))), bool(started.get("loop", false)),
					str(payload.get("status", "")), path, duration_us)):
					_fail("A trajetória não pôde entrar na fila visual; sincronização exige snapshot.")
					return
		elif kind == "action.rejected":
			_started_visual_commands.erase(str(payload.get("action_id", "")))
			_apply_action_command(action_command)
		elif kind in ["activity.progress", "activity.completed", "activity.interrupted"]:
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

func _apply_pose(position: Variant, heading: Variant, reconcile: bool = false) -> bool:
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
		var method := "reconcile_authoritative_pose" if reconcile else "apply_authoritative_pose"
		spatial_divergence = str(world.call(method, authoritative_godot, Spatial.heading_to_yaw(authoritative_heading, convention)))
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
