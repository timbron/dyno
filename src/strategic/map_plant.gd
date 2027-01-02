class_name MapPlant
extends Resource
## One kind of plant shown on the strategic map, as a miniature, in a BiomeData.

@export var scene: PackedScene
## Chance of a plant on each square map unit.
@export_range(0.0, 1.0) var density: float = 0.1
## The map is a miniature: a real-size plant would tower over it.
@export var scale_min: float = 0.07
@export var scale_max: float = 0.1
