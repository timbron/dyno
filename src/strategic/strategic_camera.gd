class_name StrategicCamera
extends Camera3D
## High angled camera over the strategic map. The wheel zooms between the whole valley and
## the party, tilting lower as it comes closer. Movement keys look around; the next travel
## order brings it back to the party.

@export var nearest: float = 14.0
@export var furthest: float = 105.0
@export var near_pitch: float = 34.0
@export var far_pitch: float = 64.0
@export var zoom_factor: float = 1.15
@export var smoothing: float = 7.0
@export var pan_speed: float = 0.9

var limit: float = 100.0

var _goal_distance: float = 42.0
var _distance: float = 42.0
var _focus: Vector3 = Vector3.ZERO
var _party: Vector3 = Vector3.ZERO
var _look_offset: Vector3 = Vector3.ZERO


## Downward tilt in degrees for a camera [param away] units from its focus.
func pitch_for(away: float) -> float:
	var t := inverse_lerp(nearest, furthest, clampf(away, nearest, furthest))
	return lerpf(near_pitch, far_pitch, sqrt(t))


func follow(party: Vector3, at_once: bool = false) -> void:
	_party = party
	if at_once:
		_focus = party
		_place()


func recentre() -> void:
	_look_offset = Vector3.ZERO


func zoom_to(away: float, at_once: bool = false) -> void:
	_goal_distance = clampf(away, nearest, furthest)
	if at_once:
		_distance = _goal_distance
		_place()


func zoom_distance() -> float:
	return _goal_distance


func _process(delta: float) -> void:
	var pan := Input.get_vector(&"move_left", &"move_right", &"move_forward", &"move_back")
	_look_offset += Vector3(pan.x, 0.0, pan.y) * _distance * pan_speed * delta
	var aim := _party + _look_offset
	aim.x = clampf(aim.x, -limit, limit)
	aim.z = clampf(aim.z, -limit, limit)
	_look_offset = aim - _party
	var ease := 1.0 - exp(-smoothing * delta)
	_focus = _focus.lerp(aim, ease)
	_distance = lerpf(_distance, _goal_distance, ease)
	_place()


func _unhandled_input(event: InputEvent) -> void:
	var button := event as InputEventMouseButton
	if button == null or not button.pressed:
		return
	if button.button_index == MOUSE_BUTTON_WHEEL_UP:
		zoom_to(_goal_distance / zoom_factor)
	elif button.button_index == MOUSE_BUTTON_WHEEL_DOWN:
		zoom_to(_goal_distance * zoom_factor)


func _place() -> void:
	var pitch := deg_to_rad(pitch_for(_distance))
	position = _focus + Vector3(0.0, sin(pitch), cos(pitch)) * _distance
	rotation = Vector3(-pitch, 0.0, 0.0)
