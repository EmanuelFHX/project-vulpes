extends SceneTree

const Baker = preload("res://addons/vegetation_painter/vegetation_multimesh_baker.gd")

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var baker = Baker.new()
	var result: Dictionary = await baker.bake_scene("res://scenes/WorldGeography3DDecorated.tscn")
	assert(not result.get("ok", true), "Headless dummy renderer must not generate an invalid MultiMesh scene")
	assert(String(result.get("error", "")).contains("renderer gráfico"), "Guard explains that graphical rendering is required")
	print("RAP-WORLD-004D PASS | headless bake safely refused; no optimized output written")
	quit(0)
