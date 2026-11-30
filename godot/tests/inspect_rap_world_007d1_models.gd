extends SceneTree

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	for path in ["res://scenes/natures/library/trees/pinetree_1.tscn", "res://scenes/natures/library/trees/birchtree_1.tscn", "res://scenes/natures/library/grass/grass.tscn"]:
		var scene := (load(path) as PackedScene).instantiate() as Node3D
		root.add_child(scene)
		await process_frame
		print("MODEL " + path)
		for node in scene.find_children("*", "MeshInstance3D", true, false):
			var mesh_node := node as MeshInstance3D
			print("  %s %s" % [mesh_node.name, str(mesh_node.get_aabb())])
		scene.queue_free()
		await process_frame
	quit()
