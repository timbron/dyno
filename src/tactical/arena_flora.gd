class_name ArenaFlora
extends Resource
## The ground a tactical encounter is fought on and the plants that grow there. One .tres per
## kind of country in data/arenas/, named after its id.

const DIRECTORY: String = "res://data/arenas/"

@export var id: StringName = &"unknown"
@export var ground_color: Color = Color(0.23, 0.29, 0.2)
## Width in metres of a shallow river across the arena; 0 for none. It can be waded.
@export var water_width: float = 0.0
## Distance from the squad's starting place to the middle of that river.
@export var water_offset: float = 20.0
@export var plants: Array[PlantGroup] = []


## The flora stored as data/arenas/<id>.tres, or null when there is none.
static func load_by_id(flora_id: StringName) -> ArenaFlora:
	var path := "%s%s.tres" % [DIRECTORY, flora_id]
	if flora_id == &"" or not ResourceLoader.exists(path):
		return null
	return load(path) as ArenaFlora
