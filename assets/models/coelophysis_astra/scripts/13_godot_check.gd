extends SceneTree
## Checks and renders of the finished asset inside Godot. Run from the project root:
##   godot --path . -s <this file> -- mesh|sweep|zooms <output folder>
##   godot --path . --write-movie out.avi --fixed-fps 30 -s <this file> -- video <folder>
## All modes need a display (xvfb-run works): --headless cannot bake posed meshes.
## This is a build tool, not game code.

const SCENE: String = "res://assets/models/coelophysis_astra/coelophysis.tscn"
const CLIPS: Array[String] = ["idle", "walk", "run", "bite", "hit", "death"]
const PITCH: float = 48.0
const FOV: float = 40.0
const BACK: Color = Color(1.0, 0.0, 1.0)

var _mode: String = "mesh"
var _out: String = "."
var _world: Node3D
var _camera: Camera3D
var _dinos: Array[Node3D] = []
var _label: Label
var _failed: int = 0


func _initialize() -> void:
	var args := OS.get_cmdline_user_args()
	if args.size() > 0:
		_mode = args[0]
	if args.size() > 1:
		_out = args[1]
	_world = Node3D.new()
	root.add_child(_world)
	_camera = Camera3D.new()
	_camera.fov = FOV
	_world.add_child(_camera)
	match _mode:
		"mesh":
			_check_mesh.call_deferred()
		"sweep":
			_sweep.call_deferred()
		"zooms":
			_zooms.call_deferred()
		"video":
			_video.call_deferred()


func _expect(ok: bool, text: String) -> void:
	print("  ", "ok   " if ok else "FAIL ", text)
	if not ok:
		_failed += 1


func _finish() -> void:
	print("GODOT ", _mode.to_upper(), ": ", "PASS" if _failed == 0 else "FAIL")
	quit(mini(_failed, 1))


func _spawn(at: Vector3, yaw: float, clip: String, offset: float) -> Node3D:
	var dino := (load(SCENE) as PackedScene).instantiate() as Node3D
	_world.add_child(dino)
	dino.position = at
	dino.rotation_degrees.y = yaw
	_dinos.append(dino)
	_play(dino, clip, offset)
	return dino


func _play(dino: Node3D, clip: String, offset: float) -> void:
	var player := dino.get_node("AnimationPlayer") as AnimationPlayer
	player.play(clip)
	player.seek(fmod(offset, player.current_animation_length), true)


func _clear() -> void:
	for dino in _dinos:
		dino.free()
	_dinos.clear()


func _light() -> void:
	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-52.0, 40.0, 0.0)
	sun.light_energy = 1.15
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 45.0
	_world.add_child(sun)
	var holder := WorldEnvironment.new()
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.55, 0.56, 0.55)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.75, 0.8, 0.88)
	env.ambient_light_energy = 0.5
	holder.environment = env
	_world.add_child(holder)


func _ground() -> void:
	# One texture repeat is one metre, so any foot sliding shows against the grid.
	var image := Image.create(128, 128, true, Image.FORMAT_RGB8)
	var noise := FastNoiseLite.new()
	noise.frequency = 0.06
	for x in 128:
		for y in 128:
			var shade := 0.5 + 0.05 * noise.get_noise_2d(x, y)
			if x < 2 or y < 2:
				shade -= 0.09
			image.set_pixel(x, y, Color(shade, shade * 0.92, shade * 0.74))
	image.generate_mipmaps()
	var material := StandardMaterial3D.new()
	material.albedo_texture = ImageTexture.create_from_image(image)
	material.uv1_scale = Vector3(200.0, 200.0, 1.0)
	material.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	var plane := PlaneMesh.new()
	plane.size = Vector2(200.0, 200.0)
	var ground := MeshInstance3D.new()
	ground.mesh = plane
	ground.material_override = material
	_world.add_child(ground)


func _aim(target: Vector3, distance: float) -> void:
	var angle := deg_to_rad(PITCH)
	var away := Vector3(0.0, sin(angle), cos(angle)) * distance
	_camera.look_at_from_position(target + away, target)


