extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var scene := load("res://scenes/WorldScalePreview3D.tscn") as PackedScene
	assert(scene != null, "Cena experimental de mundo deve carregar")
	var preview := scene.instantiate() as Node3D
	root.add_child(preview)
	await process_frame
	await process_frame
	var movement := preview.get_node("MovementRoot") as FoxMovementController3D
	var terrain := preview.get_node("World/WorldGeography3D/Terrain/TerrainMesh")
	var world := preview.get_node("World")
	var scale_preview: Node = preview
	assert(movement != null and terrain != null, "Controlador deve conectar ao sampler geográfico")
	var total := 0
	for node in world.find_children("*", "MultiMeshInstance3D", true, false):
		var batch := node as MultiMeshInstance3D
		if batch.multimesh != null:
			total += batch.multimesh.instance_count
	assert(total == 10009, "A prévia deve manter os 10.009 fragmentos MultiMesh da composição otimizada")
	var sample := _find_batch(world, "Plane_005")
	assert(sample != null, "Batch mapeado para a grama grass.tscn deve existir")
	var count_before: int = sample.multimesh.instance_count
	var original_buffer: PackedFloat32Array = sample.multimesh.buffer
	var pine_batch := _find_batch(world, "Cylinder_018")
	var birch_batch := _find_batch(world, "Cube")
	assert(pine_batch != null and birch_batch != null, "Batches de pinheiro e bétula mapeados pela auditoria devem existir")
	var pine_before: PackedFloat32Array = pine_batch.multimesh.buffer
	var birch_before: PackedFloat32Array = birch_batch.multimesh.buffer
	scale_preview.call("_set_proposal", true)
	var changed_buffer: PackedFloat32Array = sample.multimesh.buffer
	assert(sample.multimesh.instance_count == count_before, "Proposta mantém contagem de instâncias")
	assert(absf(_axis_ratio(original_buffer, changed_buffer) - 0.50) < 0.01, "Grama alta reduzida à faixa proposta")
	assert(changed_buffer.slice(9, 12) == original_buffer.slice(9, 12), "Proposta preserva posições dos elementos")
	assert(absf(_axis_ratio(pine_before, pine_batch.multimesh.buffer) - 3.0) < 0.01, "Pinheiros seguem fator experimental 3×")
	assert(absf(_axis_ratio(birch_before, birch_batch.multimesh.buffer) - 2.25) < 0.01, "Bétulas seguem fator experimental 2,25×")
	scale_preview.call("_set_proposal", false)
	assert(sample.multimesh.buffer == original_buffer, "Escala atual restaura o buffer de transform exato")
	for location_index in range(5):
		scale_preview.call("_select_location", location_index)
		var status := String(scale_preview.get("_status").text)
		if status.contains("fora da área caminhável"):
			print("LOCATION_LIMITED index=%d %s" % [location_index, status])
		else:
			assert(terrain.call("is_walkable_at", movement._reference.x, movement._reference.z, movement.max_slope_degrees), "Localização aceita deve ser caminhável")
	scale_preview.call("_set_proposal", true)
	assert(movement.set_position_immediate(Vector3.ZERO), "Raposa deve voltar à clareira por comando explícito")
	movement.set_authorized_speed(2.0)
	var start := movement._reference
	assert(movement.set_authorized_target(start + Vector3(5.0, 0.0, 0.0)), "Velocidade externa acima do ciclo deve continuar autorizável")
	await create_timer(0.25).timeout
	var diagnostics := movement.get_diagnostics()
	assert(is_equal_approx(float(diagnostics.velocidade_comandada), 2.0), "Velocidade comandada não é limitada pela referência do clipe")
	assert(float(diagnostics.velocidade_visual) > 0.0 and float(diagnostics.velocidade_visual) < 2.0, "Velocidade visual acelera suavemente de forma independente")
	assert(float(diagnostics.playback_multiplier) <= movement.max_animation_playback_multiplier, "Multiplicador de animação respeita apenas o limite visual configurado")
	movement.stop_movement()
	assert(String(movement.get_diagnostics().animacao) == "Idle", "Interrupção retorna ao repouso")
	for camera_mode in range(5):
		scale_preview.set("_mode", camera_mode)
		assert((scale_preview.call("_camera_goal") as Vector3).is_finite(), "Modo de câmera %d produz alvo válido" % camera_mode)
	print("PASS: inventário, restauração, escala experimental, sampler, velocidades e cinco câmeras")
	preview.queue_free()
	await process_frame
	quit()

func _find_batch(world: Node, mesh_name: String) -> MultiMeshInstance3D:
	for node in world.find_children("*", "MultiMeshInstance3D", true, false):
		var batch := node as MultiMeshInstance3D
		if batch.multimesh != null and batch.multimesh.mesh != null and batch.multimesh.mesh.resource_name == mesh_name:
			return batch
	return null

func _axis_ratio(before: PackedFloat32Array, after: PackedFloat32Array) -> float:
	return Vector3(after[0], after[1], after[2]).length() / maxf(Vector3(before[0], before[1], before[2]).length(), 0.0001)
