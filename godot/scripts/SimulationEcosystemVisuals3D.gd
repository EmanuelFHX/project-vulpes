extends Node3D
class_name SimulationEcosystemVisuals3D

const MANIFEST_PATH := "res://data/ecosystem_initial_v1.json"
const SPATIAL := preload("res://scripts/SimulationSpatialConvention3D.gd")
const EXPECTED_ENVIRONMENT := "rap-world-001-geography-v2-ecosystem-v1"
const GEOGRAPHY_ENVIRONMENT := "rap-world-001-geography-v2"
const CONTENT_REVISION := "ecosystem-v1"
const BERRY_SCENES := {
	"food-berries-01": "res://scenes/natures/library/bushes/bushberries_1.tscn",
	"food-berries-02": "res://scenes/natures/library/bushes/bushberries_2.tscn",
	"food-berries-03": "res://scenes/natures/library/bushes/bushberries_1.tscn",
	"food-berries-04": "res://scenes/natures/library/bushes/bushberries_2.tscn",
}
const INVESTIGABLES := ["rock-01", "rock-02", "fallen-log-01", "fallen-log-02", "tree-01", "tree-02"]
const STRUCTURES := ["cave-01", "burrow-01", "burrow-02", "hollow-log-01", "hollow-log-02", "rock-shelter-01", "rock-shelter-02"]
const WATER_IDS := ["water-river-01", "water-river-02", "water-lake-01"]

var manifest: Dictionary = {}
var entities_by_id: Dictionary = {}
var berry_nodes: Dictionary = {}
var references_by_id: Dictionary = {}
var structures_by_id: Dictionary = {}
var water_anchors: Dictionary = {}
var _valid := false

func _ready() -> void:
	load_ecosystem()

func load_ecosystem() -> bool:
	_valid = false
	_clear_visuals()
	var file := FileAccess.open(MANIFEST_PATH, FileAccess.READ)
	if file == null:
		return _fail("Manifesto funcional ausente: %s" % MANIFEST_PATH)
	var parsed: Variant = JSON.parse_string(file.get_as_text())
	if not parsed is Dictionary or not _validate_contract(parsed):
		return _fail("Contrato do ecossistema inválido")
	manifest = parsed
	entities_by_id.clear()
	for entity in manifest.objects:
		entities_by_id[entity.object_id] = entity
	if not _build_visuals():
		return _fail("Associação visual do ecossistema falhou; aplicação interrompida")
	_valid = true
	return true

func _clear_visuals() -> void:
	for node in berry_nodes.values() + water_anchors.values():
		if is_instance_valid(node):
			node.free()
	berry_nodes.clear()
	water_anchors.clear()
	references_by_id.clear()
	structures_by_id.clear()

func apply_authoritative_entities(authoritative_entities: Array) -> bool:
	if not _valid or authoritative_entities.size() != 20:
		return false
	var seen := {}
	for value in authoritative_entities:
		if not value is Dictionary or not entities_by_id.has(str(value.get("object_id", ""))):
			return false
		var id := str(value.object_id)
		var expected: Dictionary = entities_by_id[id]
		if seen.has(id) or value.get("category") != expected.get("category") \
			or not _position_matches(value.get("position"), expected.get("position")) \
			or not _position_matches(value.get("interaction_position"), expected.get("interaction_position")):
			return false
		seen[id] = true
		if berry_nodes.has(id) or water_anchors.has(id):
			if value.get("resource_type") != expected.get("resource_type") \
				or typeof(value.get("quantity")) not in [TYPE_INT, TYPE_FLOAT] \
				or not is_finite(float(value.quantity)) or float(value.quantity) < 0.0 \
				or float(value.quantity) > float(expected.quantity):
				return false
		elif value.get("quantity") != null or value.get("resource_type") != null:
			return false
		if berry_nodes.has(id) or water_anchors.has(id):
			if value.has("available") and typeof(value.available) != TYPE_BOOL:
				return false
		elif value.get("available") != null:
			return false
	if seen.size() != entities_by_id.size():
		return false
	for value in authoritative_entities:
		var id := str(value.object_id)
		if berry_nodes.has(id):
			var quantity := float(value.quantity)
			var available := bool(value.get("available", quantity > 0.0))
			var berry := berry_nodes[id] as Node3D
			berry.set_meta("quantity", quantity)
			berry.set_meta("available", available)
			_set_berry_surface_visibility(berry, quantity > 0.0 and available)
		elif water_anchors.has(id):
			var anchor := water_anchors[id] as Marker3D
			anchor.set_meta("quantity", float(value.quantity))
			anchor.set_meta("available", bool(value.get("available", float(value.quantity) > 0.0)))

	return true

