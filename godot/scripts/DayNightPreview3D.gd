@tool
extends DirectionalLight3D
class_name DayNightPreview3D
## Visual atmosphere only. Simulation time remains external and authoritative.

signal day_fraction_changed(value: float)

@export_range(0.0, 1.0, 0.0001) var day_fraction: float = 0.5:
	set(value):
		if _integrated_mode and not _authoritative_update:
			return
		day_fraction = clampf(value, 0.0, 1.0)
		if is_inside_tree():
			_apply_phase()

@export_range(0.1, 24.0, 0.1, "suffix:h/s") var preview_hours_per_second: float = 1.0
@export var fog_enabled: bool = true
@export var clouds_enabled: bool = false

const SKY_SHADER: Shader = preload("res://shaders/stylized_atmosphere.gdshader")
const TIME_KEYS := [0.0, 0.125, 0.208333, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875, 1.0]
const SKY_TOP := [
	Color(0.012, 0.020, 0.065), Color(0.010, 0.018, 0.052), Color(0.075, 0.095, 0.20),
	Color(0.20, 0.28, 0.43), Color(0.13, 0.33, 0.62), Color(0.095, 0.27, 0.56),
	Color(0.16, 0.30, 0.52), Color(0.34, 0.20, 0.24), Color(0.025, 0.035, 0.10), Color(0.012, 0.020, 0.065)
]
const HORIZON := [
	Color(0.025, 0.035, 0.075), Color(0.018, 0.026, 0.060), Color(0.34, 0.15, 0.12),
	Color(0.72, 0.38, 0.22), Color(0.62, 0.68, 0.69), Color(0.68, 0.76, 0.78),
	Color(0.72, 0.72, 0.65), Color(0.90, 0.34, 0.16), Color(0.10, 0.075, 0.14), Color(0.025, 0.035, 0.075)
]
const GROUND_SKY := [
	Color(0.025, 0.035, 0.045), Color(0.020, 0.030, 0.040), Color(0.18, 0.12, 0.09),
	Color(0.34, 0.24, 0.16), Color(0.30, 0.34, 0.30), Color(0.34, 0.37, 0.33),
	Color(0.35, 0.32, 0.25), Color(0.46, 0.20, 0.11), Color(0.07, 0.055, 0.075), Color(0.025, 0.035, 0.045)
]
const AMBIENT := [
	Color(0.36, 0.41, 0.58), Color(0.34, 0.40, 0.58), Color(0.50, 0.34, 0.27),
	Color(0.72, 0.51, 0.37), Color(0.68, 0.73, 0.76), Color(0.70, 0.75, 0.78),
	Color(0.72, 0.69, 0.62), Color(0.79, 0.47, 0.34), Color(0.38, 0.41, 0.60), Color(0.36, 0.41, 0.58)
]
const SUN_COLOR := [
	Color(0.55, 0.64, 0.88), Color(0.48, 0.57, 0.82), Color(1.0, 0.55, 0.33),
	Color(1.0, 0.70, 0.43), Color(1.0, 0.92, 0.79), Color(1.0, 0.96, 0.86),
	Color(1.0, 0.88, 0.72), Color(1.0, 0.50, 0.27), Color(0.62, 0.69, 0.92), Color(0.55, 0.64, 0.88)
]
const SUN_ENERGY := [0.035, 0.025, 0.16, 0.35, 0.72, 0.76, 0.70, 0.35, 0.025, 0.035]
const AMBIENT_ENERGY := [0.70, 0.68, 0.70, 0.74, 0.76, 0.76, 0.74, 0.70, 0.68, 0.70]
const MOON_ENERGY := [0.22, 0.24, 0.15, 0.07, 0.0, 0.0, 0.0, 0.06, 0.17, 0.22]
const STAR_VISIBILITY := [1.0, 1.0, 0.85, 0.42, 0.0, 0.0, 0.0, 0.0, 0.62, 1.0]
const FOG_DENSITY := [0.00012, 0.00014, 0.00020, 0.00024, 0.00008, 0.00006, 0.00007, 0.00024, 0.00016, 0.00012]

var _preview_playing := false
var _environment: Environment
var _sky_material: ShaderMaterial
var _water_preview: Node
var _base_light_azimuth: float
var _integrated_mode := false
var _authoritative_update := false


func _ready() -> void:
	_base_light_azimuth = rotation.y
	_setup_environment()
	_apply_phase()


func _process(delta: float) -> void:
	if not _preview_playing:
		return
	day_fraction = fposmod(day_fraction + delta * preview_hours_per_second / 24.0, 1.0)


## External visual-time API. Calling this exits the standalone preview first.
func set_day_fraction(value: float) -> void:
	if _integrated_mode:
		return
	_preview_playing = false
	day_fraction = clampf(value, 0.0, 1.0)

func set_authoritative_day_fraction(value: float) -> void:
	if _integrated_mode and is_finite(value):
		_authoritative_update = true
		day_fraction = fposmod(value, 1.0)
		_authoritative_update = false

func set_integrated_mode(enabled: bool) -> void:
	_integrated_mode = enabled
	if enabled:
		_preview_playing = false


func set_preview_playing(playing: bool) -> void:
	_preview_playing = playing and not _integrated_mode


func is_preview_playing() -> bool:
	return _preview_playing


func set_preview_speed(hours_per_second: float) -> void:
	if _integrated_mode:
		return
	preview_hours_per_second = clampf(hours_per_second, 0.1, 24.0)


func set_fog_enabled(enabled: bool) -> void:
	if _integrated_mode:
		return
	fog_enabled = enabled
	if _environment != null:
		_environment.fog_enabled = enabled


