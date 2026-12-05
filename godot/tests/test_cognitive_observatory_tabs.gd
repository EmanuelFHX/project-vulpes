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
	panel.call("consume_event", {"event_type": "decision.accepted", "sequence": 10, "payload": {"cycle_id": "live-cycle", "operational_rationale": "Investigar o som", "objective": "Verificar ruído", "action": {"kind": "inspect"}}})
	panel.call("_select_tab", "Pensamentos")
	assert((panel.get("_content_label") as RichTextLabel).text.contains("Investigar o som"), "intenção no payload WebSocket não chegou à aba Pensamentos")
	assert((panel.get("_content_label") as RichTextLabel).text.contains("Ação solicitada · Investigação"), "ação aninhada no evento ao vivo não chegou à aba Pensamentos")
	assert((panel.get("_intention_label") as Label).text == "Investigar o som", "card não mostra a intenção declarada")
	panel.call("consume_snapshot", {
		"snapshot": {"biology": {"levels": {"health": 100, "energy": 80, "hunger": 20, "thirst": 25}}, "simulation_time": {"day": 1, "time_of_day": "08:02:00"}},
		"cycles": [
			{"cycle_id": "live-cycle", "operational_rationale": "Investigar o som", "objective": "Verificar ruído", "action_kind": "inspect", "result_status": "succeeded"},
			{"cycle_id": "newer-cycle", "operational_rationale": "Retomar a exploração", "objective": "Explorar a mata", "action_kind": "approach", "result_status": "succeeded"},
		],
	})
	assert((panel.get("_intention_label") as Label).text == "Retomar a exploração", "evento antigo prevaleceu sobre snapshot posterior")
	panel.call("consume_snapshot", {"_stream_sequence": 20, "snapshot": {}, "cycles": [{"operational_rationale": "Estado mais recente", "action_kind": "observe"}]})
	panel.call("consume_event", {"sequence": 19, "event_type": "decision.accepted", "payload": {"operational_rationale": "Evento atrasado"}})
	assert((panel.get("_intention_label") as Label).text == "Estado mais recente", "evento atrasado prevaleceu sobre snapshot mais recente")
	panel.call("_render_thought_flow", [
		{"operational_rationale": "Escolha explorar", "action_kind": "approach", "result_status": "succeeded", "plan_id": "p1", "simulation_time": {"time_of_day": "08:01"}},
		{"operational_rationale": "Escolha explorar", "action_kind": "approach", "result_status": "succeeded", "plan_id": "p1", "simulation_time": {"time_of_day": "08:00"}},
		{"operational_rationale": "Escolha explorar", "action_kind": "approach", "result_status": "succeeded", "plan_id": "p1", "simulation_time": {"time_of_day": "07:59"}},
	])
	var thought_flow: VBoxContainer = panel.get("_thought_flow")
	assert(thought_flow.get_child_count() == 2, "decisões repetidas não foram compactadas no fluxo cognitivo")
	assert(str(thought_flow.get_child(0).get_child(1).text).contains("3 decisões"), "o fluxo não informa o agrupamento sem apagar ciclos")
	panel.call("consume_snapshot", {"snapshot": {"current_goal": {"objective": null}}, "cycles": [{"cycle_id": "null-cycle", "operational_rationale": null, "objective": null, "action_kind": null, "result_status": null}]})
	assert((panel.get("_intention_label") as Label).text == "Aguardando uma intenção declarada.", "valores nulos foram apresentados como texto declarativo")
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
	assert((panel.get("_status_label") as Label).text == "Offline · sincronizado", "modo offline não identificado na interface")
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
