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
| `tri_ginkgo.tscn` | Ginkgo relative, *Sphenobaiera* type | about 16 m | 50 m, 100 m | Trunk only |
| `tri_heidiphyllum.tscn` | Strap-leaf conifer, *Heidiphyllum* | about 14 m | 50 m, 100 m | Trunk only |
| `tri_heidiphyllum_thicket.tscn` | The same plant as a riverside thicket | up to 3.8 m | 28 m, 85 m | None: walk-through cover |
| `tri_podozamites.tscn` | Broad-leaf conifer, *Podozamites* | about 18 m | 55 m, 110 m | Trunk only |
| `tri_dryland_conifer.tscn` | Wind-bent Cheirolepidiaceae conifer | about 7 m | 40 m, 90 m | Trunk only |
| `tri_umbrella_fern.tscn` | Umbrella fern, *Dictyophyllum* type | about 1.3 m | 26 m, 80 m | None: walk-through cover |
| `tri_cycad.tscn` | Cycad or bennettite, *Pterophyllum* type | about 2 m | 30 m, 85 m | None |
| `tri_broadleaf.tscn` | Broad-leaved plant, *Anthrophyopsis* | about 1 m | 26 m, 75 m | None |
| `tri_seed_fern.tscn` | Seed-fern shrub, *Lepidopteris* type | about 1.5 m | 28 m, 80 m | None: walk-through cover |
| `tri_petriellaea.tscn` | Low polar shrub, *Petriellaea* | about 0.8 m | 18 m, 55 m | None |
| `tri_snag.tscn`, `tri_log.tscn`, `tri_stump.tscn` | Dead wood | 14 m high; 8.5 m long; 1.3 m high | see `make_scenes.py` | Yes |

Variants that reuse a model with another material:

- `tri_dicroidium_bare`, `tri_ginkgo_bare`, `tri_heidiphyllum_bare`: leafless, for the dark polar season
  or winter. Swap the foliage material to change season on a live plant.
- `tri_snag_burnt`, `tri_log_burnt`, `tri_stump_burnt`: charred.

- Vary scale 0.7 to 1.1 and rotation. The shader also varies tint by position.
- Keep the range margins at 0 and the shared `custom_aabb`. With fade off, a margin makes plants
  vanish when they spawn or the camera jumps inside it.
- Instance parameter `fade` (0 to 1) dissolves a plant down to a low stump and keeps its
  shadow; `TreeFader` sets it.
- Tune wind on the materials: `wind_strength`, `wind_direction`.
- For hundreds of plants, use MultiMesh in map chunks, one node per detail level.
- Plants for each biome and how densely to set them: project doc `dyno-biome-plants.md`.
- Placement: horsetails on wet banks; shrubs in thickets of 3 to 7; conifers in open woodland.
  No grass, no flowers.

## Evidence

| Plant | From fossils | Artist's choice |
| --- | --- | --- |
| Conifer | Trunk, thin bark, branch angle | Crown and leaves: none are tied to these trunks. Fossil trees reached about 59 m; 28 m keeps the camera usable |
| Horsetail | Ringed untapered stems, dome tip, cones in threes | Longer node spacing, stand density |
| Fern | Twice-divided frond, sickle-shaped leaflets | Crown shape, borrowed from living relatives (royal ferns) |
| *Dicroidium* | Leaf forked near its base, leaves in tufts on short shoots, flaking bark, ginkgo-like branching | Crown outline, leaves larger than most fossils so the fork reads |
| Ginkgo relative | Wedge leaves split into straps, short shoots | Crown outline |
| *Heidiphyllum* | Strap leaves in false whorls, shed in autumn, narrow cone-shaped tree of 10-15 m; also read as a shrub | Thicket shape |
| *Podozamites* | Broad parallel-veined leaves on shoots dropped whole | Crown shape and height |
| Dryland conifer | Scale-clad shoots; members ranged from shrubs to trees | Whole shape, wind bend |
| Umbrella fern | Stalk forks into two arms bearing toothed blades joined at the base | Stalk height |
| Cycad | Comb leaves with blunt leaflets | Trunk and crown from living cycads. Leaves enlarged several times |
| Broadleaf | Large net-veined blade, sometimes split at the edge | Rosette habit. Blades up to about twice fossil length |
| Seed fern | Twice-divided leathery leaf | Shrub habit |
| *Petriellaea* | Evergreen understorey shrub under 1 m, lobed wedge leaves, thin stems | Patch shape |
| Dead wood | Fire-scarred trunks are known from Arizona | Shapes |
| Shrub | Leaf shape | Whole plant, borrowed from relatives. Leaves are about twice fossil length so they read on screen |

All colours are inferred. Plants come from different regions: see the biome lists
before mixing them.

## Rebuild

Needs Python 3.13 with `bpy` 5.3, `numpy`, `scipy` and `Pillow`. From `scripts/`:

```
python horsetail.py
python shrub.py
python conifer.py
python fern.py
python dicroidium.py
python ginkgo.py            # also writes the bark shared by three trees
python heidiphyllum.py
python podozamites.py
python dryland_conifer.py
python umbrella_fern.py
python cycad.py             # also builds the broadleaf plant
python seed_fern.py
python petriellaea.py
python deadwood.py
python make_scenes.py
```

`treekit.py` holds the shared tree parts: a new tree is a dict of proportions and a leaf function.

Each builder writes its textures, `.glb` and `source/*.blend` in place. `make_scenes.py` writes the
materials and `.tscn` files, and keeps existing `.import` files.

## Not checked

- Frame rate on a real graphics card.
- Play by hand. Encounters plant them from `data/arenas/triassic.tres`.

## Pictures viewed for shape

All on Wikimedia Commons. None is in the repo or used in a texture.

- *Araucarioxylon arizonicum* reconstruction, Falconaumanni, CC BY-SA 3.0
- Hoop pines at Mallanganee National Park, Peter Woodard, CC BY-SA 4.0
- Hoop pine, Enoggera Creek, John Robert McPherson, CC BY-SA 4.0
- *Equisetites arenaceus* fossils, Ghedoghedo, CC BY-SA 4.0
- *Equisetum hyemale* cone, H. Zell, CC BY-SA 3.0
- *Wielandiella* reconstruction, Edward W. Berry, 1928, public domain
- *Ohaniella* holotype, Pott and Takimoto, 2025, CC BY 4.0
