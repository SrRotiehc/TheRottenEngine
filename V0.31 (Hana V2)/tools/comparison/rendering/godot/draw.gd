extends Node3D
var cam: Camera3D
var frame := 0
var last := 0
var samples: Array[float] = []

func _ready():
	Engine.max_fps = 0
	DisplayServer.window_set_vsync_mode(DisplayServer.VSYNC_DISABLED)
	RenderingServer.set_default_clear_color(Color.BLACK)
	cam = Camera3D.new()
	cam.fov = 60
	cam.keep_aspect = Camera3D.KEEP_HEIGHT
	cam.position = Vector3(2.79,2.79,6)
	add_child(cam)
	cam.make_current()
	var cube := BoxMesh.new()
	cube.size = Vector3.ONE
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.albedo_color = Color(0,1,0,1)
	cube.material = material
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = cube
	mm.instance_count = 1024
	for i in range(1024):
		mm.set_instance_transform(i, Transform3D(Basis.from_scale(Vector3.ONE * .13), Vector3((i%32)*.18, floori(i/32.0)*.18,0)))
	var obj := MultiMeshInstance3D.new()
	obj.multimesh=mm
	obj.cast_shadow=GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(obj)
	last = Time.get_ticks_usec()

func _process(_delta):
	var now := Time.get_ticks_usec()
	if frame >= 31:
		samples.push_back((now-last)/1000.0)
	last=now
	cam.position.x=2.79+sin(frame*.017)*.6
	frame+=1
	if samples.size()==120:
		set_process(false)
		# Headless mode is not a graphics benchmark. Prevent a dummy renderer
		# from emitting a misleading timing when this smoke test is misrun.
		if DisplayServer.get_name()=="headless":
			print("GODOT_DRAW_HEADLESS_CONSTRUCTION_OK")
			get_tree().quit(3)
			return
		await RenderingServer.frame_post_draw
		var img := get_viewport().get_texture().get_image()
		if img == null or img.get_width()!=640 or img.get_height()!=360:
			push_error("Unexpected viewport image dimensions")
			get_tree().quit(2)
			return
		var green := 0
		for y in range(img.get_height()):
			for x in range(img.get_width()):
				var c := img.get_pixel(x,y)
				if c.g>.7 and c.r<.12 and c.b<.12:
					green += 1
		if green<=200:
			push_error("Expected actual green geometry")
			get_tree().quit(2)
			return
		var sorted := samples.duplicate()
		sorted.sort()
		print("GODOT_DRAW_COMPARE "+JSON.stringify({
			"engine": "Godot "+Engine.get_version_info().string,
			"renderer": RenderingServer.get_video_adapter_name(),
			"resolution":[640,360], "instances":1024, "green_pixels":green,
			"metric":"wall interval between process callbacks, VSync off, no explicit GPU wait",
			"median_ms":(sorted[59]+sorted[60])/2.0,
			"p95_ms":sorted[113],"samples_ms":samples
		}))
		get_tree().quit()