func apply_resource_event(event: Dictionary, synchronized_environment: String, synchronized_session: String) -> bool:
	if not _valid or not SPATIAL.is_ecosystem_environment(synchronized_environment) or event.get("session_id") != synchronized_session \
		or synchronized_session.is_empty() or event.get("event_type") != "environment.resource.consumed":
		return false
	var payload: Variant = event.get("payload")
	if not payload is Dictionary or not payload.get("event") is Dictionary:
		return false
	var consumed: Dictionary = payload.event
	if consumed.get("kind") != "resource.consumed" or not consumed.get("object_ref") is Dictionary or not consumed.get("data") is Dictionary:
		return false
	var id := str(consumed.object_ref.get("object_id", ""))
	var data: Dictionary = consumed.data
	var quantity: Variant = data.get("remaining")
	if (not berry_nodes.has(id) and not water_anchors.has(id)) or data.get("resource_type") != entities_by_id[id].get("resource_type"):
		return false
	if typeof(quantity) not in [TYPE_INT, TYPE_FLOAT] or not is_finite(float(quantity)) \
		or float(quantity) < 0.0 or float(quantity) > float(entities_by_id[id].get("quantity", 0.0)):
		return false
	var available := float(quantity) > 0.0
	if berry_nodes.has(id):
		var berry := berry_nodes[id] as Node3D
		berry.set_meta("quantity", float(quantity))
		berry.set_meta("available", available)
		_set_berry_surface_visibility(berry, available)
	else:
		var anchor := water_anchors[id] as Marker3D
		anchor.set_meta("quantity", float(quantity))
		anchor.set_meta("available", available)
	return true

func _validate_contract(data: Dictionary) -> bool:
	if data.get("ecosystem_contract_version") != 1 or data.get("functional_content_revision") != CONTENT_REVISION:
		return false
	if data.get("environment_id") != EXPECTED_ENVIRONMENT or data.get("geography_environment_id") != GEOGRAPHY_ENVIRONMENT:
		return false
	if data.get("coordinate_system") != SPATIAL.V2 or data.get("geography_manifest") != "world3d_vulpes_v2.json":
		return false
	var entities: Variant = data.get("objects")
	if not entities is Array or entities.size() != 20:
		return false
	var seen := {}
	for entity in entities:
		if not entity is Dictionary or typeof(entity.get("object_id")) != TYPE_STRING or seen.has(entity.object_id):
			return false
		if typeof(entity.get("category")) != TYPE_STRING or not _valid_position(entity.get("position", {})) or not _valid_position(entity.get("interaction_position", {})):
			return false
		if entity.category != _expected_category(entity.object_id):
			return false
		seen[entity.object_id] = true
	for id in BERRY_SCENES.keys() + INVESTIGABLES + STRUCTURES + WATER_IDS:
		if not seen.has(id):
			return false
	return seen.size() == 20

func _expected_category(id: String) -> String:
	if id in WATER_IDS:
		return "water"
	if id in BERRY_SCENES:
		return "food"
	if id in INVESTIGABLES:
		return "investigable"
	if id in STRUCTURES:
		return "structure"
	return ""

func _build_visuals() -> bool:
	var world := _find_world_root()
	if world == null:
		push_error("Raiz do mundo otimizado não localizada.")
		return false
	var sources := {}
	for id in BERRY_SCENES:
		var entity: Dictionary = entities_by_id[id]
		var position: Variant = entity.get("position")
		if not position is Dictionary or not _valid_position(position):
			return false
	for id in INVESTIGABLES:
		var entity: Dictionary = entities_by_id[id]
		var reference: Dictionary = entity.get("visual_reference", {})
		var asset := str(reference.get("asset_path", ""))
		var position: Variant = entity.get("position")
		if asset.is_empty() or not position is Dictionary or not _valid_position(position):
			return false
		sources[id] = {"asset": asset, "position": _position(position)}
	if not _resolve_multimesh(world, sources):
		push_error("Uma das seis referências investigáveis não encontrou correspondência única no bake.")
		return false
	var structure_root := world.find_child("NaturalStructuresRAP005", true, false)
	if structure_root == null:
		push_error("Grupo de estruturas RAP-WORLD-005 não localizado.")
		return false
	for id in STRUCTURES:
		var reference: Dictionary = entities_by_id[id].get("visual_reference", {})
		var reference_path := str(reference.get("reference", ""))
		var entrance_path := reference_path.trim_prefix("NaturalStructuresRAP005/")
		var entrance := structure_root.get_node_or_null(entrance_path) if entrance_path != reference_path else null
		var found := entrance.get_parent() if entrance is Marker3D else null
		if found != null and (found.get_parent() != structure_root or str(found.get_meta("natural_structure_id", "")) != id):
			found = null
		if found == null:
			for node in structure_root.find_children("*", "Node3D", true, false):
				if str(node.get_meta("natural_structure_id", "")) == id:
					if found != null:
						return false
					found = node
		if found == null:
			push_error("Estrutura sem referência persistente válida: %s" % id)
			return false
		structures_by_id[id] = found
	for id in BERRY_SCENES:
		var entity: Dictionary = entities_by_id[id]
		var scene := load(BERRY_SCENES[id]) as PackedScene
		var berry := scene.instantiate() as Node3D if scene != null else null
		if berry == null:
			return false
		berry.name = id
		berry.set_meta("ecosystem_entity_id", id)
		berry.set_meta("quantity", int(entity.get("quantity", 0)))
		berry.set_meta("available", true)
		berry.position = _position(entity.position)
		world.add_child(berry)
		berry_nodes[id] = berry
	for id in WATER_IDS:
		var position: Variant = entities_by_id[id].get("position")
		if not position is Dictionary or not _valid_position(position):
			return false
		var anchor := Marker3D.new()
		anchor.name = id
		anchor.position = _position(position)
		anchor.set_meta("ecosystem_entity_id", id)
		world.add_child(anchor)
		water_anchors[id] = anchor
	return true

