extends Node
## Scene flow (autoload "SceneRouter"): main menu, species select, globe,
## then strategic map <-> tactical.

const MAIN_MENU: String = "res://scenes/ui/main_menu.tscn"
const SPECIES_SELECT: String = "res://scenes/ui/species_select.tscn"
const STRATEGIC_MAP: String = "res://scenes/strategic/strategic_map.tscn"
const GLOBE: String = "res://scenes/strategic/globe.tscn"
const NEXT_LIFE: String = "res://scenes/ui/next_life.tscn"
const TACTICAL: String = "res://scenes/tactical/tactical.tscn"


func go_to(scene_path: String) -> void:
	TimeController.set_paused(false)
	get_tree().change_scene_to_file.call_deferred(scene_path)
