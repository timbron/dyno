"""Write the materials, import settings and one inherited scene per plant.

Run after the plant builders. Existing .import files are kept: Godot owns them and their UIDs.
"""
import json
import os
import struct

ROOT = os.environ.get("PLANT_OUT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RES = "res://assets/vegetation/triassic"

PLANTS = {  # scene: (model, node name, materials, switch distances in metres)
    "tri_conifer": ("tri_conifer", "Conifer", ["conifer_bark", "conifer_foliage"], (65, 120)),
    "tri_horsetail": ("tri_horsetail", "Horsetail", ["horsetail"], (26, 85)),
    "tri_shrub": ("tri_shrub", "Shrub", ["shrub"], (28, 80)),
    "tri_fern": ("tri_fern", "Fern", ["fern"], (20, 70)),
    "tri_dicroidium": ("tri_dicroidium", "Dicroidium", ["dicroidium_bark", "dicroidium_foliage"], (60, 115)),
    "tri_dicroidium_bare": ("tri_dicroidium", "Dicroidium", ["dicroidium_bark", "dicroidium_bare"], (60, 115)),
    "tri_ginkgo": ("tri_ginkgo", "Ginkgo", ["ginkgo_bark", "ginkgo_foliage"], (50, 100)),
    "tri_ginkgo_bare": ("tri_ginkgo", "Ginkgo", ["ginkgo_bark", "ginkgo_bare"], (50, 100)),
    "tri_heidiphyllum": ("tri_heidiphyllum", "Heidiphyllum", ["heidiphyllum_bark", "heidiphyllum_foliage"], (50, 100)),
    "tri_heidiphyllum_bare": ("tri_heidiphyllum", "Heidiphyllum", ["heidiphyllum_bark", "heidiphyllum_bare"], (50, 100)),
    "tri_heidiphyllum_thicket": ("tri_heidiphyllum_thicket", "HeidiphyllumThicket",
                                 ["heidiphyllum_bark", "heidiphyllum_foliage"], (28, 85)),
    "tri_podozamites": ("tri_podozamites", "Podozamites", ["podozamites_bark", "podozamites_foliage"], (55, 110)),
    "tri_dryland_conifer": ("tri_dryland_conifer", "DrylandConifer", ["dryland_bark", "dryland_conifer_foliage"], (40, 90)),
    "tri_umbrella_fern": ("tri_umbrella_fern", "UmbrellaFern", ["umbrella_fern"], (26, 80)),
    "tri_cycad": ("tri_cycad", "Cycad", ["cycad"], (30, 85)),
    "tri_broadleaf": ("tri_broadleaf", "Broadleaf", ["cycad"], (26, 75)),
    "tri_seed_fern": ("tri_seed_fern", "SeedFern", ["seed_fern"], (28, 80)),
    "tri_petriellaea": ("tri_petriellaea", "Petriellaea", ["petriellaea"], (18, 55)),
    "tri_snag": ("tri_snag", "Snag", ["deadwood"], (55, 110)),
    "tri_snag_burnt": ("tri_snag", "Snag", ["charred_wood"], (55, 110)),
    "tri_log": ("tri_log", "Log", ["deadwood"], (35, 90)),
    "tri_log_burnt": ("tri_log", "Log", ["charred_wood"], (35, 90)),
    "tri_stump": ("tri_stump", "Stump", ["deadwood"], (25, 70)),
    "tri_stump_burnt": ("tri_stump", "Stump", ["charred_wood"], (25, 70)),
}


def write(name, text, keep=False):
    path = os.path.join(ROOT, name)
    if keep and os.path.exists(path):
        return
    with open(path, "w", newline="\n") as f:
        f.write(text)


def texture_import(name):
    write(f"textures/{name}.import", f"""[remap]

importer="texture"
type="CompressedTexture2D"

[deps]

source_file="{RES}/textures/{name}"

[params]

compress/mode=2
compress/high_quality=true
compress/normal_map={1 if "normal" in name else 2}
mipmaps/generate=true
process/fix_alpha_border=true
detect_3d/compress_to=0
""", keep=True)


def glb_import(name):
    write(f"{name}.glb.import", f"""[remap]

importer="scene"
type="PackedScene"

[deps]

source_file="{RES}/{name}.glb"

[params]

meshes/generate_lods=false
meshes/create_shadow_meshes=true
animation/import=false
gltf/embedded_image_handling=0
""", keep=True)


def shared_aabb(name):
    """One box for all levels, so every level measures the same camera distance."""
    with open(os.path.join(ROOT, name + ".glb"), "rb") as f:
        data = f.read()
    size = struct.unpack("<I", data[12:16])[0]
    gltf = json.loads(data[20:20 + size])
    acc = [gltf["accessors"][p["attributes"]["POSITION"]]
           for m in gltf["meshes"] if "LOD" in m["name"] for p in m["primitives"]]
    lo = [min(a["min"][i] for a in acc) - 0.3 for i in range(3)]
    hi = [max(a["max"][i] for a in acc) + 0.3 for i in range(3)]
    return "AABB(" + ", ".join(f"{v:.2f}" for v in lo + [h - l for l, h in zip(lo, hi)]) + ")"


def material(name, shader, params, tex=None):
    lines = "\n".join(f"shader_parameter/{k} = {v}" for k, v in params.items())
    tex = tex or name
    write(f"{name}.tres", f"""[gd_resource type="ShaderMaterial" format=3]

[ext_resource type="Shader" path="{RES}/{shader}.gdshader" id="1"]
[ext_resource type="Texture2D" path="{RES}/textures/{tex}_albedo.png" id="2"]
[ext_resource type="Texture2D" path="{RES}/textures/{tex}_normal.png" id="3"]

[resource]
shader = ExtResource("1")
shader_parameter/albedo_texture = ExtResource("2")
shader_parameter/normal_texture = ExtResource("3")
{lines}
""")


def scene(name, model, node, mats, switches):
    near, far = switches
    box = shared_aabb(model)
    out = ["[gd_scene format=3]", "", f'[ext_resource type="PackedScene" path="{RES}/{model}.glb" id="g"]']
    out += [f'[ext_resource type="Material" path="{RES}/{m}.tres" id="m{i}"]' for i, m in enumerate(mats)]
    out += ["", f'[node name="{name.title().replace('_', '')}" instance=ExtResource("g")]']
    for i, (lo, hi) in enumerate(((0, near), (near, far), (far, 0))):
        out += ["", f'[node name="{node}_LOD{i}" parent="." index="{i}"]', f"custom_aabb = {box}"]
        if lo:
            out.append(f"visibility_range_begin = {lo:.1f}")
        if hi:
            out.append(f"visibility_range_end = {hi:.1f}")
        out += [f'surface_material_override/{k} = ExtResource("m{k}")' for k in range(len(mats))]
    write(f"{name}.tscn", "\n".join(out) + "\n")


if __name__ == "__main__":
    for tex in sorted(os.listdir(os.path.join(ROOT, "textures"))):
        if tex.endswith(".png"):
            texture_import(tex)
    material("conifer_bark", "plant_solid", {"normal_scale": 1.3, "tint_variation": 0.08})
    material("conifer_foliage", "plant_cutout", {"cutoff": 0.38, "roughness": 0.85})
    material("horsetail", "plant_solid",
             {"roughness": 0.72, "tip_tint": "Color(1.06, 1.08, 0.88, 1)", "wind_strength": 0.35})
    material("shrub", "plant_cutout", {"roughness": 0.62, "wind_strength": 0.35})
    material("fern", "plant_cutout", {"roughness": 0.75, "wind_strength": 0.35})
    material("dicroidium_bark", "plant_solid", {"tint_variation": 0.08})
    material("dicroidium_foliage", "plant_cutout", {"cutoff": 0.38, "roughness": 0.8})
    solid, cutout = "plant_solid", "plant_cutout"
    material("dicroidium_bare", cutout, {"cutoff": 0.3, "wind_strength": 0.4, "tint_variation": 0.06})
    material("ginkgo_bark", solid, {"tint_variation": 0.08}, "furrowed_bark")
    material("ginkgo_foliage", cutout, {"cutoff": 0.36, "roughness": 0.75})
    material("ginkgo_bare", cutout, {"cutoff": 0.3, "wind_strength": 0.4, "tint_variation": 0.06})
    material("heidiphyllum_bark", solid, {"tint_variation": 0.1}, "furrowed_bark")
    material("heidiphyllum_foliage", cutout, {"cutoff": 0.32, "roughness": 0.75})
    material("heidiphyllum_bare", cutout, {"cutoff": 0.3, "wind_strength": 0.4, "tint_variation": 0.06})
    material("podozamites_bark", solid, {"tint_variation": 0.08}, "furrowed_bark")
    material("podozamites_foliage", cutout, {"cutoff": 0.38, "roughness": 0.6})
    material("dryland_bark", solid, {"normal_scale": 1.5, "tint_variation": 0.1}, "conifer_bark")
    material("dryland_conifer_foliage", cutout, {"cutoff": 0.36, "roughness": 0.9})
    material("umbrella_fern", cutout, {"roughness": 0.6, "wind_strength": 0.35})
    material("cycad", cutout, {"roughness": 0.5, "wind_strength": 0.3})
    material("seed_fern", cutout, {"roughness": 0.65, "wind_strength": 0.3})
    material("petriellaea", cutout, {"roughness": 0.7, "wind_strength": 0.3})
    material("deadwood", solid, {"roughness": 0.95, "tint_variation": 0.1, "wind_strength": 0.0})
    material("charred_wood", solid, {"roughness": 0.9, "tint_variation": 0.06, "wind_strength": 0.0})
    for file, (model, node, mats, switches) in PLANTS.items():
        glb_import(model)
        scene(file, model, node, mats, switches)