func _check_mesh() -> void:
	var dino := _spawn(Vector3.ZERO, 0.0, "idle", 0.0)
	var player := dino.get_node("AnimationPlayer") as AnimationPlayer
	var skeleton := dino.get_node("Rig/Skeleton3D") as Skeleton3D
	var head := skeleton.get_bone_global_rest(skeleton.find_bone("head")).origin
	_expect(head.z < -0.7, "faces -Z (head at z %.3f)" % head.z)
	var last_end := 0.0
	for level in 3:
		var mesh := skeleton.get_node("LOD%d" % level) as MeshInstance3D
		_expect(is_equal_approx(mesh.visibility_range_begin, last_end), "LOD%d has no gap" % level)
		last_end = mesh.visibility_range_end
		_expect(
			is_zero_approx(mesh.visibility_range_begin_margin + mesh.visibility_range_end_margin),
			"LOD%d margins are 0" % level
		)
		var first := skeleton.get_node("LOD0") as MeshInstance3D
		_expect(mesh.custom_aabb == first.custom_aabb, "LOD%d shares custom_aabb" % level)
	_expect(is_zero_approx(last_end), "last LOD has no far limit")
	for clip in CLIPS:
		_expect(player.has_animation(clip), "clip " + clip)
		var animation := player.get_animation(clip)
		var loops := animation.loop_mode != Animation.LOOP_NONE
		_expect(loops == (clip in ["idle", "walk", "run"]), "%s loop flag %s" % [clip, loops])
		player.play(clip)
		var low := INF
		var bounds := AABB()
		player.pause()
		# Quarter frames too: the game rarely shows a pose exactly on a key.
		for step in roundi(animation.length * 120.0) + 1:
			player.seek(minf(step / 120.0, animation.length - 0.0001), true)
			await process_frame
			for level in 3:
				var mesh := skeleton.get_node("LOD%d" % level) as MeshInstance3D
				var box := mesh.bake_mesh_from_current_skeleton_pose().get_aabb()
				low = minf(low, box.position.y)
				bounds = box if bounds.size == Vector3.ZERO else bounds.merge(box)
		_expect(low > -0.003, "%s lowest point %.2f mm" % [clip, low * 1000.0])
		var big := (skeleton.get_node("LOD0") as MeshInstance3D).custom_aabb
		_expect(big.encloses(bounds), "%s inside custom_aabb %s" % [clip, bounds])
	await _check_slide(player, skeleton, "walk", dino.get_meta("walk_speed"))
	await _check_slide(player, skeleton, "run", dino.get_meta("run_speed"))
	_finish()


func _check_slide(p: AnimationPlayer, s: Skeleton3D, clip: String, speed: float) -> void:
	## Skin touching the ground in two samples in a row must move back at the ground speed.
	p.play(clip)
	p.pause()
	p.seek(0.0, true)
	await process_frame
	var mesh := s.get_node("LOD0") as MeshInstance3D
	var before := PackedVector3Array()
	var worst := 0.0
	var touching := 0
	for step in roundi(p.current_animation_length * 60.0):
		p.seek(step / 60.0, true)
		await process_frame
		var now: PackedVector3Array = (
			mesh.bake_mesh_from_current_skeleton_pose().surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
		)
		var slides: Array[float] = []
		for i in before.size():
			if now[i].y < 0.0015 and before[i].y < 0.0015:
				slides.append(absf(now[i].z - before[i].z - speed / 60.0))
		if slides.size() > 0:
			# The median ignores single points caught at touchdown and lift-off.
			slides.sort()
			touching += 1
			worst = maxf(worst, slides[floori(slides.size() / 2.0)])
		before = now
	_expect(
		touching > 3 and worst < 0.003,
		"%s at %.2f m/s: worst slide %.2f mm per half frame, %d contact samples"
		% [clip, speed, worst * 1000.0, touching]
	)


func _sweep() -> void:
	## Counts dinosaur pixels on a plain backdrop; the area must fall smoothly with distance.
	var holder := WorldEnvironment.new()
	holder.environment = Environment.new()
	holder.environment.background_mode = Environment.BG_COLOR
	holder.environment.background_color = BACK
	_world.add_child(holder)
	var dino := _spawn(Vector3.ZERO, -60.0, "run", 0.0)
	(dino.get_node("AnimationPlayer") as AnimationPlayer).pause()
	var distance := 4.0
	var smallest := INF
	var lowest := INF
	var highest := 0.0
	while distance <= 40.01:
		_aim(Vector3(0.0, 0.3, 0.0), distance)
		await process_frame
		await RenderingServer.frame_post_draw
		var image := root.get_texture().get_image()
		var backdrop := image.get_pixel(0, 0)
		var count := 0
		for y in image.get_height():
			for x in image.get_width():
				var c := image.get_pixel(x, y)
				if absf(c.r - backdrop.r) + absf(c.g - backdrop.g) + absf(c.b - backdrop.b) > 0.15:
					count += 1
		var area := count * distance * distance
		smallest = minf(smallest, count)
		lowest = minf(lowest, area)
		highest = maxf(highest, area)
		print("  %.1f m  %d px  area x d^2 %.0f" % [distance, count, area])
		distance += 0.5 if absf(distance - 8.0) > 1.0 and absf(distance - 20.0) > 1.0 else 0.1
	_expect(smallest > 0.0, "always visible (smallest %d px)" % smallest)
	_expect(highest / lowest < 1.35, "no drop-out: area ratio %.2f" % (highest / lowest))
	_finish()


