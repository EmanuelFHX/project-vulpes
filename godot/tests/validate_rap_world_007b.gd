extends SceneTree

const PREVIEW := preload("res://scenes/FoxAnimationControllerPreview3D.tscn")
const CLIPS := [
	"Attack", "Death", "Eating", "Gallop", "Gallop_Jump", "Idle", "Idle_2",
	"Idle_2_HeadLow", "Idle_HitReact_Left", "Idle_HitReact_Right", "Jump_ToIdle", "Walk",
]

func _initialize() -> void:
	_run.call_deferred()

func _run() -> void:
	var preview := PREVIEW.instantiate()
	root.add_child(preview)
	await process_frame
	var controller := preview as FoxAnimationController3D
	assert(controller != null)
	var tree := controller.get_node("AnimationTree") as AnimationTree
	var player := controller._player as AnimationPlayer
	assert(tree != null and tree.active)
	assert(player != null and tree.get_node(tree.anim_player) == player)
	assert(tree.get_node(tree.root_node) != null)
	var machine := tree.tree_root as AnimationNodeStateMachine
	var playback := tree.get("parameters/playback") as AnimationNodeStateMachinePlayback
	assert(machine != null and playback != null)
	for clip in CLIPS:
		assert(player.has_animation(clip), "Missing imported clip: %s" % clip)
		assert(machine.get_node(clip) != null, "Missing state: %s" % clip)
		playback.travel(clip)
		await create_timer(0.5).timeout
		assert(playback.get_current_node() == clip, "Transition did not reach %s" % clip)
		assert(playback.get_current_play_position() >= 0.0)
	controller._on_speed_changed(1.5)
	assert(is_equal_approx(player.speed_scale, 1.5))
	controller._set_loop(false)
	assert(player.get_animation(controller._current_animation).loop_mode == Animation.LOOP_NONE)
	controller._set_loop(true)
	assert(player.get_animation(controller._current_animation).loop_mode == Animation.LOOP_LINEAR)
	controller._on_animation_selected(controller._animation_names.find(&"Walk"))
	assert(controller._current_animation == &"Walk")
	controller._toggle_play()
	assert(not tree.active)
	controller._toggle_play()
	assert(tree.active)
	var camera_start := controller._camera.position
	var drag_start := InputEventMouseButton.new()
	drag_start.button_index = MOUSE_BUTTON_RIGHT
	drag_start.pressed = true
	controller._input(drag_start)
	var drag := InputEventMouseMotion.new()
	drag.relative = Vector2(40, 16)
	controller._input(drag)
	var drag_end := InputEventMouseButton.new()
	drag_end.button_index = MOUSE_BUTTON_RIGHT
	controller._input(drag_end)
	assert(not controller._camera.position.is_equal_approx(camera_start))
	var distance_before_zoom := controller._camera.position.distance_to(Vector3(0, 0.3, 0))
	var zoom := InputEventMouseButton.new()
	zoom.button_index = MOUSE_BUTTON_WHEEL_UP
	zoom.pressed = true
	controller._input(zoom)
	assert(controller._camera.position.distance_to(Vector3(0, 0.3, 0)) < distance_before_zoom)
	print("PASS RAP-WORLD-007B: 12 states, transitions, clip binding, controls, orbit, zoom and camera.")
	quit()
