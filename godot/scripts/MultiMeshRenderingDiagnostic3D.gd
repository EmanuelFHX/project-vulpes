extends Node3D

const AUTHOR_SCENE := "res://scenes/WorldGeography3DDecorated.tscn"
const PINE_SCENE := "res://scenes/natures/library/trees/pinetree_1.tscn"
const OUTPUT_DIR := "res://../docs/assets/rap-world-006a1"
const SPACING := 9.0

var _camera: Camera3D
var _samples: Array[Dictionary] = []


func _ready() -> void:
	call_deferred("_run_diagnostic")


func _run_diagnostic() -> void:
	var output := ProjectSettings.globalize_path(OUTPUT_DIR)
	DirAccess.make_dir_recursive_absolute(output)
	_configure_neutral_stage()
	var packed := load(PINE_SCENE) as PackedScene
	if packed == null:
		push_error("Não foi possível carregar pinetree_1.")
		return
	var source_root := packed.instantiate() as Node3D
	add_child(source_root)
	await get_tree().process_frame
	var source_mesh := _find_first_mesh(source_root)
	if source_mesh == null:
		push_error("pinetree_1 não contém MeshInstance3D.")
		source_root.free()
		return
	var actual_transform := await _find_real_baker_transform(source_mesh)
	source_root.visible = false
	var source_local_transform := source_root.global_transform.affine_inverse() * source_mesh.global_transform
	var single_bake := await _run_single_instance_bake(source_local_transform, actual_transform)
	if not single_bake.ok:
		push_error("Single pine bake failed: " + String(single_bake.error))
		source_root.free()
		return
	var baked_mesh: Mesh = single_bake.mesh
	var baked_transform: Transform3D = single_bake.transform
	var mesh_signature := _mesh_signature(source_mesh.mesh)
	var effective_materials := _materials_report(source_mesh)
	var world_transform_audit := await _audit_all_world_transforms()
	var placed_real_transform := Transform3D(actual_transform.basis, Vector3.ZERO)
	var placed_baked_transform := Transform3D(baked_transform.basis, Vector3.ZERO)
	var batch_probe := await _make_optimized_pine_batch_probe(source_mesh)
	var samples := [
		{"label": "A MeshInstance original", "kind": "mesh", "transform": source_local_transform, "mesh": source_mesh.mesh, "source": source_mesh},
		{"label": "B MultiMesh identidade", "kind": "multimesh", "transform": Transform3D.IDENTITY, "mesh": source_mesh.mesh, "source": source_mesh},
		{"label": "C MultiMesh transform real", "kind": "multimesh", "transform": placed_real_transform, "mesh": source_mesh.mesh, "source": source_mesh},
		{"label": "D saída real do baker", "kind": "multimesh", "transform": placed_baked_transform, "mesh": baked_mesh, "source": source_mesh},
		{"label": "E MeshInstance espelhado", "kind": "mesh", "transform": _mirror_x(source_local_transform), "mesh": source_mesh.mesh, "source": source_mesh},
		{"label": "F MultiMesh espelhado", "kind": "multimesh", "transform": _mirror_x(placed_real_transform), "mesh": source_mesh.mesh, "source": source_mesh},
		{"label": "G MultiMesh escala original", "kind": "multimesh", "transform": source_local_transform, "mesh": source_mesh.mesh, "source": source_mesh},
	]
	if batch_probe.get("ok", false):
		samples.append(batch_probe.original_aabb_sample)
		samples.append(batch_probe.recomputed_aabb_sample)
		samples.append(batch_probe.manual_aabb_sample)
		samples.append(batch_probe.corner_aabb_sample)
		samples.append(batch_probe.individual_instances_sample)
		samples.append(batch_probe.actual_batch_sample)
		samples.append(batch_probe.high_lod_batch_sample)
	for index in range(samples.size()):
		_add_sample(samples[index], index)
	_position_camera()
	var report := {
		"renderer": ProjectSettings.get_setting("rendering/renderer/rendering_method"),
		"samples": [],
		"source_mesh": mesh_signature,
		"materials": effective_materials,
		"source_mesh_local_transform": _transform_report(source_local_transform),
		"real_baker_transform": _transform_report(actual_transform),
		"baker_output_transform": _transform_report(baked_transform),
		"single_instance_bake": single_bake.summary,
		"aggregated_batch_probe": batch_probe.get("summary", {}),
		"world_transform_audit": world_transform_audit,
		"baker_reuses_original_mesh": baked_mesh == source_mesh.mesh,
		"baker_mesh": _mesh_signature(baked_mesh),
	}
	for sample in _samples:
		report.samples.append({
			"label": sample.label,
			"kind": sample.kind,
			"transform": _transform_report(sample.transform),
			"effective_node_properties": _geometry_properties(sample.source),
		})
	await _settle()
	await _save_capture(output.path_join("01-minimo-pinetree-default.png"))
	if batch_probe.get("ok", false):
		for sample_index in [7, 8, 9, 10, 11, 12, 13]:
			for visible_index in _samples.size():
				get_node("Sample_%s" % String.chr(65 + visible_index)).visible = visible_index == sample_index
			var focus_anchor := get_node("Sample_%s" % String.chr(65 + sample_index)) as Node3D
			_camera.global_position = focus_anchor.global_position + Vector3(0.0, 7.0, 16.0)
			_camera.look_at(focus_anchor.global_position + Vector3(0.0, 1.5, 0.0), Vector3.UP)
			await _settle()
			if sample_index <= 10:
				var batch_label := "batch-original-aabb" if sample_index == 7 else "batch-recalculado-aabb" if sample_index == 8 else "batch-vertices-aabb" if sample_index == 9 else "batch-cantos-aabb"
				await _save_capture(output.path_join("04-%s.png" % batch_label))
			elif sample_index <= 12:
				var equivalent_label := "meshinstances-mesmo-lote" if sample_index == 11 else "multimesh-mesmo-lote"
				await _save_capture(output.path_join("05-%s.png" % equivalent_label))
			else:
				await _save_capture(output.path_join("05-multimesh-mesmo-lote-lod100.png"))
		for sample_index in _samples.size():
			get_node("Sample_%s" % String.chr(65 + sample_index)).visible = true
		_position_camera()
	for cull in [BaseMaterial3D.CULL_BACK, BaseMaterial3D.CULL_FRONT, BaseMaterial3D.CULL_DISABLED]:
		var applied := _set_temporary_cull(cull)
		await _settle()
		var cull_name: String = "back"
		if cull == BaseMaterial3D.CULL_FRONT:
			cull_name = "front"
		elif cull == BaseMaterial3D.CULL_DISABLED:
			cull_name = "disabled"
		await _save_capture(output.path_join("02-cull-%s.png" % cull_name))
		report["cull_%s_applied" % cull_name] = applied
	_set_temporary_cull(BaseMaterial3D.CULL_BACK)
	for bias in [2.0, 4.0, 8.0, 16.0, 100.0]:
		for sample_index in _samples.size():
			var geometry := _find_geometry(get_node("Sample_%s" % String.chr(65 + sample_index)))
			if geometry != null:
				geometry.lod_bias = bias
		await _settle()
		await _save_capture(output.path_join("03-lod-bias-%s.png" % str(int(bias))))
		report["lod_bias_%s_tested" % str(int(bias))] = true
	FileAccess.open(ProjectSettings.globalize_path(OUTPUT_DIR.path_join("diagnostico-minimo.json")), FileAccess.WRITE).store_string(JSON.stringify(report, "\t"))
	print("RAP-WORLD-006A.1 DIAGNOSTIC | ", JSON.stringify(report))
	source_root.free()
	get_tree().quit()


