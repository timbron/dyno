extends Node
## Run-wide state that survives scene changes (autoload "GameState").
## One "life" = one generation of the lineage. Save/load will serialise this node.

const HOURS_PER_DAY: float = 24.0
## The asteroid, million years ago: time does not run past it.
const LAST_AGE: float = 66.0

var species: SpeciesData
var genome: Genome = Genome.new()
var generation: int = 1
var day: int = 1
var hour: float = 6.0
## The data/world/<id>.tres this life plays in and the seed its world grows from.
var period: StringName = &"triassic"
## Million years ago it is now, and when the player last looked at the globe. The globe plays
## the time between the two.
var world_age: float = 220.0
var seen_age: float = 220.0
var world_seed: int = 1977
## Place on the strategic map in map units; a life begins at the centre.
var map_position: Vector2 = Vector2.ZERO
## Where on the globe this life began, as (longitude, latitude); Vector2.INF until chosen.
var start_point: Vector2 = Vector2.INF
## The old home after the sea took it, until the globe has told the player; otherwise
## Vector2.INF.
var flooded_home: Vector2 = Vector2.INF
var cleared_encounters: Array[int] = []
## Hand-off from the map to the tactical scene: which map marker was walked into and
## which data/encounters/<id>.tres to set up. Index -1 means none.
var pending_encounter_index: int = -1
var pending_encounter_id: StringName = &""
## The data/arenas/<id>.tres to fight it in, from the country it stands in.
var pending_arena: StringName = &""
## Marker the party retreated from; the map leaves it alone until the party has moved off.
var fled_encounter_index: int = -1
## Result of the most recent encounter, null before the first.
var last_encounter: EncounterResult


## Founds a new bloodline.
func start_new_life(chosen: SpeciesData) -> void:
	species = chosen
	genome = Genome.new()
	generation = 1
	period = &"triassic"
	world_age = 220.0
	seen_age = 220.0
	day = 1
	hour = 6.0
	world_seed = randi()
	map_position = Vector2.ZERO
	start_point = Vector2.INF
	flooded_home = Vector2.INF
	cleared_encounters.clear()
	pending_encounter_index = -1
	pending_encounter_id = &""
	pending_arena = &""
	fled_encounter_index = -1
	last_encounter = null
	EventBus.life_started.emit()


## The bloodline goes on after a death, [param years] later: as offspring of the same species, or
## after an evolutionary leap as another one. Keeps the genome and the place on the globe.
func begin_next_life(chosen: SpeciesData, years: float) -> void:
	species = chosen
	generation += 1
	day = 1
	hour = 6.0
	map_position = Vector2.ZERO
	cleared_encounters.clear()
	pending_encounter_index = -1
	pending_encounter_id = &""
	pending_arena = &""
	fled_encounter_index = -1
	last_encounter = null
	wind_forward(years)
	EventBus.life_started.emit()


## False when the asteroid falls before [param years] have passed.
func has_time_for(years: float) -> bool:
	return world_age - years / 1_000_000.0 >= LAST_AGE


## The globe calls this when the player picks where the life begins.
func choose_start(place: Vector2, million_years: float) -> void:
	start_point = place
	world_age = million_years
	seen_age = million_years
	period = GlobeConfig.period_at(world_age)
	map_position = Vector2.ZERO


## Time passing between two lives. The coasts move by exactly this much: a few years for an
## offspring cannot be seen, an evolutionary leap of millions can. May begin the next period.
## A home that is now under the sea moves to the nearest coast.
func wind_forward(years: float) -> void:
	var old_region := region_seed()
	world_age = maxf(world_age - years / 1_000_000.0, LAST_AGE)
	period = GlobeConfig.period_at(world_age)
	if start_point != Vector2.INF:
		var globe := GlobeMap.new(GlobeConfig.load_by_id(period), world_seed, world_age)
		var home := globe.nearest_land(start_point)
		if home != start_point:
			flooded_home = start_point
			start_point = home
	if region_seed() != old_region:
		# Other country: nothing remembered about the old map holds there.
		map_position = Vector2.ZERO
		cleared_encounters.clear()
		fled_encounter_index = -1


## The seed of the regional map: each part of the globe grows its own country.
func region_seed() -> int:
	if start_point == Vector2.INF:
		return world_seed
	return hash([world_seed, period, floori(start_point.x / 6.0), floori(start_point.y / 6.0)])


## The map calls this as the party walks into a marker, before going to the tactical scene.
func begin_encounter(
	index: int, encounter_id: StringName, arena: StringName = &""
) -> void:
	pending_encounter_index = index
	pending_encounter_id = encounter_id
	pending_arena = arena
	EventBus.encounter_started.emit(index)


## The tactical scene calls this once, before leaving. A won encounter is cleared from the
## map; one the party fled stays and is remembered in [member fled_encounter_index].
func record_encounter(result: EncounterResult) -> void:
	last_encounter = result
	var index := pending_encounter_index
	pending_encounter_index = -1
	pending_encounter_id = &""
	if index >= 0:
		if result.outcome == EncounterResult.Outcome.WON:
			if not cleared_encounters.has(index):
				cleared_encounters.append(index)
		elif result.outcome == EncounterResult.Outcome.FLED:
			fled_encounter_index = index
	EventBus.encounter_ended.emit(result)


func party_size() -> int:
	return species.pack_size if species != null else 1


func age_days() -> int:
	return day - 1


## True once the whole natural lifespan has been lived: the goal of every life, and its end.
func has_reached_old_age() -> bool:
	return species != null and age_days() >= species.lifespan_days


func advance_time(hours: float) -> void:
	hour += hours
	while hour >= HOURS_PER_DAY:
		hour -= HOURS_PER_DAY
		day += 1
		EventBus.day_passed.emit(day)
