extends Node3D
class_name SimulationEntityRegistry3D

const Spatial := preload("res://scripts/SimulationSpatialConvention3D.gd")
const MAX_OBJECT_ID_LENGTH := 64

var _session_id := ""
var _environment_id := ""
var _convention := ""
var _world: Node3D
var _terrain: Node
var _entities: Dictionary = {}
var _markers_visible := false
var _rejected := 0

func configure(session_id: String, environment_id: String, convention: String, world: Node) -> bool:
	if session_id.length() != 32 or not session_id.is_valid_hex_number(false):
		return _reject()
	if not Spatial.is_supported_environment(environment_id) or Spatial.convention_for_environment(environment_id) != convention:
		return _reject()
	if not world is Node3D:
		return _reject()
	if not _session_id.is_empty() and _session_id != session_id:
		for record in _entities.values():
			if record.has("marker"):
				record.marker.queue_free()
		_entities.clear()
	elif not _session_id.is_empty() and _environment_id != environment_id:
		return _reject()
	_session_id = session_id
	_environment_id = environment_id
	_convention = convention
	_world = world
	_terrain = world.find_child("TerrainMesh", true, false)
	if _terrain == null:
		_terrain = world.find_child("GeographyTerrain3D", true, false)
	for object_id in _entities:
		var record: Dictionary = _entities[object_id]
		if record.has("position_godot"):
			_ensure_marker(record, str(object_id))
	return true

func apply_snapshot(objects: Array, resources: Array, sequence: int = -1) -> bool:
	if not _validate_records(objects, resources):
		return _reject()
	for record in _entities.values():
		if bool(record.get("is_object", false)):
			record.object_stale = true
		if bool(record.get("is_resource", false)):
			record.resource_stale = true
		_update_stale(record)
		record.perceived = false
		_set_marker_visibility(record)
	return _apply_records(objects, resources, "snapshot", sequence)

func invalidate() -> void:
	for record in _entities.values():
		record.stale = true
		record.perceived = false
		_set_marker_visibility(record)

func apply_incremental(objects: Array, resources: Array, sequence: int = -1) -> bool:
	if not _validate_records(objects, resources):
		return _reject()
	return _apply_records(objects, resources, "incremental", sequence)

func apply_discovery(discovery: Dictionary, sequence: int = -1) -> bool:
	if discovery.has("payload"):
		var payload: Variant = discovery.payload
		if typeof(payload) != TYPE_DICTIONARY or typeof(payload.get("discovery")) != TYPE_DICTIONARY:
			return _reject()
		discovery = payload.discovery
	var object_id := _object_id(discovery.get("object_ref", {}))
	if object_id.is_empty():
		return _reject()
	var record: Dictionary = _entities.get(object_id, {"object_id": object_id, "discoveries": [], "stale": false, "perceived": false})
	var discoveries: Array = record.get("discoveries", []).duplicate(true)
	discoveries.append(discovery.duplicate(true))
	record.discoveries = discoveries
	record.is_object = true
	record.source = "discovery"
	record.last_update_sequence = sequence
	record.association = _association()
	_entities[object_id] = record
	return true

func apply_environment_event(event: Dictionary) -> bool:
	if event.get("event_type") != "environment.resource.consumed":
		return _reject()
	if event.has("session_id") and event.session_id != _session_id:
		return _reject()
	if event.has("environment_id") and event.environment_id != _environment_id:
		return _reject()
	var payload: Variant = event.get("payload", {})
	if typeof(payload) != TYPE_DICTIONARY:
		return _reject()
	var confirmed: Variant = payload.get("event", {})
	if typeof(confirmed) != TYPE_DICTIONARY:
		return _reject()
	if confirmed.get("kind") != "resource.consumed":
		return _reject()
	var object_id := _object_id(confirmed.get("object_ref", {}))
	var data: Variant = confirmed.get("data", {})
	if object_id.is_empty() or typeof(data) != TYPE_DICTIONARY:
		return _reject()
	if typeof(data.get("resource_type")) != TYPE_STRING or data.resource_type not in ["water", "food"]:
		return _reject()
	var units: Variant = data.get("units_consumed")
	var remaining: Variant = data.get("remaining")
	if not _valid_nonnegative_number(units) or not _valid_nonnegative_number(remaining):
		return _reject()
	var record: Dictionary = _entities.get(object_id, {"object_id": object_id, "discoveries": [], "stale": false, "perceived": false})
	if record.has("resource_type") and record.resource_type != data.resource_type:
		return _reject()
	record.is_resource = true
	record.resource_type = data.resource_type
	record.quantity = float(remaining)
	record.available = float(remaining) > 0.0
	record.resource_stale = false
	_update_stale(record)
	record.source = "environment.resource.consumed"
	record.last_update_sequence = int(event.get("sequence", -1))
	record.association = _association()
	_entities[object_id] = record
	if record.has("position_godot"):
		_ensure_marker(record, object_id)
	_set_marker_visibility(record)
	return true

func get_entity(object_id: String) -> Dictionary:
	if not _entities.has(object_id):
		return {}
	var result: Dictionary = _entities[object_id].duplicate(true)
	result.erase("marker")
	result["position_python"] = result.get("authoritative_position", "desconhecida")
	result["position_visual"] = result.get("position_visual", "desconhecida")
	result["type"] = result.get("type", result.get("resource_type", "desconhecido"))
	result["association"] = result.get("association", _association())
	result["source"] = result.get("source", "desconhecida")
	return result

func get_entity_ids() -> Array[String]:
	var ids: Array[String] = []
	for object_id in _entities:
		ids.append(str(object_id))
	ids.sort()
	return ids

