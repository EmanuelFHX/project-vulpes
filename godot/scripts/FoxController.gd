extends Node3D

var body: MeshInstance3D
var head: MeshInstance3D
var action_label: Label3D
var active_tweens: Array[Tween] = []

func _ready() -> void:
	body = MeshInstance3D.new()
	var mesh := CapsuleMesh.new()
	mesh.radius = 0.28
	mesh.height = 0.9
	body.mesh = mesh
	body.position = Vector3(0, 0.46, 0)
	body.rotation_degrees.z = 90
	body.material_override = _material(Color("c76b35"))
	add_child(body)
	var tail := MeshInstance3D.new()
	var tail_mesh := SphereMesh.new()
	tail_mesh.radius = 0.23
	tail_mesh.height = 0.7
	tail.mesh = tail_mesh
	tail.position = Vector3(-0.42, 0.42, 0)
	tail.scale = Vector3(0.75, 1.25, 0.75)
	tail.material_override = _material(Color("e5e0d3"))
	add_child(tail)
	head = MeshInstance3D.new()
	var head_mesh := SphereMesh.new()
	head_mesh.radius = 0.24
	head.mesh = head_mesh
	head.position = Vector3(0.42, 0.66, 0)
	head.material_override = _material(Color("d47a3c"))
	add_child(head)
	action_label = Label3D.new()
	action_label.font_size = 30
	action_label.pixel_size = 0.007
	action_label.position = Vector3(0, 1.25, 0)
	action_label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	add_child(action_label)

func move_to(position_record: Dictionary) -> void:
	var target := Vector3(float(position_record.get("x", 0)), float(position_record.get("y", 0)), float(position_record.get("z", 0)))
	var direction := target - position
	if direction.length() > 0.001:
		rotation.y = atan2(-direction.z, direction.x)
	var tween := create_tween()
	active_tweens.append(tween)
	tween.tween_property(self, "position", target, 0.75).set_trans(Tween.TRANS_CUBIC).set_ease(Tween.EASE_OUT)
	if direction.length() > 0.001:
		tween.parallel().tween_property(self, "rotation:y", atan2(-direction.z, direction.x), 0.45)

func perform_action(kind: String, target: Node3D) -> void:
	var labels := {"approach": "aproximando", "inspect": "inspecionando", "observe": "observando", "wait": "aguardando"}
	action_label.text = labels.get(kind, "")
	if kind == "inspect":
		var dip := create_tween()
		active_tweens.append(dip)
		dip.tween_property(head, "position:y", 0.49, 0.22)
		dip.tween_property(head, "position:y", 0.66, 0.22)
	elif kind == "observe" and target != null:
		look_at(Vector3(target.global_position.x, global_position.y, target.global_position.z), Vector3.UP)

func set_motion_paused(paused: bool) -> void:
	for tween in active_tweens:
		if tween.is_running():
			tween.pause() if paused else tween.play()

func reset_to(position_record: Dictionary) -> void:
	for tween in active_tweens:
		if tween.is_valid():
			tween.kill()
	active_tweens.clear()
	position = Vector3(float(position_record.get("x", 0)), float(position_record.get("y", 0)), float(position_record.get("z", 0)))
	rotation = Vector3.ZERO
	head.position.y = 0.66
	action_label.text = ""

func _material(color: Color) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.roughness = 0.88
	return material
