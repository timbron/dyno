extends RefCounted
## Arena plants and tree fade tests (S-07). Run by tests/suite.gd, which owns the counters.
## Classes are built through load(), as in encounter_suite.gd.

const TACTICAL_SCENE: String = "res://scenes/tactical/tactical.tscn"
const FLORA_PATH: String = "res://data/arenas/triassic_forest.tres"
const GROUP_SCRIPT: String = "res://src/tactical/plant_group.gd"
const FADER_SCRIPT: String = "res://src/tactical/tree_fader.gd"
const DINO_SCENE: PackedScene = preload("res://scenes/dino/dino.tscn")
const HALF: float = 80.0

var _suite: RefCounted


func run(tree: SceneTree, suite: RefCounted) -> void:
	_suite = suite
	_test_layout()
	_test_triassic_data()
	_test_hides()
	await _test_scene_plants(tree)
	await _test_fader(tree)


func _check(condition: bool, description: String) -> void:
	_suite.call("_check", condition, description)


func _layout(group: Resource, rng_seed: int, clearings: Array[Vector3]) -> Array[Transform3D]:
	var rng := RandomNumberGenerator.new()
	rng.seed = rng_seed
	return group.call("layout", rng, HALF, clearings)


func _test_layout() -> void:
	var group: Resource = (load(GROUP_SCRIPT) as GDScript).new()
	group.set("clumps", 30)
	group.set("clump_min", 2)
	group.set("clump_max", 5)
	group.set("clump_radius", 4.0)
	group.set("spacing", 1.5)
	group.set("clearing", 12.0)
	var clearings: Array[Vector3] = [Vector3.ZERO, Vector3(30.0, 0.0, -20.0)]
	var places := _layout(group, 5, clearings)
	_check(places.size() > 30, "clumps hold more than one plant")
	_check(places == _layout(group, 5, clearings), "the same seed grows the same arena")
	_check(places != _layout(group, 6, clearings), "another seed grows another arena")
	var clear := true
	var spaced := true
	var inside := true
	var sized := true
	for i in places.size():
		var at := places[i].origin
		for centre in clearings:
			clear = clear and at.distance_to(centre) >= 12.0
		for j in i:
			spaced = spaced and at.distance_to(places[j].origin) >= 1.5
		inside = inside and absf(at.x) <= HALF and absf(at.z) <= HALF and at.y == 0.0
		var size := places[i].basis.get_scale().x
		sized = sized and size > 0.79 and size < 1.11
	_check(clear, "no plant grows in a clearing")
	_check(spaced, "plants keep their spacing")
	_check(inside, "plants stay inside the arena, on the ground")
	_check(sized, "plant scale stays in range")


func _test_triassic_data() -> void:
	var flora: Resource = load(FLORA_PATH)
	_check(flora != null, "the Triassic flora loads")
	_check(flora.get("id") == &"triassic_forest", "flora id matches its file name")
	var fading := 0
	for group: Resource in flora.get("plants"):
		_check(group.get("scene") != null, "every plant group has a scene")
		if group.get("fades"):
			fading += 1
			var sane: bool = group.get("crown_base") < group.get("height")
			_check(sane and group.get("trunk_radius") > 0.0, "fading plant has usable sizes")
	_check(fading == 1, "only the conifer fades")


func _test_hides() -> void:
	var script: GDScript = load(FADER_SCRIPT)
	var group: Resource = (load(GROUP_SCRIPT) as GDScript).new()
	group.set("height", 20.0)
	group.set("crown_base", 8.0)
	group.set("crown_radius", 3.0)
	group.set("trunk_radius", 0.5)
	var dino := Vector3(0.0, 1.0, 0.0)
	var low := Vector3(0.0, 3.0, 20.0)
	var high := Vector3(0.0, 18.0, 12.0)
	var between := Vector3(0.0, 0.0, 10.0)
	var beside := Vector3(2.5, 0.0, 10.0)
	_check(script.call("hides", low, dino, 0.6, between, 1.0, group), "trunk in the way hides")
	_check(not script.call("hides", low, dino, 0.6, beside, 1.0, group), "trunk beside is clear")
	_check(script.call("hides", high, dino, 0.6, beside, 1.0, group), "a crown hides from above")
	var behind := Vector3(0.0, 0.0, -10.0)
	_check(not script.call("hides", low, dino, 0.6, behind, 1.0, group), "behind is clear")
	_check(script.call("hides", low, dino, 2.2, beside, 1.0, group), "a big body is easier to hide")


