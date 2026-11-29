extends Node
class_name World3DLiveViewer

const LiveSocketClient := preload("res://scripts/LiveSocketClient.gd")
@export var fox_path: NodePath
@export var camera_path: NodePath
@export var terrain_root_path: NodePath
@export var authoring_root_path: NodePath

var fox: Node3D
var camera: FlyCamera3D
var terrain_root: Node3D
var authoring_root: Node
var client: Node
var session_input: LineEdit
var status_label: Label
var last_sequence := -1

func _ready() -> void:
	fox = get_node_or_null(fox_path) as Node3D
	camera = get_node_or_null(camera_path) as FlyCamera3D
	terrain_root = get_node_or_null(terrain_root_path) as Node3D
	authoring_root = get_node_or_null(authoring_root_path)
	client = LiveSocketClient.new()
	add_child(client)
	client.connect("connection_changed", _on_connection_changed)
	client.connect("event_received", _on_event)
	client.connect("protocol_error", _on_protocol_error)
	_build_controls()
	if camera != null and fox != null:
		camera.set_follow_target(fox)
	await get_tree().physics_frame
	if fox != null:
		var start := fox.global_position
		fox.global_position.y = _terrain_height(start.x, start.z)

func _build_controls() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var panel := PanelContainer.new()
	panel.position = Vector2(18, 18)
	panel.custom_minimum_size = Vector2(360, 92)
	layer.add_child(panel)
	var column := VBoxContainer.new()
	panel.add_child(column)
	var title := Label.new()
	title.text = "Mundo 3D · observador somente leitura"
	column.add_child(title)
	var row := HBoxContainer.new()
	column.add_child(row)
	session_input = LineEdit.new()
	session_input.placeholder_text = "ID da sessão"
	session_input.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	row.add_child(session_input)
	var connect_button := Button.new()
	connect_button.text = "Conectar"
	connect_button.pressed.connect(_connect_session)
	row.add_child(connect_button)
	var export_button := Button.new()
	export_button.text = "Exportar JSON"
	export_button.pressed.connect(_export_scene)
	row.add_child(export_button)
	status_label = Label.new()
	status_label.text = "Sem sessão · F alterna câmera livre/seguimento"
	column.add_child(status_label)

func _connect_session() -> void:
	var session_id := session_input.text.strip_edges()
	if session_id.is_empty():
		status_label.text = "Informe o identificador de uma sessão existente."
		return
	last_sequence = -1
	client.call("connect_to_session", session_id)
	status_label.text = "Conectando para observação · nenhum ciclo será iniciado."

func _export_scene() -> void:
	if authoring_root == null:
		status_label.text = "Cena de autoria não encontrada; exporte pelo Inspector do root."
		return
	authoring_root.call("export_manifest")
	status_label.text = "Exportação solicitada · confira a saída do Godot."

func disconnect_from_session() -> void:
	client.call("disconnect_from_session")

func _on_connection_changed(state: String) -> void:
	status_label.text = "WebSocket · %s · sequência %d" % [state, last_sequence]

func _on_protocol_error(message: String) -> void:
	status_label.text = "WebSocket · erro de protocolo: %s" % message

func _on_event(event: Dictionary) -> void:
	var kind := str(event.get("event_type", ""))
	var sequence := int(event.get("sequence", -1))
	last_sequence = sequence
	var payload: Dictionary = event.get("payload", {})
	if kind == "session.snapshot":
		_set_fox_from_python(payload.get("fox_position", {}))
		var biology: Dictionary = payload.get("biology", {})
		var visible: Array = payload.get("objects", [])
		var seen_ids: Array[String] = []
		for item in visible:
			if item is Dictionary:
				seen_ids.append(str(item.get("object_id", "")))
		status_label.text = "Snapshot · %s · pos %s · percebe %s · biologia %s · seq %d" % [
			str(payload.get("operation_status", payload.get("status", "?"))),
			str(payload.get("fox_position", {})), str(seen_ids), str(biology), sequence
		]
		return
	var state: Variant = payload.get("result_perception", payload.get("perception", {}))
	if state is Dictionary and state.has("fox_position"):
		_set_fox_from_python(state["fox_position"])
	elif payload.has("position") and payload["position"] is Dictionary:
		_set_fox_from_python(payload["position"])
	status_label.text = "seq %d · %s" % [sequence, kind]

func _set_fox_from_python(position: Variant) -> void:
	if fox == null or not (position is Dictionary):
		return
	var x := float(position.get("x", 0.0))
	var north := float(position.get("y", 0.0))
	var height := _terrain_height(x, north)
	fox.global_position = Vector3(x, height, north)

func _terrain_height(x: float, z: float) -> float:
	if terrain_root == null or terrain_root.get_world_3d() == null:
		return 0.0
	var query := PhysicsRayQueryParameters3D.create(Vector3(x, 1000, z), Vector3(x, -1000, z), 4)
	query.collide_with_areas = false
	var hit := terrain_root.get_world_3d().direct_space_state.intersect_ray(query)
	return float(hit.position.y) if not hit.is_empty() else 0.0
