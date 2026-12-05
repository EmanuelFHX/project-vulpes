extends Node3D

class SearchMap extends Control:
	var points: Array[Dictionary] = []
	var center := Vector2.ZERO
	var source := Vector2.ZERO
	var anchor := Vector2.ZERO
	var best := Vector2.ZERO
	var best_distance := INF
	var title := ""
	var radius_m := 1.5

	func _draw() -> void:
		draw_rect(Rect2(Vector2.ZERO, size), Color(0.025, 0.04, 0.05, 0.92), true)
		var plot := Rect2(Vector2(34, 38), size - Vector2(50, 68))
		var pixels_per_m := minf(plot.size.x, plot.size.y) / (radius_m * 2.0)
		var origin := plot.position + plot.size * 0.5
		draw_string(get_theme_default_font(), Vector2(12, 22), title, HORIZONTAL_ALIGNMENT_LEFT, -1, 14, Color.WHITE)
		draw_arc(origin, radius_m * pixels_per_m, 0.0, TAU, 96, Color("ffe45e"), 1.5, true)
		draw_line(origin + Vector2(-radius_m * pixels_per_m, 0), origin + Vector2(radius_m * pixels_per_m, 0), Color(0.45, 0.5, 0.5, 0.4))
		draw_line(origin + Vector2(0, -radius_m * pixels_per_m), origin + Vector2(0, radius_m * pixels_per_m), Color(0.45, 0.5, 0.5, 0.4))
		for point in points:
			var local := (Vector2(float(point.x), float(point.z)) - center) * pixels_per_m
			var color := Color("686868")
			if point.get("status") == "disconnected":
				color = Color("ef476f")
			elif point.get("status") == "valid_current_anchor":
				var distance := float(point.get("best_distance_m", INF))
				color = Color("46e68a") if distance <= 0.002 else Color("f4b942") if distance <= 0.25 else Color("39a9c8")
			elif point.get("status") == "valid_anchor_adjustment":
				color = Color("d58b27")
			draw_circle(origin + Vector2(local.x, -local.y), 2.1, color)
		var source_local := (source - center) * pixels_per_m
		draw_circle(origin + Vector2(source_local.x, -source_local.y), 5.0, Color("35c9e8"))
		var anchor_local := (anchor - center) * pixels_per_m
		draw_circle(origin + Vector2(anchor_local.x, -anchor_local.y), 4.0, Color("ffe45e"))
		var best_local := (best - center) * pixels_per_m
		draw_arc(origin + Vector2(best_local.x, -best_local.y), 6.0, 0.0, TAU, 24, Color.WHITE, 2.0)
		draw_string(get_theme_default_font(), Vector2(12, size.y - 12), "blue source | yellow current anchor | cyan current reach | orange anchor adjustment | red disconnected", HORIZONTAL_ALIGNMENT_LEFT, -1, 11, Color.WHITE)

const DIAGNOSTIC_SCENE := preload("res://scenes/WaterContactDiagnostic3D.tscn")
const SOURCE_IDS := ["water-river-01", "water-river-02", "water-lake-01"]
const COARSE_STEP_M := 0.1
const REFINE_STEP_M := 0.025
const REFINE_RADIUS_M := 0.1
const INTERACTION_REACH_M := 1.5
const ORIENTATION_COUNT := 16
const ORIENTATION_STEP := TAU / float(ORIENTATION_COUNT)
const POSE_CLIPS: Array[StringName] = [&"Idle", &"Idle_2", &"Idle_2_HeadLow", &"Eating"]
const POSE_PHASES := [0.1, 0.35, 0.6, 0.85]
const WATER_BUCKET_M := 1.0
const WATER_QUERY_RADIUS_M := 4.0
const CONTACT_NUMERIC_TOLERANCE_M := 0.002