func _configure_neutral_stage() -> void:
	var environment := Environment.new()
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = Color(0.47, 0.65, 0.79)
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color(0.8, 0.8, 0.8)
	environment.ambient_light_energy = 0.85
	var world_environment := WorldEnvironment.new()
	world_environment.environment = environment
	add_child(world_environment)
	var light := DirectionalLight3D.new()
	light.rotation_degrees = Vector3(-42.0, -28.0, 0.0)
	light.light_energy = 1.0
	light.shadow_enabled = false
	add_child(light)
	_camera = Camera3D.new()
	_camera.position = Vector3(0.0, 8.0, 24.0)
	_camera.fov = 48.0
	_camera.current = true
	add_child(_camera)


func _add_sample(sample: Dictionary, index: int) -> void:
	var column := index % 4
	var row := floori(float(index) / 4.0)
	var anchor := Node3D.new()
	anchor.name = "Sample_%s" % String.chr(65 + index)
	anchor.position = Vector3((column - 1.5) * SPACING, 0.0, -row * SPACING)
	add_child(anchor)
	var mesh: Mesh = sample.mesh
	var source: MeshInstance3D = sample.source
	if sample.kind == "mesh":
		var instance := MeshInstance3D.new()
		instance.mesh = mesh
		instance.transform = sample.transform
		_copy_material_bindings(source, instance)
		anchor.add_child(instance)
	elif sample.kind == "mesh_set":
		for sample_transform in sample.transforms:
			var instance := MeshInstance3D.new()
			instance.mesh = mesh
			instance.transform = sample_transform
			_copy_material_bindings(source, instance)
			anchor.add_child(instance)
	elif sample.kind == "batch":
		var instance := MultiMeshInstance3D.new()
		instance.multimesh = sample.multimesh
		instance.cast_shadow = source.cast_shadow
		instance.layers = source.layers
		instance.gi_mode = source.gi_mode
		instance.material_override = sample.batch_material_override
		instance.material_overlay = sample.batch_material_overlay
		instance.lod_bias = float(sample.get("batch_lod_bias", 1.0))
		anchor.add_child(instance)
	else:
		var multimesh := MultiMesh.new()
		multimesh.transform_format = MultiMesh.TRANSFORM_3D
		multimesh.mesh = mesh
		multimesh.instance_count = 1
		multimesh.set_instance_transform(0, sample.transform)
		multimesh.custom_aabb = mesh.get_aabb() * sample.transform
		var instance := MultiMeshInstance3D.new()
		instance.multimesh = multimesh
		instance.cast_shadow = source.cast_shadow
		instance.layers = source.layers
		instance.gi_mode = source.gi_mode
		_copy_material_bindings(source, instance)
		anchor.add_child(instance)
	var label := Label3D.new()
	label.text = sample.label
	label.font_size = 48
	label.pixel_size = 0.003
	label.position = Vector3(0.0, 0.4, 0.0)
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	anchor.add_child(label)
	_samples.append(sample)


