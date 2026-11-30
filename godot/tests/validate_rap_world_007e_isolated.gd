extends SceneTree

const WORLD := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const FOX := "res://scenes/FoxAnimationControllerPreview3D.tscn"
const PREVIEW := "res://scenes/FoxWorldMovementPreview3D.tscn"

var _failures := 0

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var mode := OS.get_environment("RAP_007E_TEST_MODE")
	var started := Time.get_ticks_usec()
	var packed: PackedScene
	match mode:
		"A":
			packed = load(WORLD)
			var instance := packed.instantiate()
			root.add_child(instance)
			await process_frame
			var batches := instance.get_node_or_null("VegetationMultiMeshBatches")
			_check(batches != null and batches.get_child_count() == 112, "A: 112 lotes")
			_check(_multimesh_instances(batches) == 10009, "A: 10.009 instâncias naturais")
			_check(instance.find_children("FoxVisual3D", "Node3D", true, false).is_empty(), "A: mundo sem raposa")
			_check(instance.find_children("WorldGeography3D", "Node3D", true, false).size() == 1, "A: um mundo otimizado")
		"B":
			packed = load(FOX)
			var instance := packed.instantiate()
			instance.set("show_controls", false)
			instance.set("manage_camera", false)
			root.add_child(instance)
			await process_frame
			var animation_tree := instance.get_node_or_null("AnimationTree") as AnimationTree
			var fox := instance.get_node("FoxVisual3D")
			var player := fox.find_child("AnimationPlayer", true, false) as AnimationPlayer
			_check(animation_tree != null and animation_tree.active, "B: AnimationTree ativo")
			_check(player != null and player.get_animation_list().size() == 12, "B: exatamente 12 clipes")
		"C", "D":
			packed = load(PREVIEW)
			var instance := packed.instantiate()
			instance.set("demonstration_enabled", false)
			root.add_child(instance)
			await process_frame
			var batches := instance.find_child("VegetationMultiMeshBatches", true, false)
			_check(batches != null and batches.get_child_count() == 112, mode + ": 112 lotes")
			_check(instance.get_node_or_null("MovementRoot/SurfaceTilt/FoxVisual3D") != null, mode + ": uma raposa")
			_check(instance.find_children("FoxVisual3D", "Node3D", true, false).size() == 1, mode + ": exatamente uma raposa")
			if mode == "C":
				instance.call("set_demo_enabled", false)
				_check(instance.get_node_or_null("DemoControls") == null, "C: sem UI de demonstração")
			else:
				var camera := instance.get_node("PreviewCamera") as Camera3D
				_check(camera.current, "D: câmera atual")
				var previous_camera_position := camera.global_position
				instance.call("set_camera_mode", &"panorâmica")
				await process_frame
				_check(camera.global_position.distance_to(previous_camera_position) > 0.01, "D: câmera panorâmica move")
		_:
			push_error("Defina RAP_007E_TEST_MODE como A, B, C ou D")
			_failures += 1
	print("RAP-WORLD-007E TEST %s | init_ms=%d failures=%d" % [mode, (Time.get_ticks_usec() - started) / 1000, _failures])
	quit(1 if _failures else 0)

func _check(condition: bool, message: String) -> void:
	if not condition:
		_failures += 1
		push_error(message)

func _multimesh_instances(batches: Node) -> int:
	var total := 0
	if batches == null:
		return total
	for child in batches.get_children():
		var batch := child as MultiMeshInstance3D
		if batch != null and batch.multimesh != null:
			total += batch.multimesh.instance_count
	return total
