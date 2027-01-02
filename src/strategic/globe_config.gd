class_name GlobeConfig
extends Resource
## The whole Earth of one period: its real coastlines and climate belts. One .tres per period in
## data/world/globes/, named after its id.

const DIRECTORY: String = "res://data/world/globes/"

@export var id: StringName = &"unknown"
@export var title: String = ""
## Equirectangular mask made by tools/make_globe_mask.py: R land, G shelf, B coast.
@export_file("*.png") var mask_path: String = ""
@export var credit: String = ""
## How far the belt borders wander, in degrees of latitude; new each run.
@export var border_wander: float = 8.0
@export var biomes: Array[GlobeBiome] = []
@export var labels: Array[GlobeLabel] = []
@export var ocean_color: Color = Color(0.07, 0.16, 0.22)
@export var shelf_color: Color = Color(0.19, 0.36, 0.40)
## Where the camera looks when a life is about to begin.
@export var start_latitude: float = 10.0
@export var start_longitude: float = -40.0


static func load_by_id(config_id: StringName) -> GlobeConfig:
	var path := "%s%s.tres" % [DIRECTORY, config_id]
	if config_id == &"" or not ResourceLoader.exists(path):
		return null
	return load(path) as GlobeConfig
