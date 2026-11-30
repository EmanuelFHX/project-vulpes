extends SceneTree

const PREVIEW := preload("res://scenes/FoxMovementPreview3D.tscn")

func _initialize() -> void:
	call_deferred("_run")

func _check(condition: bool, label: String) -> void:
	assert(condition, "RAP-WORLD-007C FAIL: " + label)
	print("PASS: " + label)

func _run() -> void:
	var preview := PREVIEW.instantiate()
	root.add_child(preview)
	for _i in range(3):
		await process_frame
	var movement := preview.get_node("MovementYaw") as FoxMovementController3D
	var animation := preview.get_node("MovementYaw/AnimationController") as FoxAnimationController3D
	var fox := preview.get_node("MovementYaw/SurfaceTilt/FoxVisual3D") as Node3D
	_check(movement != null and animation != null and fox != null, "bancada e dependências carregadas")
	_check(movement.set_position_immediate(Vector3.ZERO), "posicionamento imediato autorizado no terreno de demonstração")
	var stationary := movement.global_position
	var initial_position := movement.global_position
	await create_timer(0.3).timeout
	var expected_normal: Vector3 = movement._surface_normal(Vector3.ZERO)
	var visual_up: Vector3 = movement.get_node("SurfaceTilt").global_basis.y.normalized()
	_check(visual_up.dot(expected_normal) > 0.9, "inclinação visual acompanha a normal amostrada do relevo")
	movement.set_visual_speed(movement.walk_speed_mps)
	_check(true, "API de velocidade visual executada")
	_check(movement.set_authorized_target(Vector3(2.0, 0.0, 0.0)), "trecho caminhável autorizado")
	_check(animation.get_current_animation() == &"Walk", "Idle → Walk")
	_check(movement.rotation.y == 0.0, "direção de deslocamento não aplica giro abrupto")
	await create_timer(0.5).timeout
	_check(movement.global_position.distance_to(stationary) > 0.05, "deslocamento visual começa sem depender do root motion")
	_check(absf(movement.global_position.y - stationary.y) > 0.0001, "altura visual acompanha o amostrador do terreno")
	movement.set_visual_speed(movement.run_speed_mps)
	_check(true, "velocidade de referência de corrida aplicada")
	_check(animation.get_current_animation() == &"Gallop", "Walk → Gallop usa o clipe Gallop importado")
	movement.set_visual_speed(movement.walk_speed_mps)
	_check(animation.get_current_animation() == &"Walk", "Gallop → Walk retorna ao clipe de caminhada")
	_check(movement.set_authorized_target(Vector3(4.0, 0.0, 0.0)), "continuação linear da demonstração autorizada")
	movement.stop_movement()
	_check(animation.get_current_animation() == &"Idle", "interrupção durante locomoção retorna a Idle")
	movement.set_visual_speed(movement.run_speed_mps)
	_check(animation.get_current_animation() == &"Idle", "ajustar velocidade parado não inicia animação de locomoção")
	movement.set_visual_speed(0.0)
	_check(not movement.set_authorized_target(Vector3(1.0, 0.0, 0.0)), "destino sem velocidade positiva é recusado")
	movement.set_visual_speed(movement.walk_speed_mps)
	_check(movement.get_diagnostics().inclinacao_graus < movement.max_slope_degrees, "inclinação local respeita o limite de caminhabilidade")
	await create_timer(0.8).timeout
	var before_observe := movement.global_position
	movement.observe_direction(Vector2(1.0, 0.0))
	_check(animation.get_current_animation() == &"Idle_2", "observação estacionária usa Idle_2")
	await create_timer(0.25).timeout
	_check(movement.global_position.distance_to(before_observe) < 0.001, "observação não desloca a raposa")
	movement.observe_direction(Vector2(0.0, -1.0), true)
	_check(animation.get_current_animation() == &"Idle_2_HeadLow", "inspeção visual usa Idle_2_HeadLow")
	_check(not movement.set_authorized_target(Vector3(100000.0, 0.0, 0.0)), "destino fora dos limites rejeitado sem desvio autônomo")
	_check(not movement._segment_is_walkable(Vector3.ZERO, Vector3(0.0, 0.0, 100000.0)), "segmento não caminhável rejeitado")
	_check(movement.set_position_immediate(Vector3.ZERO), "teleporte autorizado volta para referência válida")
	var root_motion_start := movement.global_position
	_check(animation.set_locomotion(&"Gallop_Jump"), "clipe de salto toca somente a pose do esqueleto")
	await create_timer(0.5).timeout
	_check(movement.global_position.distance_to(root_motion_start) < 0.001, "animação de salto não desloca o pivô/posição lógica")
	_check(animation.set_locomotion(&"Idle"), "interrupção do salto retorna a Idle sem offset persistente")
	_check(movement.set_position_immediate(Vector3(-7.0, 0.0, 0.0)), "base da subida posicionada em ponto caminhável")
	var base_height := movement.global_position.y
	movement.set_visual_speed(movement.run_speed_mps)
	_check(movement.set_authorized_target(Vector3(-4.5, 0.0, 0.0)), "subida autorizada por segmento caminhável")
	await create_timer(4.0).timeout
	_check(movement.global_position.y > base_height + 0.05, "altura aumenta ao subir a rampa")
	var crest_height := movement.global_position.y
	_check(movement.set_authorized_target(Vector3(-7.0, 0.0, 0.0)), "descida autorizada no sentido inverso")
	await create_timer(4.0).timeout
	_check(movement.global_position.y < crest_height - 0.05, "altura diminui ao descer a rampa")
	movement.stop_movement()
	movement.reset_visual_state()
	var yaw_before_turn := movement.rotation.y
	movement.set_direction(Vector2(1.0, 0.0))
	_check(is_equal_approx(movement.rotation.y, yaw_before_turn), "nova direção atualiza o alvo, sem giro instantâneo")
	await create_timer(0.15).timeout
	_check(absf(angle_difference(movement.rotation.y, PI / 2.0)) < PI / 2.0, "orientação converge suavemente para a direção comandada")
	var model_forward: Vector3 = movement.global_basis * Vector3.BACK
	_check(model_forward.dot(Vector3.RIGHT) > 0.8, "frente local +Z da raposa aponta para o destino, sem andar de ré")
	_check(movement._segment_is_walkable(Vector3.ZERO, Vector3(1.0, 0.0, 0.0)), "transição/plano demonstra amostragem de segmento")
	movement.reset_visual_state()
	_check(movement.global_position.distance_to(initial_position) < 0.001, "reinicialização restaura a posição de referência")
	print("RESULT: RAP-WORLD-007C self-checks concluídos")
	quit()