func _copy_material_bindings(source: MeshInstance3D, target: GeometryInstance3D) -> void:
	target.material_override = source.material_override
	if source is MeshInstance3D and target is MeshInstance3D:
		for surface in range(source.mesh.get_surface_count()):
			target.set_surface_override_material(surface, source.get_surface_override_material(surface))


func _find_first_mesh(root: Node) -> MeshInstance3D:
	if root is MeshInstance3D and root.mesh != null:
		return root
	for child in root.get_children():
		var found := _find_first_mesh(child)
		if found != null:
			return found
	return null


func _find_real_baker_transform(mesh_node: MeshInstance3D) -> Transform3D:
	var world_scene := load(AUTHOR_SCENE) as PackedScene
	if world_scene == null:
		return mesh_node.transform
	var world := world_scene.instantiate() as Node3D
	add_child(world)
	await get_tree().process_frame
	for candidate in world.find_children("*", "Node3D", true, false):
		if not candidate.get_meta("vegetation_painter_managed", false):
			continue
		var asset := String(candidate.get_meta("vegetation_asset_path", ""))
		if asset.is_empty():
			asset = candidate.scene_file_path
		if asset != PINE_SCENE:
			continue
		var meshes: Array[MeshInstance3D] = []
		_collect_meshes(candidate, meshes)
		if meshes.is_empty():
			continue
		var result := world.global_transform.affine_inverse() * meshes[0].global_transform
		world.queue_free()
		await get_tree().process_frame
		return result
	world.queue_free()
	await get_tree().process_frame
	return mesh_node.transform


