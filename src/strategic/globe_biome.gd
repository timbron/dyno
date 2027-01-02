class_name GlobeBiome
extends Resource
## One climate belt on the globe. A place belongs to the first belt in the GlobeConfig whose
## rules it meets.

@export var id: StringName = &"unknown"
@export var display_name: String = "Unknown"
@export var color: Color = Color(0.5, 0.4, 0.3)
## Only playable country has a regional map, so only there can a life begin.
@export var playable: bool = false
@export_range(-90.0, 90.0) var south: float = -90.0
@export_range(-90.0, 90.0) var north: float = 90.0
## Only land near the sea.
@export var coastal: bool = false
## Only land east of this longitude.
@export_range(-180.0, 180.0) var east_of: float = -180.0
