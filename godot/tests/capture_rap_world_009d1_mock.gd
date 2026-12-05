extends SceneTree

const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")
const DAY_US := 86_400_000_000
const START_US := 19_800_000_000

func _initialize() -> void:
	call_deferred("_capture")

func _capture() -> void:
	var world := (load("res://scenes/SimulationWorld3D.tscn") as PackedScene).instantiate()
	root.add_child(world)
	for frame in range(45):
		await process_frame
	var live: Node = world.get_node("LiveAdapter")
	var temporal: Node = live.get_node("TimeVisualAdapter")
	temporal.call("configure", "visual-mock-session", Spatial.ENV_V2)
	world.call("set_integrated_mode", true)
	world.call("set_interface_mode", &"imersivo")
	world.call("set_camera_mode", &"aerea")
	world.call("set_camera_height", 86.0)
	world.call("set_aerial_camera_follow", false)
	var times := [
		["amanhecer", 21_600_000_000, 1],
		["manha", 32_400_000_000, 1],
		["meio-dia", 43_200_000_000, 1],
		["entardecer", 64_800_000_000, 1],
		["noite", 75_600_000_000, 1],
		["transicao-dia-2", 21_600_000_000, 2],
	]
	var prior_elapsed := 0
	for index in range(times.size()):
		var item: Array = times[index]
		var name: String = item[0]
		var tod_us: int = item[1]
		var day: int = item[2]
		var elapsed := (day - 1) * DAY_US + tod_us - START_US
		var state := {
			"contract_id": "simulation_time", "contract_version": 1,
			"session_id": "visual-mock-session", "environment_id": Spatial.ENV_V2,
			"elapsed_simulation_microseconds": elapsed,
			"day_length_microseconds": DAY_US, "start_day": 1,
			"start_time_microseconds": START_US, "day": day,
			"time_of_day_microseconds": tod_us, "day_fraction": float(tod_us) / DAY_US,
			"solar_period": _period(tod_us),
			"solar_boundaries": {"madrugada_end_hour": 5, "amanhecer_end_hour": 7, "manha_end_hour": 12, "tarde_end_hour": 17, "entardecer_end_hour": 19},
			"revision": index,
			"last_action_id": null if index == 0 else "mock-action-%d" % index,
			"last_cycle_id": null if index == 0 else "mock-cycle-%d" % index,
			"last_action_duration_microseconds": 0 if index == 0 else elapsed - prior_elapsed,
			"origin": "backend_action_commit",
		}
		var accepted: bool = temporal.call("apply_state", state, "snapshot" if index == 0 else "evento", index == 0)
		assert(accepted, "payload temporal mock inválido: " + name + " / " + str(temporal.call("get_diagnostics")))
		for frame in range(50):
			await process_frame
		var output := ProjectSettings.globalize_path("res://screenshots/rap-world-009d1-%s.png" % name)
		var error := get_root().get_texture().get_image().save_png(output)
		assert(error == OK, "captura indisponível: " + output)
		print("RAP-WORLD-009D.1 mock capture: ", output)
		prior_elapsed = elapsed
	world.queue_free()
	await process_frame
	quit(0)

func _period(time_us: int) -> String:
	var hour := float(time_us) / 3_600_000_000.0
	if hour < 5.0:
		return "madrugada"
	if hour < 7.0:
		return "amanhecer"
	if hour < 12.0:
		return "manhã"
	if hour < 17.0:
		return "tarde"
	if hour < 19.0:
		return "entardecer"
	return "noite"
