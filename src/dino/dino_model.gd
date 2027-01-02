class_name DinoModel
extends Node3D
## Shows a species' 3D model on a Dino and picks its animation from what the body does.
## It only watches: nothing in the game waits for an animation.
##
## The model scene needs an AnimationPlayer with the clips idle, walk, run, bite, hit and
## death, plus walk_speed and run_speed metadata: metres per second at scale 1.

const STANDING_SPEED: float = 0.25
const BLEND: float = 0.15
const MAX_PLAYBACK: float = 2.6
## Side ring: its radius in body radii and the width of its line in metres.
const RING_REACH: float = 1.9
const RING_WIDTH: float = 0.09

var _dino: Dino
var _player: AnimationPlayer
var _ring: MeshInstance3D
var _walk_speed: float = 1.0
var _run_speed: float = 4.0


## The looping clip and its playback speed for a body moving at [param speed], so that the
## feet keep pace with the ground. Speeds are metres per second.
static func gait(speed: float, walk_speed: float, run_speed: float) -> Dictionary:
	if speed < STANDING_SPEED:
		return {"clip": &"idle", "playback": 1.0}
	# Halfway by ratio: both clips are equally stretched there.
	var running := speed > sqrt(walk_speed * run_speed)
	var pace := run_speed if running else walk_speed
	return {
		"clip": &"run" if running else &"walk",
		"playback": clampf(speed / pace, 0.3, MAX_PLAYBACK),
	}


## Call before adding it under the Dino's Visual node.
func setup(dino: Dino) -> void:
	_dino = dino
	var model := dino.species.model.instantiate() as Node3D
	scale = Vector3.ONE * dino.species.model_scale
	add_child(model)
	var size := dino.species.model_scale * dino.species.body_scale
	_walk_speed = float(model.get_meta(&"walk_speed", 1.0)) * size
	_run_speed = float(model.get_meta(&"run_speed", 4.0)) * size
	_player = model.get_node("AnimationPlayer") as AnimationPlayer
	_ring = MeshInstance3D.new()
	_ring.name = "SideRing"
	_ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	# Sized in metres and flat on the ground, whatever the scale of the animal.
	_ring.scale = Vector3(1.0, 0.25, 1.0) / size
	_ring.position.y = 0.04 / size
	add_child(_ring)
	dino.bit.connect(_on_bit)
	dino.damaged.connect(_on_damaged)
	dino.died.connect(_on_died)


func _ready() -> void:
	_player.play(&"idle")
	# A herd must not breathe in step.
	_player.seek(randf() * _player.current_animation_length, true)


func current_clip() -> StringName:
	return _player.current_animation


## Marks the side with a ring on the ground. The skin keeps its own colours.
func set_tint(color: Color) -> void:
	var ring := TorusMesh.new()
	ring.outer_radius = _dino.body_radius() * RING_REACH
	ring.inner_radius = ring.outer_radius - RING_WIDTH
	ring.rings = 40
	ring.ring_segments = 4
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_ring.mesh = ring
	_ring.material_override = material


func _process(_delta: float) -> void:
	if _dino.is_dead() or _in_one_shot():
		return
	var step := gait(_ground_speed(), _walk_speed, _run_speed)
	_player.play(step["clip"], BLEND, step["playback"])


func _ground_speed() -> float:
	return Vector2(_dino.velocity.x, _dino.velocity.z).length()


func _in_one_shot() -> bool:
	return _player.current_animation in [&"bite", &"hit"]


func _on_bit(_target: Dino, _damage: float, _zone: int) -> void:
	_restart(&"bite")


## A flinch never cuts a bite short, and a running animal does not stop to flinch.
func _on_damaged(_amount: float, _attacker: Dino) -> void:
	if _dino.health > 0.0 and not _in_one_shot() and _ground_speed() < _walk_speed:
		_restart(&"hit")


func _on_died() -> void:
	_ring.hide()
	_restart(&"death")


func _restart(clip: StringName) -> void:
	_player.stop(true)
	_player.play(clip, BLEND)
