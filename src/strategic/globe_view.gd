extends Node3D
## The whole Earth: drag or movement keys turn it, the wheel zooms, a click chooses a place.
## A new life picks its period and start here. Later visits only look, and lead back to the
## regional map. Changing period plays the coastlines drifting from one age to the other.

const RADIUS: float = 10.0
const NEAREST: float = 15.0
const FURTHEST: float = 40.0
const ZOOM_FACTOR: float = 1.12
## Degrees turned per pixel dragged, at the furthest zoom.
const DRAG_SPEED: float = 0.28
const KEY_SPEED: float = 60.0
## A press that moves further than this many pixels turns the globe and picks nothing.
const CLICK_SLACK: float = 6.0
const MAX_TILT: float = 85.0
## Names turned further than this from the camera are hidden (cosine of the angle).
const LABEL_FACING: float = 0.55
## Million years that pass on screen each second while the coasts drift.
const DRIFT_SPEED: float = 14.0

var globe: GlobeMap
## The age on screen in million years; between two periods while the coasts drift.
var shown_age: float = 220.0
## The chosen place, Vector2.INF while there is none.
var selected: Vector2 = Vector2.INF

var _choosing: bool = true
## Longitude and latitude under the middle of the screen.
var _focus: Vector2
var _distance: float = 34.0
var _pressed_at: Vector2 = Vector2.INF
var _dragged: bool = false
var _marker: MeshInstance3D
var _labels: Array[Label3D] = []
var _material: ShaderMaterial
var _age_from: float
var _goal_age: float
var _tints: Dictionary = {}
var _frames: Vector2i = Vector2i.ZERO
var _title: Label
var _legend: VBoxContainer
var _period_buttons: Dictionary = {}
var _info: Label
var _button: Button

@onready var _camera: Camera3D = $Camera


func _ready() -> void:
	_choosing = GameState.start_point == Vector2.INF
	var period := GameState.period
	if _choosing:
		shown_age = GlobeConfig.load_by_id(period).age
	else:
		# Opens on the world as the player last saw it; the time since then plays below.
		shown_age = GameState.seen_age
		period = GlobeConfig.period_at(shown_age)
	globe = GlobeMap.new(GlobeConfig.load_by_id(period), GameState.world_seed, shown_age)
	_focus = Vector2(globe.config.start_longitude, globe.config.start_latitude)
	_age_from = shown_age
	_goal_age = shown_age
	_build_globe()
	_build_marker()
	_build_ui()
	_show_period_details()
	if not _choosing:
		_focus = GameState.start_point
		if GameState.seen_age != GameState.world_age:
			_button.text = "Begin your new life"
		_drift_to(GameState.period, GameState.world_age)
	_place_camera()


## Switches the globe to another period; the coasts drift there over a few seconds.
func show_period(period: StringName) -> void:
	if period == globe.config.id or is_drifting():
		return
	var age := float(GlobeConfig.load_by_id(period).age)
	if not _choosing and period == GameState.period:
		age = GameState.world_age
	_drift_to(period, age)


## Plays the time between the age on screen and [param age]: the more time, the longer it takes
## and the further the coasts move.
func _drift_to(period: StringName, age: float) -> void:
	if age == shown_age:
		return
	_set_tints(&"from")
	_age_from = shown_age
	_goal_age = age
	globe = GlobeMap.new(GlobeConfig.load_by_id(period), GameState.world_seed, age)
	_set_tints(&"to")
	_material.set_shader_parameter(&"tint_blend", 0.0)
	_marker.visible = false
	selected = Vector2.INF
	for button_id: StringName in _period_buttons:
		var choice := _period_buttons[button_id] as Button
		choice.set_pressed_no_signal(button_id == period)
		choice.disabled = true
	_legend.visible = false
	_info.text = "The continents are drifting..."
	if _choosing:
		_button.text = "Choose a place"
		_button.disabled = true
	for label in _labels:
		label.visible = false


func is_drifting() -> bool:
	return shown_age != _goal_age