var bench: Node
var world: Node
var terrain: Node
var water: Node
var fox: Node3D
var movement: Node
var skeleton: Skeleton3D
var animation_player: AnimationPlayer
var map_plot: SearchMap
var result_label: Label
var manifest: Dictionary
var component_cells: Dictionary = {}
var grid_origin_x := -125.0
var grid_origin_z := -125.0
var grid_spacing := 1.0
var max_step_height := 0.45
var water_triangles: Array[Dictionary] = []
var water_buckets: Dictionary = {}
var water_triangle_count := 0
var source_id := ""
var interaction_center := Vector2.ZERO
var source_position := Vector2.ZERO
var search_center_position := Vector2.ZERO
var base_basis := Basis.IDENTITY
var base_forward_yaw := 0.0
var pose_samples: Array[Dictionary] = []
var valid_orientations_evaluated := 0
var pose_evaluations := 0
var best_position := Vector2.ZERO
var best_position_result: Dictionary = {}

func _ready() -> void:
	call_deferred("_run")

func _run() -> void:
	bench = DIAGNOSTIC_SCENE.instantiate()
	add_child(bench)
	for _frame in 60:
		await get_tree().process_frame
	world = bench.get("world")
	terrain = bench.get("terrain")
	water = bench.get("water")
	fox = bench.get("fox")
	movement = bench.get("movement")
	var skeletons := fox.find_children("*", "Skeleton3D", true, false)
	skeleton = skeletons[0] as Skeleton3D
	animation_player = fox.find_child("AnimationPlayer", true, false) as AnimationPlayer
	manifest = JSON.parse_string(FileAccess.get_file_as_string("res://data/world3d_vulpes_v2.json"))
	grid_origin_x = float(manifest.height_grid.origin_x)
	grid_origin_z = float(manifest.height_grid.origin_z)
	grid_spacing = float(manifest.height_grid.spacing_m)
	max_step_height = float(manifest.max_step_height_m)
	_load_spawn_component()
	_add_search_overlay()
	var report := {
		"method": "Godot 4.4 Compatibility; full 0.1m lattice within 1.5m of the logical source; current interaction anchor remains unchanged and is separately reach-tested; 16 yaw orientations; 4 existing clips x 4 phases; exact nearest point on rendered water triangles; 0.025m refinement around three best coarse points",
		"environment_id": manifest.environment_id,
		"coordinate_system": "godot_xz_to_python_xy_v2",
		"interaction_reach_m": INTERACTION_REACH_M,
		"coarse_resolution_m": COARSE_STEP_M,
		"refinement_resolution_m": REFINE_STEP_M,
		"refinement_radius_m": REFINE_RADIUS_M,
		"orientation_count_per_position": ORIENTATION_COUNT,
		"pose_samples_per_orientation": POSE_CLIPS.size() * POSE_PHASES.size(),
		"pose_sample_definition": {"clips": POSE_CLIPS.map(func(v): return String(v)), "phase_fractions": POSE_PHASES},
		"contact_numeric_tolerance_m": CONTACT_NUMERIC_TOLERANCE_M,
		"limits": ["foot support uses four foot/ankle bone origins, not sole collision", "no water collider or hydrodynamics", "decorative MultiMesh is not a collision/navigation obstacle", "candidate proximity is not biological proof of a drink posture"],
		"sources": []
	}
	for id in SOURCE_IDS:
		var source_report := await _search_source(id)
		report.sources.append(source_report)
		print("Water search ", id, " grid=", source_report.coarse_positions_inside_reach,
			" valid=", source_report.positions_walkable_and_connected,
			" combos=", source_report.orientation_pose_evaluations,
			" best=", source_report.best_candidates.front() if not source_report.best_candidates.is_empty() else "none")
	var output_dir := "res://screenshots/rap-world-009f-water-diagnosis"
	var file := FileAccess.open(output_dir + "/systematic-search.json", FileAccess.WRITE)
	file.store_string(JSON.stringify(report, "  "))
	file.close()
	result_label.text = "Search complete | 3 sources | see systematic-search.json"
	print("Systematic water search saved: ", ProjectSettings.globalize_path(output_dir + "/systematic-search.json"))

func _load_spawn_component() -> void:
	var data: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/ecosystem_initial_v1a_connectivity.json"))
	assert(data.environment_id == "rap-world-001-geography-v2" and data.coordinate_system == "godot_xz_to_python_xy_v2")
	var spawn_id := int(data.spawn_component_id)
	var record: Dictionary = data.components.filter(func(item): return int(item.component_id) == spawn_id)[0]
	for cell in record.cells_row_col:
		component_cells["%d,%d" % [int(cell[0]), int(cell[1])]] = true