func _run_single_instance_bake(mesh_local: Transform3D, real_transform: Transform3D) -> Dictionary:
	var root := Node3D.new()
	root.name = "SinglePineBakeSource"
	var pine_scene := load(PINE_SCENE) as PackedScene
	var pine := pine_scene.instantiate() as Node3D
	pine.name = "DiagnosticManagedPine"
	pine.set_meta("vegetation_painter_managed", true)
	pine.set_meta("vegetation_asset_path", PINE_SCENE)
	pine.transform = real_transform * mesh_local.affine_inverse()
	root.add_child(pine)
	pine.owner = root
	var packed_source := PackedScene.new()
	var pack_error := packed_source.pack(root)
	root.free()
	if pack_error != OK:
		return {"ok": false, "error": "pack source=%d" % pack_error}
	var source_path := "user://rap_world_006a1_single_pine_source.tscn"
	var output_path := "user://rap_world_006a1_single_pine_baked.tscn"
	var save_error := ResourceSaver.save(packed_source, source_path)
	if save_error != OK:
		return {"ok": false, "error": "save source=%d" % save_error}
	var baker_script := load("res://addons/vegetation_painter/vegetation_multimesh_baker.gd")
	var result: Dictionary = await baker_script.new().bake_scene(source_path, output_path)
	if not result.get("ok", false):
		return {"ok": false, "error": result.get("error", "unknown"), "summary": result}
	var packed_result := ResourceLoader.load(output_path, "PackedScene", ResourceLoader.CACHE_MODE_REPLACE) as PackedScene
	if packed_result == null:
		return {"ok": false, "error": "load baker output"}
	var baked_root := packed_result.instantiate() as Node3D
	var batches := baked_root.find_children("*", "MultiMeshInstance3D", true, false)
	if batches.is_empty():
		baked_root.free()
		return {"ok": false, "error": "no MultiMesh generated", "summary": result}
	var batch := batches[0] as MultiMeshInstance3D
	var mesh := batch.multimesh.mesh
	var transform := batch.multimesh.get_instance_transform(0)
	baked_root.free()
	return {"ok": true, "mesh": mesh, "transform": transform, "summary": result}


