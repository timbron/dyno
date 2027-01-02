# Architecture

This file is the contract between agents. Change it in the same commit as the code.

## Scene flow

```
main_menu  ->  species_select  ->  globe  ->  strategic_map  <->  tactical
(Control)       (Control)          (Node3D)     (Node3D)          (Node3D)

tactical (wiped out) or strategic_map (old age)  ->  next_life  ->  strategic_map (offspring) or globe (leap)
strategic_map  <->  globe (G, or wheel out past the furthest zoom)
```

`SceneRouter.go_to(path)` is the only way to change scene. `GameState` carries everything that
must survive the change.

## Autoloads (`src/core/`, load order)

| Name | Role | Public API |
| --- | --- | --- |
| `EventBus` | Global signals | see below |
| `InputSetup` | Registers input actions (`globe_view` = G) | `KEY_ACTIONS` |
| `GameState` | Run state | `species`, `genome`, `generation`, `day`, `hour`, `period`, `world_seed`, `map_position`, `start_point`, `world_age`, `seen_age`, `flooded_home`, `choose_start()`, `wind_forward(years)`, `begin_next_life(species, years)`, `has_time_for(years)`, `has_reached_old_age()`, `region_seed()`, `cleared_encounters`, `pending_encounter_index`, `pending_encounter_id`, `pending_arena`, `fled_encounter_index`, `last_encounter`, `begin_encounter()`, `record_encounter()`, `start_new_life()`, `party_size()`, `age_days()`, `advance_time()` |
| `TimeController` | Tactical pause | `is_paused`, `set_paused()` |
| `SceneRouter` | Scene changes | `go_to()`, path constants |

## Signals (`EventBus`)

| Signal | Emitted by | Payload |
| --- | --- | --- |
| `life_started` | GameState | none |
| `day_passed(day)` | GameState | new day number |
| `tactical_pause_changed(paused)` | TimeController | bool |
| `unit_selected(dino)` | SquadController | selected `Dino` |
| `squad_changed(members)` | SquadController (in `select()`, when the member list differs from the one last announced) | `Array[Node3D]`: the whole player squad as `Dino` nodes, in order, dead included |
| `dino_died(dino)` | Dino | the dead `Dino` |
| `pack_mode_changed(following)` | SquadController | bool: true = follow, false = hold |
| `encounter_started(index)` | GameState (`begin_encounter()`) | map marker index |
| `encounter_ended(result)` | GameState (`record_encounter()`) | the `EncounterResult` |
| `xp_gained(amount)` | reserved for progression | int |

## Classes