## Moves the drift on by [param delta] seconds.
func drift(delta: float) -> void:
	if not is_drifting():
		return
	shown_age = move_toward(shown_age, _goal_age, DRIFT_SPEED * delta)
	_show_coast()
	var done := inverse_lerp(_age_from, _goal_age, shown_age)
	_material.set_shader_parameter(&"tint_blend", smoothstep(0.0, 1.0, done))
	_title.text = "%d million years ago" % roundi(shown_age)
	if not is_drifting():
		_show_period_details()


func select(place: Vector2) -> void:
	if is_drifting():
		return
	selected = place
	var biome := globe.biome_at(place)
	_info.text = "Open sea" if biome == null else biome.display_name
	_marker.visible = true
	_marker.position = GlobeMap.direction(place) * (RADIUS + 0.12)
	if _choosing:
		var ready := biome != null and biome.playable
		_button.disabled = not ready
		_button.text = "Start here" if ready else "No life can begin here yet"


func can_start() -> bool:
	if not _choosing or selected == Vector2.INF:
		return false
	var biome := globe.biome_at(selected)
	return biome != null and biome.playable


func _process(delta: float) -> void:
	drift(delta)
	var turn := Input.get_vector(&"move_left", &"move_right", &"move_forward", &"move_back")
	if turn != Vector2.ZERO:
		_turn(Vector2(turn.x, -turn.y) * KEY_SPEED * delta)


func _unhandled_input(event: InputEvent) -> void:
	var button := event as InputEventMouseButton
	var motion := event as InputEventMouseMotion
	if button != null:
		_mouse_button(button)
	elif motion != null and _pressed_at != Vector2.INF:
		_dragged = _dragged or motion.position.distance_to(_pressed_at) > CLICK_SLACK
		if _dragged:
			var speed := DRAG_SPEED * (_distance - RADIUS) / (FURTHEST - RADIUS)
			_turn(Vector2(-motion.relative.x, motion.relative.y) * speed)
	elif event.is_action_pressed(&"ui_cancel") or event.is_action_pressed(&"globe_view"):
		if not _choosing:
			SceneRouter.go_to(SceneRouter.STRATEGIC_MAP)
		elif event.is_action_pressed(&"ui_cancel"):
			SceneRouter.go_to(SceneRouter.SPECIES_SELECT)


func _mouse_button(button: InputEventMouseButton) -> void:
	if button.button_index == MOUSE_BUTTON_LEFT:
		if button.pressed:
			_pressed_at = button.position
			_dragged = false
			return
		if _pressed_at != Vector2.INF and not _dragged and _choosing:
			var from := _camera.project_ray_origin(button.position)
			var ray := _camera.project_ray_normal(button.position)
			var place := GlobeMap.pick(from, ray, RADIUS)
			if place != Vector2.INF:
				select(place)
		_pressed_at = Vector2.INF
	elif button.pressed and button.button_index == MOUSE_BUTTON_WHEEL_UP:
		# Zooming all the way in on your own country goes back down to it.
		if not _choosing and _distance <= NEAREST:
			SceneRouter.go_to(SceneRouter.STRATEGIC_MAP)
		_zoom(_distance / ZOOM_FACTOR)
	elif button.pressed and button.button_index == MOUSE_BUTTON_WHEEL_DOWN:
		_zoom(_distance * ZOOM_FACTOR)


func _turn(degrees: Vector2) -> void:
	_focus.x = wrapf(_focus.x + degrees.x, -180.0, 180.0)
	_focus.y = clampf(_focus.y + degrees.y, -MAX_TILT, MAX_TILT)
	_place_camera()


func _zoom(away: float) -> void:
	_distance = clampf(away, NEAREST, FURTHEST)
	_place_camera()


func _place_camera() -> void:
	_camera.position = GlobeMap.direction(_focus) * _distance
	_camera.look_at(Vector3.ZERO, Vector3.UP)
	var facing := GlobeMap.direction(_focus)
	for label in _labels:
		label.visible = label.position.normalized().dot(facing) > LABEL_FACING


