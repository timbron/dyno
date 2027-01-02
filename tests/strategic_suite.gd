extends RefCounted
## Generated world and strategic map tests (S-05). Run by tests/suite.gd, which owns the
## counters. Classes are built through load(), as in encounter_suite.gd.

const MAP_SCENE: String = "res://scenes/strategic/strategic_map.tscn"
const GLOBE_SCENE: String = "res://scenes/strategic/globe.tscn"
const GLOBE_SCRIPT: String = "res://src/strategic/globe_map.gd"
const GLOBE_CONFIG: String = "res://data/world/globes/triassic.tres"
const HUNTER: String = "res://data/species/raptor.tres"
const TACTICAL_SCENE: String = "res://scenes/tactical/tactical.tscn"
const WORLD_SCRIPT: String = "res://src/strategic/world_map.gd"
const CONFIG_PATH: String = "res://data/world/triassic.tres"
const SEEDS: Array[int] = [1, 42, 1977, 900001]

var _suite: RefCounted


func run(tree: SceneTree, suite: RefCounted) -> void:
	_suite = suite
	_test_reproducible()
	for world_seed in SEEDS:
		_test_world(world_seed)
	_test_data()
	await _test_travel_and_encounter(tree)
	await _test_arena_matches(tree)
	_test_globe()
	await _test_choosing_a_start(tree)
	await _test_periods(tree)
	await _test_wind_forward(tree)
	await _test_flooded_home(tree)
	await _test_next_life(tree)
	await _test_old_age(tree)


func _check(condition: bool, description: String) -> void:
	_suite.call("_check", condition, description)


func _world(world_seed: int) -> RefCounted:
	return (load(WORLD_SCRIPT) as GDScript).new(load(CONFIG_PATH), world_seed)


func _print_of(world: RefCounted) -> Array:
	var marks := []
	for i in 40:
		var at := Vector2(i * 4.7 - 90.0, i * -3.1 + 60.0)
		marks.append(world.call("height_at", at))
		marks.append((world.call("biome_at", at) as Resource).get("id"))
	for site: RefCounted in world.get("sites"):
		marks.append(site.get("at"))
		marks.append(site.get("encounter_id"))
	return marks


func _test_reproducible() -> void:
	var first := _print_of(_world(5))
	_check(first == _print_of(_world(5)), "the same seed gives the same world")
	_check(first != _print_of(_world(6)), "another seed gives another world")


func _test_world(world_seed: int) -> void:
	var world := _world(world_seed)
	var config: Resource = load(CONFIG_PATH)
	var sites: Array = world.get("sites")
	_check(sites.size() == config.get("site_count"), "seed %d places every site" % world_seed)
	var kinds := {}
	var fair := true
	for site: RefCounted in sites:
		var at: Vector2 = site.get("at")
		kinds[site.get("biome")] = true
		fair = fair and world.call("biome_at", at) == site.get("biome")
		fair = fair and at == world.call("clamp_to_valley", at)
		fair = fair and world.call("height_at", at) > 0.0
		fair = fair and at.length() >= config.get("safe_radius")
	_check(kinds.size() == 3, "seed %d has fights in all three kinds of country" % world_seed)
	_check(fair, "seed %d: sites are dry, reachable and in their own country" % world_seed)
	_check(world.call("height_at", Vector2.ZERO) > 0.0, "seed %d starts on dry land" % world_seed)
	var down := Vector3(0.0, -1.0, -0.4).normalized()
	var ground: Vector3 = world.call("on_ground", Vector2(10.0, 12.0))
	var hit: Vector2 = world.call("pick", ground - down * 40.0, down)
	_check(hit.distance_to(Vector2(10.0, 12.0)) < 0.5, "a click lands where it points")
	_check(world.call("pick", ground, Vector3.UP) == Vector2.INF, "a click on the sky is nothing")


func _test_data() -> void:
	var config: Resource = load(CONFIG_PATH)
	for key: String in ["open_ground", "forest", "riverbank"]:
		var biome: Resource = config.get(key)
		var arena: StringName = biome.get("arena")
		_check(ResourceLoader.exists("res://data/arenas/%s.tres" % arena), "%s has an arena" % key)
		_check((biome.get("encounters") as Array).size() > 0, "%s has encounters" % key)
		for id: StringName in biome.get("encounters"):
			_check(ResourceLoader.exists("res://data/encounters/%s.tres" % id), "%s exists" % id)


