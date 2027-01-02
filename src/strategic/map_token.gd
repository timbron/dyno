class_name MapToken
extends Node3D
## An animal on the strategic map: the player's party or something waiting at a site.
## Stands for the whole group. A ring and a name stay visible through trees.

const LENGTH_SCALE: float = 0.95
const BLEND: float = 0.2

var _player: AnimationPlayer


func setup(species: SpeciesData, color: Color, title: String = "") -> void:
	var size := LENGTH_SCALE * clampf(sqrt(species.body_scale / 0.8), 0.85, 1.6)
	if species.model != null:
		var model := species.model.instantiate() as Node3D
		model.scale = Vector3.ONE * size
		add_child(model)
		_player = model.get_node_or_null("AnimationPlayer") as AnimationPlayer
	_add_ring(color, size)
	if title != "":
		_add_title(title, size)


func _ready() -> void:
	if _player != null:
		_player.play(&"idle")
		_player.seek(randf() * _player.current_animation_length, true)


## Moves to [param at] on the ground and animates the way there.
func travel(at: Vector3, moving: bool) -> void:
	var step := at - position
	if moving and Vector2(step.x, step.z).length() > 0.001:
		rotation.y = lerp_angle(rotation.y, atan2(-step.x, -step.z), 0.2)
	position = at
	if _player != null:
		_player.play(&"run" if moving else &"idle", BLEND)


func _add_ring(color: Color, size: float) -> void:
	var torus := TorusMesh.new()
	torus.outer_radius = 1.25 * size
	torus.inner_radius = torus.outer_radius - 0.12
	torus.ring_segments = 4
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.no_depth_test = true
	material.render_priority = 1
	var ring := MeshInstance3D.new()
	ring.mesh = torus
	ring.material_override = material
	ring.scale.y = 0.2
	ring.position.y = 0.12
	ring.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(ring)


func _add_title(title: String, size: float) -> void:
	var label := Label3D.new()
	label.text = title
	label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
	label.fixed_size = true
	label.no_depth_test = true
	label.render_priority = 3
	label.outline_render_priority = 2
	label.pixel_size = 0.0011
	label.font_size = 22
	label.outline_size = 8
	label.modulate = Palette.BONE
	label.outline_modulate = Palette.CANOPY
	label.position.y = 2.3 * size
	add_child(label)