func get_diagnostics() -> Dictionary:
	var stale_count := 0
	var resource_count := 0
	var positioned_count := 0
	for record in _entities.values():
		stale_count += int(bool(record.get("stale", false)))
		if bool(record.get("is_resource", false)):
			resource_count += 1
			positioned_count += int(record.has("position_godot"))
	return {"session_id": _session_id, "environment_id": _environment_id,
		"convention": _convention, "entities": _entities.size(), "resources": resource_count,
		"positioned_resources": positioned_count, "stale": stale_count, "rejected": _rejected,
		"markers_visible": _markers_visible}

func set_markers_visible(visible: bool) -> void:
	_markers_visible = visible
	for record in _entities.values():
		_set_marker_visibility(record)

func _validate_records(objects: Array, resources: Array) -> bool:
	if _session_id.is_empty() or _world == null:
		return false
	var object_ids := {}
	var resource_ids := {}
	for item in objects:
		if typeof(item) != TYPE_DICTIONARY:
			return false
		var object_id := _object_id(item)
		if object_id.is_empty() or object_ids.has(object_id):
			return false
		object_ids[object_id] = true
	for item in resources:
		if typeof(item) != TYPE_DICTIONARY:
			return false
		var object_id := _object_id(item)
		if object_id.is_empty() or resource_ids.has(object_id):
			return false
		resource_ids[object_id] = true
		if item.has("quantity") and not _valid_nonnegative_number(item.quantity):
			return false
		if item.has("available") and typeof(item.available) != TYPE_BOOL:
			return false
		if item.has("type") and (typeof(item.type) != TYPE_STRING or item.type not in ["water", "food"]):
			return false
		if item.has("unit_size") and not _valid_nonnegative_number(item.unit_size):
			return false
		if item.has("interaction_reach_m") and not _valid_nonnegative_number(item.interaction_reach_m):
			return false
		if item.has("position") and not _valid_position(item.position):
			return false
	return true

func _apply_records(objects: Array, resources: Array, source: String, sequence: int) -> bool:
	for item in objects:
		var object_id := _object_id(item)
		var record: Dictionary = _entities.get(object_id, {"object_id": object_id, "discoveries": []})
		record.merge(item, true)
		record.is_object = true
		record.object_stale = false
		record.perceived = true
		record.source = source
		record.last_update_sequence = sequence
		record.association = _association()
		_update_stale(record)
		_entities[object_id] = record
	for item in resources:
		var object_id := _object_id(item)
		var record: Dictionary = _entities.get(object_id, {"object_id": object_id, "discoveries": []})
		record.merge(item, true)
		record.is_resource = true
		record.resource_stale = false
		record.perceived = true
		record.source = source
		record.last_update_sequence = sequence
		record.association = _association()
		if item.has("position"):
			var position: Dictionary = item.position
			record.authoritative_position = Vector2(float(position.x), float(position.y))
			record.position_godot = Spatial.python_to_godot(record.authoritative_position, _convention)
		if record.has("position_godot"):
			_ensure_marker(record, object_id)
		_entities[object_id] = record
		_update_stale(record)
		_set_marker_visibility(record)
	return true

func _ensure_marker(record: Dictionary, object_id: String) -> void:
	var horizontal: Vector3 = record.position_godot
	if _terrain == null or not _terrain.has_method("height_at"):
		record.erase("position_visual")
		if record.has("marker"):
			record.marker.visible = false
		return
	var height := float(_terrain.call("height_at", horizontal.x, horizontal.z))
	if not is_finite(height):
		record.erase("position_visual")
		if record.has("marker"):
			record.marker.visible = false
		return
	var visual_position := Vector3(horizontal.x, height, horizontal.z)
	record.position_visual = visual_position
	if record.has("marker"):
		record.marker.global_position = _world.to_global(visual_position)
		return
	var marker := MeshInstance3D.new()
	marker.name = "ResourceMarker_" + object_id
	var mesh := SphereMesh.new()
	mesh.radius = 0.16
	mesh.height = 0.32
	marker.mesh = mesh
	var material := StandardMaterial3D.new()
	material.albedo_color = Color("f2c14e")
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	marker.material_override = material
	add_child(marker)
	marker.global_position = _world.to_global(visual_position)
	marker.visible = false
	record.marker = marker

func _set_marker_visibility(record: Dictionary) -> void:
	if record.has("marker"):
		record.marker.visible = _markers_visible and record.has("position_visual") \
			and not bool(record.stale) and bool(record.perceived)

func _update_stale(record: Dictionary) -> void:
	record.stale = (bool(record.get("is_object", false)) and bool(record.get("object_stale", false))) \
		or (bool(record.get("is_resource", false)) and bool(record.get("resource_stale", false)))

func _association() -> Dictionary:
	return {"session_id": _session_id, "environment_id": _environment_id}

func _valid_position(value: Variant) -> bool:
	return typeof(value) == TYPE_DICTIONARY and value.has("x") and value.has("y") \
		and _finite_number(value.x) and _finite_number(value.y)

func _valid_nonnegative_number(value: Variant) -> bool:
	return _finite_number(value) and float(value) >= 0.0

func _finite_number(value: Variant) -> bool:
	return typeof(value) in [TYPE_INT, TYPE_FLOAT] and is_finite(float(value))

func _object_id(value: Variant) -> String:
	if typeof(value) != TYPE_DICTIONARY:
		return ""
	var reference: Variant = value.get("object_ref", {})
	var id: Variant = value.get("object_id", reference.get("object_id", "") if reference is Dictionary else "")
	if typeof(id) != TYPE_STRING or id.is_empty() or id.length() > MAX_OBJECT_ID_LENGTH:
		return ""
	return id

func _reject() -> bool:
	_rejected += 1
	return false
