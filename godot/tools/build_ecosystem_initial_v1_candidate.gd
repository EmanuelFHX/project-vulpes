extends SceneTree

const WORLD_PATH := "res://scenes/WorldGeography3DDecoratedOptimized.tscn"
const OUTPUT_PATH := "res://data/ecosystem_initial_v1_candidate.json"
const SPATIAL := preload("res://scripts/SimulationSpatialConvention3D.gd")
const ENVIRONMENT_ID := "rap-world-001-geography-v2"
const REACH_M := 1.5
const LAKE_ANGLE := 2.84706834231575

var _terrain: Node3D
var _water: Node3D
var _entities: Array[Dictionary] = []


func _initialize() -> void:
	call_deferred("_build")


func _build() -> void:
	var packed := load(WORLD_PATH) as PackedScene
	assert(packed != null, "Cena geográfica otimizada não carregou")
	var world := packed.instantiate()
	root.add_child(world)
	await process_frame
	_terrain = world.find_child("TerrainMesh", true, false) as Node3D
	_water = world.find_child("WaterPreview3D", true, false) as Node3D
	assert(_terrain != null and _water != null, "Terreno/água ausentes na cena")
	_add_water_candidates()
	_add_food_candidates()
	_add_object_candidates(world)
	_add_structure_candidates(world)
	assert(_entities.size() == 20, "A proposta precisa conter 20 IDs")
	var ids := {}
	for entity in _entities:
		assert(not ids.has(entity.id), "ID candidato duplicado: " + entity.id)
		ids[entity.id] = true
	var proposal := {
		"proposal_id": "RAP-WORLD-009E.1",
		"proposal_revision": "ecosystem-initial-v1-candidate",
		"status": "proposal_only_not_for_backend",
	"proposed_content_identity": {"geography_environment_id_preserved": ENVIRONMENT_ID,
		"functional_content_revision_candidate": "ecosystem-initial-v1-candidate",
		"final_session_environment_identity": "pending_engineering_decision"},
		"geography": {"environment_id": ENVIRONMENT_ID, "coordinate_convention": SPATIAL.V2,
			"source_scene": WORLD_PATH, "source_manifest": "res://data/world3d_vulpes_v2.json",
			"bounds_m": {"min_x": -125.0, "max_x": 125.0, "min_z": -125.0, "max_z": 125.0},
			"spawn_godot_xyz": [0.0, 1.244684278965, 0.0]},
		"interaction_reach_m_reference": REACH_M,
		"quantity_note": "Valores de água/alimento são provisórios de experimento; não são cadastro nem contrato aprovado.",
		"entities": _entities,
	}
	var file := FileAccess.open(OUTPUT_PATH, FileAccess.WRITE)
	assert(file != null, "Não abriu arquivo candidato")
	file.store_string(JSON.stringify(proposal, "\t"))
	file.close()
	print("009E.1 candidate export: entities=", _entities.size(), " located=", _located_count(), " path=", OUTPUT_PATH)
	quit()


func _add_water_candidates() -> void:
	for item in [
		{"id": "water-river-01", "z": -15.0, "side": -1.0},
		{"id": "water-river-02", "z": 25.0, "side": -1.0},
	]:
		var z: float = item.z
		var center_x: float = _terrain.call("river_center_x", z)
		var half_width: float = _terrain.call("river_half_width_at", z)
		var side: float = item.side
		var source_x: float = center_x + half_width * side
		var access_x: float = source_x + REACH_M * side
		var source_y: float = _water.call("_river_level_with_lake_transition", z) + _water.get("river_surface_offset_m")
		var source := Vector3(source_x, source_y, z)
		var access := Vector3(access_x, _terrain.call("height_at", access_x, z), z)
		_entities.append(_located("water", item.id, "water", "res://scripts/GeographyWaterPreview3D.gd",
			"GeographyTerrain3D.river_center_x(z), river_half_width_at(z); borda derivada; z=" + str(z),
			source, access, "water-surface-derived", 8.0, "unidade experimental", true,
			"Fonte lógica proposta na borda gerada do rio; não cria recurso funcional."))
	var angle := LAKE_ANGLE
	var edge: Vector2 = _terrain.call("lake_edge_point", angle)
	var normal := Vector2(cos(angle), sin(angle))
	var access_2d := edge + normal * REACH_M
	var lake_y: float = _water.get("lake_level_m") + _water.get("lake_surface_offset_m")
	var lake_source := Vector3(edge.x, lake_y, edge.y)
	var lake_access := Vector3(access_2d.x, _terrain.call("height_at", access_2d.x, access_2d.y), access_2d.y)
	_entities.append(_located("water", "water-lake-01", "water", "res://scripts/GeographyWaterPreview3D.gd",
		"GeographyTerrain3D.lake_edge_point(angle); angle_rad=" + str(angle), lake_source,
		lake_access, "water-surface-derived", 8.0, "unidade experimental",
		_terrain.call("is_walkable_at", access_2d.x, access_2d.y),
		"Ponto de margem derivado da borda; candidato escolhido entre amostras da geometria."))


