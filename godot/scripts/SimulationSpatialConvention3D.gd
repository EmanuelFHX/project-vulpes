extends RefCounted
class_name SimulationSpatialConvention3D

const V1 := "godot_xz_to_python_xy_v1"
const V2 := "godot_xz_to_python_xy_v2"
const ENV_V1 := "rap-world-001-geography-v1"
const ENV_V2 := "rap-world-001-geography-v2"
const ENV_ECOSYSTEM_V1 := "rap-world-001-geography-v2-ecosystem-v1"
const ENV_ECOSYSTEM_V1_PHYSIOLOGY_V2 := ENV_ECOSYSTEM_V1 + "-physiology-v2"
const ENV_CONTINUOUS_LIFE_V1 := ENV_ECOSYSTEM_V1_PHYSIOLOGY_V2 + "-continuous-life-v1"

static func is_supported(value: String) -> bool:
	return value == V1 or value == V2

static func convention_for_environment(environment_id: String) -> String:
	match environment_id:
		ENV_V1: return V1
		ENV_V2, ENV_ECOSYSTEM_V1, ENV_ECOSYSTEM_V1_PHYSIOLOGY_V2, ENV_CONTINUOUS_LIFE_V1: return V2
		_: return ""

static func is_supported_environment(environment_id: String) -> bool:
	return not convention_for_environment(environment_id).is_empty()

static func is_ecosystem_environment(environment_id: String) -> bool:
	return environment_id in [ENV_ECOSYSTEM_V1, ENV_ECOSYSTEM_V1_PHYSIOLOGY_V2, ENV_CONTINUOUS_LIFE_V1]

static func python_to_godot(position: Vector2, convention: String) -> Vector3:
	assert(is_supported(convention), "Convenção espacial desconhecida")
	return Vector3(position.x, 0.0, -position.y if convention == V2 else position.y)

static func godot_to_python(position: Vector3, convention: String) -> Vector2:
	assert(is_supported(convention), "Convenção espacial desconhecida")
	return Vector2(position.x, -position.z if convention == V2 else position.z)

static func heading_to_yaw(heading_degrees: float, convention: String) -> float:
	assert(is_supported(convention), "Convenção espacial desconhecida")
	var angle := deg_to_rad(heading_degrees)
	var godot_z := -sin(angle) if convention == V2 else sin(angle)
	return atan2(cos(angle), godot_z)

static func heading_forward(heading_degrees: float, convention: String) -> Vector3:
	var yaw := heading_to_yaw(heading_degrees, convention)
	return Vector3(sin(yaw), 0.0, cos(yaw))
