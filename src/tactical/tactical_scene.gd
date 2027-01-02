extends Node3D
## Root of an encounter. Builds the arena and its plants, spawns the player's squad from
## GameState and the wild animals from the pending EncounterData, wires selection to the
## camera and sends the EncounterResult back through GameState when the director calls
## the encounter over. Backspace retreats.

const DINO_SCENE: PackedScene = preload("res://scenes/dino/dino.tscn")
const FALLBACK_SPECIES_PATH: String = "res://data/species/raptor.tres"
const FALLBACK_ENCOUNTER: StringName = &"dryosaur_herd"
## Ground beyond the arena edge, so an animal that crosses it does not fall off the world.
const GROUND_MARGIN: float = 14.0
const FALLBACK_FLORA: StringName = &"triassic_forest"
const FLORA_SEED: int = 1977
const EDGE_POSTS: int = 60
## Seconds the field stays up after a win or a wipe before the scene changes.
const END_DELAY: float = 3.0
const SQUAD_TINT: Color = Palette.BONE
const PREY_TINT: Color = Palette.AMBER
const HUNTER_TINT: Color = Palette.CLAY

var _encounter: EncounterData
var _ground: ArenaFlora

@onready var _camera: ThirdPersonCamera = $CameraRig
@onready var _squad: SquadController = $Squad
@onready var _director: EncounterDirector = $Director
@onready var _flora: Node3D = $Flora
@onready var _tree_fader: TreeFader = $TreeFader


func _ready() -> void:
	_encounter = EncounterData.load_by_id(GameState.pending_encounter_id)
	if _encounter == null:
		_encounter = EncounterData.load_by_id(FALLBACK_ENCOUNTER)
	_ground = ArenaFlora.load_by_id(GameState.pending_arena)
	if _ground == null:
		_ground = ArenaFlora.load_by_id(FALLBACK_FLORA)
	_build_environment()
	_build_ground()
	_plant_flora()
	_mark_edge()
	_spawn_squad()
	_spawn_wild()
	_director.arena_radius = _encounter.arena_radius
	_director.finished.connect(_on_encounter_finished)
	EventBus.unit_selected.connect(_on_unit_selected)
	_squad.select(0)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed(&"leave_encounter"):
		_director.finish(EncounterResult.Outcome.FLED)


func _on_unit_selected(dino: Node3D) -> void:
	_camera.set_target(dino)


## Results go to GameState before the scene changes. A retreat leaves at once; a win or a
## wipe leaves the field up for a moment so the player sees how it ended.
func _on_encounter_finished(result: EncounterResult) -> void:
	GameState.record_encounter(result)
	if result.outcome == EncounterResult.Outcome.FLED:
		SceneRouter.go_to(SceneRouter.STRATEGIC_MAP)
		return
	var next := SceneRouter.STRATEGIC_MAP
	if result.outcome == EncounterResult.Outcome.DIED:
		next = SceneRouter.MAIN_MENU
	# Connected to this node, so the timer does nothing if the scene is gone by then.
	get_tree().create_timer(END_DELAY).timeout.connect(_leave.bind(next))


func _leave(scene_path: String) -> void:
	SceneRouter.go_to(scene_path)


func _spawn_squad() -> void:
	var species: SpeciesData = GameState.species
	if species == null:
		species = load(FALLBACK_SPECIES_PATH) as SpeciesData
	for i in species.pack_size:
		var dino := DINO_SCENE.instantiate() as Dino
		var label := species.display_name
		if species.pack_size > 1:
			label = "%s %d" % [species.display_name, i + 1]
		dino.setup(species, label)
		dino.faction = Dino.FACTION_PLAYER
		dino.position = Vector3((i - (species.pack_size - 1) * 0.5) * 3.0, 0.5, 0.0)
		add_child(dino)
		dino.set_tint(SQUAD_TINT)
		_squad.members.append(dino)
		_director.squad.append(dino)