func _test_travel_and_encounter(tree: SceneTree) -> void:
	GameState.start_new_life(load(HUNTER) as SpeciesData)
	_check(GameState.map_position == Vector2.ZERO, "a life begins at the centre")
	GameState.world_seed = 42
	var map := (load(MAP_SCENE) as PackedScene).instantiate()
	tree.root.add_child(map)
	var hour := GameState.hour
	await tree.process_frame
	_check(GameState.hour == hour, "time stands still while the party does")
	map.call("travel_to", Vector2(3.0, 0.0))
	map.call("_process", 0.1)
	_check(GameState.map_position.x > 0.0 and GameState.hour > hour, "travel takes time")
	map.call("travel_to", Vector2(5000.0, 0.0))
	_check((map.get("_destination") as Vector2).x < 100.0, "nobody walks out of the valley")
	var site: RefCounted = (map.get("world").get("sites") as Array)[2]
	GameState.fled_encounter_index = 2
	GameState.map_position = site.get("at")
	map.call("_check_encounters")
	_check(GameState.pending_encounter_index == -1, "a fled encounter waits")
	GameState.map_position += Vector2(4.0, 0.0)
	map.call("_check_encounters")
	_check(GameState.fled_encounter_index == -1, "until the party has walked clear")
	map.free()
	GameState.start_new_life(null)


## Each kind of country hands over its own arena, and the scene builds it.
func _test_arena_matches(tree: SceneTree) -> void:
	for arena: StringName in [&"triassic_plain", &"triassic_forest", &"triassic_riverbank"]:
		GameState.begin_encounter(-1, &"dryosaur_herd", arena)
		var scene := (load(TACTICAL_SCENE) as PackedScene).instantiate()
		tree.root.add_child(scene)
		await tree.physics_frame
		_check((scene.get("_ground") as Resource).get("id") == arena, "fights in %s" % arena)
		var wet := scene.has_node("Water")
		_check(wet == (arena == &"triassic_riverbank"), "only the riverbank has a river")
		scene.free()
	GameState.start_new_life(null)


func _test_globe() -> void:
	var script: GDScript = load(GLOBE_SCRIPT)
	var config: Resource = load(GLOBE_CONFIG)
	var globe: RefCounted = script.new(config, 42)
	var arizona := Vector2(-48.0, 8.0)
	_check(globe.call("is_land", arizona), "Pangaea covers the dry river country")
	_check(not globe.call("is_land", Vector2(-160.0, 0.0)), "Panthalassa is sea")
	_check(not globe.call("is_land", Vector2(60.0, 0.0)), "the Tethys is sea")
	_check(globe.call("biome_at", Vector2(-160.0, 0.0)) == null, "the sea has no belt")
	var dry: Resource = globe.call("biome_at", arizona)
	_check(dry.get("id") == &"triassic_river" and dry.get("playable"), "a life can start there")
	_check(
		(globe.call("climate_at", Vector2(0.0, 80.0)) as Resource).get("id") == &"triassic_arctic",
		"the far north is arctic forest"
	)
	_check(
		(globe.call("climate_at", Vector2(0.0, -80.0)) as Resource).get("id") == &"triassic_polar",
		"the far south is polar forest"
	)
	for place: Vector2 in [Vector2.ZERO, Vector2(-120.0, 45.0), Vector2(150.0, -60.0)]:
		var back: Vector2 = script.call("place_of", script.call("direction", place))
		_check(back.distance_to(place) < 0.01, "a place survives the trip to the sphere")
	var from: Vector3 = (script.call("direction", arizona) as Vector3) * 30.0
	var hit: Vector2 = script.call("pick", from, -from.normalized(), 10.0)
	_check(hit.distance_to(arizona) < 0.01, "a click lands on the place under it")
	var miss: Vector2 = script.call("pick", from, from.normalized(), 10.0)
	_check(miss == Vector2.INF, "a click on the sky picks nothing")


func _test_choosing_a_start(tree: SceneTree) -> void:
	GameState.start_new_life(null)
	GameState.world_seed = 42
	_check(GameState.region_seed() == 42, "no start chosen yet")
	var view := (load(GLOBE_SCENE) as PackedScene).instantiate()
	tree.root.add_child(view)
	await tree.process_frame
	view.call("select", Vector2(-160.0, 0.0))
	_check(not view.call("can_start"), "nobody starts at sea")
	view.call("select", Vector2(0.0, 80.0))
	_check(not view.call("can_start"), "nor where there is no regional map")
	view.call("select", Vector2(-48.0, 8.0))
	_check(view.call("can_start"), "dry river country can be chosen")
	view.free()
	GameState.choose_start(Vector2(-48.0, 8.0), 220.0)
	var first := GameState.region_seed()
	GameState.choose_start(Vector2(-20.0, 2.0), 220.0)
	_check(GameState.region_seed() != first, "another region is other country")
	GameState.start_new_life(null)
	_check(GameState.start_point == Vector2.INF, "a new life chooses again")


