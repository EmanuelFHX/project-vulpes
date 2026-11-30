extends Node3D

const FOX_SCENE := preload("res://scenes/animals/FoxVisual3D.tscn")
const MOVEMENT_SCRIPT := preload("res://scripts/FoxMovementController3D.gd")
const ANIMATION_SCRIPT := preload("res://scripts/FoxAnimationController3D.gd")

class DemoTerrain:
	extends Node3D

	func height_at(x: float, z: float) -> float:
		var ramp := clampf((x + 7.0) / 12.0, 0.0, 1.0) * 2.7
		return ramp + sin(x * 0.47) * cos(z * 0.38) * 0.22 + sin((x + z) * 0.21) * 0.14

	func is_walkable_at(x: float, z: float, max_slope_degrees: float = 38.0) -> bool:
		if absf(x) > 17.0 or absf(z) > 17.0:
			return false
		var dx := (height_at(x + 0.25, z) - height_at(x - 0.25, z)) * 2.0
		var dz := (height_at(x, z + 0.25) - height_at(x, z - 0.25)) * 2.0
		return rad_to_deg(atan(sqrt(dx * dx + dz * dz))) <= max_slope_degrees

var _movement: FoxMovementController3D
var _speed_slider: HSlider
var _diagnostic: Label
var _curve_targets: Array[Vector3] = []
var _curve_index := 0
var _curve_active := false
var _curve_segment_active := false

func _ready() -> void:
	_build_demo_terrain()
	_build_camera_and_light()
	_build_fox()
	_movement.set_position_immediate(Vector3(-14.0, 0.0, 0.0))
	_build_controls()

func _process(_delta: float) -> void:
	if _diagnostic != null:
		var data: Dictionary = _movement.get_diagnostics()
		_diagnostic.text = "Estado: %s | animação: %s | velocidade: %.1f m/s\nPosição X/Z: %.1f, %.1f | altura: %.2f m | inclinação: %.1f°\n%s" % [data.estado, data.animacao, data.velocidade_mps, data.posicao_local.x, data.posicao_local.y, data.altura, data.inclinacao_graus, data.rejeicao]
		if _curve_active and _curve_segment_active and data.estado == "parado":
			_curve_index += 1
			if _curve_index >= _curve_targets.size():
				_curve_active = false
			else:
				_curve_segment_active = _movement.set_authorized_target(_curve_targets[_curve_index])
				if not _curve_segment_active:
					_curve_active = false

func _build_fox() -> void:
	var yaw := Node3D.new()
	yaw.name = "MovementYaw"
	var tilt := Node3D.new()
	tilt.name = "SurfaceTilt"
	yaw.add_child(tilt)
	var fox := FOX_SCENE.instantiate()
	fox.name = "FoxVisual3D"
	tilt.add_child(fox)
	var animation := Node3D.new()
	animation.name = "AnimationController"
	animation.set_script(ANIMATION_SCRIPT)
	animation.set("fox_path", NodePath("../SurfaceTilt/FoxVisual3D"))
	animation.set("camera_path", NodePath("../../PreviewCamera"))
	animation.set("show_controls", false)
	animation.set("manage_camera", false)
	yaw.add_child(animation)
	yaw.set_script(MOVEMENT_SCRIPT)
	yaw.set("terrain_path", NodePath("../DemoTerrain"))
	yaw.set("fox_path", NodePath("SurfaceTilt"))
	yaw.set("animation_controller_path", NodePath("AnimationController"))
	add_child(yaw)
	_movement = yaw as FoxMovementController3D

func _build_demo_terrain() -> void:
	var terrain := DemoTerrain.new()
	terrain.name = "DemoTerrain"
	add_child(terrain)
	var surface := MeshInstance3D.new()
	surface.name = "ProceduralSurface"
	surface.mesh = _make_terrain_mesh()
	var material := StandardMaterial3D.new()
	material.vertex_color_use_as_albedo = true
	material.roughness = 1.0
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	surface.material_override = material
	terrain.add_child(surface)

