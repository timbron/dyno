extends Control
## Choose the species (pack or solo hunter) for this lineage. Lists every playable
## species in data/species/. Esc or Back returns to the main menu.

var _first_button: Button


func _ready() -> void:
	theme = JungleTheme.build()

	var background := ColorRect.new()
	background.color = Palette.CANOPY
	background.set_anchors_preset(Control.PRESET_FULL_RECT)
	background.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(background)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	add_child(center)

	var column := VBoxContainer.new()
	column.add_theme_constant_override(&"separation", 28)
	center.add_child(column)

	var title := JungleTheme.label("CHOOSE YOUR LINEAGE", Palette.BONE, 34)
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	column.add_child(title)

	var cards := HBoxContainer.new()
	cards.alignment = BoxContainer.ALIGNMENT_CENTER
	cards.add_theme_constant_override(&"separation", 24)
	column.add_child(cards)
	for species in SpeciesData.load_playable():
		var card := SpeciesCard.new()
		card.setup(species, "Begin life")
		card.chosen.connect(_on_species_chosen)
		cards.add_child(card)
		if _first_button == null:
			_first_button = card.button

	var back := Button.new()
	back.text = "Back"
	back.size_flags_horizontal = Control.SIZE_SHRINK_CENTER
	back.custom_minimum_size = Vector2(160.0, 0.0)
	back.pressed.connect(_go_back)
	column.add_child(back)

	if _first_button != null:
		_first_button.grab_focus()
	else:
		back.grab_focus()


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed(&"ui_cancel"):
		_go_back()


func _go_back() -> void:
	SceneRouter.go_to(SceneRouter.MAIN_MENU)


func _on_species_chosen(species: SpeciesData) -> void:
	GameState.start_new_life(species)
	SceneRouter.go_to(SceneRouter.GLOBE)