func _test_periods(tree: SceneTree) -> void:
	var script: GDScript = load("res://src/strategic/globe_config.gd")
	_check(script.call("frames_around", 190.0) == Vector2i(195, 185), "190 Ma is between frames")
	_check(script.call("frames_around", 150.0) == Vector2i(150, 150), "150 Ma is on a frame")
	for age: int in script.get_script_constant_map()["FRAMES"]:
		_check(script.call("coast_at", age) != null, "there is a coastline for %d Ma" % age)
	GameState.start_new_life(null)
	var view := (load(GLOBE_SCENE) as PackedScene).instantiate()
	tree.root.add_child(view)
	await tree.process_frame
	for period: StringName in [&"jurassic", &"cretaceous", &"triassic", &"cretaceous"]:
		view.call("show_period", period)
		_check(view.call("is_drifting"), "the coasts drift to the %s" % period)
		view.call("select", Vector2(0.0, 0.0))
		_check(not view.call("can_start"), "no start while they move")
		view.call("drift", 60.0)
		_check(not view.call("is_drifting"), "and arrive")
		var globe: RefCounted = view.get("globe")
		_check(_can_start_somewhere(view, globe), "a life can start in the %s" % period)
	view.free()
	GameState.choose_start(Vector2(-90.0, 45.0), 80.0)
	_check(GameState.period == &"cretaceous", "the chosen age sets the period")
	var map := (load(MAP_SCENE) as PackedScene).instantiate()
	tree.root.add_child(map)
	await tree.process_frame
	_check(map.get("world") != null, "a later period has a regional map")
	map.free()
	GameState.start_new_life(null)
	_check(GameState.period == &"triassic", "a new life starts over in the Triassic")


func _can_start_somewhere(view: Node, globe: RefCounted) -> bool:
	for lat in range(-60, 61, 5):
		for lon in range(-180, 180, 10):
			var biome: Resource = globe.call("biome_at", Vector2(lon, lat))
			if biome != null and biome.get("playable"):
				view.call("select", Vector2(lon, lat))
				return view.call("can_start")
	return false


func _test_wind_forward(tree: SceneTree) -> void:
	GameState.start_new_life(null)
	GameState.choose_start(Vector2(-48.0, 8.0), 220.0)
	GameState.wind_forward(20.0)
	_check(220.0 - GameState.world_age < 0.001, "an offspring's few years hardly count")
	_check(GameState.period == &"triassic", "and stay in the same period")
	# The same leap twice as long takes the globe twice as long to play.
	var short := await _seconds_of_drift(tree, 10_000_000.0)
	var long := await _seconds_of_drift(tree, 20_000_000.0)
	_check(absf(long / short - 2.0) < 0.1, "drift time follows the time elapsed")
	_check(GameState.period == &"jurassic", "30 million years lead into the Jurassic")
	_check(absf(GameState.world_age - 190.0) < 0.01, "at the age that was counted")
	_check(await _seconds_of_drift(tree, 0.0) == 0.0, "time already seen is not played again")
	GameState.wind_forward(900_000_000.0)
	_check(GameState.world_age == 66.0, "time stops at the asteroid")
	_check(GameState.period == &"cretaceous", "in the Cretaceous")
	GameState.start_new_life(null)


func _seconds_of_drift(tree: SceneTree, years: float) -> float:
	GameState.wind_forward(years)
	var view := (load(GLOBE_SCENE) as PackedScene).instantiate()
	view.set_process(false)
	tree.root.add_child(view)
	view.set_process(false)
	await tree.process_frame
	var seconds := 0.0
	while view.call("is_drifting") and seconds < 60.0:
		view.call("drift", 0.01)
		seconds += 0.01
	_check(view.get("shown_age") == GameState.world_age, "the globe arrives at today")
	view.free()
	return seconds