func _make_optimized_pine_batch_probe(source: MeshInstance3D) -> Dictionary:
	var optimized_scene := load("res://scenes/WorldGeography3DDecoratedOptimized.tscn") as PackedScene
	if optimized_scene == null:
		return {"ok": false, "error": "optimized scene unavailable"}
	var world := optimized_scene.instantiate() as Node3D
	add_child(world)
	await get_tree().process_frame
	var generated := world.get_node_or_null("VegetationMultiMeshBatches")
	var selected: MultiMeshInstance3D
	if generated != null:
		for candidate in generated.get_children():
			if not candidate is MultiMeshInstance3D:
				continue
			var batch := candidate as MultiMeshInstance3D
			if String(batch.get_meta("asset_path", "")) != PINE_SCENE or batch.multimesh == null:
				continue
			if selected == null or batch.multimesh.instance_count > selected.multimesh.instance_count:
				selected = batch
	if selected == null or selected.multimesh.instance_count == 0:
		world.queue_free()
		await get_tree().process_frame
		return {"ok": false, "error": "optimized pine batch unavailable"}
	var source_mm := selected.multimesh
	var batch_to_world_local := world.global_transform.affine_inverse() * selected.global_transform
	var focus := batch_to_world_local * source_mm.get_instance_transform(0)
	var multi := MultiMesh.new()
	multi.transform_format = MultiMesh.TRANSFORM_3D
	multi.mesh = source_mm.mesh
	multi.instance_count = source_mm.instance_count
	var bounds := AABB()
	var minimum_origin := Vector3(INF, INF, INF)
	var maximum_origin := Vector3(-INF, -INF, -INF)
	var minimum_scale := Vector3(INF, INF, INF)
	var maximum_scale := Vector3.ZERO
	for index in range(source_mm.instance_count):
		var world_transform := batch_to_world_local * source_mm.get_instance_transform(index)
		var recentered := Transform3D(world_transform.basis, world_transform.origin - focus.origin)
		multi.set_instance_transform(index, recentered)
		minimum_origin = minimum_origin.min(world_transform.origin)
		maximum_origin = maximum_origin.max(world_transform.origin)
		var scale := world_transform.basis.get_scale().abs()
		minimum_scale = minimum_scale.min(scale)
		maximum_scale = maximum_scale.max(scale)
		var instance_bounds := source_mm.mesh.get_aabb() * recentered
		bounds = instance_bounds if index == 0 else bounds.merge(instance_bounds)
	multi.custom_aabb = bounds.grow(1.0)
	var original_bounds := source_mm.custom_aabb * batch_to_world_local
	original_bounds.position -= focus.origin
	var original_aabb_multi := multi.duplicate(true) as MultiMesh
	original_aabb_multi.custom_aabb = original_bounds
	var manual_bounds := _bounds_from_transformed_vertices(source_mm.mesh, multi)
	var manual_aabb_multi := multi.duplicate(true) as MultiMesh
	manual_aabb_multi.custom_aabb = manual_bounds
	var corner_bounds := _bounds_from_transformed_aabb(source_mm.mesh.get_aabb(), multi)
	var corner_aabb_multi := multi.duplicate(true) as MultiMesh
	corner_aabb_multi.custom_aabb = corner_bounds
	var sample_original_aabb := _batch_sample("H lote AABB original (%d)" % source_mm.instance_count, original_aabb_multi, source, selected)
	var sample_recomputed_aabb := _batch_sample("I lote AABB recalculado (%d)" % source_mm.instance_count, multi, source, selected)
	var sample_manual_aabb := _batch_sample("J lote AABB por vértices (%d)" % source_mm.instance_count, manual_aabb_multi, source, selected)
	var sample_corner_aabb := _batch_sample("K lote AABB por cantos (%d)" % source_mm.instance_count, corner_aabb_multi, source, selected)
	var summary := {
		"instances": source_mm.instance_count,
		"mesh_surface_count": source_mm.mesh.get_surface_count(),
		"scene_root_transform": _transform_report(world.global_transform),
		"batch_transform_in_scene_root": _transform_report(batch_to_world_local),
		"first_instance_transform": _transform_report(focus),
		"transform_origin_min": minimum_origin,
		"transform_origin_max": maximum_origin,
		"transform_scale_min": minimum_scale,
		"transform_scale_max": maximum_scale,
		"recomputed_aabb_position": multi.custom_aabb.position,
		"recomputed_aabb_size": multi.custom_aabb.size,
		"manual_aabb_position": manual_bounds.position,
		"manual_aabb_size": manual_bounds.size,
		"corner_aabb_position": corner_bounds.position,
		"corner_aabb_size": corner_bounds.size,
		"source_aabb_position": source_mm.custom_aabb.position,
		"selected_source_aabb_size": source_mm.custom_aabb.size,
		"source_cell": selected.get_meta("cell", Vector2i.ZERO),
		"asset_mesh_aabb_size": source_mm.mesh.get_aabb().size,
		"asset_mesh_aabb_position": source_mm.mesh.get_aabb().position,
		"source_multimesh_get_aabb": source_mm.get_aabb(),
	}
	var relative_transforms: Array[Transform3D] = []
	for index in range(source_mm.instance_count):
		var world_transform := batch_to_world_local * source_mm.get_instance_transform(index)
		relative_transforms.append(Transform3D(world_transform.basis, world_transform.origin - focus.origin))
	var equivalent_multimesh := MultiMesh.new()
	equivalent_multimesh.transform_format = MultiMesh.TRANSFORM_3D
	equivalent_multimesh.mesh = source_mm.mesh
	equivalent_multimesh.instance_count = relative_transforms.size()
	for index in range(relative_transforms.size()):
		equivalent_multimesh.set_instance_transform(index, relative_transforms[index])
	equivalent_multimesh.custom_aabb = corner_bounds
	var individual_instances_sample := {
		"label": "L MeshInstance3D x%d mesmas transforms" % relative_transforms.size(),
		"kind": "mesh_set",
		"transform": Transform3D.IDENTITY,
		"mesh": source_mm.mesh,
		"source": source,
		"transforms": relative_transforms,
	}
	var actual_batch_sample := _batch_sample("M MultiMesh x%d mesmas transforms" % relative_transforms.size(), equivalent_multimesh, source, selected)
	var high_lod_batch_sample := actual_batch_sample.duplicate()
	high_lod_batch_sample.label = "N MultiMesh x%d LOD bias 100" % relative_transforms.size()
	high_lod_batch_sample.batch_lod_bias = 100.0
	world.queue_free()
	await get_tree().process_frame
	return {"ok": true, "original_aabb_sample": sample_original_aabb, "recomputed_aabb_sample": sample_recomputed_aabb, "manual_aabb_sample": sample_manual_aabb, "corner_aabb_sample": sample_corner_aabb, "individual_instances_sample": individual_instances_sample, "actual_batch_sample": actual_batch_sample, "high_lod_batch_sample": high_lod_batch_sample, "summary": summary}


