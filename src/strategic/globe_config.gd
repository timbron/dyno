class_name GlobeConfig
extends Resource
## The whole Earth of one period: its real coastlines and climate belts. One .tres per period in
## data/world/globes/, named after its id.

const DIRECTORY: String = "res://data/world/globes/"
const COAST: String = "res://assets/world/coast/%d.png"
## Oldest first.
const PERIODS: Array[StringName] = [&"triassic", &"jurassic", &"cretaceous"]
## Ages with a coastline frame, oldest first. The source has no others in this span.
const FRAMES: Array[int] = [
	220, 205, 200, 195, 185, 180, 170, 165, 160, 155, 150,
	140, 135, 130, 125, 120, 105, 95, 90, 85, 80,
]

@export var id: StringName = &"unknown"
## Age in million years at which a life started in this period begins; one of FRAMES.
@export var age: int = 220
## The next period begins at this age.
@export var ends_at: float = 201.0
@export var period_name: String = ""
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


## The coastline frame of an age, made by tools/make_globe_mask.py.
static func coast_at(million_years: int) -> Image:
	return load(COAST % million_years) as Image


## The frames either side of an age, as (older, younger); the same one twice on a frame.
static func frames_around(million_years: float) -> Vector2i:
	var older := FRAMES[0]
	for frame in FRAMES:
		if frame <= million_years:
			return Vector2i(frame if frame == million_years else older, frame)
		older = frame
	return Vector2i(older, older)


## The period an age falls in; the last one has no end.
static func period_at(million_years: float) -> StringName:
	for period in PERIODS:
		if million_years > load_by_id(period).ends_at:
			return period
	return PERIODS.back()


static func load_by_id(config_id: StringName) -> GlobeConfig:
	var path := "%s%s.tres" % [DIRECTORY, config_id]
	if config_id == &"" or not ResourceLoader.exists(path):
		return null
	return load(path) as GlobeConfig
