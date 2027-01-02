extends Control
## After a death, in a fight or of old age, the player chooses how the bloodline goes on: as
## offspring a few years later, or after an evolutionary leap as another species. The leap leads
## to the globe, which plays the time that passes; offspring go straight back to the map.

const CARD_WIDTH: float = 360.0

var _config: LineageConfig
var _choice: Control
var _species: Control
var _offspring_button: Button
var _leap_button: Button
var _first_species: Button


func _ready() -> void:
	theme = JungleTheme.build()
	_config = LineageConfig.load_default()
	var background := ColorRect.new()
	background.color = Palette.CANOPY
	background.set_anchors_preset(Control.PRESET_FULL_RECT)
	background.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(background)
	_choice = _build_choice()
	_species = _build_species()
	show_species(false)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed(&"ui_cancel") and _species.visible:
		show_species(false)


## Switches between the choice and the list of species to leap to.
func show_species(shown: bool) -> void:
	_species.visible = shown
	_choice.visible = not shown
	var focus := _first_species if shown else _offspring_button
	if focus != null:
		focus.grab_focus()


func choose_offspring() -> void:
	GameState.begin_next_life(GameState.species, _config.offspring_years)
	# Only if the sea reached the home in those few years is there something to see.
	var flooded := GameState.flooded_home != Vector2.INF
	SceneRouter.go_to(SceneRouter.GLOBE if flooded else SceneRouter.STRATEGIC_MAP)


func choose_leap(species: SpeciesData) -> void:
	GameState.begin_next_life(species, _config.leap_years)
	SceneRouter.go_to(SceneRouter.GLOBE)


func _build_choice() -> Control:
	var old := GameState.has_reached_old_age()
	var column := _build_page("A LONG LIFE, LIVED TO THE END" if old else "YOUR LIFE HAS ENDED")
	var ending := "died of old age after %d days" if old else "lived %d days"
	var life := JungleTheme.label(
		("Generation %d  ·  " + ending) % [GameState.generation, GameState.age_days()],
		Palette.LICHEN, 14
	)
	life.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	column.add_child(life)
	var cards := HBoxContainer.new()
	cards.alignment = BoxContainer.ALIGNMENT_CENTER
	cards.add_theme_constant_override(&"separation", 24)
	column.add_child(cards)

	_offspring_button = Button.new()
	_offspring_button.text = "Live on as offspring"
	_offspring_button.pressed.connect(choose_offspring)
	cards.add_child(_build_card(
		"Offspring", "%s LATER" % HudFormat.years(_config.offspring_years).to_upper(),
		"Your young have grown up. Stay the same species, in the country you know.",
		_offspring_button
	))

	var possible := GameState.has_time_for(_config.leap_years)
	_leap_button = Button.new()
	_leap_button.text = "Choose a species"
	_leap_button.disabled = not possible
	_leap_button.pressed.connect(show_species.bind(true))
	var leap := "Become another species. Continents will have moved and the climate changed."
	if not possible:
		leap = "Too late for a leap: the time of the dinosaurs is running out."
	cards.add_child(_build_card(
		"Evolutionary leap", "%s LATER" % HudFormat.years(_config.leap_years).to_upper(),
		leap, _leap_button
	))

	var leave := Button.new()
	leave.text = "End this bloodline"
	leave.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	leave.pressed.connect(SceneRouter.go_to.bind(SceneRouter.MAIN_MENU))
	column.add_child(leave)
	return column.get_parent()


func _build_species() -> Control:
	var column := _build_page("WHAT WILL YOU BECOME?")
	var cards := HBoxContainer.new()
	cards.alignment = BoxContainer.ALIGNMENT_CENTER
	cards.add_theme_constant_override(&"separation", 24)
	column.add_child(cards)
	for species in SpeciesData.load_playable():
		var card := SpeciesCard.new()
		card.setup(species, "Leap")
		card.chosen.connect(choose_leap)
		cards.add_child(card)
		if _first_species == null:
			_first_species = card.button
	var back := Button.new()
	back.text = "Back"
	back.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	back.custom_minimum_size = Vector2(160.0, 0.0)
	back.pressed.connect(show_species.bind(false))
	column.add_child(back)
	return column.get_parent()


## A centred column with a title; its parent is the page to show or hide.
func _build_page(title_text: String) -> VBoxContainer:
	var page := CenterContainer.new()
	page.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(page)
	var column := VBoxContainer.new()
	column.add_theme_constant_override(&"separation", 28)
	page.add_child(column)
	var title := JungleTheme.label(title_text, Palette.BONE, 34)
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	column.add_child(title)
	return column


func _build_card(
	title: String, caption: String, text: String, button: Button
) -> PanelContainer:
	var card := PanelContainer.new()
	card.custom_minimum_size = Vector2(CARD_WIDTH, 0.0)
	var box := VBoxContainer.new()
	box.add_theme_constant_override(&"separation", 10)
	card.add_child(box)
	box.add_child(JungleTheme.label(title, Palette.BONE, 24))
	box.add_child(JungleTheme.label(caption, Palette.AMBER, 12))
	var body := JungleTheme.label(text, Palette.LICHEN, 14)
	body.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	body.custom_minimum_size = Vector2(CARD_WIDTH - 40.0, 80.0)
	box.add_child(body)
	box.add_child(button)
	return card