func _add_search_overlay() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var panel := PanelContainer.new()
	panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	panel.offset_left = -530
	panel.offset_top = 12
	panel.offset_right = -14
	panel.offset_bottom = 480
	layer.add_child(panel)
	var box := VBoxContainer.new()
	panel.add_child(box)
	map_plot = SearchMap.new()
	map_plot.custom_minimum_size = Vector2(500, 430)
	box.add_child(map_plot)
	result_label = Label.new()
	result_label.text = "Search running; diagnostic positions only."
	box.add_child(result_label)

func _search_source(id: String) -> Dictionary:
	source_id = id
	bench.call("select_source", id)
	for _frame in 4:
		await get_tree().process_frame
	var item: Dictionary = bench.get("_water_objects")[id]
	var source: Dictionary = item.position
	var anchor: Dictionary = item.interaction_position
	source_position = Vector2(float(source.x), float(source.z))
	interaction_center = Vector2(float(anchor.x), float(anchor.z))
	search_center_position = source_position
	base_basis = fox.global_basis
	var forward := base_basis.z.normalized()
	base_forward_yaw = atan2(forward.x, forward.z)
	pose_samples = await _capture_pose_geometry()
	_build_water_index(["RiverSurface", "LakeSurface"] if id != "water-lake-01" else ["LakeSurface"])
	var anchor_result: Dictionary = await _evaluate_position(interaction_center, false)
	var positions: Array[Vector2] = []
	var seen := {}
	for ix in range(-15, 16):
		for iz in range(-15, 16):
			var p := search_center_position + Vector2(float(ix), float(iz)) * COARSE_STEP_M
			if p.distance_to(search_center_position) <= INTERACTION_REACH_M + 0.00001:
				_add_position(p, search_center_position, positions, seen)
	var results: Array[Dictionary] = []
	var counts := {"within_reach": positions.size(), "outside_bounds": 0, "not_walkable": 0, "disconnected": 0, "walkable_connected": 0}
	var evaluated_combinations := 0
	for index in positions.size():
		var result := await _evaluate_position(positions[index], results.size() % 6 == 0)
		match result.status:
			"out_of_bounds": counts.outside_bounds += 1
			"not_walkable": counts.not_walkable += 1
			"disconnected": counts.disconnected += 1
			"valid":
				counts.walkable_connected += 1
				results.append(result)
				evaluated_combinations += ORIENTATION_COUNT * pose_samples.size()
		if index % 8 == 0:
			map_plot.points = _map_points(positions, results)
			map_plot.center = search_center_position
			map_plot.source = source_position
			map_plot.anchor = interaction_center
			map_plot.title = "%s | varredura grossa 0,10 m" % id
			map_plot.queue_redraw()
			await get_tree().process_frame
	results.sort_custom(_result_before)
	var coarse_top := results.slice(0, mini(results.size(), 3))
	var refine_positions: Array[Vector2] = []
	var refine_seen := {}
	for p in positions:
		refine_seen["%d,%d" % [roundi(p.x / 0.005), roundi(p.y / 0.005)]] = true
	for candidate in coarse_top:
		var root: Vector3 = candidate.root_godot_xyz
		for ix in range(-4, 5):
			for iz in range(-4, 5):
				_add_position(Vector2(root.x, root.z) + Vector2(float(ix), float(iz)) * REFINE_STEP_M,
					search_center_position, refine_positions, refine_seen)
	var refined: Array[Dictionary] = []
	for index in refine_positions.size():
		var result := await _evaluate_position(refine_positions[index], false)
		if result.status == "valid":
			refined.append(result)
			evaluated_combinations += ORIENTATION_COUNT * pose_samples.size()
		if index % 8 == 0:
			await get_tree().process_frame
	results.append_array(refined)
	results.sort_custom(_result_before)
	var unique_results: Array[Dictionary] = []
	var result_keys := {}
	for result in results:
		var key := "%d,%d,%d" % [roundi(float(result.root_godot_xyz.x) / 0.005),
			roundi(float(result.root_godot_xyz.z) / 0.005), roundi(float(result.orientation_yaw_degrees) / 2.0)]
		if not result_keys.has(key):
			result_keys[key] = true
			unique_results.append(result)
	var top := unique_results.slice(0, mini(unique_results.size(), 10))
	var current_reach_results: Array[Dictionary] = unique_results.filter(func(candidate): return float(candidate.backend_anchor_distance_m) <= INTERACTION_REACH_M + 0.00001)
	var reachable_top := current_reach_results.slice(0, mini(current_reach_results.size(), 10))
	var best_per_clip := {}
	var projected_samples_inside_water := 0
	var best_projected_sample := {}
	for candidate in results:
		projected_samples_inside_water += int(candidate.get("projection_samples_inside_water_mesh", 0))
		var projected: Dictionary = candidate.get("closest_projected_sample", {})
		if not projected.is_empty() and (best_projected_sample.is_empty() or float(projected.water_distance_3d_m) < float(best_projected_sample.water_distance_3d_m)):
			best_projected_sample = projected
		for clip_name in candidate.best_by_clip:
			var clip_candidate: Dictionary = candidate.best_by_clip[clip_name]
			if not best_per_clip.has(clip_name) or float(clip_candidate.water_distance_3d_m) < float(best_per_clip[clip_name].water_distance_3d_m):
				best_per_clip[clip_name] = clip_candidate
	var geometric_contact_count := unique_results.filter(func(v): return float(v.water_distance_3d_m) <= CONTACT_NUMERIC_TOLERANCE_M).size()
	var all_map_positions := positions.duplicate()
	for p in refine_positions:
		all_map_positions.append(p)
	var updated_map := _map_points(all_map_positions, results)
	map_plot.points = updated_map
	map_plot.center = search_center_position
	map_plot.source = source_position
	map_plot.anchor = interaction_center
	map_plot.best = Vector2(float(top[0].root_godot_xyz.x), float(top[0].root_godot_xyz.z)) if not top.is_empty() else interaction_center
	map_plot.best_distance = float(top[0].water_distance_3d_m) if not top.is_empty() else INF
	map_plot.title = "%s | 0,10 m + refinamento 0,025 m" % id
	map_plot.queue_redraw()
	result_label.text = "%s | %d walkable connected positions | %d orientation/pose evaluations | best %.3f m" % [id, counts.walkable_connected, evaluated_combinations, float(top[0].water_distance_3d_m) if not top.is_empty() else INF]
	await _capture_source_evidence(id, top)
	return {
		"id": id,
		"source_godot_xyz": _vec3(float(source.x), float(source.y), float(source.z)),
		"source_python_xy_v2": [float(source.x), -float(source.z)],
		"backend_interaction_anchor_godot_xyz": _vec3(float(anchor.x), float(anchor.y), float(anchor.z)),
		"backend_interaction_anchor_python_xy_v2": [float(anchor.x), -float(anchor.z)],
		"search_center": "logical source; source and current backend interaction anchor unchanged",
		"counts": counts,
		"coarse_positions_inside_reach": positions.size(),
		"refinement_positions_considered": refine_positions.size(),
		"unique_positions_considered": positions.size() + refine_positions.size(),
		"positions_walkable_and_connected": counts.walkable_connected,
		"orientation_pose_evaluations": evaluated_combinations,
		"anchor_best_match": _json_candidate(anchor_result),
		"anchor_best_sample_per_clip": _json_candidate(anchor_result.get("best_by_clip", {})),
		"anchor_projection_samples_inside_water_mesh": int(anchor_result.get("projection_samples_inside_water_mesh", 0)),
		"anchor_closest_projected_sample": _json_candidate(anchor_result.get("closest_projected_sample", {})),
		"best_sample_per_clip": _json_candidate(best_per_clip),
		"projection_samples_inside_water_mesh": projected_samples_inside_water,
		"closest_projected_sample": _json_candidate(best_projected_sample),
		"best_candidates_reachable_by_current_anchor": reachable_top.map(func(candidate): return _json_candidate(candidate)),
		"current_anchor_reachable_candidates_count": current_reach_results.size(),
		"water_triangles_in_local_index": water_triangle_count,
		"geometric_contacts_within_numeric_tolerance": geometric_contact_count,
		"water_surface_has_collider": false,
		"best_candidates": top.map(func(candidate): return _json_candidate(candidate)),
		"coarse_best_candidates": coarse_top.map(func(candidate): return _json_candidate(candidate))
	}

