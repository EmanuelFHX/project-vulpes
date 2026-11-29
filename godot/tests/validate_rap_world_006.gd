extends SceneTree

const WORLD_SCENE := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"

var _passed := 0
var _failed := 0


func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var packed := load(WORLD_SCENE) as PackedScene
	_check(packed != null, "Cena otimizada carrega")
	if packed == null:
		quit(1)
		return
	var world := packed.instantiate() as Node3D
	root.add_child(world)
	await process_frame
	var base := world.get_node("WorldGeography3D") as Node3D
	var light := base.get_node("Environment/DirectionalLight3D") as DayNightPreview3D
	var environment := (base.get_node("Environment/WorldEnvironment") as WorldEnvironment).environment
	var sky_material := environment.sky.sky_material as ShaderMaterial
	var vegetation_root := world.find_child("VegetationMultiMeshBatches", true, false)
	var batches := world.find_children("*", "MultiMeshInstance3D", true, false)
	var represented_roots := int(vegetation_root.get_meta("instance_count", -1)) if vegetation_root != null else -1
	_check(batches.size() == 112, "112 lotes MultiMesh permanecem")
	_check(represented_roots == 10009, "10.008 plantas pintadas mais a árvore manual preexistente")
	_check(world.get_node_or_null("NaturalStructuresRAP005/Cave01/UserCaveAsset/Model") != null, "A caverna TRELLIS permanece instanciada")
	_check((base.get_node("Terrain/TerrainMesh") as MeshInstance3D).cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF, "O terreno continua sem auto-sombreamento")
	_check(base.get_node_or_null("AtmospherePanel") is CanvasLayer, "O painel atmosférico está ligado à cena compartilhada")
	_check(environment.background_mode == Environment.BG_SKY, "O fundo usa o céu procedural")
	var water := base.get_node("Water/WaterPreview3D")
	var river_material := (water.get_node("RiverSurface") as MeshInstance3D).material_override as ShaderMaterial
	light.set_day_fraction(0.0)
	var midnight_basis := light.basis
	var midnight_sky_top: Color = sky_material.get_shader_parameter("sky_top_color")
	var midnight_stars := float(sky_material.get_shader_parameter("star_visibility"))
	light.set_day_fraction(1.0)
	_check(light.basis.is_equal_approx(midnight_basis), "A orientação solar fecha continuamente entre 23:59 e 00:00")
	var end_sky_top: Color = sky_material.get_shader_parameter("sky_top_color")
	_check(end_sky_top.is_equal_approx(midnight_sky_top), "A paleta do céu fecha continuamente em 0 e 1")
	light.set_day_fraction(0.5)
	_check(light.light_energy > 0.7, "A energia solar atinge o pico visual ao meio-dia")
	_check(float(sky_material.get_shader_parameter("star_visibility")) < midnight_stars, "As estrelas diminuem durante o dia")
	_check(float(river_material.get_shader_parameter("atmosphere_brightness")) > 0.9, "A água recebe a condição diurna")
	light.set_day_fraction(0.875)
	_check(light.light_energy > 0.0 and light.light_energy < 0.3, "A lua mantém iluminação noturna discreta")
	_check(float(sky_material.get_shader_parameter("star_visibility")) > 0.5, "As estrelas voltam a aparecer à noite")
	_check(float(river_material.get_shader_parameter("atmosphere_brightness")) < 0.6, "A água escurece durante a noite")
	light.set_fog_enabled(false)
	_check(not environment.fog_enabled, "O painel pode desativar a névoa")
	light.set_fog_enabled(true)
	light.set_preview_speed(24.0)
	light.set_preview_playing(true)
	_check(light.is_preview_playing(), "A prévia visual pode iniciar independentemente")
	light.set_day_fraction(0.75)
	_check(not light.is_preview_playing() and is_equal_approx(light.day_fraction, 0.75), "Uma fração externa interrompe a prévia e assume a autoridade visual")
	light.restore_atmosphere_defaults()
	_check(is_equal_approx(light.day_fraction, 0.5) and not light.is_preview_playing(), "Os parâmetros padrão restauram o meio-dia e pausam a prévia")
	print("RAP-WORLD-006 VALIDATION | passed=%d failed=%d" % [_passed, _failed])
	world.free()
	await process_frame
	await RenderingServer.frame_post_draw
	quit(1 if _failed > 0 else 0)


func _check(condition: bool, description: String) -> void:
	if condition:
		_passed += 1
	else:
		_failed += 1
		push_error("RAP-WORLD-006 FAIL: " + description)