func _valid_position(value: Variant) -> bool:
	if not value is Dictionary:
		return false
	for key in ["x", "y", "z"]:
		if typeof(value.get(key)) not in [TYPE_INT, TYPE_FLOAT] or not is_finite(float(value[key])):
			return false
	return true

func _position(value: Dictionary) -> Vector3:
	return Vector3(float(value.x), float(value.y), float(value.z))

func _position_matches(authoritative: Variant, visual: Variant) -> bool:
	if not visual is Dictionary or not _valid_position(visual) or not authoritative is Dictionary:
		return false
	if authoritative.has("z"):
		return _valid_position(authoritative) and _position(authoritative).is_equal_approx(_position(visual))
	if not authoritative.has("x") or not authoritative.has("y"):
		return false
	for key in ["x", "y"]:
		if typeof(authoritative[key]) not in [TYPE_INT, TYPE_FLOAT] or not is_finite(float(authoritative[key])):
			return false
	var mapped := SPATIAL.python_to_godot(Vector2(float(authoritative.x), float(authoritative.y)), SPATIAL.V2)
	var expected_position := _position(visual)
	return is_equal_approx(mapped.x, expected_position.x) and is_equal_approx(mapped.z, expected_position.z)

func _find_world_root() -> Node3D:
	var scope := get_parent()
	while scope != null:
		if _owns_optimized_world_nodes(scope):
			return scope as Node3D
		for nested in scope.find_children("*", "Node3D", true, false):
			if _owns_optimized_world_nodes(nested):
				return nested as Node3D
		scope = scope.get_parent()
	return null

func _owns_optimized_world_nodes(node: Node) -> bool:
	return node.get_node_or_null("VegetationMultiMeshBatches") != null and node.get_node_or_null("NaturalStructuresRAP005") != null

func _resolve_multimesh(world: Node, pending: Dictionary) -> bool:
	var root := world.find_child("VegetationMultiMeshBatches", true, false)
	if root == null:
		return false
	for id in pending:
		var wanted: Dictionary = pending[id]
		var matches: Array = []
		for candidate in root.get_children():
			if not candidate is MultiMeshInstance3D or str(candidate.get_meta("asset_path", "")) != wanted.asset or candidate.multimesh == null:
				continue
			var buffer: PackedFloat32Array = candidate.multimesh.buffer
			var stride := 12 + (4 if candidate.multimesh.use_colors else 0) + (4 if candidate.multimesh.use_custom_data else 0)
			if buffer.size() < candidate.multimesh.instance_count * stride:
				return false
			for index in range(candidate.multimesh.instance_count):
				var offset := index * stride
				var local := Transform3D(Basis.IDENTITY, Vector3(buffer[offset + 3], buffer[offset + 7], buffer[offset + 11]))
				var world_transform: Transform3D = world.global_transform.affine_inverse() * candidate.global_transform * local
				if world_transform.origin.is_equal_approx(wanted.position):
					matches.append(candidate)
		if matches.size() != 1:
			push_error("Associação %s encontrou %d transforms de bake." % [id, matches.size()])
			return false
		references_by_id[id] = matches[0]
	return true

func _set_berry_surface_visibility(berry: Node, show_fruit: bool) -> void:
	for mesh_node in berry.find_children("*", "MeshInstance3D", true, false):
		var mesh_instance := mesh_node as MeshInstance3D
		if mesh_instance.mesh == null:
			continue
		for surface in range(mesh_instance.mesh.get_surface_count()):
			var material := mesh_instance.get_active_material(surface)
			if material != null and (material.resource_name.to_lower().contains("berry") or material.resource_name.to_lower().contains("fruit")):
				mesh_instance.set_surface_override_material(surface, null if show_fruit else _hidden_material(material))

func _hidden_material(source: Material) -> Material:
	var hidden := source.duplicate() as Material
	if hidden is BaseMaterial3D:
		hidden.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		hidden.albedo_color.a = 0.0
	return hidden

func _fail(message: String) -> bool:
	push_error(message)
	return false
