extends Node
class_name SimulationTimeVisualAdapter3D
## Converts temporal v1 payloads to a short visual-only atmosphere transition.

signal presentation_fraction_changed(value: float)
signal diagnostics_changed(state: Dictionary)

const CONTRACT_ID := "simulation_time"
const CONTRACT_VERSION := 1
const DEFAULT_PRESENTATION_SECONDS := 0.6

var expected_session_id := ""
var expected_environment_id := ""
var authoritative: Dictionary = {}
var status := "sem contrato temporal"
var source := "nenhuma"
var presentation_fraction := 0.0
var _start_fraction := 0.0
var _target_fraction := 0.0
var _transition_elapsed := 0.0
var _transition_duration_seconds := DEFAULT_PRESENTATION_SECONDS
var _transition_active := false
var _presentation_paused := false
var _received_at_msec := -1

func configure(session_id: String, environment_id: String) -> void:
	expected_session_id = session_id
	expected_environment_id = environment_id
	authoritative.clear()
	status = "aguardando snapshot temporal"
	source = "nenhuma"
	_transition_active = false
	_emit_diagnostics()

func set_connection_state(connected: bool) -> void:
	if not connected:
		status = "desconectado" if authoritative.is_empty() else "desatualizado"
	elif authoritative.is_empty():
		status = "aguardando snapshot temporal"
	_emit_diagnostics()

func set_unavailable(reason: String) -> void:
	authoritative.clear()
	status = reason
	source = "nenhuma"
	_transition_active = false
	_emit_diagnostics()

func apply_state(value: Variant, origin: String, is_snapshot := false,
		presentation_duration_seconds := DEFAULT_PRESENTATION_SECONDS) -> bool:
	if typeof(value) != TYPE_DICTIONARY:
		return _reject("payload temporal ausente ou inválido")
	var incoming: Dictionary = value
	if str(incoming.get("contract_id", "")) != CONTRACT_ID:
		return _reject("contrato temporal incompatível")
	if not _is_integer_number(incoming.get("contract_version")) or int(incoming.contract_version) != CONTRACT_VERSION:
		return _reject("versão temporal desconhecida")
	if str(incoming.get("session_id", "")) != expected_session_id:
		return _reject("sessão temporal incompatível")
	if str(incoming.get("environment_id", "")) != expected_environment_id:
		return _reject("ambiente temporal incompatível")
	for key in ["revision", "elapsed_simulation_microseconds", "day_length_microseconds", "time_of_day_microseconds", "day", "start_day", "start_time_microseconds", "last_action_duration_microseconds"]:
		if not _is_integer_number(incoming.get(key)) or int(incoming[key]) < 0:
			return _reject("campo temporal inválido: " + key)
	var fraction: Variant = incoming.get("day_fraction")
	if typeof(fraction) not in [TYPE_FLOAT, TYPE_INT] or not is_finite(float(fraction)) or float(fraction) < 0.0 or float(fraction) >= 1.0:
		return _reject("fração do dia inválida")
	var day_length := int(incoming.day_length_microseconds)
	if day_length <= 0 or int(incoming.time_of_day_microseconds) >= day_length:
		return _reject("faixa do horário temporal inválida")
	var absolute_time := int(incoming.start_time_microseconds) + int(incoming.elapsed_simulation_microseconds)
	if int(incoming.start_day) < 1 or int(incoming.start_time_microseconds) >= day_length or int(incoming.day) != int(incoming.start_day) + floori(float(absolute_time) / float(day_length)):
		return _reject("dia não corresponde ao tempo acumulado")
	if int(incoming.time_of_day_microseconds) != absolute_time % day_length:
		return _reject("horário não corresponde ao tempo acumulado")
	if absf(float(fraction) - float(incoming.time_of_day_microseconds) / day_length) > 0.000001:
		return _reject("fração do dia não corresponde ao horário")
	var boundaries: Variant = incoming.get("solar_boundaries")
	if typeof(boundaries) != TYPE_DICTIONARY:
		return _reject("limites do período solar ausentes")
	var boundary_keys := ["madrugada_end_hour", "amanhecer_end_hour", "manha_end_hour", "tarde_end_hour", "entardecer_end_hour"]
	var prior_hour := 0
	for key in boundary_keys:
		if not _is_integer_number(boundaries.get(key)) or int(boundaries[key]) <= prior_hour or int(boundaries[key]) >= 24:
			return _reject("limites do período solar inválidos")
		prior_hour = int(boundaries[key])
	var scaled_time := int(incoming.time_of_day_microseconds) * 24
	var expected_period := "noite"
	for index in range(boundary_keys.size()):
		if scaled_time < int(boundaries[boundary_keys[index]]) * day_length:
			expected_period = ["madrugada", "amanhecer", "manhã", "tarde", "entardecer"][index]
			break
	if str(incoming.get("solar_period", "")) != expected_period:
		return _reject("período solar não corresponde ao horário")
	if str(incoming.get("origin", "")) != "backend_action_commit":
		return _reject("origem temporal não autorizada")
	if int(incoming.revision) == 0 and (incoming.get("last_action_id") != null or int(incoming.last_action_duration_microseconds) != 0):
		return _reject("metadados de ação incompatíveis com revisão inicial")
	var revision := int(incoming.revision)
	var prior_revision := int(authoritative.get("revision", -1))
	if revision < prior_revision:
		status = "evento temporal antigo ignorado"
		_emit_diagnostics()
		return false
	if revision == prior_revision and not authoritative.is_empty() and not is_snapshot:
		return false
	if revision > prior_revision + 1 and prior_revision >= 0 and not is_snapshot:
		status = "desatualizado: lacuna temporal; aguardando snapshot"
		_emit_diagnostics()
		return false
	authoritative = incoming.duplicate(true)
	source = origin
	status = "sincronizado" if origin == "evento" else "sincronizado por snapshot"
	_transition_duration_seconds = clampf(float(presentation_duration_seconds), 0.1, 14_400.0)
	_received_at_msec = Time.get_ticks_msec()
	_set_target(float(fraction), is_snapshot or prior_revision < 0)
	_emit_diagnostics()
	return true

