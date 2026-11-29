extends Node3D
## Independent visual review scene. Runtime capture is opt-in via --gallery-capture.

@onready var _camera: Camera3D = $Camera3D
@onready var _oga_kit: Node3D = $OgaKit

const CAPTURE_DIR: String = "res://screenshots/rap-world-005d"
const OGA_MATERIALS: Dictionary[String, Material] = {
	"mine_carts": preload("res://assets/external/cave_candidates/imported/OgaMineCarts.tres"),
	"minestrim": preload("res://assets/external/cave_candidates/imported/OgaMinesTrim.tres"),
	"mines_ground": preload("res://assets/external/cave_candidates/imported/OgaMinesGround.tres"),
	"mines_walls": preload("res://assets/external/cave_candidates/imported/OgaMinesWalls.tres"),
}


func _ready() -> void:
	_apply_oga_materials()
	if "--gallery-capture" in OS.get_cmdline_user_args():
		_capture_gallery()


func _capture_gallery() -> void:
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path(CAPTURE_DIR))
	await _save_view("vinish-mouth-exterior", Vector3(-22.0, 0.65, 13.5), Vector3(-22.0, 1.6, -0.3))
	await _save_view("vinish-mouth-side", Vector3(-13.0, 0.65, 1.0), Vector3(-22.0, 1.4, -2.0))
	await _save_view("vinish-interior", Vector3(-22.0, 0.42, 2.0), Vector3(-22.0, 0.42, -6.0))
	await _save_view("vinish-grotto-exterior", Vector3(0.0, 0.65, 12.0), Vector3(0.0, 2.2, 0.0))
	await _save_view("vinish-grotto-interior", Vector3(0.0, 0.42, 1.2), Vector3(0.0, 0.42, -3.5))
	await _save_view("oga-kit-overview", Vector3(200.0, 15.0, 35.0), Vector3(200.0, 0.0, 0.0))
	await _save_view("oga-kit-caves", Vector3(200.0, 5.0, 10.0), Vector3(200.0, 1.0, 0.0))
	get_tree().quit()


func _apply_oga_materials() -> void:
	var material_names: Dictionary = {}
	for node: Node in _oga_kit.find_children("*", "MeshInstance3D", true, false):
		var mesh_node: MeshInstance3D = node as MeshInstance3D
		if mesh_node.mesh == null:
			continue
		for surface_index: int in range(mesh_node.mesh.get_surface_count()):
			var source_material: Material = mesh_node.mesh.surface_get_material(surface_index)
			if source_material == null:
				continue
			var material_name: String = source_material.resource_name.to_lower()
			material_names[material_name] = true
			for key: String in OGA_MATERIALS:
				if material_name.contains(key):
					mesh_node.set_surface_override_material(surface_index, OGA_MATERIALS[key])
	print("OGA material names: ", material_names.keys())


func _save_view(file_stem: String, camera_position: Vector3, target: Vector3) -> void:
	_camera.global_position = camera_position
	_camera.look_at(target, Vector3.UP)
	await get_tree().process_frame
	await get_tree().process_frame
	await get_tree().process_frame
	var image: Image = get_viewport().get_texture().get_image()
	var output_path: String = CAPTURE_DIR.path_join(file_stem + ".png")
	var result: Error = image.save_png(ProjectSettings.globalize_path(output_path))
	if result != OK:
		push_error("Failed to save gallery capture %s: %s" % [output_path, error_string(result)])