func _json_candidate(candidate: Dictionary) -> Dictionary:
	var output := candidate.duplicate()
	for key in ["root_godot_xyz", "nearest_water_godot_xyz", "mouth_godot_xyz", "orientation_forward", "nose", "water_point"]:
		if output.has(key) and output[key] is Vector3:
			var value: Vector3 = output[key]
			output[key] = _vec3(value.x, value.y, value.z)
	for key in output:
		if output[key] is Dictionary:
			output[key] = _json_candidate(output[key])
	return output

func _capture_pose_geometry() -> Array[Dictionary]:
	var samples: Array[Dictionary] = []
	for clip_name in POSE_CLIPS:
		var clip := animation_player.get_animation(clip_name)
		assert(clip != null, "Missing existing clip: " + String(clip_name))
		for phase in POSE_PHASES:
			animation_player.play(clip_name)
			animation_player.seek(clip.length * float(phase), true)
			animation_player.advance(0.0)
			skeleton.force_update_all_bone_transforms()
			for _frame in 2:
				await get_tree().process_frame
			var measurement: Dictionary = bench.call("get_measurements")
			samples.append({"animation": String(clip_name), "phase_fraction": phase,
				"nose_local": measurement.fox_local_mouth_contact_point,
				"feet_local": measurement.feet_local})
	return samples

