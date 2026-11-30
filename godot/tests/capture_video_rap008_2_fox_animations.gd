extends SceneTree

const SCENE := "res://scenes/FoxAnimationControllerPreview3D.tscn"
const LOOPS := [&"Idle", &"Idle_2", &"Walk", &"Gallop"]
const SEQUENCE := [
	[&"Idle", "Repouso"],
	[&"Idle_2", "Observação"],
	[&"Idle_2_HeadLow", "Inspeção"],
	[&"Walk", "Caminhada"],
	[&"Gallop", "Corrida"],
	[&"Gallop_Jump", "Salto em corrida"],
	[&"Eating", "Alimentação"],
	[&"Attack", "Ataque"],
	[&"Idle_HitReact_Left", "Reação à esquerda"],
	[&"Idle_HitReact_Right", "Reação à direita"],
	[&"Jump_ToIdle", "Retorno do salto"],
	[&"Death", "Pose final"],
]

func _initialize() -> void:
	call_deferred("_capture")

func _capture() -> void:
	var controller := (load(SCENE) as PackedScene).instantiate() as FoxAnimationController3D
	controller.show_controls = false
	controller.manage_camera = false
	root.add_child(controller)
	await process_frame
	var camera := controller.get_node("PreviewCamera") as Camera3D
	camera.position = Vector3(2.45, 1.22, 3.05)
	camera.look_at(Vector3(0, 0.28, 0), Vector3.UP)
	var player := controller.get("_player") as AnimationPlayer
	var tree := controller.get("_tree") as AnimationTree
	var playback := controller.get("_playback") as AnimationNodeStateMachinePlayback
	if player == null or tree == null or playback == null:
		push_error("Controlador da galeria não inicializou AnimationTree/AnimationPlayer")
		quit(1)
		return
	var overlay := _make_overlay()
	root.add_child(overlay)
	var clip_label := overlay.find_child("Clip", true, false) as Label
	var progress := overlay.find_child("Progress", true, false) as Label
	for index in SEQUENCE.size():
		var clip: StringName = SEQUENCE[index][0]
		var animation := player.get_animation(clip)
		if animation == null:
			push_error("Clipe ausente: " + String(clip))
			quit(1)
			return
		animation.loop_mode = Animation.LOOP_LINEAR if LOOPS.has(clip) else Animation.LOOP_NONE
		player.speed_scale = 1.0
		tree.active = true
		playback.start(clip, true)
		clip_label.text = "%s  ·  %s" % [String(clip), String(SEQUENCE[index][1])]
		progress.text = "%02d / %02d" % [index + 1, SEQUENCE.size()]
		var seconds := 3.0 if LOOPS.has(clip) else maxf(animation.length + 0.35, 1.0)
		for _frame in ceili(seconds * 30.0):
			await process_frame
	print("VIDEO 2: %d clipes originais reproduzidos" % SEQUENCE.size())
	quit()

func _make_overlay() -> CanvasLayer:
	var layer := CanvasLayer.new()
	layer.layer = 30
	var title := Label.new()
	title.position = Vector2(36, 34)
	title.text = "RAPOSA · ANIMAÇÕES"
	title.add_theme_font_size_override("font_size", 24)
	layer.add_child(title)
	var panel := PanelContainer.new()
	panel.position = Vector2(36, 590)
	panel.custom_minimum_size = Vector2(600, 0)
	layer.add_child(panel)
	var column := VBoxContainer.new()
	panel.add_child(column)
	var clip := Label.new()
	clip.name = "Clip"
	clip.add_theme_font_size_override("font_size", 22)
	column.add_child(clip)
	var progress := Label.new()
	progress.name = "Progress"
	progress.add_theme_font_size_override("font_size", 14)
	column.add_child(progress)
	return layer
