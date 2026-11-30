extends SceneTree

const SCENE := "res://scenes/SimulationWorld3D.tscn"
const CAMERA_CONTROLLER_SCRIPT := preload("res://scripts/SimulationCameraController3D.gd")
var _failures := 0

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var packed := load(SCENE) as PackedScene
	_check(packed != null, "cena definitiva carrega")
	if packed == null:
		quit(1)
		return
	var world := packed.instantiate() as SimulationWorld3D
	root.add_child(world)
	await process_frame
	await process_frame
	var preview := world.get_node("IntegratedPreview")
	var camera := preview.get_node("PreviewCamera") as Camera3D
	var camera_controller := world.get_node("CameraController")
	var movement := preview.get_node("MovementRoot") as FoxMovementController3D
	_check(preview.find_children("FoxVisual3D", "Node3D", true, false).size() == 1, "uma raposa")
	_check(camera != null and camera_controller != null and camera_controller.call("get_camera") == camera, "gerenciador reutiliza a câmera de inspeção existente")
	_check(_active_camera_count(world) == 1 and camera.current, "exatamente uma câmera ativa")
	_check(world.get_node("IntegratedPreview/World/VegetationMultiMeshBatches").get_child_count() == 112, "112 lotes MultiMesh preservados")
	_check(_multimesh_instances(world.get_node("IntegratedPreview/World/VegetationMultiMeshBatches")) == 10009, "10.009 instâncias preservadas")
	var original_position: Vector2 = movement.get_diagnostics().posicao_local
	for mode in CAMERA_CONTROLLER_SCRIPT.MODES:
		_check(world.set_camera_mode(mode), "seleção da câmera %s" % mode)
		await process_frame
		_check(camera.current, "uma câmera continua ativa em %s" % mode)
	camera_controller.set("follow_smoothing", 40.0)
	world.set_camera_mode(&"terceira_pessoa")
	for _frame in 50:
		await process_frame
	var heading := Vector3(sin(movement.rotation.y), 0.0, cos(movement.rotation.y))
	var camera_offset := camera.global_position - movement.global_position - Vector3.UP * 0.48
	_check(camera_offset.dot(heading) < 0.0, "terceira pessoa acompanha por trás do rumo")
	_check(original_position.distance_to(movement.get_diagnostics().posicao_local) < 0.001, "observação não move a raposa")
	_check(world.set_camera_mode(&"acompanhamento"), "alias 007E acompanhamento")
	_check(world.set_camera_mode(&"panorâmica"), "alias 007E panorâmica")
	_check(world.set_camera_mode(&"desacoplada"), "alias 007E câmera desacoplada")
	_check(world.set_interface_mode(&"imersivo") and not world.get_node("SimulationDiagnostics/Panel").visible, "modo imersivo esconde painel")
	_check(world.set_interface_mode(&"observador") and world.get_node("SimulationDiagnostics/Panel").visible, "modo observador mostra painel")
	_check(world.set_interface_mode(&"pesquisador"), "modo pesquisador disponível")
	var atmosphere_panel := preview.find_child("AtmospherePanel", true, false) as CanvasLayer
	_check(atmosphere_panel != null and not atmosphere_panel.visible, "painel atmosférico começa oculto")
	var f6 := InputEventKey.new()
	f6.keycode = KEY_F6
	f6.pressed = true
	world._input(f6)
	_check(atmosphere_panel != null and atmosphere_panel.visible and atmosphere_panel.call("is_inspection_visible") and not world.get_node("SimulationDiagnostics/Panel").visible, "F6 abre controles atmosféricos sem sobreposição")
	world._input(f6)
	_check(atmosphere_panel != null and not atmosphere_panel.visible and not atmosphere_panel.call("is_inspection_visible"), "F6 fecha controles atmosféricos")
	world.set_interface_mode(&"pesquisador")
	world.set_demo_enabled(false)
	_check(not world.demo_enabled, "demonstração continua desativável")
	_check(world.set_camera_mode(&"orbital"), "câmera independente do modo demo")
	world.set_aerial_camera_follow(true)
	_check(world.get_node("CameraController").get("aerial_follows_target"), "acompanhamento aéreo opcional exposto")
	_check(world.get_visual_state().camera == "Orbital", "estado expõe a câmera ativa")
	if _failures == 0:
		print("RAP-WORLD-008 VALIDATION | cameras=8 trailing=ok aliases=3 interfaces=3 fox=1 batches=112 instances=10009 independent=ok")
	else:
		push_error("RAP-WORLD-008: %d verificações falharam" % _failures)
	quit(1 if _failures > 0 else 0)

func _check(condition: bool, message: String) -> void:
	if not condition:
		_failures += 1
		push_error("RAP-WORLD-008 FAIL: " + message)

func _multimesh_instances(batches: Node) -> int:
	var total := 0
	for child in batches.get_children():
		var batch := child as MultiMeshInstance3D
		if batch != null and batch.multimesh != null:
			total += batch.multimesh.instance_count
	return total

func _active_camera_count(node: Node) -> int:
	var total := 1 if node is Camera3D and (node as Camera3D).current else 0
	for child in node.get_children():
		total += _active_camera_count(child)
	return total