func _on_button() -> void:
	if not _choosing:
		SceneRouter.go_to(SceneRouter.STRATEGIC_MAP)
	elif can_start():
		GameState.choose_start(selected, shown_age)
		SceneRouter.go_to(SceneRouter.STRATEGIC_MAP)


func _build_globe() -> void:
	var sphere := SphereMesh.new()
	sphere.radius = RADIUS
	sphere.height = RADIUS * 2.0
	sphere.radial_segments = 128
	sphere.rings = 64
	_material = ShaderMaterial.new()
	_material.shader = preload("res://src/strategic/globe.gdshader")
	_set_tints(&"from")
	_set_tints(&"to")
	_material.set_shader_parameter(&"ocean", globe.config.ocean_color)
	_material.set_shader_parameter(&"shelf", globe.config.shelf_color)
	_material.set_shader_parameter(&"choosing", 1.0 if _choosing else 0.0)
	_show_coast()
	var node := MeshInstance3D.new()
	node.name = "Earth"
	node.mesh = sphere
	node.material_override = _material
	add_child(node)


## Gives the shader the belt colours of the current globe, as the "from" or the "to" side.
func _set_tints(side: StringName) -> void:
	if not _tints.has(globe.config.id):
		_tints[globe.config.id] = [
			ImageTexture.create_from_image(globe.tint_image(false)),
			ImageTexture.create_from_image(globe.tint_image(true)),
		]
	_material.set_shader_parameter("tint_%s" % side, _tints[globe.config.id][0])
	_material.set_shader_parameter("shore_%s" % side, _tints[globe.config.id][1])


## Hands the shader the two coastline frames either side of the age on screen.
func _show_coast() -> void:
	var frames := GlobeConfig.frames_around(shown_age)
	if _frames != frames:
		_frames = frames
		for entry: Array in [[&"coast_from", frames.x], [&"coast_to", frames.y]]:
			var image := GlobeConfig.coast_at(entry[1])
			_material.set_shader_parameter(entry[0], ImageTexture.create_from_image(image))
	var blend := 0.0
	if frames.x != frames.y:
		blend = inverse_lerp(frames.x, frames.y, shown_age)
	_material.set_shader_parameter(&"coast_blend", blend)


## Title, belt key, names and marker of the period now on screen.
func _show_period_details() -> void:
	_set_tints(&"from")
	_material.set_shader_parameter(&"tint_blend", 0.0)
	_title.text = "%s  ·  %d million years ago" % [globe.config.period_name, roundi(shown_age)]
	if not _choosing and shown_age == GameState.world_age:
		GameState.seen_age = shown_age
	_legend.visible = true
	for choice: Button in _period_buttons.values():
		choice.disabled = false
	_build_legend()
	_build_labels()
	_place_camera()
	_info.text = "Drag to turn  ·  Wheel to zoom  ·  Click a place to begin"
	if not _choosing and globe.config.id == GameState.period:
		select(GameState.start_point)
		if shown_age == GameState.world_age:
			_tell_of_flood()
	elif not _choosing:
		_info.text = "How the world looks in another period"


## Once, after the sea has taken the old home.
func _tell_of_flood() -> void:
	if GameState.flooded_home == Vector2.INF:
		return
	var moved := GlobeMap.kilometres(GameState.flooded_home, GameState.start_point)
	_info.text = (
		"The sea has covered your old home. Your bloodline moved %d km to the nearest coast."
		% maxi(roundi(moved / 10.0) * 10, 10)
	)
	GameState.flooded_home = Vector2.INF