func _evaluate_position(p: Vector2, allow_yield: bool) -> Dictionary:
	var maximum := 125.0
	if absf(p.x) > maximum - 1.0 or absf(p.y) > maximum - 1.0:
		return {"status": "out_of_bounds"}
	if not bool(terrain.call("is_walkable_at", p.x, p.y, 38.0)):
		return {"status": "not_walkable"}
	if not _connected_to_spawn_component(p.x, p.y):
		return {"status": "disconnected"}
	var root_y := float(terrain.call("height_at", p.x, p.y))
	var root := Vector3(p.x, root_y, p.y)
	var slope := _slope_at(p.x, p.y)
	var best := {"distance": INF}
	var best_by_clip := {}
	var projected_sample_count := 0
	var best_projected_sample := {}
	for orientation_index in ORIENTATION_COUNT:
		var delta_yaw := float(orientation_index) * ORIENTATION_STEP
		var basis := Basis(Vector3.UP, delta_yaw) * base_basis
		var forward := basis.z.normalized()
		var yaw_degrees := rad_to_deg(atan2(forward.x, forward.z))
		for pose in pose_samples:
			var nose_local: Vector3 = pose.nose_local
			var nose := root + basis * nose_local
			var sample: Dictionary = _nearest_water_in_3d(nose)
			var foot_clearances: Array[float] = []
			for local_point in pose.feet_local.values():
				var foot_world: Vector3 = root + basis * Vector3(local_point)
				var terrain_local: Vector3 = terrain.to_local(foot_world)
				var ground_world: Vector3 = terrain.to_global(Vector3(terrain_local.x,
					float(terrain.call("height_at", terrain_local.x, terrain_local.z)), terrain_local.z))
				foot_clearances.append(foot_world.y - ground_world.y)
			var nose_terrain_local: Vector3 = terrain.to_local(nose)
			var nose_ground: float = terrain.to_global(Vector3(nose_terrain_local.x,
				float(terrain.call("height_at", nose_terrain_local.x, nose_terrain_local.z)), nose_terrain_local.z)).y
			var candidate := {"distance": sample.distance_3d_m,
				"distance_3d": sample.distance_3d_m,
				"horizontal": sample.horizontal_m,
				"vertical": sample.vertical_m,
				"edge": sample.edge_horizontal_m,
				"projection_inside": sample.projection_inside_mesh,
				"water_point": sample.point,
				"nose": nose,
				"nose_ground_clearance": nose.y - nose_ground,
				"feet_clearances": foot_clearances,
				"max_abs_foot_bone_clearance": _max_abs(foot_clearances),
				"orientation_yaw_degrees": yaw_degrees,
				"orientation_forward": forward,
				"animation": pose.animation,
				"phase_fraction": pose.phase_fraction}
			if float(candidate.distance) < float(best.distance):
				best = candidate
			var clip_key := String(pose.animation)
			if not best_by_clip.has(clip_key) or float(candidate.distance) < float(best_by_clip[clip_key].distance):
				best_by_clip[clip_key] = candidate
			if bool(candidate.projection_inside):
				projected_sample_count += 1
				if best_projected_sample.is_empty() or float(candidate.distance) < float(best_projected_sample.distance):
					best_projected_sample = candidate
			pose_evaluations += 1
			if allow_yield and pose_evaluations % 2048 == 0:
				await get_tree().process_frame
		valid_orientations_evaluated += ORIENTATION_COUNT
	if not best.has("nose"):
		return {"status": "valid", "root_godot_xyz": root, "water_distance_3d_m": INF}
	var position_data := {
		"status": "valid",
		"root_godot_xyz": root,
		"root_python_xy_v2": [p.x, -p.y],
		"source_distance_m": p.distance_to(source_position),
		"backend_anchor_distance_m": p.distance_to(interaction_center),
		"reachable_by_current_backend_anchor": p.distance_to(interaction_center) <= INTERACTION_REACH_M + 0.00001,
		"minimum_interaction_anchor_shift_m": maxf(0.0, p.distance_to(interaction_center) - INTERACTION_REACH_M),
		"altitude_m": root_y,
		"slope_degrees": slope,
		"obstacle_validation": "not_proven_by_grid; no inferred collision from decorative meshes"
	}
	var result := _combine_position_and_pose(position_data, best)
	var clip_results := {}
	for clip_key in best_by_clip:
		clip_results[clip_key] = _combine_position_and_pose(position_data, best_by_clip[clip_key])
	result.best_by_clip = clip_results
	result.projection_samples_inside_water_mesh = projected_sample_count
	result.closest_projected_sample = _combine_position_and_pose(position_data, best_projected_sample) if not best_projected_sample.is_empty() else {}
	return result