| Class | File | Notes |
| --- | --- | --- |
| `SpeciesData` (Resource) | `src/dino/species_data.gd` | One `.tres` per species in `data/species/`. `playable`, `temperament`, `flee_health_fraction`, `bite_cooldown`, `meat`, `model`, `model_scale`; `load_all()`, `load_playable()` |
| `LineageConfig` (Resource) | `src/progression/lineage_config.gd` | Years between two lives: `offspring_years`, `leap_years`. `data/progression/lineage.tres`; `load_default()` |
| `SpeciesCard` (PanelContainer) | `src/ui/species_card.gd` | One species to choose: `setup(species, action)`, signal `chosen(species)` |
| `Genome` (Resource) | `src/dino/genome.gd` | Heritable mutation ids, `inherit()` |
| `Dino` (CharacterBody3D) | `src/dino/dino.gd` | Body only: `move_intent`, `wants_sprint`, `commands`, `faction`, `take_damage(amount, attacker)`, `bite(target)`, `can_reach(target)`, `bite_ready()`, `is_dead()`, `health_fraction()`, `body_radius()`, `set_tint(color)`, `stage_for()`; local signals `damaged(amount, attacker)`, `died`, `bit(target, damage, zone)`; group `Dino.GROUP` |
| `DinoModel` (Node3D) | `src/dino/dino_model.gd` | Child of `Visual`, made by `Dino` when the species has a `model`. Plays its clips from velocity, bites, wounds and death: `current_clip()`, `set_tint(color)`, pure `gait()` |
| `TacticalCommand` | `src/tactical/tactical_command.gd` | `move_to()` and `attack()` work; `USE_ABILITY`, `WAIT` are stubs |
| `CombatMath` | `src/tactical/combat_math.gd` | Pure bite maths: `hit_zone()`, `bite_damage()`, `bite_reach()`, `in_reach()`, `in_bite_arc()` |
| `WildBrain` (Node) | `src/ai/wild_brain.gd` | Child of a wild `Dino`. States `IDLE`, `FLEE`, `ATTACK`; pure `decide()` |
| `AiProfile` (Resource) | `src/ai/ai_profile.gd` | Sight, safe, cornered and territory ranges, wander tuning. One `.tres` per temperament in `data/ai/` |
| `CommandQueue` | `src/tactical/command_queue.gd` | Per-dino FIFO; `remove_last()` drops the newest order |
| `OrderTargeting` | `src/tactical/order_targeting.gd` | Pure click-order maths: `ray_capsule_distance()`, `pick_radius()`, `pick_enemy()`, `command_destination()`, `path_points()` |
| `OrderPathPreview` (MeshInstance3D) | `src/tactical/order_path_preview.gd` | Ground ribbon and markers for the selected dino's queue; runs while paused |
| `EncounterData` (Resource) | `src/tactical/encounter_data.gd` | One `.tres` per encounter in `data/encounters/`, named after its `id`. `arena_radius`, `groups`; `load_by_id()`, `load_all()`, `body_count()` |
| `EncounterGroup` (Resource) | `src/tactical/encounter_group.gd` | Sub-resource of an encounter: `species`, `count` (0 = pack size), `distance`, `bearing_degrees`, `spread`; `body_count()`, `centre()`, `positions()` |
| `WorldConfig` (Resource) | `src/strategic/world_config.gd` | Recipe for a generated world: size, river, hills, three `BiomeData`, encounter sites. One `.tres` per period in `data/world/`; `load_by_id()` |
| `GlobeConfig` (Resource) | `src/strategic/globe_config.gd` | The whole Earth of a period: age, `GlobeBiome` belts, `GlobeLabel` names. One `.tres` per period in `data/world/globes/`; `PERIODS`, `period_at(age)`, `load_by_id()`, `FRAMES`, `frames_around(age)`, `coast_at(age)` (frames in `assets/world/coast/`). A period with no `WorldConfig` borrows the Triassic one |
| `GlobeBiome` (Resource) | `src/strategic/globe_biome.gd` | A climate belt: colour, latitude range, `coastal`, `east_of`, `playable` |
| `GlobeLabel` (Resource) | `src/strategic/globe_label.gd` | A name written on the globe |
| `GlobeMap` (RefCounted) | `src/strategic/globe_map.gd` | Pure globe data: `is_land()`, `biome_at()`, `climate_at()`, `belt_at()`, `nearest_land()`, `kilometres()`, `tint_image()`, `direction()`, `place_of()`, `pick()`. Places are (longitude, latitude) |
| `BiomeData` (Resource) | `src/strategic/biome_data.gd` | A kind of country: colour, `travel_factor`, `arena`, `encounters`, `plants`. In `data/world/biomes/` |
| `MapPlant` (Resource) | `src/strategic/map_plant.gd` | Sub-resource of a biome: `scene`, `density`, miniature scale |
| `WorldMap` (RefCounted) | `src/strategic/world_map.gd` | Pure generated world from a config and seed: `height_at()`, `biome_at()`, `river_distance()`, `sites`, `speed_at()`, `clamp_to_valley()`, `pick()` |
| `WorldView` (Node3D) | `src/strategic/world_view.gd` | Draws a `WorldMap`: `build(world)` |
| `MapToken` (Node3D) | `src/strategic/map_token.gd` | An animal on the map: `setup(species, color, title)`, `travel(at, moving)` |
| `StrategicCamera` (Camera3D) | `src/strategic/strategic_camera.gd` | `follow()`, `zoom_to()`, `recentre()`, `pitch_for()` |
| `ArenaFlora` (Resource) | `src/tactical/arena_flora.gd` | Ground colour, river and plants of a tactical arena. One `.tres` per kind of country in `data/arenas/`, named after its `id`. `plants`; `load_by_id()` |
| `PlantGroup` (Resource) | `src/tactical/plant_group.gd` | Sub-resource of a flora: `scene`, clump, spacing and scale ranges, `clearing`, fade sizes; `on_banks`; `layout(rng, half, clearings, water_x, water_width)` |
| `TreeFader` (Node) | `src/tactical/tree_fader.gd` | Dissolves trees that hide a living dino: `add_tree(root, group)`, `tree_count()`, `fade_of(root)`, pure `hides()`; runs while paused |
| `EncounterResult` | `src/tactical/encounter_result.gd` | `outcome` (`ONGOING`, `WON`, `FLED`, `DIED`), `survivors`, `wounds`, `lost`, `kills`, `escaped`, `meat`; pure `decide()` |
| `EncounterDirector` (Node) | `src/tactical/encounter_director.gd` | Referee: `squad`, `wild`, `leader`, `arena_radius`, `finish(outcome)`, `is_finished()`, `outside_arena()`; signal `finished(result)` |
| `Formation` | `src/tactical/formation.gd` | Pure wedge maths: `slot_offset()`, `slot_position()`, `spacing_for()` |
| `SquadController` | `src/tactical/squad_controller.gd` | Selection (living only), direct control, click orders, pack follow / hold: `pack_following`, `set_pack_following()`, `living()`, `order_move(point, append)`, `order_attack(target, append)`, `cancel_orders(last_only)` |
| `ThirdPersonCamera` | `src/camera/third_person_camera.gd` | `set_target()`; runs while paused |
| `Palette`, `JungleTheme` | `src/ui/` | Colours and Theme builder; HUD looks are theme type variations named by `JungleTheme` constants |
| `HudFormat` (RefCounted) | `src/ui/hud_format.gd` | Pure HUD text and state: `portrait_glyph()`, `member_look()`, `member_state()`, `pack_caption()`, `status_line()`, `order_labels()`, `is_attack_label()` |
| `SquadPortrait` (PanelContainer) | `src/ui/squad_portrait.gd`, `scenes/ui/squad_portrait.tscn` | One squad member's row in the HUD: `dino`, `setup(member, number)`, `refresh(selected)` |
| `OrderStrip` (PanelContainer) | `src/ui/order_strip.gd` | Selected dino's live orders as chips, shown while paused: `show_orders(dino)`, `chip_count()`, `MAX_CHIPS` |