func _save(file: String) -> void:
	for i in 4:
		await process_frame
	await RenderingServer.frame_post_draw
	root.get_texture().get_image().save_png(_out.path_join(file))
	print("  wrote ", file)


func _pack(clip: String) -> void:
	var spots: Array[Vector3] = [
		Vector3(0, 0, 0), Vector3(-1.9, 0, -1.3), Vector3(1.7, 0, -1.5),
		Vector3(-1.5, 0, 1.4), Vector3(1.9, 0, 1.1)
	]
	for i in spots.size():
		_spawn(spots[i], -62.0 + 7.0 * sin(i * 2.4), clip, i * 0.23)


func _herd(clip: String) -> void:
	for i in 40:
		var column := i % 8
		var row := floori(i / 8.0)
		var at := Vector3(column * 2.6 - 9.1, 0, row * 2.5 - 5.0)
		at += Vector3(sin(i * 5.3), 0, cos(i * 3.7)) * 0.7
		_spawn(at, -62.0 + 10.0 * sin(i * 2.4), clip, i * 0.37)


func _zooms() -> void:
	_light()
	_ground()
	_spawn(Vector3.ZERO, -60.0, "walk", 0.1)
	_aim(Vector3(0.0, 0.3, 0.0), 4.4)
	await _save("godot_close.png")
	_clear()
	_pack("run")
	_aim(Vector3(0.0, 0.3, 0.0), 9.0)
	await _save("godot_normal.png")
	_clear()
	_herd("walk")
	_aim(Vector3(0.0, 0.3, 0.0), 24.0)
	await _save("godot_far.png")
	_clear()
	_spawn(Vector3.ZERO, -60.0, "death", 1.79)
	_aim(Vector3(0.0, 0.1, 0.0), 4.4)
	await _save("godot_death.png")
	_finish()


func _advance(seconds: float, speed: float, distance: float, title: String) -> void:
	_label.text = title
	var centre := Vector3.ZERO
	for dino in _dinos:
		centre += dino.position / _dinos.size()
	var heading := -_dinos[0].global_basis.z
	for frame in roundi(seconds * 30.0):
		for dino in _dinos:
			dino.position += heading * speed / 30.0
		centre += heading * speed / 30.0
		_aim(centre + Vector3(0.0, 0.3, 0.0), distance)
		await process_frame


func _video() -> void:
	_light()
	_ground()
	var layer := CanvasLayer.new()
	root.add_child(layer)
	_label = Label.new()
	_label.position = Vector2(28, 20)
	_label.add_theme_font_size_override("font_size", 30)
	_label.add_theme_color_override("font_outline_color", Color.BLACK)
	_label.add_theme_constant_override("outline_size", 8)
	layer.add_child(_label)
	var dino := _spawn(Vector3.ZERO, -60.0, "idle", 0.0)
	var walk: float = dino.get_meta("walk_speed")
	var run: float = dino.get_meta("run_speed")
	await _advance(3.0, 0.0, 4.4, "idle")
	_play(dino, "walk", 0.0)
	await _advance(3.3, walk, 4.4, "walk  %.2f m/s" % walk)
	_play(dino, "run", 0.0)
	await _advance(2.8, run, 4.4, "run  %.2f m/s" % run)
	for clip: String in ["bite", "hit"]:
		for i in 2:
			_play(dino, clip, 0.0)
			await _advance(0.85 if clip == "bite" else 0.6, 0.0, 4.4, clip)
	_play(dino, "death", 0.0)
	await _advance(3.0, 0.0, 4.4, "death")
	_clear()
	_pack("run")
	for each in _dinos:
		each.rotation_degrees.y = -62.0
	await _advance(3.0, run, 9.0, "normal zoom")
	_clear()
	_herd("walk")
	for each in _dinos:
		each.rotation_degrees.y = -62.0
	await _advance(3.0, walk, 24.0, "far zoom")
	_finish()
