extends SceneTree

const Observatory := preload("res://scripts/CognitiveObservatoryPanel3D.gd")


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var panel := Observatory.new()
	root.add_child(panel)
	await process_frame
	assert((panel.get("_panel") as PanelContainer).theme != null, "Theme visual próprio não foi aplicado ao painel")
	panel.call("consume_snapshot", {
		"_stream_sequence": 4,
		"snapshot": {
			"biology": {"levels": {"health": 100, "energy": 80, "hunger": 20, "thirst": 25}},
			"behavior": {"curiosity": 0.6, "caution": 0.4, "persistence": 0.7, "familiarity": 0.2, "flexibility": 0.5},
			"simulation_time": {"day": 1, "time_of_day": "08:00:00"},
			"strategic_plan": {"objective": "Explorar", "status": "running"},
		},
		"cycles": [{"operational_rationale": "Examinar a clareira", "objective": "Explorar", "action_kind": "observe", "result_status": "succeeded", "simulation_time": {"time_of_day": "08:00:00"}}],
		"memories": [{"content": "A clareira foi visitada", "memory_type": "episodic"}],
		"hypotheses": [{"statement": "Pode haver alimento", "status": "pending", "evidence_count": 1}],
		"discoveries": [{"description": "Arbusto observado", "simulation_time": {"time_of_day": "08:00:00"}}],
		"diary": [{"day": 1, "text": "Explorou a clareira", "simulation_time": {"time_of_day": "08:00:00"}}],
	})
	var expected := {
		"Pensamentos": "Intenção declarada",
		"Memórias": "Hipóteses pendentes",
		"Descobertas": "Arbusto observado",
		"Diário": "Explorou a clareira",
		"Perfil": "Curiosidade",
	}
	for tab in expected:
		panel.call("_select_tab", tab)
		var content: RichTextLabel = panel.get("_content_label")
		assert(content.text.contains(expected[tab]), "aba sem conteúdo esperado: %s" % tab)
	panel.call("consume_event", {"event_type": "decision.accepted", "sequence": 10, "payload": {"cycle_id": "live-cycle", "declared_intention": "Quero investigar o som.", "operational_rationale": "O ruído foi percebido.", "objective": "Verificar ruído", "action": {"kind": "inspect"}}})
	panel.call("_select_tab", "Pensamentos")
	assert((panel.get("_content_label") as RichTextLabel).text.contains("Quero investigar o som."), "intenção no payload WebSocket não chegou à aba Pensamentos")
	assert((panel.get("_content_label") as RichTextLabel).text.contains("Ação solicitada · Investigação"), "ação aninhada no evento ao vivo não chegou à aba Pensamentos")
	assert((panel.get("_intention_label") as Label).text == "Quero investigar o som.", "card não mostra a intenção declarada")
	panel.set("_session_id", "test-session")
	panel.set("_base_url", "http://127.0.0.1:1")
	panel.set("_authorization_header", "Authorization: Bearer test")
	panel.call("consume_event", {"event_type": "presentation.mode", "sequence": 21,
		"payload": {"mode": "accelerated"}})
	assert(panel.get("_presentation_mode") == "accelerated" and not panel.get("_request_busy")
		and (panel.get("_pending_controls") as Array).is_empty(),
		"evento autoritativo de modo deve sincronizar a UI sem reenviar comando")
	panel.set("_request_busy", true)
	panel.call("set_simulation_speed", 5.0)
	panel.call("set_passive_activity_acceleration", true)
	var pending_controls: Array = panel.get("_pending_controls")
	assert(pending_controls.size() == 1, "mudanças de apresentação devem coalescer em um controle pendente")
	var presentation_update: Dictionary = JSON.parse_string(pending_controls[0]["body"])
	assert(presentation_update["simulation_speed"] == 5.0 and presentation_update["passive_activity_acceleration"] == true,
		"o controle pendente deve preservar as últimas escolhas do operador")
	panel.set("_request_busy", false)
	panel.set("_pending_controls", [])
	panel.call("consume_snapshot", {
		"snapshot": {
			"biology": {"levels": {"energy": 79.5}},
			"active_activity": {"kind": "rest", "status": "in_progress",
				"elapsed_simulation_microseconds": 3_720_000_000,
				"total_simulation_microseconds": 28_800_000_000,
				"energy_current": 79.5, "energy_target": 80.0,
				"energy_progress": 0.9, "simulation_speed": 10.0},
		},
	})
	var rest_status := str((panel.get("_activity_label") as Label).text)
	assert(rest_status.contains("1h 02min") and rest_status.contains("até 8h 00min")
		and rest_status.contains("79.5/80.0%") and rest_status.contains("10.0×"),
		"progresso do repouso deve informar horas, meta fisiológica e velocidade efetiva: %s" % rest_status)
	panel.call("consume_snapshot", {
		"snapshot": {"biology": {"levels": {"health": 100, "energy": 80, "hunger": 20, "thirst": 25}}, "simulation_time": {"day": 1, "time_of_day": "08:02:00"}},
		"cycles": [
			{"cycle_id": "live-cycle", "declared_intention": "Quero investigar o som.", "operational_rationale": "O ruído foi percebido.", "objective": "Verificar ruído", "action_kind": "inspect", "result_status": "succeeded"},
			{"cycle_id": "newer-cycle", "declared_intention": "Vou retomar a exploração.", "operational_rationale": "Retomar a exploração", "objective": "Explorar a mata", "action_kind": "approach", "result_status": "succeeded"},
		],
	})
	assert((panel.get("_intention_label") as Label).text == "Vou retomar a exploração.", "evento antigo prevaleceu sobre snapshot posterior")
	panel.call("consume_snapshot", {"_stream_sequence": 20, "snapshot": {}, "cycles": [{"declared_intention": "Vou observar o entorno.", "operational_rationale": "Estado mais recente", "action_kind": "observe"}]})
	panel.call("consume_event", {"sequence": 19, "event_type": "decision.accepted", "payload": {"operational_rationale": "Evento atrasado"}})
	assert((panel.get("_intention_label") as Label).text == "Vou observar o entorno.", "evento atrasado prevaleceu sobre snapshot mais recente")
	panel.call("consume_snapshot", {
		"snapshot": {"strategic_plan": {"status": "active", "declared_intention": "Quero mapear esta região.", "objective": "Explorar o entorno"}},
		"cycles": [{"status": "completed", "declared_intention_source": "active_plan", "declared_intention": "Quero mapear esta região.",
			"operational_rationale": null, "action_kind": "observe", "result_status": "succeeded"}],
	})
	assert((panel.get("_intention_label") as Label).text == "Quero mapear esta região.", "intenção original do plano ativo não foi preservada")
	assert(not (panel.get("_content_label") as RichTextLabel).text.contains("Execução da próxima etapa persistida"), "mensagem técnica do executor foi apresentada como pensamento")
	panel.call("_render_thought_flow", [
		{"operational_rationale": "Escolha explorar", "action_kind": "approach", "result_status": "succeeded", "plan_id": "p1", "simulation_time": {"time_of_day": "08:01"}},
		{"operational_rationale": "Escolha explorar", "action_kind": "approach", "result_status": "succeeded", "plan_id": "p1", "simulation_time": {"time_of_day": "08:00"}},
		{"operational_rationale": "Escolha explorar", "action_kind": "approach", "result_status": "succeeded", "plan_id": "p1", "simulation_time": {"time_of_day": "07:59"}},
	])
	var thought_flow: VBoxContainer = panel.get("_thought_flow")
	assert(thought_flow.get_child_count() == 3, "decisão sem intenção deve mostrar ação, justificativa e resultado")
	assert(str(thought_flow.get_child(0).get_child(1).text).contains("3 decisões"), "o fluxo não informa o agrupamento sem apagar ciclos")
	panel.call("consume_snapshot", {"snapshot": {"current_goal": {"objective": null}}, "cycles": [{"cycle_id": "null-cycle", "operational_rationale": null, "objective": null, "action_kind": null, "result_status": null}]})
	assert((panel.get("_intention_label") as Label).text == "Aguardando relato declarado.", "valores nulos foram apresentados como texto declarativo")
	assert(not (panel.get("_objective_label") as Label).text.contains("<null>") and not (panel.get("_activity_label") as Label).text.contains("<null>"), "campos nulos vazaram para os rótulos do cabeçalho")
	assert(not (panel.get("_content_label") as RichTextLabel).text.contains("<null>"), "campo nulo vazou como texto técnico")
	var tab_names := ["Pensamentos", "Memórias", "Descobertas", "Diário", "Perfil"]
	for index in tab_names.size():
		var key := InputEventKey.new()
		key.pressed = true
		key.keycode = KEY_F9 + index
		panel.call("_input", key)
		assert(panel.get("_active_tab") == tab_names[index], "atalho da aba não funciona: %s" % tab_names[index])
	var tabs: HBoxContainer = panel.get("_tabs")
	tabs.get_child(4).pressed.emit()
	assert(panel.get("_active_tab") == "Perfil", "botão nativo da aba Perfil não está conectado")
	for size in [Vector2i(280, 720), Vector2i(320, 720), Vector2i(1280, 720), Vector2i(1600, 900), Vector2i(1920, 1080)]:
		root.size = size
		await process_frame
		panel.call("_layout_panel")
		await process_frame
		var panel_rect: Rect2 = (panel.get("_panel") as Control).get_global_rect()
		assert(panel_rect.position.x >= 0.0 and panel_rect.end.x <= size.x and panel_rect.size.x > 0.0 and panel_rect.size.x <= size.x - 24.0 and (size.x < 700.0 or panel_rect.size.x <= size.x * 0.53), "largura responsiva inválida em %s rect=%s" % [size, panel_rect])
		for tab_button in tabs.get_children():
			var tab_rect: Rect2 = (tab_button as Control).get_global_rect()
			assert(tab_rect.position.x >= panel_rect.position.x and tab_rect.end.x <= panel_rect.end.x, "aba cortada em %s" % size)
	panel.set("_runtime_mode", "offline")
	panel.call("set_connection_status", "sincronizado")
	assert((panel.get("_status_label") as Label).text.contains("Offline") and (panel.get("_status_label") as Label).text.contains("Conectado"), "modo offline não identificado na interface")
	panel.set("_runtime_mode", "real")
	panel.call("consume_snapshot", {
		"snapshot": {"operation_status": "failed", "real_operation": {"status": "failed"}},
		"cycles": [{"status": "invalid_response", "result_error": "Formato das etapas do plano incompatível; nenhuma ação foi executada.",
			"simulation_time": {"time_of_day": "08:03:00"}}],
	})
	assert((panel.get("_status_label") as Label).text.contains("operação encerrada: Formato das etapas do plano incompatível"), "operação encerrada não refletiu o diagnóstico sanitizado do payload")
	var failed_flow: VBoxContainer = panel.get("_thought_flow")
	assert(str(failed_flow.get_child(failed_flow.get_child_count() - 1).get_child(1).text).contains("Formato das etapas do plano incompatível"), "falha cognitiva não foi explicada ao operador")
	panel.call("consume_snapshot", {
		"snapshot": {"operation_status": "running", "real_operation": {"status": "running"}},
		"cycles": [{"status": "invalid_response", "result_error": "Contrato da decisão incompatível; nenhuma ação foi executada."}],
	})
	var running_status := (panel.get("_status_label") as Label).text
	assert(running_status.to_lower().contains("decisão rejeitada") and not running_status.to_lower().contains("operação encerrada"), "falha isolada de ciclo foi confundida com término da operação: %s" % running_status)
	panel.call("consume_event", {"sequence": 21, "event_type": "cognition.inference.started", "payload": {"cycle_id": "waiting"}})
	assert((panel.get("_status_label") as Label).text.contains("Aguardando decisão da IA"), "Observatório não mostra inferência em andamento")
	panel.call("consume_event", {"sequence": 22, "event_type": "cognition.inference.finished", "payload": {"cycle_id": "waiting", "status": "provider_error", "error_type": "APITimeoutError", "error_stage": "read"}})
	assert((panel.get("_status_label") as Label).text.contains("Tempo limite da leitura excedido") and (panel.get("_status_label") as Label).text.contains("nenhuma ação executada"), "timeout de provider não foi descrito sem sugerir ação")
	panel.call("consume_snapshot", {
		"snapshot": {"operation_status": "failed", "real_operation": {"status": "failed"}},
		"cycles": [{"cycle_id": "waiting", "status": "provider_error", "result_error": "Tempo limite da leitura excedido; nenhuma ação foi executada."}],
	})
	assert((panel.get("_status_label") as Label).text.contains("operação encerrada: Tempo limite da leitura excedido"), "timeout final não foi apresentado como causa do encerramento")
	panel.call("consume_snapshot", {
		"snapshot": {"status": "active", "real_operation": {"status": "limit_reached", "max_actions": 8, "actions_reserved": 8}},
		"cycles": [{"status": "completed", "result_status": "succeeded"}],
	})
	panel.call("set_connection_status", "Conectado · histórico atualizado")
	var limited_status := (panel.get("_status_label") as Label).text
	assert(limited_status.contains("Conectado") and limited_status.contains("Existência ativa") and limited_status.contains("limite de ações atingido"), "conexão, existência e término por limite não foram distinguidos")
	var recent: PackedStringArray = panel.call("_recent_cycles_text", [
		{"action_kind": "approach", "result_status": "succeeded", "plan_id": "p1", "simulation_time": {"time_of_day": "08:00"}},
		{"action_kind": "approach", "result_status": "succeeded", "plan_id": "p1", "simulation_time": {"time_of_day": "08:01"}},
	])
	assert(recent.size() == 1 and recent[0].contains("×2"), "deslocamentos consecutivos não foram agrupados")
	var diary: String = str(panel.call("_records_text", [
		{"source": "cycle", "day": 1, "text": "Ciclo completed: approach", "evidence": {"action_kind": "approach", "result_status": "succeeded"}, "simulation_time": {"time_of_day": "08:00:01"}},
		{"source": "cycle", "day": 1, "text": "Ciclo completed: approach", "evidence": {"action_kind": "approach", "result_status": "succeeded"}, "simulation_time": {"time_of_day": "08:00:02"}},
	], "diary"))
	assert(diary.contains("Deslocamento realizado") and diary.contains("2 ações") and not diary.contains("Ciclo completed"), "diário não está amigável/agregado")
	var goal_diary: String = str(panel.call("_records_text", [{"source": "goal_transition", "day": null, "text": "Objetivo Exploring: active (deterministic selection)", "evidence": {"objective": "Explorar", "to_lifecycle": "active"}}], "diary"))
	assert(goal_diary.contains("Data virtual não informada") and goal_diary.contains("Explorar") and not goal_diary.contains("<null>"), "diário inventa ou exibe data nula")
	print("PASS: cinco abas usam os dados persistidos e não fabricam conteúdo")
	quit(0)
