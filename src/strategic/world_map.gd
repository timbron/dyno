class_name WorldMap
extends RefCounted
## A generated world: the shape of the land, which country is where and what waits in it.
## Pure data from a WorldConfig and a seed; the same two always give the same world.
## Map positions are Vector2: x is east, y is south. A life begins at the centre.

const WATER_LEVEL: float = 0.0
const RIVER_BED: float = -1.4
## Share of the half size where the ridge that closes the valley begins.
const RIDGE_START: float = 0.84
const SITE_TRIES: int = 400

var config: WorldConfig
var world_seed: int
var sites: Array[Site] = []

var _hills: FastNoiseLite
var _woods: FastNoiseLite
var _bends: FastNoiseLite
var _river_offset: float


class Site:
	var at: Vector2
	var biome: BiomeData
	var encounter_id: StringName


func _init(world_config: WorldConfig, seed_value: int) -> void:
	config = world_config
	world_seed = seed_value
	_hills = _noise(0, 0.022, 4)
	_woods = _noise(1, 0.018, 3)
	_bends = _noise(2, 0.011, 2)
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	var side := -1.0 if rng.randf() < 0.5 else 1.0
	_river_offset = side * rng.randf_range(0.28, 0.5) * config.half_size
	_place_sites(rng)


## Ground height; below [constant WATER_LEVEL] only in the river.
func height_at(at: Vector2) -> float:
	var river := river_distance(at)
	var inland := smoothstep(config.river_width * 0.5, config.bank_reach * 2.5, river)
	var hills := (_hills.get_noise_2d(at.x, at.y) * 0.5 + 0.5) * config.hill_height * inland
	var edge := maxf(absf(at.x), absf(at.y)) / config.half_size
	var ridge := smoothstep(RIDGE_START, 1.0, edge) * config.ridge_height
	# The river leaves the valley through a gap.
	ridge *= (0.7 + _hills.get_noise_2d(at.y * 3.0, at.x * 3.0) * 0.6) * inland
	var shore := smoothstep(config.river_width * 0.35, config.river_width * 0.7, river)
	return lerpf(RIVER_BED, 0.35 + hills + ridge, shore)


func river_distance(at: Vector2) -> float:
	return absf(at.x - _river_x(at.y))


func biome_at(at: Vector2) -> BiomeData:
	if river_distance(at) <= config.bank_reach:
		return config.riverbank
	return config.forest if forest_amount(at) > 0.5 else config.open_ground


## How wooded a place is, 0 to 1, with a soft edge around 0.5.
func forest_amount(at: Vector2) -> float:
	var wood := _woods.get_noise_2d(at.x, at.y) * 1.6 * 0.5 + 0.5
	return clampf((wood - (1.0 - config.forest_share)) * 6.0 + 0.5, 0.0, 1.0)


func ground_color_at(at: Vector2) -> Color:
	var land := config.open_ground.ground_color.lerp(
		config.forest.ground_color, forest_amount(at)
	)
	var dry := smoothstep(config.bank_reach * 0.5, config.bank_reach * 1.3, river_distance(at))
	return config.riverbank.ground_color.lerp(land, dry)


## The closest place to [param at] the party can walk to: inside the ridge.
func clamp_to_valley(at: Vector2) -> Vector2:
	var reach := config.half_size * RIDGE_START
	return at.clamp(Vector2(-reach, -reach), Vector2(reach, reach))


func speed_at(at: Vector2) -> float:
	return config.travel_speed * biome_at(at).travel_factor


func on_ground(at: Vector2) -> Vector3:
	return Vector3(at.x, maxf(height_at(at), WATER_LEVEL - 0.25), at.y)


## Where a ray from the camera meets the land, or Vector2.INF when it misses the map.
func pick(from: Vector3, direction: Vector3, reach: float = 400.0) -> Vector2:
	var before := 0.0
	var along := 0.0
	while along < reach:
		along += 1.0
		var point := from + direction * along
		if point.y > on_ground(Vector2(point.x, point.z)).y:
			before = along
			continue
		for i in 8:
			var middle := (before + along) * 0.5
			point = from + direction * middle
			if point.y > on_ground(Vector2(point.x, point.z)).y:
				before = middle
			else:
				along = middle
		var hit := Vector2(point.x, point.z)
		if maxf(absf(hit.x), absf(hit.y)) > config.half_size:
			return Vector2.INF
		return hit
	return Vector2.INF


func _river_x(south: float) -> float:
	return _river_offset + _bends.get_noise_1d(south) * config.half_size * 0.3


func _noise(channel: int, frequency: float, octaves: int) -> FastNoiseLite:
	var noise := FastNoiseLite.new()
	noise.seed = hash([world_seed, channel])
	noise.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	noise.frequency = frequency
	noise.fractal_octaves = octaves
	return noise


## Takes the three kinds of country in turn, so every world has fights in each of them.
func _place_sites(rng: RandomNumberGenerator) -> void:
	var wanted: Array[BiomeData] = [config.open_ground, config.forest, config.riverbank]
	var reach := config.half_size * RIDGE_START * 0.95
	for i in config.site_count:
		var biome := wanted[i % wanted.size()]
		for attempt in SITE_TRIES:
			var at := Vector2(rng.randf_range(-reach, reach), rng.randf_range(-reach, reach))
			if not _is_free(at, biome):
				continue
			var site := Site.new()
			site.at = at
			site.biome = biome
			site.encounter_id = biome.encounters[rng.randi() % biome.encounters.size()]
			sites.append(site)
			break


func _is_free(at: Vector2, biome: BiomeData) -> bool:
	if at.length() < config.safe_radius or biome_at(at) != biome:
		return false
	if river_distance(at) < config.river_width:
		return false
	for site in sites:
		if site.at.distance_to(at) < config.site_spacing:
			return false
	return true
