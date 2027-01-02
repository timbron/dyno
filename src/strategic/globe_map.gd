class_name GlobeMap
extends RefCounted
## The globe at one age as pure data: where land is and which climate belt holds it. Places are
## Vector2(longitude, latitude) in degrees. The coastlines are fixed; the belt borders
## come from the seed.

## How far inland shore belts reach, as in globe.gdshader.
const SHORE: float = 0.2083
const EARTH_RADIUS_KM: float = 6371.0
## Degrees between two rings of the search for land, and places tried on each.
const SEARCH_STEP: float = 0.5
const SEARCH_BEARINGS: int = 180

var config: GlobeConfig
var age: float

var _older: Image
var _younger: Image
var _blend: float = 0.0
var _wander: FastNoiseLite


## Without an age, the one at which lives in this period begin.
func _init(globe_config: GlobeConfig, seed_value: int, million_years: float = 0.0) -> void:
	config = globe_config
	age = million_years if million_years > 0.0 else float(config.age)
	var frames := GlobeConfig.frames_around(age)
	_older = GlobeConfig.coast_at(frames.x)
	_younger = GlobeConfig.coast_at(frames.y)
	if frames.x != frames.y:
		_blend = inverse_lerp(frames.x, frames.y, age)
	_wander = FastNoiseLite.new()
	_wander.seed = hash([seed_value, &"globe"])
	_wander.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	_wander.frequency = 2.2
	_wander.fractal_octaves = 3


## Unit vector from the middle of the globe to a place; longitude 0 faces +Z.
static func direction(place: Vector2) -> Vector3:
	var lon := deg_to_rad(place.x)
	var lat := deg_to_rad(place.y)
	return Vector3(cos(lat) * sin(lon), sin(lat), cos(lat) * cos(lon))


static func place_of(point: Vector3) -> Vector2:
	var unit := point.normalized()
	return Vector2(
		rad_to_deg(atan2(unit.x, unit.z)), rad_to_deg(asin(clampf(unit.y, -1.0, 1.0)))
	)


## Where a ray meets a sphere of [param radius] at the origin, or Vector2.INF when it misses.
static func pick(from: Vector3, ray: Vector3, radius: float) -> Vector2:
	var along := -from.dot(ray)
	var inside := radius * radius - (from + ray * along).length_squared()
	if inside < 0.0 or along < 0.0:
		return Vector2.INF
	return place_of(from + ray * (along - sqrt(inside)))


## "9° N, 48° W"
static func describe(place: Vector2) -> String:
	return "%d° %s, %d° %s" % [
		roundi(absf(place.y)), "N" if place.y >= 0.0 else "S",
		roundi(absf(place.x)), "E" if place.x >= 0.0 else "W",
	]


func is_land(place: Vector2) -> bool:
	return _sample(place).r > 0.5


## The place itself on land, otherwise the closest point of the nearest coast.
func nearest_land(place: Vector2) -> Vector2:
	if is_land(place):
		return place
	var middle := direction(place)
	var side := middle.cross(Vector3.RIGHT if absf(middle.y) > 0.9 else Vector3.UP).normalized()
	var away := SEARCH_STEP
	while away <= 180.0:
		var edge := middle.rotated(side, deg_to_rad(away))
		for i in SEARCH_BEARINGS:
			var found := place_of(edge.rotated(middle, TAU * i / SEARCH_BEARINGS))
			if is_land(found):
				return found
		away += SEARCH_STEP
	return place


static func kilometres(from: Vector2, to: Vector2) -> float:
	return direction(from).angle_to(direction(to)) * EARTH_RADIUS_KM


## The belt of a land place, or null at sea.
func biome_at(place: Vector2) -> GlobeBiome:
	return climate_at(place) if is_land(place) else null


## The belt a place would belong to if it were land.
func climate_at(place: Vector2) -> GlobeBiome:
	return belt_at(place, _sample(place).r < 0.5 + SHORE)


## The belt at a place, either as country near the sea or as inland country.
func belt_at(place: Vector2, coastal: bool) -> GlobeBiome:
	var at := direction(place)
	var lat := place.y + _wander.get_noise_3d(at.x, at.y, at.z) * config.border_wander
	for biome in config.biomes:
		if lat < biome.south or lat > biome.north or place.x < biome.east_of:
			continue
		if biome.coastal and not coastal:
			continue
		return biome
	return config.biomes.back()


## Belt colours for the whole globe, one pixel per degree: as if all of it were near the sea,
## or none of it. Alpha marks playable country.
func tint_image(coastal: bool) -> Image:
	var image := Image.create(360, 180, false, Image.FORMAT_RGBA8)
	for row in 180:
		for column in 360:
			var biome := belt_at(Vector2(column - 179.5, 89.5 - row), coastal)
			image.set_pixel(column, row, Color(biome.color, 1.0 if biome.playable else 0.0))
	return image


func _sample(place: Vector2) -> Color:
	var size := _older.get_size()
	var x := posmod(int((place.x + 180.0) / 360.0 * size.x), size.x)
	var y := clampi(int((90.0 - place.y) / 180.0 * size.y), 0, size.y - 1)
	return _older.get_pixel(x, y).lerp(_younger.get_pixel(x, y), _blend)
