class_name GlobeLabel
extends Resource
## A name written on the globe.

@export var text: String = ""
@export_range(-90.0, 90.0) var latitude: float = 0.0
@export_range(-180.0, 180.0) var longitude: float = 0.0
@export var size: int = 48
