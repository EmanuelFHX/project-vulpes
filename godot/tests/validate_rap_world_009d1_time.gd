extends SceneTree

const TimeAdapter := preload("res://scripts/SimulationTimeVisualAdapter3D.gd")
const Atmosphere := preload("res://scripts/DayNightPreview3D.gd")

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var adapter := TimeAdapter.new()
	root.add_child(adapter)
	adapter.configure("session-mock", "environment-mock")
	var initial := _state(0, 1, 21_600_000_000, 21_600_000_000, 0.25)
	var contradictory := initial.duplicate(true)
	contradictory.solar_period = "noite"
	assert(not adapter.apply_state(contradictory, "snapshot", true), "período solar contraditório deve ser rejeitado")
	assert(adapter.apply_state(initial, "snapshot", true))
	var short_day_adapter := TimeAdapter.new()
	root.add_child(short_day_adapter)
	short_day_adapter.configure("session-mock", "environment-mock")
	var short_day := initial.duplicate(true)
	short_day.day_length_microseconds = 43_200_000_000
	short_day.start_time_microseconds = 10_800_000_000
	short_day.time_of_day_microseconds = 10_800_000_000
	short_day.solar_period = "amanhecer"
	assert(short_day_adapter.apply_state(short_day, "snapshot", true), "período solar respeita duração configurada do dia")
	short_day_adapter.queue_free()
	assert(adapter.get_diagnostics().status == "sincronizado por snapshot")
	var next := _state(21_600_000_000, 1, 43_200_000_000, 43_200_000_000, 0.5)
	assert(adapter.apply_state(next, "evento"))
	assert(not adapter.apply_state(next, "evento"), "duplicata não pode reaplicar a revisão")
	await create_timer(0.75).timeout
	assert(is_equal_approx(adapter.presentation_fraction, 0.5), "apresentação visual deve convergir")
	var stale := _state(0, 1, 21_600_000_000, 21_600_000_000, 0.25)
	assert(not adapter.apply_state(stale, "evento"), "evento antigo não pode retroceder o relógio")
	var unknown := next.duplicate(true)
	unknown.contract_version = 99
	assert(not adapter.apply_state(unknown, "evento"))
	assert(str(adapter.get_diagnostics().status).begins_with("contrato incompatível"))
	assert(adapter.apply_state(next, "snapshot", true), "snapshot reconcilia e prevalece")
	adapter.set_connection_state(false)
	assert(adapter.get_diagnostics().status == "desatualizado")
	adapter.queue_free()
	var atmosphere := Atmosphere.new()
	atmosphere.set_integrated_mode(true)
	atmosphere.set_day_fraction(0.8)
	atmosphere.set_preview_playing(true)
	assert(is_equal_approx(atmosphere.day_fraction, 0.5), "controles da prévia não alteram tempo integrado")
	assert(not atmosphere.is_preview_playing())
	atmosphere.set_authoritative_day_fraction(0.8)
	assert(is_equal_approx(atmosphere.day_fraction, 0.8), "estado autorizado atualiza atmosfera")
	atmosphere.free()
	print("RAP-WORLD-009D.1: adaptador temporal mock aprovado")
	quit(0)

func _state(elapsed: int, day: int, time_us: int, _start_us: int, fraction: float) -> Dictionary:
	return {
		"contract_id": "simulation_time", "contract_version": 1,
		"session_id": "session-mock", "environment_id": "environment-mock",
		"elapsed_simulation_microseconds": elapsed,
		"day_length_microseconds": 86_400_000_000,
		"start_day": 1, "start_time_microseconds": 21_600_000_000,
		"day": day, "time_of_day_microseconds": time_us,
		"day_fraction": fraction, "solar_period": _period(time_us),
		"solar_boundaries": {"madrugada_end_hour": 5, "amanhecer_end_hour": 7, "manha_end_hour": 12, "tarde_end_hour": 17, "entardecer_end_hour": 19},
		"revision": 0 if elapsed == 0 else 1,
		"last_action_id": null if elapsed == 0 else "action-1",
		"last_cycle_id": null if elapsed == 0 else "cycle-1",
		"last_action_duration_microseconds": elapsed,
		"origin": "backend_action_commit",
	}

func _period(time_us: int) -> String:
	var hour := time_us / 3600000000
	if hour < 5: return "madrugada"
	if hour < 7: return "amanhecer"
	if hour < 12: return "manhã"
	if hour < 17: return "tarde"
	if hour < 19: return "entardecer"
	return "noite"
