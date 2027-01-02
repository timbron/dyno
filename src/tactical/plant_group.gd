class_name PlantGroup
extends Resource
## One kind of plant in an ArenaFlora: which scene, how many and how they stand together.
## Plants grow in clumps; a clump size of 1 scatters them singly.

@export var scene: PackedScene
@export_range(0, 500) var clumps: int = 10
@export_range(1, 20) var clump_min: int = 1
@export_range(1, 20) var clump_max: int = 1
## Metres from the middle of a clump to its outermost plant.
@export var clump_radius: float = 0.0
## Metres kept free between plants of this kind.
@export var spacing: float = 1.0
## Metres kept free around the squad and every wild animal's starting place.
@export var clearing: float = 5.0
## Grows only along the water of the arena.
@export var on_banks: bool = false
@export var scale_min: float = 0.8
@export var scale_max: float = 1.1

@export_group("Fade")
## Fades when it stands between the camera and a dinosaur. The sizes below are metres at
## scale 1 and describe a thin trunk with a wide crown on top.
@export var fades: bool = false
@export var height: float = 10.0
@export var crown_base: float = 4.0
@export var crown_radius: float = 3.0
@export var trunk_radius: float = 0.5


## Places every plant of this kind inside a square reaching [param half] metres from the
## centre. The same [param rng] state gives the same arena. A plant that finds no room is
## left out, so the result can be shorter than asked. [param water_x] and [param water_width]
## describe a river running north to south that nothing grows in.
func layout(
	rng: RandomNumberGenerator,
	half: float,
	clearings: Array[Vector3],
	water_x: float = 0.0,
	water_width: float = 0.0
) -> Array[Transform3D]:
	var placed: Array[Transform3D] = []
	for i in clumps:
		var middle := Vector3(rng.randf_range(-half, half), 0.0, rng.randf_range(-half, half))
		if on_banks:
			var side := -1.0 if middle.x < 0.0 else 1.0
			middle.x = water_x + side * (water_width * 0.5 + absf(middle.x) / half * clump_radius)
		for j in rng.randi_range(clump_min, maxi(clump_min, clump_max)):
			# Every number is drawn before the spot is judged, so moving one clearing does
			# not reshuffle the rest of the arena.
			var reach := clump_radius * sqrt(rng.randf())
			var spot := middle + Vector3.RIGHT.rotated(Vector3.UP, rng.randf() * TAU) * reach
			var turn := Basis(Vector3.UP, rng.randf() * TAU)
			var size := rng.randf_range(scale_min, scale_max)
			if absf(spot.x) > half or absf(spot.z) > half or not _has_room(spot, clearings, placed):
				continue
			if absf(spot.x - water_x) < water_width * 0.5:
				continue
			placed.append(Transform3D(turn.scaled(Vector3.ONE * size), spot))
	return placed


func _has_room(spot: Vector3, clearings: Array[Vector3], placed: Array[Transform3D]) -> bool:
	for centre in clearings:
		if spot.distance_to(centre) < clearing:
			return false
	for other in placed:
		if spot.distance_to(other.origin) < spacing:
			return false
	return true