func _test_flooded_home(tree: SceneTree) -> void:
	var script: GDScript = load(GLOBE_SCRIPT)
	var before: RefCounted = script.new(load(GLOBE_CONFIG), 42)
	var after: RefCounted = script.new(load("res://data/world/globes/cretaceous.tres"), 42, 80.0)
	var lost := 0
	for lat in range(-60, 61, 20):
		for lon in range(-180, 180, 20):
			var home := Vector2(lon, lat)
			if not before.call("is_land", home):
				continue
			GameState.start_new_life(null)
			GameState.choose_start(home, 220.0)
			GameState.cleared_encounters.append(1)
			GameState.wind_forward(140_000_000.0)
			var now := GameState.start_point
			_check(after.call("is_land", now), "the bloodline lives on land")
			_check(GameState.cleared_encounters.is_empty(), "in country not yet explored")
			if after.call("is_land", home):
				_check(now == home and GameState.flooded_home == Vector2.INF, "a dry home stays")
				continue
			lost += 1
			_check(GameState.flooded_home == home, "a flooded home is remembered")
			# Nothing closer is land, give or take one step of the search.
			var moved: float = script.call("kilometres", home, now)
			for other_lat in range(lat - 10, lat + 11, 2):
				for other_lon in range(lon - 10, lon + 11, 2):
					var other := Vector2(wrapf(other_lon, -180.0, 180.0), other_lat)
					var closer: bool = script.call("kilometres", home, other) < moved - 60.0
					if closer and after.call("is_land", other):
						_check(false, "%s has a nearer coast than %s" % [home, now])
	_check(lost > 0, "some homes are lost to the sea")
	var view := (load(GLOBE_SCENE) as PackedScene).instantiate()
	GameState.start_new_life(null)
	GameState.choose_start(Vector2(-48.0, 8.0), 220.0)
	GameState.flooded_home = Vector2(-50.0, 8.0)
	tree.root.add_child(view)
	await tree.process_frame
	_check((view.get("_info") as Label).text.contains("old home"), "the player is told")
	_check(GameState.flooded_home == Vector2.INF, "once")
	view.free()
	GameState.start_new_life(null)


func _test_next_life(tree: SceneTree) -> void:
	var hunter := load(HUNTER) as SpeciesData
	GameState.start_new_life(hunter)
	GameState.choose_start(Vector2(-48.0, 8.0), 220.0)
	GameState.genome.add_mutation(&"test")
	var region := GameState.region_seed()
	GameState.map_position = Vector2(30.0, 10.0)
	GameState.cleared_encounters.append(2)
	GameState.advance_time(100.0)
	var screen := await _next_life_screen(tree)
	screen.call("choose_offspring")
	screen.free()
	_check(GameState.generation == 2 and GameState.species == hunter, "offspring: same species")
	_check(GameState.region_seed() == region, "in the same country")
	_check(GameState.age_days() == 0 and GameState.map_position == Vector2.ZERO, "a fresh life")
	_check(GameState.cleared_encounters.is_empty(), "with new animals around")
	_check(220.0 - GameState.world_age < 0.001, "only years have passed")
	screen = await _next_life_screen(tree)
	var giant := load("res://data/species/tyrannosaur.tres") as SpeciesData
	screen.call("choose_leap", giant)
	screen.free()
	_check(GameState.generation == 3 and GameState.species == giant, "a leap: another species")
	_check(absf(GameState.world_age - 210.0) < 0.001, "ten million years later")
	_check(GameState.genome.has_mutation(&"test"), "the genome goes along")
	GameState.world_age = 70.0
	screen = await _next_life_screen(tree)
	_check((screen.get("_leap_button") as Button).disabled, "no leap past the asteroid")
	_check(not (screen.get("_offspring_button") as Button).disabled, "offspring still can")
	screen.free()
	GameState.start_new_life(null)
	_check(GameState.generation == 1, "a new bloodline starts at generation 1")
	_check(not GameState.genome.has_mutation(&"test"), "with its own genome")


func _next_life_screen(tree: SceneTree) -> Node:
	var screen := (load("res://scenes/ui/next_life.tscn") as PackedScene).instantiate()
	tree.root.add_child(screen)
	await tree.process_frame
	return screen


func _test_old_age(tree: SceneTree) -> void:
	GameState.start_new_life(load(HUNTER) as SpeciesData)
	var days := GameState.species.lifespan_days
	# A life begins at 06:00, so this is 23:00 on the last day.
	GameState.advance_time(24.0 * days - 7.0)
	_check(not GameState.has_reached_old_age(), "the last day is still lived")
	var map := (load(MAP_SCENE) as PackedScene).instantiate()
	map.set_process(false)
	tree.root.add_child(map)
	map.set_process(false)
	map.call("travel_to", Vector2(10.0, 0.0))
	map.call("_process", 1.0)
	_check(GameState.has_reached_old_age(), "the lifespan ends a life on the map")
	_check(not map.is_processing(), "and the journey with it")
	map.free()
	var screen := await _next_life_screen(tree)
	var title: String = screen.find_children("*", "Label", true, false)[0].get("text")
	_check(title.contains("LONG LIFE"), "old age gets its own title")
	screen.call("choose_offspring")
	screen.free()
	_check(not GameState.has_reached_old_age(), "the offspring is young")
	GameState.start_new_life(null)
