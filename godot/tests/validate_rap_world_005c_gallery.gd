extends SceneTree

const GALLERY_SCENE := "res://scenes/VegetationStructureGallery3D.tscn"

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var packed := load(GALLERY_SCENE) as PackedScene
	assert(packed != null, "Independent external-structure gallery loads")
	var gallery := packed.instantiate() as Node3D
	root.add_child(gallery)
	for _frame in range(3):
		await process_frame
	var contents := gallery.get_node_or_null("GalleryContents") as Node3D
	assert(contents != null, "Gallery content was assembled")
	for name in ["cave_ProceduralArchive", "cave_ExternalAssetComposition", "burrow_ProceduralArchive", "burrow_ExternalAssetComposition", "hollow_log_ProceduralArchive", "hollow_log_ExternalAssetComposition", "rock_shelter_ProceduralArchive", "rock_shelter_ExternalAssetComposition", "OpenGameArt_CaveEntrance", "Quaternius_Rock_1", "Quaternius_Rock_2", "Quaternius_Rock_3", "FoxScaleReference_0_65m"]:
		assert(contents.get_node_or_null(name) != null, "Gallery contains model or comparison: " + name)
	var labels := contents.find_children("Label_*", "Label3D", true, false)
	assert(labels.size() >= 18, "Gallery labels sources, variants, and scale")
	assert(gallery.get_node_or_null("Cameras/OverviewCamera") is Camera3D, "Overview camera exists")
	assert(gallery.get_node_or_null("Cameras/InspectionCamera") is Camera3D, "Free inspection camera exists")
	gallery.free()
	print("RAP-WORLD-005C GALLERY PASS | external cave + 3 rocks + four archived comparisons + scale labels + two cameras")
	quit(0)