func _add_food_candidates() -> void:
	var missing_reasons := [
		"Periferia da clareira: nenhum arbusto de berries instanciado com referência persistente.",
		"Interior da floresta: bake MultiMesh não preserva identidade individual de arbustos/frutos.",
		"Sopé das montanhas: nenhum arbusto de berries identificável no bake atual.",
		"Região distante do spawn: nenhum asset alimentar instanciado com posição rastreável.",
	]
	for index in range(4):
		var id := "food-berries-%02d" % (index + 1)
		_entities.append(_unlocated("food", id, "food", "Biblioteca: bushberries_1/2; sem instância no mapa",
			"res://scenes/natures/library/bushes/bushberries_%d.tscn" % (1 if index < 2 else 2),
			5.0, "unidade experimental", missing_reasons[index]))


func _add_object_candidates(world: Node) -> void:
	var specs := [
		{"id": "rock-01", "kind": "rock", "path": "NaturalStructuresRAP005/Burrow01/BurrowMoundWest/QuaterniusRockMesh", "asset": "res://assets/external/natural_structures/imported/quaternius/Rock_Medium_1.gltf", "parent": "burrow-01"},
		{"id": "rock-02", "kind": "rock", "path": "NaturalStructuresRAP005/Burrow02/BurrowMoundWest/QuaterniusRockMesh", "asset": "res://assets/external/natural_structures/imported/quaternius/Rock_Medium_1.gltf", "parent": "burrow-02"},
		{"id": "fallen-log-01", "kind": "fallen_log", "path": "NaturalStructuresRAP005/HollowLog01/ExistingQuaterniusWoodLog", "asset": "res://scenes/natures/library/logs/woodlog_moss.tscn", "parent": "hollow-log-01"},
		{"id": "fallen-log-02", "kind": "fallen_log", "path": "NaturalStructuresRAP005/HollowLog02/ExistingQuaterniusWoodLog", "asset": "res://scenes/natures/library/logs/woodlog.tscn", "parent": "hollow-log-02"},
	]
	for spec in specs:
		var node := world.get_node(spec.path) as Node3D
		var access := _nearest_walkable(node.global_position)
		var entity := _located("investigable", spec.id, spec.kind, spec.asset, spec.path,
			node.global_position, access, "authored-structure-subtree", null, "não aplicável",
			access != Vector3.INF, "Componente físico pertencente a " + spec.parent + "; associação independente pode duplicar a semântica da estrutura.")
		entity["parent_structure_id"] = spec.parent
		entity["properties_candidate"] = []
		entity["property_note"] = "Nenhuma propriedade investigável nova proposta; aparência/estado só podem vir dos contratos atuais."
		_entities.append(entity)
	for item in [
		{"id": "tree-01", "asset": "res://scenes/natures/library/trees/pinetree_1.tscn"},
		{"id": "tree-02", "asset": "res://scenes/natures/library/trees/birchtree_1.tscn"},
	]:
		_entities.append(_unlocated("investigable", item.id, "tree", item.asset,
			"sem instância persistente individual no bake MultiMesh", null, "não aplicável",
			"O bake otimizado não mantém mapeamento estável de cada transformação para Pine/Birch; índice MultiMesh seria temporário."))