func _build_labels() -> void:
	for old in _labels:
		old.queue_free()
	_labels.clear()
	for entry in globe.config.labels:
		var label := Label3D.new()
		label.text = entry.text
		label.font_size = entry.size
		label.outline_size = 10
		label.pixel_size = 0.014
		label.modulate = Palette.BONE
		label.outline_modulate = Palette.CANOPY
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		# Names near the edge would sink into the globe; those behind it are hidden instead.
		label.no_depth_test = true
		var place := Vector2(entry.longitude, entry.latitude)
		label.position = GlobeMap.direction(place) * (RADIUS * 1.06)
		add_child(label)
		_labels.append(label)


func _on_period(period: StringName) -> void:
	# Pressing the period already shown must not leave its button up.
	(_period_buttons[period] as Button).set_pressed_no_signal(true)
	show_period(period)


func _build_legend() -> void:
	for old in _legend.get_children():
		_legend.remove_child(old)
		old.queue_free()
	var listed: Array[String] = []
	for biome in globe.config.biomes:
		if listed.has(biome.display_name):
			continue
		listed.append(biome.display_name)
		var row := HBoxContainer.new()
		row.add_theme_constant_override(&"separation", 8)
		var swatch := ColorRect.new()
		swatch.color = biome.color
		swatch.custom_minimum_size = Vector2(14.0, 14.0)
		swatch.size_flags_vertical = Control.SIZE_SHRINK_CENTER
		row.add_child(swatch)
		var note := "  (playable)" if biome.playable else ""
		var tone := Palette.BONE if biome.playable else Palette.LICHEN
		row.add_child(JungleTheme.label(biome.display_name + note, tone, 13))
		_legend.add_child(row)


func _build_marker() -> void:
	var dot := SphereMesh.new()
	dot.radius = 0.16
	dot.height = 0.32
	var material := StandardMaterial3D.new()
	material.albedo_color = Palette.AMBER
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_marker = MeshInstance3D.new()
	_marker.name = "Marker"
	_marker.mesh = dot
	_marker.material_override = material
	_marker.visible = false
	add_child(_marker)


func _build_ui() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.theme = JungleTheme.build()
	layer.add_child(root)

	var legend := PanelContainer.new()
	root.add_child(legend)
	var column := VBoxContainer.new()
	legend.add_child(column)
	var periods := HBoxContainer.new()
	column.add_child(periods)
	for period in GlobeConfig.PERIODS:
		var choice := Button.new()
		choice.text = GlobeConfig.load_by_id(period).period_name
		choice.toggle_mode = true
		choice.button_pressed = period == globe.config.id
		choice.pressed.connect(_on_period.bind(period))
		periods.add_child(choice)
		_period_buttons[period] = choice
	_title = JungleTheme.label("", Palette.BONE, 22)
	column.add_child(_title)
	_legend = VBoxContainer.new()
	column.add_child(_legend)
	legend.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT, Control.PRESET_MODE_MINSIZE, 24)

	var bar := PanelContainer.new()
	root.add_child(bar)
	var line := HBoxContainer.new()
	line.alignment = BoxContainer.ALIGNMENT_CENTER
	line.add_theme_constant_override(&"separation", 16)
	bar.add_child(line)
	_info = JungleTheme.label(
		"Drag to turn  ·  Wheel to zoom  ·  Click a place to begin", Palette.BONE, 14
	)
	line.add_child(_info)
	_button = Button.new()
	_button.text = "Choose a place" if _choosing else "Back to the map"
	_button.disabled = _choosing
	_button.pressed.connect(_on_button)
	line.add_child(_button)
	bar.grow_horizontal = Control.GROW_DIRECTION_BOTH
	bar.grow_vertical = Control.GROW_DIRECTION_BEGIN
	bar.set_anchors_and_offsets_preset(Control.PRESET_CENTER_BOTTOM, Control.PRESET_MODE_MINSIZE, 24)

	var credit := JungleTheme.label(globe.config.credit, Palette.LICHEN, 11)
	root.add_child(credit)
	credit.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	credit.grow_vertical = Control.GROW_DIRECTION_BEGIN
	credit.set_anchors_and_offsets_preset(
		Control.PRESET_BOTTOM_RIGHT, Control.PRESET_MODE_MINSIZE, 6
	)