func set_clouds_enabled(enabled: bool) -> void:
	if _integrated_mode:
		return
	clouds_enabled = enabled
	if _sky_material != null:
		_sky_material.set_shader_parameter("clouds_enabled", enabled)


func restore_atmosphere_defaults() -> void:
	if _integrated_mode:
		return
	_preview_playing = false
	preview_hours_per_second = 1.0
	fog_enabled = true
	clouds_enabled = false
	day_fraction = 0.5


func _setup_environment() -> void:
	shadow_enabled = true
	shadow_opacity = 0.45
	light_angular_distance = 1.2
	var environment_node := get_parent().get_node_or_null("WorldEnvironment") as WorldEnvironment
	if environment_node == null or environment_node.environment == null:
		push_warning("Atmosfera visual: WorldEnvironment não encontrado; céu procedural indisponível.")
		return
	_environment = environment_node.environment.duplicate() as Environment
	environment_node.environment = _environment
	_environment.background_mode = Environment.BG_SKY
	_environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	_environment.fog_enabled = fog_enabled
	_environment.fog_depth_begin = 80.0
	_environment.fog_depth_end = 500.0
	_environment.fog_sky_affect = 0.0
	_environment.fog_sun_scatter = 0.04
	_environment.fog_aerial_perspective = 0.05
	_sky_material = ShaderMaterial.new()
	_sky_material.shader = SKY_SHADER
	var sky := Sky.new()
	sky.sky_material = _sky_material
	sky.radiance_size = Sky.RADIANCE_SIZE_64
	_environment.sky = sky
	_water_preview = get_parent().get_parent().get_node_or_null("Water/WaterPreview3D")


func _apply_phase() -> void:
	var solar_angle := day_fraction * TAU - PI * 0.5
	var solar_altitude := sin(solar_angle)
	var active_altitude := absf(solar_altitude)
	# Keep the pre-RAP-WORLD-006 light azimuth used by the authored vegetation.
	# The moon moves to the opposite horizon half while keeping its elevation.
	var light_azimuth := _base_light_azimuth + (PI if solar_altitude < 0.0 else 0.0)
	rotation = Vector3(asin(clampf(active_altitude, -1.0, 1.0)), light_azimuth, rotation.z)
	# The scene's established light axis is local +Z; the visible sun is opposite
	# the emitted rays. Deriving this from the light keeps sky and foliage aligned.
	var sun_direction := -global_transform.basis.z.normalized()
	var moon_direction := -sun_direction
	var sun_energy := _sample_number(SUN_ENERGY, day_fraction)
	var moon_energy := _sample_number(MOON_ENERGY, day_fraction)
	light_energy = sun_energy if solar_altitude >= 0.0 else moon_energy
	light_color = _sample_color(SUN_COLOR, day_fraction) if solar_altitude >= 0.0 else Color(0.58, 0.68, 0.91)
	if _sky_material != null:
		_sky_material.set_shader_parameter("sky_top_color", _sample_color(SKY_TOP, day_fraction))
		_sky_material.set_shader_parameter("horizon_color", _sample_color(HORIZON, day_fraction))
		_sky_material.set_shader_parameter("ground_color", _sample_color(GROUND_SKY, day_fraction))
		_sky_material.set_shader_parameter("sun_direction", sun_direction)
		_sky_material.set_shader_parameter("moon_direction", moon_direction)
		_sky_material.set_shader_parameter("sun_visibility", smoothstep(-0.08, 0.06, solar_altitude))
		_sky_material.set_shader_parameter("moon_visibility", 1.0 - smoothstep(-0.10, 0.12, solar_altitude))
		_sky_material.set_shader_parameter("star_visibility", _sample_number(STAR_VISIBILITY, day_fraction))
		_sky_material.set_shader_parameter("clouds_enabled", clouds_enabled)
	if _environment != null:
		_environment.ambient_light_color = _sample_color(AMBIENT, day_fraction)
		_environment.ambient_light_energy = _sample_number(AMBIENT_ENERGY, day_fraction)
		_environment.fog_light_color = _sample_color(HORIZON, day_fraction).lerp(_sample_color(GROUND_SKY, day_fraction), 0.45)
		_environment.fog_density = _sample_number(FOG_DENSITY, day_fraction)
		_environment.fog_enabled = fog_enabled
	if is_instance_valid(_water_preview) and _water_preview.has_method("set_atmosphere_look"):
		var water_brightness := lerpf(0.48, 1.0, clampf(sun_energy / 0.9, 0.0, 1.0))
		var water_tint := Color(0.56, 0.68, 0.88).lerp(_sample_color(SUN_COLOR, day_fraction), clampf(sun_energy, 0.0, 1.0))
		_water_preview.call("set_atmosphere_look", water_tint, water_brightness)
	day_fraction_changed.emit(day_fraction)


func _sample_color(values: Array, fraction: float) -> Color:
	var index := _lower_time_index(fraction)
	var amount := _segment_amount(index, fraction)
	return values[index].lerp(values[index + 1], amount)


func _sample_number(values: Array, fraction: float) -> float:
	var index := _lower_time_index(fraction)
	var amount := _segment_amount(index, fraction)
	return lerpf(values[index], values[index + 1], amount)


func _lower_time_index(fraction: float) -> int:
	for index in range(TIME_KEYS.size() - 1):
		if fraction <= TIME_KEYS[index + 1]:
			return index
	return TIME_KEYS.size() - 2


func _segment_amount(index: int, fraction: float) -> float:
	var width: float = float(TIME_KEYS[index + 1]) - float(TIME_KEYS[index])
	var linear_amount := clampf((fraction - float(TIME_KEYS[index])) / width, 0.0, 1.0)
	return linear_amount * linear_amount * (3.0 - 2.0 * linear_amount)
