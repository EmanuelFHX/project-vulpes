extends SceneTree

const SCENE := "res://scenes/SimulationWorld3D.tscn"
var _failures := 0
const TIMING_LOG := "user://rap_world_007e_timing.log"

func _initialize() -> void:
	var log := FileAccess.open(TIMING_LOG, FileAccess.WRITE)
	if log != null:
		log.close()
	_mark("00 initialize")
	call_deferred("_run")

func _run() -> void:
	var started := Time.get_ticks_usec()
	var packed := load(SCENE) as PackedScene
	_mark("01 load resource %d ms" % ((Time.get_ticks_usec() - started) / 1000))
	_check(packed != null, "SimulationWorld3D deve carregar")
	if packed == null:
		quit(1)
		return
	started = Time.get_ticks_usec()
	var world := packed.instantiate() as SimulationWorld3D
	_mark("02 instantiate %d ms" % ((Time.get_ticks_usec() - started) / 1000))
	world.simulation_ready.connect(func(): _mark("03 simulation_ready signal"))
	started = Time.get_ticks_usec()
	root.add_child(world)
	_mark("04 enter tree and recursive _ready %d ms" % ((Time.get_ticks_usec() - started) / 1000))
	started = Time.get_ticks_usec()
	await process_frame
	await process_frame
	_mark("05 first two frames %d ms" % ((Time.get_ticks_usec() - started) / 1000))
	var preview := world.get_node("IntegratedPreview")
	_mark("06 optimized world instance resolved")
	var geography := preview.get_node("World/WorldGeography3D")
	_check(preview.find_children("WorldGeography3D", "Node3D", true, false).size() == 1, "Uma instância do mundo otimizado")
	_check(preview.find_children("VegetationPainter", "Node", true, false).is_empty(), "Nenhum nó de autoria duplicado")
	var terrain := geography.find_child("TerrainMesh", true, false)
	_mark("07 geography and terrain resolved")
	var fox := preview.get_node("MovementRoot/SurfaceTilt/FoxVisual3D")
	_mark("08 fox instance resolved")
	_check(fox != null, "A cena deve ter uma raposa")
	var batches := preview.find_child("VegetationMultiMeshBatches", true, false)
	_mark("09 vegetation batch root resolved; count=%d" % (batches.get_child_count() if batches != null else -1))
	_check(batches != null and batches.get_child_count() == 112, "O mundo otimizado deve reusar os 112 lotes")
	_check(_multimesh_instances(batches) == 10009, "Os 10.009 elementos devem permanecer instanciados")
	var animation_controller := preview.get_node("MovementRoot/AnimationController")
	var animation_tree := animation_controller.find_child("AnimationTree", true, false) as AnimationTree
	_mark("10 AnimationTree/controller resolved active=%s" % (animation_tree.active if animation_tree != null else false))
	_check(animation_controller.has_method("set_locomotion") and animation_tree != null and animation_tree.active, "AnimationTree controller presente")
	var movement := preview.get_node("MovementRoot") as FoxMovementController3D
	_mark("11 movement controller resolved")
	var atmosphere := geography.find_child("DirectionalLight3D", true, false) as DayNightPreview3D
	_mark("12 atmosphere resolved=%s terrain=%s" % [atmosphere != null, terrain != null])
	_check(atmosphere != null and terrain != null, "Terreno e atmosfera carregados")
	var preview_camera := preview.get_node("PreviewCamera") as Camera3D
	_mark("13 camera resolved current=%s" % preview_camera.current)
	var panel := world.get_node("SimulationDiagnostics/Panel") as Control
	_mark("14 diagnostics panel resolved=%s" % (panel != null))
	var demo_hud := preview.get_node("DemoControls") as CanvasLayer
	_check(panel != null and panel.visible and demo_hud != null and not demo_hud.visible, "HUDs não se sobrepõem inicialmente")
	var f8 := InputEventKey.new()
	f8.keycode = KEY_F8
	f8.pressed = true
	world._input(f8)
	_check(not panel.visible and demo_hud.visible, "HUD de rotas aparece quando diagnóstico oculta")
	world._input(f8)
	_check(panel.visible and not demo_hud.visible, "HUD de rotas oculta quando diagnóstico retorna")
	var controller: Node = world
	_check(controller.request_action(&"wait"), "wait")
	_check(controller.get_visual_state().estado == "parado" and controller.get_visual_state().animacao == "Idle", "wait state/animation")
	_mark("08 wait")
	_check(controller.request_action(&"observe", Vector2.LEFT), "observe")
	_check(controller.get_visual_state().estado == "observando" and controller.get_visual_state().animacao == "Idle_2", "observe state/animation")
	_mark("09 observe")
	_check(controller.request_action(&"inspect", Vector2.UP), "inspect")
	_check(controller.get_visual_state().estado == "inspecionando" and controller.get_visual_state().animacao == "Idle_2_HeadLow", "inspect state/animation")
	_mark("10 inspect")
	_check(controller.request_action(&"approach", Vector2(1, 0)), "approach")
	_check(controller.get_visual_state().alvo_local.distance_to(Vector2(1, 0)) < 0.01, "approach target")
	_check(not controller.request_action(&"unknown"), "unknown action rejected")
	_check(not controller.set_target(Vector3(100000.0, 0.0, 100000.0)), "unwalkable target rejected")
	_mark("11 approach")
	controller.set_day_fraction(0.5)
	var time_light := world.get_node("IntegratedPreview").find_child("DirectionalLight3D", true, false) as DayNightPreview3D
	_check(time_light != null and is_equal_approx(time_light.day_fraction, 0.5), "atmosphere time command")
	_check(controller.set_camera_mode(&"panorâmica"), "panorâmica")
	var camera: Camera3D = world.get_node("IntegratedPreview/PreviewCamera")
	var before_pan := camera.global_position
	await process_frame
	_check(camera.global_position.distance_to(before_pan) > 0.01, "panoramic camera moves")
	_mark("12 panoramic camera")
	_check(controller.set_camera_mode(&"desacoplada"), "desacoplada")
	var detached_position := camera.global_position
	await process_frame
	_check(camera.global_position.distance_to(detached_position) < 0.001, "detached camera remains fixed")
	_mark("13 detached camera")
	controller.set_demo_enabled(false)
	_mark("15 demo disabled")
	_check(not controller.demo_enabled, "demo off")
	print("RAP-WORLD-007E | fox=1 multimesh=%d actions=4 camera=3 demo_toggle=ok" % batches.get_child_count())
	quit(1 if _failures > 0 else 0)

func _check(condition: bool, label: String) -> void:
	if not condition:
		_failures += 1
		push_error("RAP-WORLD-007E FAIL: " + label)

func _mark(message: String) -> void:
	var file := FileAccess.open(TIMING_LOG, FileAccess.READ_WRITE)
	if file == null:
		return
	file.seek_end()
	file.store_line("%d %s" % [Time.get_ticks_usec(), message])
	file.flush()

func _multimesh_instances(batches: Node) -> int:
	var total := 0
	if batches == null:
		return total
	for child in batches.get_children():
		var batch := child as MultiMeshInstance3D
		if batch != null and batch.multimesh != null:
			total += batch.multimesh.instance_count
	return total