func _bounds_from_transformed_aabb(local_aabb: AABB, multi: MultiMesh) -> AABB:
	var minimum := Vector3(INF, INF, INF)
	var maximum := Vector3(-INF, -INF, -INF)
	for index in range(multi.instance_count):
		var transform := multi.get_instance_transform(index)
		for corner_index in range(8):
			var corner := local_aabb.position + Vector3(
				local_aabb.size.x if corner_index & 1 else 0.0,
				local_aabb.size.y if corner_index & 2 else 0.0,
				local_aabb.size.z if corner_index & 4 else 0.0
			)
			var point := transform * corner
			minimum = minimum.min(point)
			maximum = maximum.max(point)
	return AABB(minimum, maximum - minimum).grow(1.0)


func _bounds_from_transformed_vertices(mesh: Mesh, multi: MultiMesh) -> AABB:
	var minimum := Vector3(INF, INF, INF)
	var maximum := Vector3(-INF, -INF, -INF)
	for surface in range(mesh.get_surface_count()):
		var arrays := mesh.surface_get_arrays(surface)
		var vertices := arrays[Mesh.ARRAY_VERTEX] as PackedVector3Array
		for index in range(multi.instance_count):
			var transform := multi.get_instance_transform(index)
			for vertex in vertices:
				var point := transform * vertex
				minimum = minimum.min(point)
				maximum = maximum.max(point)
	return AABB(minimum, maximum - minimum).grow(1.0)


func _batch_sample(label: String, multimesh: MultiMesh, source: MeshInstance3D, batch: MultiMeshInstance3D) -> Dictionary:
	return {
		"label": label,
		"kind": "batch",
		"transform": Transform3D.IDENTITY,
		"mesh": multimesh.mesh,
		"multimesh": multimesh,
		"source": source,
		"batch_material_override": batch.material_override,
		"batch_material_overlay": batch.material_overlay,
		"batch_lod_bias": batch.lod_bias,
	}


func _audit_all_world_transforms() -> Dictionary:
	var author_scene := load(AUTHOR_SCENE) as PackedScene
	var optimized_scene := load("res://scenes/WorldGeography3DDecoratedOptimized.tscn") as PackedScene
	if author_scene == null or optimized_scene == null:
		return {"error": "authoring/optimized scene unavailable"}
	var authored := author_scene.instantiate() as Node3D
	var optimized := optimized_scene.instantiate() as Node3D
	add_child(authored)
	add_child(optimized)
	await get_tree().process_frame
	var authored_stats: Dictionary = {}
	var optimized_stats: Dictionary = {}
	for candidate in authored.find_children("*", "Node3D", true, false):
		if not candidate.get_meta("vegetation_painter_managed", false):
			continue
		var parent := candidate.get_parent()
		if parent != null and parent.get_meta("vegetation_painter_managed", false):
			continue
		var asset := String(candidate.get_meta("vegetation_asset_path", ""))
		if asset.is_empty():
			asset = candidate.scene_file_path
		var mesh_nodes: Array[MeshInstance3D] = []
		_collect_meshes(candidate, mesh_nodes)
		for mesh_node in mesh_nodes:
			_add_transform_audit_entry(authored_stats, asset, authored.global_transform.affine_inverse() * mesh_node.global_transform)
	var generated := optimized.get_node_or_null("VegetationMultiMeshBatches")
	if generated != null:
		for candidate in generated.get_children():
			if not candidate is MultiMeshInstance3D or candidate.multimesh == null:
				continue
			var batch := candidate as MultiMeshInstance3D
			var asset := String(batch.get_meta("asset_path", ""))
			for index in range(batch.multimesh.instance_count):
				_add_transform_audit_entry(optimized_stats, asset, batch.global_transform * batch.multimesh.get_instance_transform(index))
	authored.queue_free()
	optimized.queue_free()
	await get_tree().process_frame
	return {"authored": authored_stats, "optimized": optimized_stats}


