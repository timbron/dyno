class_name LineageConfig
extends Resource
## How much time passes between two lives. One file: data/progression/lineage.tres.

const PATH: String = "res://data/progression/lineage.tres"

## Years until the offspring leads a life of its own.
@export var offspring_years: float = 20.0
## Years an evolutionary leap skips.
@export var leap_years: float = 10_000_000.0


static func load_default() -> LineageConfig:
	return load(PATH) as LineageConfig