func _spawn_wild() -> void:
	for group in _encounter.groups:
		if group.species == null:
			continue
		var spots := group.positions()
		var predator := group.species.temperament != SpeciesData.Temperament.SKITTISH
		for i in spots.size():
			var dino := DINO_SCENE.instantiate() as Dino
			dino.setup(group.species, "%s %d" % [group.species.display_name, i + 1])
			dino.position = spots[i] + Vector3.UP * 0.5
			dino.rotation.y = i * EncounterGroup.GOLDEN_ANGLE
			var brain := WildBrain.new()
			brain.name = "Brain"
			dino.add_child(brain)
			add_child(dino)
			dino.set_tint(HUNTER_TINT if predator else PREY_TINT)
			_director.wild.append(dino)


func _build_environment() -> void:
	var environment := Environment.new()
	environment.background_mode = Environment.BG_COLOR
	environment.background_color = Color(0.47, 0.54, 0.44)
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.ambient_light_color = Color(0.55, 0.62, 0.5)
	environment.ambient_light_energy = 0.6
	environment.fog_enabled = true
	environment.fog_light_color = Color(0.47, 0.54, 0.44)
	environment.fog_density = 0.012
	var world_environment := WorldEnvironment.new()
	world_environment.environment = environment
	add_child(world_environment)


func _build_ground() -> void:
	var side := (_encounter.arena_radius + GROUND_MARGIN) * 2.0
	var size := Vector3(side, 1.0, side)
	var shape := BoxShape3D.new()
	shape.size = size
	var mesh := BoxMesh.new()
	mesh.size = size
	_add_static_body(Vector3(0.0, -0.5, 0.0), shape, mesh, _ground.ground_color)
	if _ground.water_width > 0.0:
		_build_water(side)


## A shallow river to the squad's right. It is only looks: animals wade through it.
func _build_water(length: float) -> void:
	var plane := PlaneMesh.new()
	plane.size = Vector2(_ground.water_width, length)
	var material := StandardMaterial3D.new()
	material.albedo_color = Color(0.13, 0.21, 0.20)
	material.roughness = 0.15
	var water := MeshInstance3D.new()
	water.name = "Water"
	water.mesh = plane
	water.material_override = material
	water.position = Vector3(_ground.water_offset, 0.02, 0.0)
	add_child(water)


## Plants the arena: the same every time. Trees go to the fader, which
## dissolves the ones that hide a dinosaur.
func _plant_flora() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = FLORA_SEED
	var half := _encounter.arena_radius + GROUND_MARGIN - 4.0
	var clearings: Array[Vector3] = [Vector3.ZERO]
	for group in _encounter.groups:
		clearings.append_array(group.positions())
	for group in _ground.plants:
		var places := group.layout(
			rng, half, clearings, _ground.water_offset, _ground.water_width
		)
		for place in places:
			var plant := group.scene.instantiate() as Node3D
			plant.transform = place
			_flora.add_child(plant)
			if group.fades:
				_tree_fader.add_tree(plant, group)


## A ring of low posts on the arena edge: crossing it is a retreat (or an escape).
func _mark_edge() -> void:
	var mesh := CylinderMesh.new()
	mesh.top_radius = 0.12
	mesh.bottom_radius = 0.12
	mesh.height = 1.2
	var material := StandardMaterial3D.new()
	material.albedo_color = Color(0.87, 0.84, 0.76)
	material.roughness = 1.0
	for i in EDGE_POSTS:
		var angle := TAU * i / EDGE_POSTS
		var post := MeshInstance3D.new()
		post.mesh = mesh
		post.material_override = material
		post.position = Vector3(cos(angle), 0.0, sin(angle)) * _encounter.arena_radius
		post.position.y = mesh.height * 0.5
		add_child(post)


func _add_static_body(at: Vector3, shape: Shape3D, mesh: Mesh, color: Color) -> void:
	var body := StaticBody3D.new()
	body.position = at
	var collision := CollisionShape3D.new()
	collision.shape = shape
	body.add_child(collision)
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	material.roughness = 1.0
	var mesh_instance := MeshInstance3D.new()
	mesh_instance.mesh = mesh
	mesh_instance.material_override = material
	body.add_child(mesh_instance)
	add_child(body)
