class_name SpeciesCard
extends PanelContainer
## One species to choose: what it is, its stats and a button.

signal chosen(species: SpeciesData)

const CARD_WIDTH: float = 360.0

var button: Button


func setup(species: SpeciesData, action: String) -> void:
	custom_minimum_size = Vector2(CARD_WIDTH, 0.0)
	var box := VBoxContainer.new()
	box.add_theme_constant_override(&"separation", 10)
	add_child(box)

	box.add_child(JungleTheme.label(species.display_name, Palette.BONE, 24))
	var kind := "SOLO HUNTER"
	if species.is_pack():
		kind = "PACK OF %d" % species.pack_size
	box.add_child(JungleTheme.label(kind, Palette.AMBER, 12))

	var description := JungleTheme.label(species.description, Palette.LICHEN, 14)
	description.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	description.custom_minimum_size = Vector2(CARD_WIDTH - 40.0, 90.0)
	box.add_child(description)

	box.add_child(_stat_row("HEALTH", species.max_health, 320.0, Palette.CLAY))
	box.add_child(_stat_row("STAMINA", species.max_stamina, 140.0, Palette.RIVER))
	box.add_child(_stat_row("SPEED", species.move_speed, 9.0, Palette.FERN))
	box.add_child(_stat_row("BITE", species.bite_damage, 60.0, Palette.AMBER))
	box.add_child(
		JungleTheme.label("Lifespan %d days" % species.lifespan_days, Palette.LICHEN, 12)
	)

	button = Button.new()
	button.text = action
	button.pressed.connect(chosen.emit.bind(species))
	box.add_child(button)


## A labelled bar with the number written out, so the stat never reads by colour alone.
func _stat_row(title: String, value: float, scale_max: float, fill: Color) -> HBoxContainer:
	var row := HBoxContainer.new()
	row.add_theme_constant_override(&"separation", 8)
	var name_label := JungleTheme.label(title, Palette.LICHEN, 12)
	name_label.custom_minimum_size = Vector2(70.0, 0.0)
	row.add_child(name_label)
	var bar := ProgressBar.new()
	bar.show_percentage = false
	bar.max_value = scale_max
	bar.value = value
	bar.custom_minimum_size = Vector2(0.0, 12.0)
	bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	bar.size_flags_vertical = Control.SIZE_SHRINK_CENTER
	bar.add_theme_stylebox_override(&"fill", JungleTheme.flat_box(fill, fill, 0, 2))
	row.add_child(bar)
	var number := JungleTheme.label(String.num(value, 1).trim_suffix(".0"), Palette.BONE, 12)
	number.custom_minimum_size = Vector2(36.0, 0.0)
	number.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	row.add_child(number)
	return row
