class_name BiomeData
extends Resource
## One kind of country on the strategic map: how it looks, how fast it is to cross, what
## lives there and which arena a fight there takes place in.

@export var id: StringName = &"unknown"
@export var display_name: String = "Unknown"
@export var ground_color: Color = Color(0.3, 0.26, 0.18)
## Travel speed here compared with open ground.
@export var travel_factor: float = 1.0
## The data/arenas/<id>.tres used for encounters here.
@export var arena: StringName = &""
## data/encounters/<id>.tres that can turn up here, all equally likely.
@export var encounters: Array[StringName] = []
@export var plants: Array[MapPlant] = []