func _add_transform_audit_entry(stats: Dictionary, asset: String, transform: Transform3D) -> void:
	var entry: Dictionary = stats.get(asset, {"count": 0, "positive": 0, "negative": 0, "near_zero": 0, "non_orthogonal": 0, "negative_examples": []})
	var determinant := transform.basis.determinant()
	entry.count = int(entry.count) + 1
	if determinant > 0.000001:
		entry.positive = int(entry.positive) + 1
	elif determinant < -0.000001:
		entry.negative = int(entry.negative) + 1
		if entry.negative_examples.size() < 4:
			entry.negative_examples.append({"determinant": determinant, "basis": transform.basis, "origin": transform.origin})
	else:
		entry.near_zero = int(entry.near_zero) + 1
	if not _basis_is_orthogonal(transform.basis):
		entry.non_orthogonal = int(entry.non_orthogonal) + 1
	stats[asset] = entry


func _basis_is_orthogonal(basis: Basis) -> bool:
	return absf(basis.x.normalized().dot(basis.y.normalized())) < 0.0001 \
		and absf(basis.x.normalized().dot(basis.z.normalized())) < 0.0001 \
		and absf(basis.y.normalized().dot(basis.z.normalized())) < 0.0001


func _collect_meshes(node: Node, result: Array[MeshInstance3D]) -> void:
	if node is MeshInstance3D and node.mesh != null:
		result.append(node)
	for child in node.get_children():
		_collect_meshes(child, result)


func _mirror_x(transform: Transform3D) -> Transform3D:
	var mirror := Basis(Vector3(-1.0, 0.0, 0.0), Vector3(0.0, 1.0, 0.0), Vector3(0.0, 0.0, 1.0))
	return Transform3D(mirror * transform.basis, transform.origin)


func _set_temporary_cull(mode: BaseMaterial3D.CullMode) -> bool:
	var changed := false
	for sample in _samples:
		for surface in range(sample.mesh.get_surface_count()):
			var material := _effective_material(sample.source, surface)
			if material is BaseMaterial3D:
				var duplicate := material.duplicate(true) as BaseMaterial3D
				duplicate.cull_mode = mode
				var anchor := get_node("Sample_%s" % String.chr(65 + _samples.find(sample)))
				var geometry := _find_geometry(anchor)
				if geometry != null:
					if geometry is MeshInstance3D:
						geometry.material_override = null
						geometry.set_surface_override_material(surface, duplicate)
					else:
						_set_mesh_surface(geometry, surface, duplicate)
				changed = true
	return changed


func _find_geometry(root: Node) -> GeometryInstance3D:
	for child in root.get_children():
		if child is GeometryInstance3D:
			return child
	return null


func _set_mesh_surface(geometry: GeometryInstance3D, surface: int, material: Material) -> void:
	var mesh := (geometry as MultiMeshInstance3D).multimesh.mesh
	var copy := mesh.duplicate(true) as ArrayMesh
	if copy != null:
		copy.surface_set_material(surface, material)
		(geometry as MultiMeshInstance3D).multimesh.mesh = copy


func _effective_material(source: MeshInstance3D, surface: int) -> Material:
	if source.material_override != null:
		return source.material_override
	var override := source.get_surface_override_material(surface)
	return override if override != null else source.mesh.surface_get_material(surface)


func _materials_report(source: MeshInstance3D) -> Array[Dictionary]:
	var result: Array[Dictionary] = []
	for surface in range(source.mesh.get_surface_count()):
		var material := _effective_material(source, surface)
		var properties := {}
		if material != null:
			for property in material.get_property_list():
				var property_name := String(property.name)
				if property.usage & PROPERTY_USAGE_EDITOR and not property_name.begins_with("resource_"):
					var value: Variant = material.get(property_name)
					if value is String or value is int or value is float or value is bool or value is Color or value is Vector2 or value is Vector3 or value is Vector4:
						properties[property_name] = value
		result.append({"surface": surface, "material_class": material.get_class() if material else "null", "material_resource_path": material.resource_path if material else "", "properties": properties})
	return result


