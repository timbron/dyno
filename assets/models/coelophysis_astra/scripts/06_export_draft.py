"""Bake the preview colours of each LOD to one texture and export the static draft .glb.

No rig yet. Output nodes per LOD: LODn_Body and LODn_Jaw (origin on the jaw hinge).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy

from coelo_shape import BLEND, ROOT, WORK

SIZES = (2048, 1024, 512)


def select(objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


def bake(level, objs):
    size = SIZES[level]
    select(objs)
    for o in objs:
        o.data.uv_layers.new(name="UVMap")
    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=1.15, island_margin=4.0 / size)
    bpy.ops.object.mode_set(mode="OBJECT")
    img = bpy.data.images.new("coelophysis_lod%d_color" % level, size, size)
    for mat in {s.material for o in objs for s in o.material_slots}:
        node = mat.node_tree.nodes.new("ShaderNodeTexImage")
        node.image = img
        mat.node_tree.nodes.active = node
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"COLOR"}, margin=max(4, size // 128))
    img.filepath_raw = str(WORK / (img.name + ".png"))
    img.file_format = "PNG"
    img.save()
    img.pack()
    return img


def baked_material(level, img):
    mat = bpy.data.materials.new("coelophysis_lod%d" % level)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.75
    return mat


def join(objs, name, mat):
    select(objs)
    bpy.ops.object.parent_clear(type="CLEAR_KEEP_TRANSFORM")
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = name
    o.data.materials.clear()
    o.data.materials.append(mat)
    for p in o.data.polygons:
        p.material_index = 0
    for a in [a.name for a in o.data.color_attributes]:
        o.data.color_attributes.remove(o.data.color_attributes[a])
    return o


def main():
    WORK.mkdir(exist_ok=True)
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 4
    out = []
    for level in range(3):
        objs = [o for o in bpy.data.collections["LOD%d" % level].objects if o.type == "MESH"]
        for o in objs:
            o.hide_render = o.hide_viewport = False
        bpy.data.collections["LOD%d" % level].hide_render = False
        bpy.data.collections["LOD%d" % level].hide_viewport = False
        jaw = next(o for o in objs if o.name.endswith("_Mandible"))
        jaws = [jaw] + [o for o in objs if o.parent == jaw]
        body = next(o for o in objs if o.name.endswith("_Body"))
        rest = [body] + [o for o in objs if o not in jaws and o != body]
        mat = baked_material(level, bake(level, objs))
        out += [join(rest, "LOD%d_Body" % level, mat), join(jaws, "LOD%d_Jaw" % level, mat)]
        print("LOD%d" % level, sum(len(o.data.polygons) for o in out[-2:]), "triangles")
    select(out)
    bpy.ops.export_scene.gltf(filepath=str(ROOT / "coelophysis.glb"), export_format="GLB",
                              use_selection=True, export_yup=True, export_animations=False)


if __name__ == "__main__":
    main()