## Death and corpses

A `Dino` at zero health emits `died` and `EventBus.dino_died` once, clears its commands and
ignores intent from then on. It stays in the scene as a corpse: group `Dino.CORPSE_GROUP`,
physics layer `Dino.LAYER_CORPSE` (2) instead of `Dino.LAYER_BODY` (1), so the living walk
through it. Controllers and AI must check `is_dead()` before driving or targeting a dino.

The collision capsule is built per dino from `Dino.BASE_RADIUS` / `BASE_HEIGHT` times
`SpeciesData.body_scale`; use `body_radius()` for reach and spacing maths.

## Combat

A bite lands when the target is within `CombatMath.bite_reach()` (both body radii plus a
margin) and inside the attacker's 100 degree frontal arc, and the attacker's
`SpeciesData.bite_cooldown` has run out. Damage is `bite_damage` times a zone multiplier
taken from where the attacker stands relative to the target's facing: front 1.0 (within
60 degrees), flank 1.25, rear 1.5 (120 degrees or more).

An `ATTACK` command makes the dino run at its target, turn to face it and bite until the
target is dead, then the queue moves on. Dinos with the same `faction` never threaten or
target each other; the player's squad is `Dino.FACTION_PLAYER`, everything else defaults to
`Dino.FACTION_WILD`.

## Encounters

Hand-off: the map calls `GameState.begin_encounter(index, id, arena)` and goes to the tactical
scene, which loads `data/encounters/<id>.tres` (falling back to `dryosaur_herd`). The squad
spawns at the arena centre facing -Z; each `EncounterGroup` is placed by distance and
bearing from there, every body gets a `WildBrain` and faction `Dino.FACTION_WILD`.

The `EncounterDirector` ends the encounter exactly once:

- **Won**: no living wild animal is left on the field. A wild animal that crosses
  `arena_radius` has escaped and is removed, so a herd that scatters also ends it.
- **Fled**: the selected dino crosses `arena_radius`, or the player presses
  `leave_encounter`. Followers over the edge do not count.
- **Died**: every squad member is dead.

The tactical scene passes the `EncounterResult` to `GameState.record_encounter()` before
it changes scene: at once on a retreat, after a few seconds on a win (back to the map) or
a wipe (to `next_life`, where the player goes on as offspring or leaps). A won encounter joins `cleared_encounters`; a fled one stays on
the map and is held in `fled_encounter_index` so it cannot trigger again until the party
has walked clear of its marker.

## Strategic world

`start_new_life()` draws a `world_seed`. `strategic_map.gd` builds a `WorldMap` from
`data/world/<period>.tres` and that seed each time it opens, so the same life always returns to the
same world and only the seed needs saving. `cleared_encounters` holds indices into `WorldMap.sites`.
Map positions are `Vector2` map units, x east and y south, with the start at the centre.

The valley is closed by a ridge the party cannot cross; the river can be waded. Sites take plain,
forest and riverbank in turn, so every world has fights in each.

## Arena plants

The tactical scene plants the `ArenaFlora` in `data/arenas/` from a fixed seed, so an arena is the
same every time. The map chooses it: `GameState.pending_arena` is the `arena` of the biome the
encounter stands in, falling back to `triassic_forest`. A river is shallow and only looks: animals
wade it at full speed. Conifer trunks
block movement and the camera arm; shrubs and horsetails are walk-through.

