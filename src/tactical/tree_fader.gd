class_name TreeFader
extends Node
## Dissolves trees that stand between the camera and a living dinosaur, so the player can
## always see the fight. A low stump stays to mark the trunk, and so do the shadow and the
## collision. Runs while paused, because the player looks around while planning.

const FADE_PARAMETER: StringName = &"fade"
## Just under stump_height in plant_common.gdshaderinc, where the shader cuts the trunk.
const STUMP_TOP: float = 0.43
const CUT_WOOD: Color = Color(0.47, 0.38, 0.28)

## How far a hiding tree dissolves: 0 solid, 1 gone but for its stump. Values between leave
## a visible dot pattern on screen.
@export_range(0.0, 1.0) var strongest_fade: float = 1.0
## Fade change per second.
@export var fade_speed: float = 4.0
## Dinosaurs further than this from the camera do not dissolve trees.
@export var reveal_distance: float = 45.0
## Seconds between line-of-sight checks; fading itself is smooth every frame.
@export var check_interval: float = 0.1

var _trees: Array[FadingTree] = []
var _until_check: float = 0.0


class FadingTree:
	var root: Node3D
	var group: PlantGroup
	var meshes: Array[GeometryInstance3D] = []
	var cap: MeshInstance3D
	var fade: float = 0.0
	var goal: float = 0.0


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS


## Starts watching a tree. Call once it is in the scene tree, in its final place.
func add_tree(root: Node3D, group: PlantGroup) -> void:
	var tree := FadingTree.new()
	tree.root = root
	tree.group = group
	for node in root.find_children("*", "GeometryInstance3D", true, false):
		tree.meshes.append(node as GeometryInstance3D)
	tree.cap = _make_cap(group, root.scale.x)
	root.add_child(tree.cap)
	_trees.append(tree)


func tree_count() -> int:
	return _trees.size()


## Current fade of a watched tree, 0 for one that is not watched.
func fade_of(root: Node3D) -> float:
	for tree in _trees:
		if tree.root == root:
			return tree.fade
	return 0.0


## True when a tree standing at [param base] blocks the view from [param eye] to a body of
## [param body_radius] around [param target]. [param size] is the scale of the tree.
static func hides(
	eye: Vector3,
	target: Vector3,
	body_radius: float,
	base: Vector3,
	size: float,
	group: PlantGroup
) -> bool:
	var crown_start := base + Vector3.UP * group.crown_base * size
	var top := base + Vector3.UP * group.height * size
	if _gap(eye, target, base, crown_start) < group.trunk_radius * size + body_radius:
		return true
	return _gap(eye, target, crown_start, top) < group.crown_radius * size + body_radius


static func _gap(a: Vector3, b: Vector3, c: Vector3, d: Vector3) -> float:
	var ends := Geometry3D.get_closest_points_between_segments(a, b, c, d)
	return ends[0].distance_to(ends[1])


## The flat face of the cut: the trunk model is a hollow tube. Hidden inside a solid tree.
func _make_cap(group: PlantGroup, size: float) -> MeshInstance3D:
	var disc := CylinderMesh.new()
	disc.top_radius = group.trunk_radius
	disc.bottom_radius = group.trunk_radius
	disc.height = 0.02
	var material := StandardMaterial3D.new()
	material.albedo_color = CUT_WOOD
	material.roughness = 1.0
	var cap := MeshInstance3D.new()
	cap.name = "StumpCap"
	cap.mesh = disc
	cap.material_override = material
	cap.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	cap.position.y = STUMP_TOP / size
	cap.visible = false
	return cap


func _process(delta: float) -> void:
	_until_check -= delta
	if _until_check <= 0.0:
		_until_check = check_interval
		_find_hiding_trees()
	for tree in _trees:
		if is_equal_approx(tree.fade, tree.goal):
			continue
		tree.fade = move_toward(tree.fade, tree.goal, fade_speed * delta)
		for mesh in tree.meshes:
			mesh.set_instance_shader_parameter(FADE_PARAMETER, tree.fade)
		tree.cap.visible = tree.fade > 0.0


func _find_hiding_trees() -> void:
	var camera := get_viewport().get_camera_3d()
	if camera == null:
		return
	var eye := camera.global_position
	var seen: Array[Dino] = []
	for node in get_tree().get_nodes_in_group(Dino.GROUP):
		var dino := node as Dino
		if dino == null or dino.is_dead():
			continue
		var near := eye.distance_to(dino.global_position) <= reveal_distance
		if near and camera.is_position_in_frustum(dino.global_position):
			seen.append(dino)
	for tree in _trees:
		tree.goal = 0.0
		for dino in seen:
			var radius := dino.body_radius()
			var middle := dino.global_position + Vector3.UP * radius
			var base := tree.root.global_position
			if hides(eye, middle, radius, base, tree.root.scale.x, tree.group):
				tree.goal = strongest_fade
				break
