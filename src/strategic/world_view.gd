class_name WorldView
extends Node3D
## Draws a WorldMap: land, river and miniature plants. Built once per visit to the map.

enum CropRange { NEAR, NEAR_SHADOW, FAR }

const TERRAIN_SHADER: Shader = preload("res://src/strategic/terrain.gdshader")
## Map units between two vertices of the land.
const CELL: float = 1.0
## Plants are drawn in square chunks, so those off screen cost nothing.
const CHUNK: float = 20.0
## Chunks nearer than this to the camera use the middle detail level, the rest the far one.
const NEAR_DETAIL: float = 27.0
const SEED_OFFSET: int = 77
## Kept clear of plants, so a waiting animal can be seen.
const SITE_CLEARING: float = 2.2

var _world: WorldMap


func build(world: WorldMap) -> void:
	_world = world
	_build_land()
	_build_water()
	_build_plants()


func _build_land() -> void:
	var half := _world.config.half_size
	var side := int(half * 2.0 / CELL) + 1
	var vertices := PackedVector3Array()
	var colors := PackedColorArray()
	vertices.resize(side * side)
	colors.resize(side * side)
	for row in side:
		for column in side:
			var at := Vector2(column * CELL - half, row * CELL - half)
			var i := row * side + column
			vertices[i] = Vector3(at.x, _world.height_at(at), at.y)
			colors[i] = _world.ground_color_at(at)
	var normals := PackedVector3Array()
	normals.resize(side * side)
	var indices := PackedInt32Array()
	for row in side:
		for column in side:
			var i := row * side + column
			var west := vertices[i - 1 if column > 0 else i].y
			var east := vertices[i + 1 if column < side - 1 else i].y
			var north := vertices[i - side if row > 0 else i].y
			var south := vertices[i + side if row < side - 1 else i].y
			normals[i] = Vector3(west - east, 2.0 * CELL, north - south).normalized()
			if row < side - 1 and column < side - 1:
				indices.append_array([i, i + 1, i + side, i + 1, i + side + 1, i + side])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_INDEX] = indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	var material := ShaderMaterial.new()
	material.shader = TERRAIN_SHADER
	var land := MeshInstance3D.new()
	land.name = "Land"
	land.mesh = mesh
	land.material_override = material
	add_child(land)


func _build_water() -> void:
	var plane := PlaneMesh.new()
	plane.size = Vector2.ONE * _world.config.half_size * 2.0
	var material := StandardMaterial3D.new()
	material.albedo_color = Color(0.13, 0.21, 0.20)
	material.roughness = 0.15
	var water := MeshInstance3D.new()
	water.name = "Water"
	water.mesh = plane
	water.material_override = material
	water.position.y = WorldMap.WATER_LEVEL
	add_child(water)


func _build_plants() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = _world.world_seed + SEED_OFFSET
	var half := _world.config.half_size
	var chunks := ceili(half * 2.0 / CHUNK)
	for row in chunks:
		for column in chunks:
			var corner := Vector2(column * CHUNK - half, row * CHUNK - half)
			_build_chunk(rng, corner)


func _build_chunk(rng: RandomNumberGenerator, corner: Vector2) -> void:
	var middle := corner + Vector2.ONE * CHUNK * 0.5
	var origin := Vector3(middle.x, 0.0, middle.y)
	var crops: Dictionary = {}
	for row in int(CHUNK):
		for column in int(CHUNK):
			var at := corner + Vector2(column + rng.randf(), row + rng.randf())
			var roll := rng.randf()
			var size := rng.randf()
			var turn := Basis(Vector3.UP, rng.randf() * TAU)
			if not _can_grow(at):
				continue
			for plant in _world.biome_at(at).plants:
				roll -= plant.density
				if roll > 0.0:
					continue
				size = lerpf(plant.scale_min, plant.scale_max, size)
				var spot := Vector3(at.x, _world.height_at(at) - 0.03, at.y) - origin
				if not crops.has(plant):
					crops[plant] = [] as Array[Transform3D]
				crops[plant].append(Transform3D(turn.scaled(Vector3.ONE * size), spot))
				break
	for plant: MapPlant in crops:
		_add_crop(plant, crops[plant], origin)


func _can_grow(at: Vector2) -> bool:
	var half := _world.config.half_size
	if absf(at.x) >= half or absf(at.y) >= half:
		return false
	if _world.river_distance(at) < _world.config.river_width * 0.62 or at.length() < 2.0:
		return false
	for site in _world.sites:
		if site.at.distance_to(at) < SITE_CLEARING:
			return false
	return true


func _add_crop(plant: MapPlant, places: Array[Transform3D], origin: Vector3) -> void:
	var model := plant.scene.instantiate()
	var levels: Array[MeshInstance3D] = []
	for child in model.get_children():
		if child is MeshInstance3D:
			levels.append(child as MeshInstance3D)
	# The full-detail level is never needed at this size. Up close the far level still casts
	# the shadow: nobody sees the difference, and shadows are most of the cost.
	var far_level := levels[levels.size() - 1]
	_add_crop_level(plant, levels[levels.size() - 2], places, origin, CropRange.NEAR)
	_add_crop_level(plant, far_level, places, origin, CropRange.NEAR_SHADOW)
	_add_crop_level(plant, far_level, places, origin, CropRange.FAR)
	model.free()


func _add_crop_level(
	plant: MapPlant,
	level: MeshInstance3D,
	places: Array[Transform3D],
	origin: Vector3,
	band: CropRange
) -> void:
	var crop := MultiMesh.new()
	crop.transform_format = MultiMesh.TRANSFORM_3D
	crop.mesh = _miniature(level, plant)
	crop.instance_count = places.size()
	for i in places.size():
		crop.set_instance_transform(i, places[i])
	var node := MultiMeshInstance3D.new()
	node.multimesh = crop
	node.position = origin
	# One box for both levels, so they always swap at the same camera distance.
	node.custom_aabb = AABB(
		Vector3(-CHUNK * 0.5, -2.0, -CHUNK * 0.5), Vector3(CHUNK, 26.0, CHUNK)
	)
	if band == CropRange.FAR:
		node.visibility_range_begin = NEAR_DETAIL
	else:
		node.visibility_range_end = NEAR_DETAIL
	if band == CropRange.NEAR:
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	elif band == CropRange.NEAR_SHADOW:
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
	add_child(node)


## The plant's mesh with its own materials, their wind shrunk to the size of the map.
func _miniature(level: MeshInstance3D, plant: MapPlant) -> Mesh:
	var mesh := level.mesh.duplicate() as Mesh
	for i in mesh.get_surface_count():
		var material := level.get_surface_override_material(i).duplicate() as ShaderMaterial
		var wind: Variant = material.get_shader_parameter(&"wind_strength")
		var strength := float(wind) if wind != null else 0.6
		material.set_shader_parameter(&"wind_strength", strength * plant.scale_max)
		mesh.surface_set_material(i, material)
	return mesh