func _add_structure_candidates(world: Node) -> void:
	var specs := [
		{"id": "cave-01", "path": "NaturalStructuresRAP005/Cave01", "asset": "res://scenes/natures/structures/caves/cave_entrance_trellis_optimized.tscn"},
		{"id": "burrow-01", "path": "NaturalStructuresRAP005/Burrow01", "asset": "res://scenes/natures/structures/burrows/burrow.tscn"},
		{"id": "burrow-02", "path": "NaturalStructuresRAP005/Burrow02", "asset": "res://scenes/natures/structures/burrows/burrow.tscn"},
		{"id": "hollow-log-01", "path": "NaturalStructuresRAP005/HollowLog01", "asset": "res://scenes/natures/structures/hollow_logs/hollow_log.tscn"},
		{"id": "hollow-log-02", "path": "NaturalStructuresRAP005/HollowLog02", "asset": "res://scenes/natures/structures/hollow_logs/hollow_log.tscn"},
		{"id": "rock-shelter-01", "path": "NaturalStructuresRAP005/RockShelter01", "asset": "res://scenes/natures/structures/rock_shelters/rock_shelter.tscn"},
		{"id": "rock-shelter-02", "path": "NaturalStructuresRAP005/RockShelter02", "asset": "res://scenes/natures/structures/rock_shelters/rock_shelter.tscn"},
	]
	for spec in specs:
		var node := world.get_node(spec.path) as Node3D
		assert(str(node.get_meta("natural_structure_id")) == spec.id, "ID da estrutura divergiu: " + spec.id)
		var entrance := node.get_node("Entrance") as Node3D
		var exit_marker := node.get_node("Exit") as Node3D
		var outward := entrance.global_position - exit_marker.global_position
		outward.y = 0.0
		outward = outward.normalized()
		var interaction := entrance.global_position + outward * REACH_M
		interaction.y = _terrain.call("height_at", interaction.x, interaction.z)
		var entity := _located("structure", spec.id, str(node.get_meta("natural_structure_kind")), spec.asset,
			spec.path + "/Entrance", entrance.global_position, interaction, "natural_structure_id + scene_node_path", null,
			"não aplicável", _terrain.call("is_walkable_at", interaction.x, interaction.z),
			"Acesso por marcador Entrance; cave-01 é somente entrada, sem interior transitável." )
		entity["entrance_godot_xyz"] = _array3(entrance.global_position)
		entity["structure_root_godot_xyz"] = _array3(node.global_position)
		entity["orientation_yaw_rad"] = node.global_rotation.y
		var limitations: Array = ["Estrutura é visual; não cria abrigo, colisão, navegação nem benefício biológico."]
		limitations.append_array(entity.limitations)
		entity["limitations"] = limitations
		_entities.append(entity)


func _located(category: String, id: String, kind: String, asset: String, reference: String,
		position: Vector3, interaction: Vector3, ref_kind: String, quantity: Variant,
		unit: String, walkable: bool, limitation: String) -> Dictionary:
	var py := SPATIAL.godot_to_python(Vector3(position.x, 0.0, position.z), SPATIAL.V2)
	var spawn := Vector2.ZERO
	var sector_column := clampi(int(floor((position.x + 125.0) / 50.0)), 0, 4)
	var sector_row := clampi(int(floor((position.z + 125.0) / 50.0)), 0, 4) + 1
	var access_py := SPATIAL.godot_to_python(Vector3(interaction.x, 0.0, interaction.z), SPATIAL.V2)
	var access_distance := py.distance_to(access_py)
	return {
		"id": id, "category": category, "logical_type_candidate": kind,
		"selection_status": "spatial_candidate_requires_engineering_approval",
		"asset_reference": asset, "visual_reference": {"kind": ref_kind, "reference": reference},
		"godot_position_xyz": _array3(position), "python_position_xy": [py.x, py.y],
		"interaction_position_godot_xyz": _array3(interaction),
		"interaction_position_python_xy": [access_py.x, access_py.y],
		"altitude_m": position.y, "sector": "%s%d" % [String.chr(65 + sector_column), sector_row],
		"distance_from_spawn_m": py.length(), "interaction_distance_m": access_distance,
		"walkable_by_godot_sampler": walkable,
		"within_backend_interaction_reach": access_distance <= REACH_M + 0.0001,
		"quantity_candidate": quantity, "quantity_unit_candidate": unit,
		"decorative_obstacle_clearance": "not_certified_by_geography_mask",
		"limitations": [limitation],
	}


func _unlocated(category: String, id: String, kind: String, asset: String, reference: String,
		quantity: Variant, unit: String, reason: String) -> Dictionary:
	return {
		"id": id, "category": category, "logical_type_candidate": kind,
		"selection_status": "blocked_no_verified_spatial_instance",
		"asset_reference": asset, "visual_reference": {"kind": "none", "reference": reference},
		"godot_position_xyz": null, "python_position_xy": null,
		"interaction_position_godot_xyz": null, "interaction_position_python_xy": null,
		"altitude_m": null, "sector": null, "distance_from_spawn_m": null,
		"interaction_distance_m": null, "walkable_by_godot_sampler": null,
		"within_backend_interaction_reach": null, "quantity_candidate": quantity,
		"quantity_unit_candidate": unit, "decorative_obstacle_clearance": "unknown",
		"limitations": [reason],
	}


func _nearest_walkable(position: Vector3) -> Vector3:
	for radius in [0.5, 1.0, 1.5]:
		for sample in range(16):
			var angle := TAU * float(sample) / 16.0
			var x: float = position.x + cos(angle) * radius
			var z: float = position.z + sin(angle) * radius
			if _terrain.call("is_walkable_at", x, z):
				return Vector3(x, _terrain.call("height_at", x, z), z)
	return Vector3.INF


func _array3(value: Vector3) -> Array[float]:
	return [value.x, value.y, value.z]


func _located_count() -> int:
	var total := 0
	for entity in _entities:
		if entity.godot_position_xyz != null:
			total += 1
	return total