func _mesh_signature(mesh: Mesh) -> Dictionary:
	var surfaces: Array[Dictionary] = []
	for index in range(mesh.get_surface_count()):
		var arrays := mesh.surface_get_arrays(index)
		var surface := {
			"primitive": mesh.surface_get_primitive_type(index),
			"vertices": arrays[Mesh.ARRAY_VERTEX].size() if arrays[Mesh.ARRAY_VERTEX] is PackedVector3Array else 0,
			"indices": arrays[Mesh.ARRAY_INDEX].size() if arrays[Mesh.ARRAY_INDEX] is PackedInt32Array else 0,
			"normals": arrays[Mesh.ARRAY_NORMAL].size() if arrays[Mesh.ARRAY_NORMAL] is PackedVector3Array else 0,
			"tangents": arrays[Mesh.ARRAY_TANGENT].size() if arrays[Mesh.ARRAY_TANGENT] is PackedFloat32Array else 0,
			"uv": arrays[Mesh.ARRAY_TEX_UV].size() if arrays[Mesh.ARRAY_TEX_UV] is PackedVector2Array else 0,
			"uv2": arrays[Mesh.ARRAY_TEX_UV2].size() if arrays[Mesh.ARRAY_TEX_UV2] is PackedVector2Array else 0,
			"colors": arrays[Mesh.ARRAY_COLOR].size() if arrays[Mesh.ARRAY_COLOR] is PackedColorArray else 0,
			"material_class": mesh.surface_get_material(index).get_class() if mesh.surface_get_material(index) else "null",
		}
		surface["array_hash"] = hash(arrays)
		surfaces.append(surface)
	return {"class": mesh.get_class(), "surface_count": mesh.get_surface_count(), "surfaces": surfaces}


func _geometry_properties(source: MeshInstance3D) -> Dictionary:
	return {
		"cast_shadow": source.cast_shadow,
		"gi_mode": source.gi_mode,
		"layers": source.layers,
		"transparency": source.transparency,
		"lod_bias": source.lod_bias,
		"extra_cull_margin": source.extra_cull_margin,
		"material_override": source.material_override.get_class() if source.material_override else "null",
		"material_overlay": source.material_overlay.get_class() if source.material_overlay else "null",
		"visibility_range_begin": source.visibility_range_begin,
		"visibility_range_end": source.visibility_range_end,
		"visibility_range_fade_mode": source.visibility_range_fade_mode,
		"local_transform": _transform_report(source.transform),
	}


func _transform_report(transform: Transform3D) -> Dictionary:
	return {
		"origin": transform.origin,
		"basis_x": transform.basis.x,
		"basis_y": transform.basis.y,
		"basis_z": transform.basis.z,
		"determinant": transform.basis.determinant(),
		"scale": transform.basis.get_scale(),
		"orthogonal": absf(transform.basis.x.normalized().dot(transform.basis.y.normalized())) < 0.0001 \
			and absf(transform.basis.x.normalized().dot(transform.basis.z.normalized())) < 0.0001 \
			and absf(transform.basis.y.normalized().dot(transform.basis.z.normalized())) < 0.0001,
	}


func _position_camera() -> void:
	_camera.position = Vector3(0.0, 12.0, 31.0)
	_camera.fov = 55.0
	_camera.look_at(Vector3(0.0, 4.0, -4.5), Vector3.UP)


func _settle() -> void:
	for _frame in range(8):
		await get_tree().process_frame
	await RenderingServer.frame_post_draw


func _save_capture(path: String) -> void:
	var image := get_viewport().get_texture().get_image()
	var error := image.save_png(path)
	if error != OK:
		push_error("Falha ao salvar captura %s (%d)" % [path, error])
	else:
		print("RAP-WORLD-006A.1 CAPTURE | ", path)
