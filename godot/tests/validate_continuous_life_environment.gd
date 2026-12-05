extends SceneTree

const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")
const Registry := preload("res://scripts/SimulationEntityRegistry3D.gd")

func _initialize() -> void:
	var environment := Spatial.ENV_CONTINUOUS_LIFE_V1
	assert(Spatial.convention_for_environment(environment) == Spatial.V2)
	assert(Spatial.is_ecosystem_environment(environment))
	var registry := Registry.new()
	var world := Node3D.new()
	root.add_child(world)
	root.add_child(registry)
	assert(registry.configure("0123456789abcdef0123456789abcdef", environment, Spatial.V2, world))
	quit(0)