func _combine_position_and_pose(position_data: Dictionary, pose: Dictionary) -> Dictionary:
	var result := position_data.duplicate()
	result.merge(pose, true)
	result["water_distance_3d_m"] = pose.distance_3d
	result["water_distance_horizontal_m"] = pose.horizontal
	result["water_delta_vertical_m"] = pose.vertical
	result["water_edge_distance_horizontal_m"] = pose.edge
	result["mouth_projection_inside_water_mesh"] = pose.projection_inside
	result["nearest_water_godot_xyz"] = pose.water_point
	result["mouth_godot_xyz"] = pose.nose
	result["mouth_terrain_clearance_m"] = pose.nose_ground_clearance
	result["foot_bone_clearances_m"] = pose.feet_clearances
	result["max_abs_foot_bone_clearance_m"] = pose.max_abs_foot_bone_clearance
	result["orientation_yaw_degrees"] = pose.orientation_yaw_degrees
	result["orientation_forward"] = pose.orientation_forward
	result["pose"] = pose.animation
	result["pose_phase_fraction"] = pose.phase_fraction
	result["contact_numeric_tolerance_pass"] = float(pose.distance_3d) <= CONTACT_NUMERIC_TOLERANCE_M
	result["classification"] = "geometrically_promissora_contacto_numerico" if float(pose.distance_3d) <= CONTACT_NUMERIC_TOLERANCE_M else "requer_avaliacao_adicional"
	return result

func _add_position(p: Vector2, center: Vector2, points: Array[Vector2], seen: Dictionary) -> void:
	if p.distance_to(center) > INTERACTION_REACH_M + 0.00001:
		return
	var key := "%d,%d" % [roundi(p.x / 0.005), roundi(p.y / 0.005)]
	if not seen.has(key):
		seen[key] = true
		points.append(p)

func _connected_to_spawn_component(x: float, z: float) -> bool:
	var row := roundi((z - grid_origin_z) / grid_spacing)
	var col := roundi((x - grid_origin_x) / grid_spacing)
	for dr in range(-1, 2):
		for dc in range(-1, 2):
			var nr := row + dr
			var nc := col + dc
			if not component_cells.has("%d,%d" % [nr, nc]):
				continue
			var target := Vector2(grid_origin_x + float(nc) * grid_spacing,
				grid_origin_z + float(nr) * grid_spacing)
			if _segment_walkable(Vector2(x, z), target):
				return true
	return false