func set_presentation_paused(paused: bool) -> void:
	_presentation_paused = paused

func _set_target(value: float, immediate: bool) -> void:
	_target_fraction = value
	if immediate:
		presentation_fraction = value
		_transition_active = false
		presentation_fraction_changed.emit(presentation_fraction)
		return
	_start_fraction = presentation_fraction
	_transition_elapsed = 0.0
	_transition_active = not is_equal_approx(_start_fraction, _target_fraction)
	if not _transition_active:
		presentation_fraction_changed.emit(presentation_fraction)

func _process(delta: float) -> void:
	if not _transition_active or _presentation_paused:
		return
	_transition_elapsed = minf(_transition_duration_seconds, _transition_elapsed + delta)
	var difference := fposmod(_target_fraction - _start_fraction + 0.5, 1.0) - 0.5
	var eased := smoothstep(0.0, 1.0, _transition_elapsed / _transition_duration_seconds)
	presentation_fraction = fposmod(_start_fraction + difference * eased, 1.0)
	if _transition_elapsed >= _transition_duration_seconds:
		presentation_fraction = _target_fraction
		_transition_active = false
	presentation_fraction_changed.emit(presentation_fraction)

func get_diagnostics() -> Dictionary:
	var elapsed := int(authoritative.get("elapsed_simulation_microseconds", 0))
	var time_us := int(authoritative.get("time_of_day_microseconds", 0))
	var day_length := maxi(1, int(authoritative.get("day_length_microseconds", 1)))
	var minutes := int(round(float(time_us) / day_length * 1440.0)) % 1440
	var authoritative_fraction := float(authoritative.get("day_fraction", 0.0))
	var divergence := absf(fposmod(authoritative_fraction - presentation_fraction + 0.5, 1.0) - 0.5)
	return {
		"status": status, "source": source,
		"contract_version": authoritative.get("contract_version", null),
		"session_id": authoritative.get("session_id", expected_session_id),
		"environment_id": authoritative.get("environment_id", expected_environment_id),
		"revision": authoritative.get("revision", null),
		"day": authoritative.get("day", null),
		"time": "%02d:%02d" % [minutes / 60, minutes % 60] if not authoritative.is_empty() else "indisponível",
		"elapsed_simulation_microseconds": elapsed if not authoritative.is_empty() else null,
		"last_action_duration_microseconds": authoritative.get("last_action_duration_microseconds", null),
		"solar_period": authoritative.get("solar_period", "indisponível"),
		"presentation_fraction": presentation_fraction,
		"presentation_pending": _transition_active,
		"presentation_remaining_seconds": maxf(0.0, _transition_duration_seconds - _transition_elapsed),
		"divergence_fraction": divergence,
		"age_milliseconds": Time.get_ticks_msec() - _received_at_msec if _received_at_msec >= 0 else null,
	}

func _reject(reason: String) -> bool:
	status = "contrato incompatível: " + reason
	_emit_diagnostics()
	return false

func _is_integer_number(value: Variant) -> bool:
	return typeof(value) in [TYPE_INT, TYPE_FLOAT] and is_finite(float(value)) and floorf(float(value)) == float(value)

func _emit_diagnostics() -> void:
	diagnostics_changed.emit(get_diagnostics())