func _make_terrain_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var cells := 48
	var half := 18.0
	for z in range(cells):
		for x in range(cells):
			var x0 := -half + float(x) * 2.0 * half / cells
			var z0 := -half + float(z) * 2.0 * half / cells
			var x1 := -half + float(x + 1) * 2.0 * half / cells
			var z1 := -half + float(z + 1) * 2.0 * half / cells
			_add_triangle(st, Vector3(x0, _demo_height(x0, z0), z0), Vector3(x0, _demo_height(x0, z1), z1), Vector3(x1, _demo_height(x1, z0), z0))
			_add_triangle(st, Vector3(x1, _demo_height(x1, z0), z0), Vector3(x0, _demo_height(x0, z1), z1), Vector3(x1, _demo_height(x1, z1), z1))
	st.generate_normals()
	return st.commit()

func _add_triangle(st: SurfaceTool, a: Vector3, b: Vector3, c: Vector3) -> void:
	for vertex in [a, b, c]:
		st.set_color(Color(0.30, 0.43, 0.27) if vertex.y < 1.0 else Color(0.40, 0.48, 0.30))
		st.add_vertex(vertex)

func _demo_height(x: float, z: float) -> float:
	var ramp := clampf((x + 7.0) / 12.0, 0.0, 1.0) * 2.7
	return ramp + sin(x * 0.47) * cos(z * 0.38) * 0.22 + sin((x + z) * 0.21) * 0.14

func _build_camera_and_light() -> void:
	var camera := Camera3D.new()
	camera.name = "PreviewCamera"
	camera.current = true
	camera.position = Vector3(-9.5, 4.2, 5.5)
	add_child(camera)
	camera.look_at(Vector3(-14.0, 1.0, 0.0))
	var light := DirectionalLight3D.new()
	light.rotation_degrees = Vector3(-48.0, -32.0, 0.0)
	add_child(light)
	var environment := Environment.new()
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = Color("8998a0")
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color("d8ddcf")
	environment.ambient_light_energy = 0.7
	var world_environment := WorldEnvironment.new()
	world_environment.environment = environment
	add_child(world_environment)
	_add_scale_reference()

func _add_scale_reference() -> void:
	var pole := MeshInstance3D.new()
	pole.name = "EscalaUmMetro"
	var pole_mesh := CylinderMesh.new()
	pole_mesh.height = 1.0
	pole_mesh.top_radius = 0.025
	pole_mesh.bottom_radius = 0.025
	pole.mesh = pole_mesh
	var pole_material := StandardMaterial3D.new()
	pole_material.albedo_color = Color("d9d0a5")
	pole.material_override = pole_material
	pole.position = Vector3(-16.0, _demo_height(-16.0, 1.0) + 0.5, 1.0)
	add_child(pole)
	var label := Label3D.new()
	label.text = "1 m"
	label.position = pole.position + Vector3(0.0, 0.58, 0.0)
	add_child(label)
	for point in [Vector2(-8.0, 0.0), Vector2(-5.0, 0.0), Vector2(5.0, 0.0)]:
		var stop := MeshInstance3D.new()
		stop.name = "PontoDeParada"
		var marker_mesh := SphereMesh.new()
		marker_mesh.radius = 0.07
		marker_mesh.height = 0.14
		stop.mesh = marker_mesh
		stop.position = Vector3(point.x, _demo_height(point.x, point.y) + 0.07, point.y)
		add_child(stop)

