extends Node3D
var origins: Array[Vector3] = []
var times: Array[float] = []
var block := 0
var hit_count := 0

func _ready():
	var shape := BoxShape3D.new()
	shape.size = Vector3.ONE
	for i in range(1024):
		var body := StaticBody3D.new()
		var collider := CollisionShape3D.new()
		collider.shape = shape
		body.add_child(collider)
		body.position = Vector3(2 * (i % 32), 0, 2 * floori(i / 32.0))
		add_child(body)
	for i in range(512):
		origins.push_back(Vector3(2 * (i % 32) + i % 2, 5, 2 * floori(i / 32.0)))

func _physics_process(_delta):
	var state := get_world_3d().direct_space_state
	hit_count = 0
	var worst := 0.0
	var begin := Time.get_ticks_usec()
	for origin in origins:
		var query := PhysicsRayQueryParameters3D.create(origin, origin + Vector3(0, -10, 0))
		var result := state.intersect_ray(query)
		if not result.is_empty():
			hit_count += 1
			worst = maxf(worst, absf(origin.distance_to(result.position) - 4.5))
	var elapsed := (Time.get_ticks_usec() - begin) / 1000.0
	if hit_count != 256 or worst > 0.00001:
		push_error("Unexpected hits/distance: %s %s" % [hit_count, worst])
		get_tree().quit(2)
		return
	if block >= 3:
		times.push_back(elapsed)
	block += 1
	if times.size() == 20:
		var sorted := times.duplicate()
		sorted.sort()
		print("GODOT_COMPARE " + JSON.stringify({
			"engine": "Godot " + Engine.get_version_info().string,
			"backend": ProjectSettings.get_setting("physics/3d/physics_engine", ""),
			"runtime": "GDScript", "renderer": "headless dummy (no drawing)",
			"bodies": 1024, "rays_per_batch": 512, "hits": hit_count,
			"samples_ms": times, "median_ms": (sorted[9] + sorted[10]) / 2.0,
			"p95_ms": sorted[18]
		}))
		get_tree().quit()