func _test_scene_plants(tree: SceneTree) -> void:
	var scene := (load(TACTICAL_SCENE) as PackedScene).instantiate()
	tree.root.add_child(scene)
	await tree.physics_frame
	await tree.physics_frame
	var fader := scene.get_node("TreeFader")
	var trees: int = fader.call("tree_count")
	_check(trees > 50, "the arena has a wood in it")
	_check(scene.get_node("Flora").get_child_count() > trees, "and undergrowth")
	# Trunks block at the scale they are drawn, so a ray at chest height must meet one.
	var space := (scene as Node3D).get_world_3d().direct_space_state
	var solid := 0
	for plant in scene.get_node("Flora").get_children():
		if not plant.has_node("Trunk"):
			continue
		var at := (plant as Node3D).global_position + Vector3.UP
		var query := PhysicsRayQueryParameters3D.create(at + Vector3.RIGHT * 1.5, at)
		var hit := space.intersect_ray(query)
		if not hit.is_empty() and hit["collider"] == plant.get_node("Trunk"):
			solid += 1
	_check(solid == trees, "every tree trunk is solid (%d of %d)" % [solid, trees])
	scene.queue_free()
	await tree.process_frame


func _test_fader(tree: SceneTree) -> void:
	var world := Node3D.new()
	tree.root.add_child(world)
	var camera := Camera3D.new()
	world.add_child(camera)
	camera.look_at_from_position(Vector3(0.0, 4.0, 20.0), Vector3(0.0, 1.0, 0.0))
	camera.make_current()
	var dino := DINO_SCENE.instantiate() as Dino
	dino.setup(load("res://data/species/raptor.tres") as SpeciesData, "Test")
	world.add_child(dino)
	dino.set_physics_process(false)
	var group: Resource = (load(FLORA_PATH).get("plants") as Array)[0]
	var trunk := (group.get("scene") as PackedScene).instantiate() as Node3D
	trunk.position = Vector3(0.0, 0.0, 10.0)
	world.add_child(trunk)
	var fader: Node = (load(FADER_SCRIPT) as GDScript).new()
	fader.set("fade_speed", 1000.0)
	fader.set("check_interval", 0.0)
	world.add_child(fader)
	fader.call("add_tree", trunk, group)
	tree.paused = true
	await _frames(tree)
	_check(fader.call("fade_of", trunk) > 0.5, "a hiding tree dissolves, even while paused")
	var cap := trunk.get_node("StumpCap") as Node3D
	_check(cap.visible, "and leaves a stump")
	trunk.position = Vector3(15.0, 0.0, 10.0)
	await _frames(tree)
	_check(is_zero_approx(fader.call("fade_of", trunk)), "it comes back when out of the way")
	_check(not cap.visible, "with no stump left inside")
	trunk.position = Vector3(0.0, 0.0, 10.0)
	fader.set("reveal_distance", 10.0)
	await _frames(tree)
	_check(is_zero_approx(fader.call("fade_of", trunk)), "far dinosaurs dissolve nothing")
	fader.set("reveal_distance", 45.0)
	tree.paused = false
	dino.take_damage(99999.0, null)
	await _frames(tree)
	_check(is_zero_approx(fader.call("fade_of", trunk)), "corpses dissolve nothing")
	world.queue_free()
	await tree.process_frame


func _frames(tree: SceneTree) -> void:
	for i in 3:
		await tree.process_frame