func _segment_walkable(a: Vector2, b: Vector2) -> bool:
	var steps := maxi(1, ceili(a.distance_to(b) / 0.25))
	var previous_height := float(terrain.call("height_at", a.x, a.y))
	for step in range(steps + 1):
		var point := a.lerp(b, float(step) / float(steps))
		if not bool(terrain.call("is_walkable_at", point.x, point.y, 38.0)):
			return false
		var height := float(terrain.call("height_at", point.x, point.y))
		if absf(height - previous_height) > max_step_height:
			return false
		previous_height = height
	return true

func _slope_at(x: float, z: float) -> float:
	var sx := (float(terrain.call("height_at", x + 1.0, z)) - float(terrain.call("height_at", x - 1.0, z))) * 0.5
	var sz := (float(terrain.call("height_at", x, z + 1.0)) - float(terrain.call("height_at", x, z - 1.0))) * 0.5
	return rad_to_deg(atan(sqrt(sx * sx + sz * sz)))

func _build_water_index(mesh_names: Array) -> void:
	water_triangles.clear()
	water_buckets.clear()
	water_triangle_count = 0
	for mesh_name in mesh_names:
		var instance := water.get_node(mesh_name) as MeshInstance3D
		if instance.mesh == null:
			continue
		for surface in instance.mesh.get_surface_count():
			var arrays := instance.mesh.surface_get_arrays(surface)
			var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
			var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
			for i in range(0, indices.size(), 3):
				var tri := {"a": instance.to_global(vertices[indices[i]]),
					"b": instance.to_global(vertices[indices[i + 1]]),
					"c": instance.to_global(vertices[indices[i + 2]])}
				var tri_index := water_triangles.size()
				water_triangles.append(tri)
				_index_triangle(tri_index, tri)
	water_triangle_count = water_triangles.size()

func _index_triangle(index: int, tri: Dictionary) -> void:
	var a: Vector3 = tri.a
	var b: Vector3 = tri.b
	var c: Vector3 = tri.c
	var min_x := floori(minf(a.x, minf(b.x, c.x)) / WATER_BUCKET_M)
	var max_x := floori(maxf(a.x, maxf(b.x, c.x)) / WATER_BUCKET_M)
	var min_z := floori(minf(a.z, minf(b.z, c.z)) / WATER_BUCKET_M)
	var max_z := floori(maxf(a.z, maxf(b.z, c.z)) / WATER_BUCKET_M)
	for bx in range(min_x, max_x + 1):
		for bz in range(min_z, max_z + 1):
			var key := "%d,%d" % [bx, bz]
			if not water_buckets.has(key):
				water_buckets[key] = []
			water_buckets[key].append(index)

func _nearest_water_in_3d(point: Vector3) -> Dictionary:
	var best := {"found": false, "distance_3d_m": INF, "horizontal_m": INF, "vertical_m": INF,
		"edge_horizontal_m": INF, "projection_inside_mesh": false, "point": Vector3.ZERO}
	var min_x := floori((point.x - WATER_QUERY_RADIUS_M) / WATER_BUCKET_M)
	var max_x := floori((point.x + WATER_QUERY_RADIUS_M) / WATER_BUCKET_M)
	var min_z := floori((point.z - WATER_QUERY_RADIUS_M) / WATER_BUCKET_M)
	var max_z := floori((point.z + WATER_QUERY_RADIUS_M) / WATER_BUCKET_M)
	var seen := {}
	var point_xz := Vector2(point.x, point.z)
	for bx in range(min_x, max_x + 1):
		for bz in range(min_z, max_z + 1):
			for index in water_buckets.get("%d,%d" % [bx, bz], []):
				if seen.has(index):
					continue
				seen[index] = true
				var tri: Dictionary = water_triangles[index]
				var a: Vector3 = tri.a
				var b: Vector3 = tri.b
				var c: Vector3 = tri.c
				var q3: Vector3 = bench.call("_closest_point_triangle_3d", point, a, b, c)
				var d3 := point.distance_to(q3)
				var inside: bool = bench.call("_point_in_triangle_xz", point_xz, Vector2(a.x, a.z), Vector2(b.x, b.z), Vector2(c.x, c.z))
				var qxz: Vector2 = bench.call("_closest_point_triangle_xz", point_xz, a, b, c)
				var edge_distance := point_xz.distance_to(qxz)
				if d3 < float(best.distance_3d_m):
					best = {"found": true, "distance_3d_m": d3,
						"horizontal_m": Vector2(point.x - q3.x, point.z - q3.z).length(),
						"vertical_m": point.y - q3.y,
						"edge_horizontal_m": edge_distance,
						"projection_inside_mesh": inside, "point": q3}
	return best

