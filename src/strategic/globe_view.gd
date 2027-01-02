extends Node3D
## The whole Earth: drag or movement keys turn it, the wheel zooms, a click chooses a place.
## A new life picks its start here. Later visits only look, and lead back to the regional map.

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

var globe: GlobeMap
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
var _info: Label
var _button: Button

@onready var _camera: Camera3D = $Camera


func _ready() -> void:
	globe = GlobeMap.new(GlobeConfig.load_by_id(GameState.period), GameState.world_seed)
	_choosing = GameState.start_point == Vector2.INF
	_focus = Vector2(globe.config.start_longitude, globe.config.start_latitude)
	_build_globe()
	_build_labels()
	_build_marker()
	_build_ui()
	if not _choosing:
		_focus = GameState.start_point
		select(GameState.start_point)
	_place_camera()


func select(place: Vector2) -> void:
	selected = place
	var biome := globe.biome_at(place)
	var where := "Open sea" if biome == null else biome.display_name
	_info.text = "%s  ·  %s" % [where, GlobeMap.describe(place)]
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
		GameState.choose_start(selected)
		SceneRouter.go_to(SceneRouter.STRATEGIC_MAP)


func _build_globe() -> void:
	var sphere := SphereMesh.new()
	sphere.radius = RADIUS
	sphere.height = RADIUS * 2.0
	sphere.radial_segments = 128
	sphere.rings = 64
	var material := ShaderMaterial.new()
	material.shader = preload("res://src/strategic/globe.gdshader")
	material.set_shader_parameter(&"mask", ImageTexture.create_from_image(globe.mask))
	material.set_shader_parameter(&"tint", ImageTexture.create_from_image(globe.tint_image()))
	material.set_shader_parameter(&"ocean", globe.config.ocean_color)
	material.set_shader_parameter(&"shelf", globe.config.shelf_color)
	material.set_shader_parameter(&"choosing", 1.0 if _choosing else 0.0)
	var node := MeshInstance3D.new()
	node.name = "Earth"
	node.mesh = sphere
	node.material_override = material
	add_child(node)


func _build_labels() -> void:
	for entry in globe.config.labels:
		var label := Label3D.new()
		label.text = entry.text
		label.font_size = entry.size
		label.outline_size = 10
		label.pixel_size = 0.014
		label.modulate = Palette.BONE
		label.outline_modulate = Palette.CANOPY
		label.billboard = BaseMaterial3D.BILLBOARD_ENABLED
		var place := Vector2(entry.longitude, entry.latitude)
		label.position = GlobeMap.direction(place) * (RADIUS * 1.06)
		add_child(label)
		_labels.append(label)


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
	var rows := VBoxContainer.new()
	legend.add_child(rows)
	rows.add_child(JungleTheme.label(globe.config.title, Palette.BONE, 22))
	for biome in globe.config.biomes:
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
		rows.add_child(row)
	legend.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT, Control.PRESET_MODE_MINSIZE, 24)

	var bar := PanelContainer.new()
	root.add_child(bar)
	var line := HBoxContainer.new()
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
