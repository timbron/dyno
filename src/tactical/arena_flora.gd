class_name ArenaFlora
extends Resource
## The plants that grow in a tactical arena. One .tres per period in data/arenas/, named
## after its id.

const DIRECTORY: String = "res://data/arenas/"

@export var id: StringName = &"unknown"
@export var plants: Array[PlantGroup] = []


## The flora stored as data/arenas/<id>.tres, or null when there is none.
static func load_by_id(flora_id: StringName) -> ArenaFlora:
	var path := "%s%s.tres" % [DIRECTORY, flora_id]
	if flora_id == &"" or not ResourceLoader.exists(path):
		return null
	return load(path) as ArenaFlora