`TreeFader` checks the line from the camera to every living dino on screen within
`reveal_distance`. It sets the shader instance parameter `fade` on trees in the way; both plant
shaders dissolve by it, leaving a low stump and the shadow. A new tree needs that parameter and the fade sizes in
its `PlantGroup`.

## Orders

Every click order goes through `SquadController.order_move()` / `order_attack()` /
`cancel_orders()`; mouse input only decides which one to call. A left click on a living
dino of another faction orders an attack, anywhere else a move to that point on the ground;
with `queue_modifier` (Ctrl) held the order is appended, otherwise it replaces the queue.
A right click cancels the selected dino's orders (with Ctrl only the newest); a right drag
is a camera orbit and cancels nothing. Enemies are picked by ray against an upright capsule
wider than the collision shape (`OrderTargeting.pick_radius()`), not by a physics query, so
picking works the same while paused and is not blocked by trees.

`OrderPathPreview` draws the selected dino's queue: move legs in `Palette.BONE`, attack
legs in `Palette.CLAY`, following a live target and dropping an order whose target died.

## Wild AI

`WildBrain.decide()` picks the state from the species temperament: no threat in sight is
idle; cornered (threat on top of it and out of stamina) always fights; hurt (below
`flee_health_fraction`) flees; otherwise skittish flees, predator attacks, territorial
attacks only threats inside its territory radius. Being bitten alerts a brain at once.

## Pack follow

Unselected living members follow the selected dino in a wedge (`Formation`) while
`SquadController.pack_following` is true; F toggles follow / hold. A member given a click
order holds where the order ends until the pack is told to follow again or it is driven
directly. Dinos never treat each other as moving platforms (`platform_floor_layers = 0`).

## Input actions

`move_forward/back/left/right`, `sprint`, `tactical_pause`, `select_next`, `queue_modifier`,
`toggle_pack_follow` (F),
`leave_encounter`, `ability_1..4`. Add new ones in `src/core/input_setup.gd`.

## Pause model

`TimeController` sets `get_tree().paused`. Camera, HUD, TreeFader and SquadController process always, so
the player can look around and issue orders. Dinos, AI, physics-driven gameplay and the clock
stop. The strategic map does not use tactical pause: time there passes only while travelling.

## Layer ownership

| Path | Owner brief |
| --- | --- |
| `src/core/`, `project.godot`, `docs/ARCHITECTURE.md` | orchestrator |
| `src/strategic/`, `scenes/strategic/`, `data/world/` | 01 strategic |
| `src/dino/`, `scenes/dino/`, `data/species/` | 02 dino core |
| `src/tactical/`, `src/camera/`, `scenes/tactical/`, `data/encounters/`, `data/arenas/` | 03 tactical |
| `src/ai/`, `data/ai/` | 04 AI |
| `src/progression/`, `data/abilities/`, `data/mutations/` | 05 progression |
| `src/ui/`, `scenes/ui/` | 06 UI |
| `assets/` | 07 art and audio |
| `tests/`, `.github/`, export presets | 08 QA and build |

## Known gaps in the scaffold

- Strategic animals stand still until S-03, and a cleared map stays empty.
- Ground is the y = 0 plane; click orders intersect that plane, not terrain.
- No save/load or audio. Plants are real art, the ground is greybox, and every
  species uses the Coelophysis model as a stand-in until it has its own. Sides are told apart by a ground ring (bone: squad, amber: prey, clay: hunter).
- `EncounterResult` is recorded but nothing reads it yet: dead pack members and wounds
  are back at the next encounter (S-02), meat is not eaten (S-01), a wipe only returns
  to the main menu.
- Retreat has no chase check, and all wild animals share one faction, so a rival
  predator ignores prey in the same encounter.
- Only the selected dino takes click orders, and only its queue is previewed.
- Click-pick tuning (`PICK_RADIUS_SCALE`, `PICK_RADIUS_MARGIN`) is constants in
  `OrderTargeting`, not data.
- Combat tuning (arc, zone multipliers, reach margin) is constants in `CombatMath`,
  not data.
- Main menu "Continue" is disabled until save and load exist (C-01).
- UI screens were built without the "Dyno UI" design canvas; check them against it.
- HUD has no encounter objective panel (top right): the HUD has no source for the objective
  or the wild count.
- HUD portraits are letter tiles (species initial, member number); there is no art.
- HUD has no clickable controls: selection is Tab only, clicks reach the SquadController.
- Barlow fonts are not installed, so the HUD uses the default font and no letter tracking.
- `JungleTheme` Button focus stylebox uses a `Color(0, 0, 0, 0)` literal, which breaks the
  palette rule (pre-existing).
