extends SceneTree

const BAKER := preload("res://addons/vegetation_painter/vegetation_multimesh_baker.gd")
const VISUALS := preload("res://scripts/SimulationEcosystemVisuals3D.gd")
const SOURCE := "res://scenes/WorldGeography3DDecorated.tscn"
const OUTPUT := "res://data/rap-world-009f-supplement/WorldGeography3DDecoratedOptimized-bake-test.tscn"
const IDS := ["rock-01", "rock-02", "fallen-log-01", "fallen-log-02", "tree-01", "tree-02"]

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	assert(DisplayServer.get_name() != "headless", "A validação do baker requer renderer gráfico.")
	DirAccess.make_dir_recursive_absolute(ProjectSettings.globalize_path("res://data/rap-world-009f-supplement"))
	var report: Dictionary = await BAKER.new().bake_scene(SOURCE, OUTPUT)
	assert(report.get("ok", false), "Bake descartável falhou: " + JSON.stringify(report))
	assert(int(report.get("instances_processed", 0)) == 10009)
	assert(int(report.get("batch_count", 0)) == 112)
	assert(int(report.get("incompatible_roots", -1)) == 0)
	var packed := load(OUTPUT) as PackedScene
	assert(packed != null)
	var world := packed.instantiate() as Node3D
	root.add_child(world)
	await process_frame
	var visuals := VISUALS.new() as Node3D
	world.add_child(visuals)
	assert(bool(visuals.get("_valid")), "Associações falharam no bake descartável.")
	var resolved: Dictionary = visuals.get("references_by_id")
	assert(resolved.size() == IDS.size())
	var evidence := {
		"source_scene": SOURCE,
		"output_scene": OUTPUT,
		"bake": report,
		"resolved_ids": resolved.keys(),
		"associations_valid": resolved.size() == IDS.size(),
	}
	var file := FileAccess.open("res://data/rap-world-009f-supplement/bake-evidence.json", FileAccess.WRITE)
	assert(file != null)
	file.store_string(JSON.stringify(evidence, "  "))
	file.close()
	print("RAP-WORLD-009F disposable bake: ", JSON.stringify({"instances": report.instances_processed, "batches": report.batch_count, "associations": resolved.keys()}))
	quit(0)
