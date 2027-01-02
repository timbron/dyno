extends Node3D
## Strategic map (Battle Brothers style) over a generated 3D world: click to travel, time
## passes only while moving, walking up to a waiting animal starts a tactical encounter in
## the kind of country it stands in.

const ENCOUNTER_RADIUS: float = 2.6
const PATH_SPACING: float = 1.4
const PATH_DOTS: int = 200

var world: WorldMap

var _destination: Vector2
var _status: Label
## True once the camera is fully zoomed out, so the next notch leaves for the globe.
var _zoomed_out: bool = false
var _party: MapToken
var _dots: MultiMesh

@onready var _view: WorldView = $View
@onready var _camera: StrategicCamera = $Camera


func _ready() -> void:
	var config := WorldConfig.load_by_id(GameState.period)
	if config == null:
		# Later periods have no regional recipe yet and borrow the Triassic one.
		config = WorldConfig.load_by_id(GlobeConfig.PERIODS[0])
	world = WorldMap.new(config, GameState.region_seed())
	_view.build(world)
	_destination = GameState.map_position
	_place_tokens()
	_build_path()
	_build_status()
	_camera.limit = world.config.half_size * WorldMap.RIDGE_START
	_camera.follow(world.on_ground(GameState.map_position), true)


## Sets where the party walks to; places beyond the ridge become the nearest one inside.
func travel_to(at: Vector2) -> void:
	_destination = world.clamp_to_valley(at)
	_camera.recentre()
	_draw_path()


func _unhandled_input(event: InputEvent) -> void:
	var click := event as InputEventMouseButton
	var wheel_out := click != null and click.pressed
	wheel_out = wheel_out and click.button_index == MOUSE_BUTTON_WHEEL_DOWN
	if event.is_action_pressed(&"globe_view") or (wheel_out and _zoomed_out):
		SceneRouter.go_to(SceneRouter.GLOBE)
		return
	if click == null or not click.pressed or click.button_index != MOUSE_BUTTON_LEFT:
		return
	var from := _camera.project_ray_origin(click.position)
	var at := world.pick(from, _camera.project_ray_normal(click.position))
	if at != Vector2.INF:
		travel_to(at)


func _process(delta: float) -> void:
	var here := GameState.map_position
	var moving := here.distance_to(_destination) > 0.05
	if moving:
		here = here.move_toward(_destination, world.speed_at(here) * delta)
		GameState.map_position = here
		GameState.advance_time(world.config.hours_per_second * delta)
		if GameState.has_reached_old_age():
			SceneRouter.go_to(SceneRouter.NEXT_LIFE)
			set_process(false)
			return
		_draw_path()
		_check_encounters()
	_party.travel(world.on_ground(here), moving)
	_camera.follow(_party.position)
	_zoomed_out = _camera.zoom_distance() >= _camera.furthest - 0.01
	_status.text = "%s  ·  Day %d of %d  ·  %02d:00  ·  %s  ·  Click to travel  ·  G for globe" % [
		_species().display_name, GameState.day, _species().lifespan_days,
		int(GameState.hour),
		world.biome_at(here).display_name,
	]


func _check_encounters() -> void:
	for i in world.sites.size():
		if GameState.cleared_encounters.has(i):
			continue
		var site := world.sites[i]
		var inside := GameState.map_position.distance_to(site.at) <= ENCOUNTER_RADIUS
		if i == GameState.fled_encounter_index:
			# The party just retreated from this one: it triggers again only after it
			# has walked clear of the marker.
			if not inside:
				GameState.fled_encounter_index = -1
			continue
		if inside:
			GameState.begin_encounter(i, site.encounter_id, site.biome.arena)
			SceneRouter.go_to(SceneRouter.TACTICAL)
			set_process(false)
			return


func _species() -> SpeciesData:
	if GameState.species != null:
		return GameState.species
	return load("res://data/species/raptor.tres") as SpeciesData


func _place_tokens() -> void:
	_party = MapToken.new()
	_party.setup(_species(), Palette.BONE)
	_party.position = world.on_ground(GameState.map_position)
	add_child(_party)
	for i in world.sites.size():
		if GameState.cleared_encounters.has(i):
			continue
		var site := world.sites[i]
		var encounter := EncounterData.load_by_id(site.encounter_id)
		var token := MapToken.new()
		var lead := _lead_species(encounter)
		var gentle := lead.temperament == SpeciesData.Temperament.SKITTISH
		token.setup(lead, Palette.AMBER if gentle else Palette.CLAY, encounter.display_name)
		token.position = world.on_ground(site.at)
		token.rotation.y = i * EncounterGroup.GOLDEN_ANGLE
		add_child(token)


## The most dangerous animal of an encounter stands for all of it.
func _lead_species(encounter: EncounterData) -> SpeciesData:
	var lead := encounter.groups[0].species
	for group in encounter.groups:
		if group.species.body_scale > lead.body_scale:
			lead = group.species
	return lead


func _build_path() -> void:
	var dot := CylinderMesh.new()
	dot.top_radius = 0.16
	dot.bottom_radius = 0.16
	dot.height = 0.04
	dot.radial_segments = 8
	var material := StandardMaterial3D.new()
	material.albedo_color = Palette.BONE
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.no_depth_test = true
	_dots = MultiMesh.new()
	_dots.transform_format = MultiMesh.TRANSFORM_3D
	_dots.mesh = dot
	_dots.instance_count = PATH_DOTS
	_dots.visible_instance_count = 0
	var node := MultiMeshInstance3D.new()
	node.name = "Path"
	node.multimesh = _dots
	node.material_override = material
	node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(node)


## Dots from the destination back to the party, so they vanish under its feet.
func _draw_path() -> void:
	var back := GameState.map_position - _destination
	var count := mini(int(back.length() / PATH_SPACING), PATH_DOTS)
	var step := back.normalized() * PATH_SPACING
	for i in count:
		var at := world.on_ground(_destination + step * i) + Vector3.UP * 0.15
		_dots.set_instance_transform(i, Transform3D(Basis.IDENTITY, at))
	_dots.visible_instance_count = count


func _build_status() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	var root := Control.new()
	root.set_anchors_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	root.theme = JungleTheme.build()
	layer.add_child(root)
	var panel := PanelContainer.new()
	panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_status = JungleTheme.label("", Palette.BONE, 14)
	panel.add_child(_status)
	root.add_child(panel)
	panel.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT, Control.PRESET_MODE_MINSIZE, 24)
