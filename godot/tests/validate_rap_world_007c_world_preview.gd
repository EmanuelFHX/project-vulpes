extends SceneTree

const WORLD_PREVIEW := preload("res://scenes/FoxWorldMovementPreview3D.tscn")

func _initialize() -> void:
	call_deferred("_run")

func _check(condition: bool, label: String) -> void:
	assert(condition, "RAP-WORLD-007C WORLD FAIL: " + label)
	print("PASS: " + label)

func _run() -> void:
	var preview := WORLD_PREVIEW.instantiate()
	root.add_child(preview)
	await process_frame
	var movement := preview.get_node("MovementRoot") as FoxMovementController3D
	preview.call("_select_route", 0)
	_check(bool(preview.call("_position_route_start")), "início de percurso fixo aprovado pelo sampler")
	preview.call("_start_route")
	_check(bool(preview.get("_route_active")), "percurso demonstrativo iniciado por comando")
	var initial := movement.global_position
	preview.call("_on_speed_changed", 0.0)
	_check(not bool(preview.get("_route_active")), "slider em zero cancela a sequência de demonstração")
	_check(not bool(preview.get("_segment_started")), "parada não é confundida com chegada ao waypoint")
	await create_timer(0.4).timeout
	_check(movement.global_position.distance_to(initial) < 0.001, "nenhum segmento seguinte inicia após parada")
	print("RESULT: world preview controls passed")
	quit()