func _map_points(positions: Array[Vector2], results: Array[Dictionary]) -> Array[Dictionary]:
	var best_by_position := {}
	for result in results:
		var p: Vector3 = result.root_godot_xyz
		var key := "%d,%d" % [roundi(p.x / 0.005), roundi(p.z / 0.005)]
		if not best_by_position.has(key) or float(result.water_distance_3d_m) < float(best_by_position[key].water_distance_3d_m):
			best_by_position[key] = result
	var points: Array[Dictionary] = []
	for p in positions:
		var x := float(terrain.call("height_at", p.x, p.y))
		var status := "valid" if bool(terrain.call("is_walkable_at", p.x, p.y, 38.0)) else "not_walkable"
		if status == "valid" and not _connected_to_spawn_component(p.x, p.y):
			status = "disconnected"
		elif status == "valid":
			status = "valid_current_anchor" if p.distance_to(interaction_center) <= INTERACTION_REACH_M else "valid_anchor_adjustment"
		var key := "%d,%d" % [roundi(p.x / 0.005), roundi(p.y / 0.005)]
		var result: Dictionary = best_by_position.get(key, {})
		points.append({"x": p.x, "z": p.y, "ground_y": x, "status": status,
			"best_distance_m": result.get("water_distance_3d_m", INF)})
	return points

func _capture_source_evidence(id: String, candidates: Array[Dictionary]) -> void:
	var output := "res://screenshots/rap-world-009f-water-diagnosis"
	bench.call("set_view", "superior")
	for _frame in 3:
		await get_tree().process_frame
	_save_capture(output + "/%s-busca-superior.png" % id)
	bench.call("set_view", "perfil")
	for _frame in 3:
		await get_tree().process_frame
	_save_capture(output + "/%s-busca-perfil.png" % id)
	if candidates.is_empty():
		return
	var chosen: Dictionary = candidates[0]
	var root: Vector3 = chosen.root_godot_xyz
	world.call("set_authorized_position", Vector3(root.x, 0.0, root.z))
	var forward: Vector3 = chosen.orientation_forward
	movement.call("set_direction", Vector2(forward.x, forward.z))
	var clip_name := StringName(chosen.pose)
	var clip := animation_player.get_animation(clip_name)
	animation_player.play(clip_name)
	animation_player.seek(clip.length * float(chosen.pose_phase_fraction), true)
	animation_player.advance(0.0)
	bench.call("set_view", "altura-raposa")
	for _frame in 8:
		await get_tree().process_frame
	_save_capture(output + "/%s-melhor-candidato-lateral.png" % id)
	bench.call("set_view", "superior")
	for _frame in 3:
		await get_tree().process_frame
	_save_capture(output + "/%s-melhor-candidato-superior.png" % id)

func _save_capture(path: String) -> void:
	var global_path := ProjectSettings.globalize_path(path)
	var image := get_viewport().get_texture().get_image()
	assert(image.save_png(global_path) == OK, "Could not save capture: " + global_path)

func _result_before(a: Dictionary, b: Dictionary) -> bool:
	if is_inf(float(a.get("water_distance_3d_m", INF))):
		return false
	if is_inf(float(b.get("water_distance_3d_m", INF))):
		return true
	return float(a.water_distance_3d_m) < float(b.water_distance_3d_m)

func _max_abs(values: Array[float]) -> float:
	var result := 0.0
	for value in values:
		result = maxf(result, absf(value))
	return result

func _vec3(x: float, y: float, z: float) -> Dictionary:
	return {"x": x, "y": y, "z": z}
