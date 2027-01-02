class_name WorldConfig
extends Resource
## Recipe for a generated world. One .tres per period in data/world/, named after its id.
## Distances are map units; the party is about two units long.

const DIRECTORY: String = "res://data/world/"

@export var id: StringName = &"unknown"
## Half the side of the square map.
@export var half_size: float = 100.0
@export var travel_speed: float = 9.0
@export var hours_per_second: float = 2.0

@export_group("Land")
@export var open_ground: BiomeData
@export var forest: BiomeData
@export var riverbank: BiomeData
## Share of the noise range that becomes forest: 0 none, 1 everything.
@export_range(0.0, 1.0) var forest_share: float = 0.5
@export var hill_height: float = 7.0
@export var ridge_height: float = 15.0
@export var river_width: float = 5.0
## Distance from the middle of the river to the edge of the riverbank country.
@export var bank_reach: float = 9.0

@export_group("Encounters")
@export var site_count: int = 14
@export var site_spacing: float = 16.0
## Nothing waits this close to where a life begins.
@export var safe_radius: float = 18.0


static func load_by_id(config_id: StringName) -> WorldConfig:
	var path := "%s%s.tres" % [DIRECTORY, config_id]
	if config_id == &"" or not ResourceLoader.exists(path):
		return null
	return load(path) as WorldConfig
