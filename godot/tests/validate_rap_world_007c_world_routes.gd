extends SceneTree

const WORLD := preload("res://scenes/WorldGeography3DDecoratedOptimized.tscn")
const ROUTES := {
	"clareira": [Vector2(0, 0), Vector2(10, 0), Vector2(14, 9), Vector2(3, 14), Vector2(-12, 8), Vector2(0, 0)],
	"floresta": [Vector2(-42, 0), Vector2(-48, 7), Vector2(-54, 0), Vector2(-48, -8), Vector2(-42, 0)],
	"colinas": [Vector2(-40, 40), Vector2(-38, 48), Vector2(-34, 56), Vector2(-31, 64), Vector2(-35, 56), Vector2(-40, 40)],
	"rio": [Vector2(61, -8), Vector2(61, 0), Vector2(61, 8), Vector2(61, 16), Vector2(61, 8), Vector2(61, -8)],
	"lago": [Vector2(36, 80), Vector2(40, 94), Vector2(46, 105), Vector2(43, 104), Vector2(38, 90), Vector2(36, 80)],
}

func _initialize() -> void:
	call_deferred("_run")

func _run() -> void:
	var world := WORLD.instantiate()
	root.add_child(world)
	await process_frame
	var terrain := world.find_child("TerrainMesh", true, false)
	assert(terrain != null and terrain.has_method("height_at") and terrain.has_method("is_walkable_at"))
	var results: Dictionary = {}
	for route_name in ROUTES:
		var points: Array = ROUTES[route_name]
		var failures: Array[String] = []
		for point in points:
			if not terrain.call("is_walkable_at", point.x, point.y, 38.0):
				failures.append("ponto %.1f,%.1f" % [point.x, point.y])
		for segment in range(points.size() - 1):
			var a: Vector2 = points[segment]
			var b: Vector2 = points[segment + 1]
			var count := maxi(1, ceili(a.distance_to(b) / 0.5))
			for index in range(count + 1):
				var p := a.lerp(b, float(index) / float(count))
				if not terrain.call("is_walkable_at", p.x, p.y, 38.0):
					failures.append("segmento %d em %.1f,%.1f" % [segment, p.x, p.y])
					break
		results[route_name] = {"ok": failures.is_empty(), "failure": failures, "samples_per_segment": "<= 0.5 m"}
		print("%s: %s" % [route_name, "PASS" if failures.is_empty() else "FAIL " + str(failures)])
	print("ROUTE_CHECK=" + JSON.stringify(results))
	quit()
