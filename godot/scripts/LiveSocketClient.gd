extends Node

signal connection_changed(state: String)
signal event_received(event: Dictionary)
signal protocol_error(message: String)

const RETRY_SECONDS := 2.0
var session_id := ""
var port := 8000
var peer := WebSocketPeer.new()
var last_sequence := -1
var stream_epoch := ""
var retry_elapsed := 0.0
var auto_reconnect := false
var was_open := false
var awaiting_snapshot := true

func send_playback_status(pending_actions: int, pending_virtual_microseconds: int = 0) -> void:
	if peer.get_ready_state() == WebSocketPeer.STATE_OPEN:
		peer.send_text(JSON.stringify({"type": "viewer.playback", "pending_actions": clampi(pending_actions, 0, 128),
			"pending_virtual_microseconds": maxi(0, pending_virtual_microseconds)}))

func connect_to_session(value: String, server_port := 8000) -> void:
	auto_reconnect = true
	session_id = value.strip_edges()
	port = server_port
	last_sequence = -1
	retry_elapsed = 0.0
	_open()

func disconnect_from_session() -> void:
	auto_reconnect = false
	if peer.get_ready_state() != WebSocketPeer.STATE_CLOSED:
		peer.close(1000, "Observer disconnected")
	was_open = false
	connection_changed.emit("desconectado")

func _process(delta: float) -> void:
	peer.poll()
	var state := peer.get_ready_state()
	if state == WebSocketPeer.STATE_OPEN:
		if not was_open:
			was_open = true
			connection_changed.emit("conectado")
		while peer.get_available_packet_count() > 0:
			var packet := peer.get_packet()
			if not peer.was_string_packet():
				protocol_error.emit("O servidor enviou um pacote não textual.")
				_reconnect_now()
				return
			if not _consume_packet(packet.get_string_from_utf8()):
				return
	elif state == WebSocketPeer.STATE_CLOSED:
		if was_open:
			was_open = false
			if auto_reconnect:
				connection_changed.emit("desconectado; tentando reconectar")
			else:
				connection_changed.emit("desconectado")
		if auto_reconnect:
			retry_elapsed += delta
			if retry_elapsed >= RETRY_SECONDS:
				retry_elapsed = 0.0
				_open()

func _open() -> void:
	peer = WebSocketPeer.new()
	_begin_snapshot_epoch()
	var url := "ws://127.0.0.1:%d/ws/sessions/%s" % [port, session_id]
	var token := OS.get_environment("VULPES_OBSERVATORY_TOKEN")
	if not token.is_empty():
		peer.set_handshake_headers(PackedStringArray(["Authorization: Bearer %s" % token]))
	var result := peer.connect_to_url(url)
	if result != OK:
		connection_changed.emit("falha ao conectar (%s); tentando novamente" % error_string(result))
		return
	connection_changed.emit("conectando")

func _consume_packet(raw: String) -> bool:
	var parsed = JSON.parse_string(raw)
	if typeof(parsed) != TYPE_DICTIONARY:
		protocol_error.emit("Mensagem WebSocket não é um objeto JSON.")
		_reconnect_now()
		return false
	var event: Dictionary = parsed
	for key in ["schema_version", "session_id", "event_id", "sequence", "event_type", "timestamp", "payload"]:
		if not event.has(key):
			protocol_error.emit("Evento sem campo obrigatório: %s" % key)
			_reconnect_now()
			return false
	var version_value: Variant = event["schema_version"]
	if typeof(version_value) not in [TYPE_INT, TYPE_FLOAT] or not is_finite(float(version_value)) or float(version_value) != 1.0 or typeof(event["session_id"]) != TYPE_STRING or event["session_id"] != session_id:
		protocol_error.emit("Versão ou sessão do evento não corresponde à assinatura.")
		_reconnect_now()
		return false
	var sequence_value = event["sequence"]
	if typeof(event["event_id"]) != TYPE_STRING or str(event["event_id"]).is_empty() or typeof(event["event_type"]) != TYPE_STRING or str(event["event_type"]).is_empty() or typeof(event["timestamp"]) != TYPE_STRING or typeof(sequence_value) not in [TYPE_INT, TYPE_FLOAT] or typeof(event["payload"]) != TYPE_DICTIONARY:
		protocol_error.emit("Envelope contém identificador, tipo, timestamp, sequência ou payload inválido.")
		_reconnect_now()
		return false
	var sequence_float := float(sequence_value)
	if not is_finite(sequence_float) or sequence_float != floor(sequence_float):
		protocol_error.emit("A sequência do evento não é um inteiro válido.")
		_reconnect_now()
		return false
	var sequence := int(sequence_float)
	if event["event_type"] == "session.snapshot":
		var incoming_epoch := str(event.get("stream_epoch", "legacy"))
		if incoming_epoch.is_empty():
			protocol_error.emit("Snapshot sem identidade de stream válida.")
			_reconnect_now()
			return false
		if not awaiting_snapshot and incoming_epoch == stream_epoch and sequence < last_sequence:
			return true
		stream_epoch = incoming_epoch
		last_sequence = sequence
		awaiting_snapshot = false
		event_received.emit(event)
		return true
	if awaiting_snapshot:
		protocol_error.emit("Aguardando snapshot inicial para estabelecer a sequência da sessão.")
		_reconnect_now()
		return false
	if str(event.get("stream_epoch", "legacy")) != stream_epoch:
		protocol_error.emit("Evento pertence a outra época de stream; aguardando snapshot.")
		_reconnect_now()
		return false
	if sequence <= last_sequence:
		return true # duplicate or stale message
	if sequence != last_sequence + 1:
		protocol_error.emit("Lacuna na sequência; reconectando para receber novo snapshot.")
		_reconnect_now()
		return false
	last_sequence = sequence
	event_received.emit(event)
	return true

func _reconnect_now() -> void:
	if peer.get_ready_state() != WebSocketPeer.STATE_CLOSED:
		peer.close(1012, "Resynchronize from snapshot")
	was_open = false
	retry_elapsed = 0.0
	_begin_snapshot_epoch()

func _begin_snapshot_epoch() -> void:
	last_sequence = -1
	awaiting_snapshot = true
