extends SceneTree

const Baker = preload("res://addons/vegetation_painter/vegetation_multimesh_baker.gd")

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var baker = Baker.new()
	var report: Dictionary = await baker.bake_scene("res://scenes/WorldGeography3DDecorated.tscn")
	print("RAP-WORLD-004D BAKE | %s" % JSON.stringify(report))
	quit(0 if report.get("ok", false) else 1)