func _build_controls() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var panel := PanelContainer.new()
	panel.position = Vector2(16, 16)
	panel.custom_minimum_size.x = 390.0
	layer.add_child(panel)
	var box := VBoxContainer.new()
	panel.add_child(box)
	var title := Label.new()
	title.text = "Bancada de movimento visual — RAP-WORLD-007C"
	box.add_child(title)
	var row := HBoxContainer.new()
	box.add_child(row)
	_add_button(row, "Caminhar", func(): _start_move(_movement.walk_speed_mps, Vector3(-8.0, 0.0, 0.0)))
	_add_button(row, "Correr", func(): _start_move(_movement.run_speed_mps, Vector3(8.0, 0.0, 0.0)))
	_add_button(row, "Parar", func(): _stop_demo())
	_add_button(row, "Curva", func(): _start_curve())
	var direction_row := HBoxContainer.new()
	box.add_child(direction_row)
	_add_button(direction_row, "←", func(): _movement.set_direction(Vector2(-1.0, 0.0)))
	_add_button(direction_row, "↑", func(): _movement.set_direction(Vector2(0.0, -1.0)))
	_add_button(direction_row, "↓", func(): _movement.set_direction(Vector2(0.0, 1.0)))
	_add_button(direction_row, "→", func(): _movement.set_direction(Vector2(1.0, 0.0)))
	var speed_label := Label.new()
	speed_label.text = "Velocidade visual (m/s)"
	box.add_child(speed_label)
	_speed_slider = HSlider.new()
	_speed_slider.min_value = 0.0
	_speed_slider.max_value = 1.5
	_speed_slider.step = 0.1
	_speed_slider.value = _movement.walk_speed_mps
	_speed_slider.value_changed.connect(_on_speed_changed)
	box.add_child(_speed_slider)
	var hill_row := HBoxContainer.new()
	box.add_child(hill_row)
	_add_button(hill_row, "Subir", func(): _start_move(_movement.walk_speed_mps, Vector3(10.0, 0.0, 0.0)))
	_add_button(hill_row, "Descer", func(): _test_descent())
	_add_button(hill_row, "Observar", func(): _movement.observe_direction(Vector2(-1.0, 0.0)))
	_add_button(hill_row, "Inspecionar", func(): _movement.observe_direction(Vector2(0.0, -1.0), true))
	_add_button(hill_row, "Reset", func(): _reset())
	_diagnostic = Label.new()
	_diagnostic.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_child(_diagnostic)
	var help := Label.new()
	help.text = "Caminhada e corrida seguem uma linha reta; segmentos inviáveis são rejeitados."
	help.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	box.add_child(help)

func _add_button(parent: Node, label: String, callback: Callable) -> void:
	var button := Button.new()
	button.text = label
	button.pressed.connect(callback)
	parent.add_child(button)

func _start_move(speed: float, target: Vector3) -> void:
	_curve_active = false
	_curve_segment_active = false
	_speed_slider.value = speed
	_movement.set_visual_speed(speed)
	_movement.set_authorized_target(target)

func _start_curve() -> void:
	_curve_targets = [Vector3(-8, 0, 0), Vector3(-6, 0, 2), Vector3(-5, 0, 4), Vector3(-6, 0, 6), Vector3(-8, 0, 7)]
	_curve_index = 0
	_curve_active = true
	_movement.set_visual_speed(_movement.walk_speed_mps)
	_curve_segment_active = _movement.set_authorized_target(_curve_targets[0])
	_curve_active = _curve_segment_active

func _stop_demo() -> void:
	_curve_active = false
	_curve_segment_active = false
	_movement.stop_movement()

func _on_speed_changed(value: float) -> void:
	_movement.set_visual_speed(value)
	if value <= 0.0:
		_curve_active = false
		_curve_segment_active = false

func _test_descent() -> void:
	_curve_active = false
	_movement.set_position_immediate(Vector3(10.0, 0.0, 0.0))
	_start_move(_movement.walk_speed_mps, Vector3(-12.0, 0.0, 0.0))

func _reset() -> void:
	_curve_active = false
	_curve_segment_active = false
	_movement.reset_visual_state()
	_movement.set_position_immediate(Vector3(-14.0, 0.0, 0.0))
	_speed_slider.value = _movement.walk_speed_mps

