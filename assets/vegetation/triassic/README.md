# Triassic plants

Period 1 vegetation. Built by script in Blender 5.3; checked in Godot 4.7.2 (Forward+).

## Use

Drop a `.tscn` into a scene. Do not place the `.glb` directly: it has no textures, no switch
distances and no wind.

| Scene | Plant | Size | Switches at | Collision |
| --- | --- | --- | --- | --- |
| `tri_conifer.tscn` | Araucarioxylon-type conifer | 28 m | 65 m, 120 m | Trunk only |
| `tri_horsetail.tscn` | Giant horsetail, *Equisetites arenaceus* | up to 4 m | 26 m, 85 m | None: walk-through cover |
| `tri_shrub.tscn` | Shrub, *Laurozamites powellii* | about 1.5 m | 28 m, 80 m | None: walk-through cover |
| `tri_fern.tscn` | Ground fern patch, *Cladophlebis* type | about 0.7 m high, 2 m wide | 20 m, 70 m | None |
| `tri_dicroidium.tscn` | *Dicroidium* seed-fern tree | about 24 m | 60 m, 115 m | Trunk only |

- Vary scale 0.7 to 1.1 and rotation. The shader also varies tint by position.
- Keep the range margins at 0 and the shared `custom_aabb`. With fade off, a margin makes plants
  vanish when they spawn or the camera jumps inside it.
- Tune wind on the materials: `wind_strength`, `wind_direction`.
- For hundreds of plants, use MultiMesh in map chunks, one node per detail level.
- Placement: horsetails on wet banks; shrubs in thickets of 3 to 7; conifers in open woodland.
  No grass, no flowers.

## Evidence

| Plant | From fossils | Artist's choice |
| --- | --- | --- |
| Conifer | Trunk, thin bark, branch angle | Crown and leaves: none are tied to these trunks. Fossil trees reached about 59 m; 28 m keeps the camera usable |
| Horsetail | Ringed untapered stems, dome tip, cones in threes | Longer node spacing, stand density |
| Fern | Twice-divided frond, sickle-shaped leaflets | Crown shape, borrowed from living relatives (royal ferns) |
| *Dicroidium* | Leaf forked near its base, leaves in tufts on short shoots, flaking bark, ginkgo-like branching | Crown outline, leaves larger than most fossils so the fork reads |
| Shrub | Leaf shape | Whole plant, borrowed from relatives. Leaves are about twice fossil length so they read on screen |

All colours are inferred. *E. arenaceus* is a European species; the other two are from Arizona and
New Mexico.

## Rebuild

Needs Python 3.13 with `bpy` 5.3, `numpy`, `scipy` and `Pillow`. From `scripts/`:

```
python horsetail.py
python shrub.py
python conifer.py
python fern.py
python dicroidium.py
python make_scenes.py
```

Each builder writes its textures, `.glb` and `source/*.blend` in place. `make_scenes.py` writes the
materials and `.tscn` files, and keeps existing `.import` files.

## Not checked

- Frame rate on a real graphics card.
- Play inside an encounter: nothing places these plants yet.

## Pictures viewed for shape

All on Wikimedia Commons. None is in the repo or used in a texture.

- *Araucarioxylon arizonicum* reconstruction, Falconaumanni, CC BY-SA 3.0
- Hoop pines at Mallanganee National Park, Peter Woodard, CC BY-SA 4.0
- Hoop pine, Enoggera Creek, John Robert McPherson, CC BY-SA 4.0
- *Equisetites arenaceus* fossils, Ghedoghedo, CC BY-SA 4.0
- *Equisetum hyemale* cone, H. Zell, CC BY-SA 3.0
- *Wielandiella* reconstruction, Edward W. Berry, 1928, public domain
- *Ohaniella* holotype, Pott and Takimoto, 2025, CC BY 4.0
