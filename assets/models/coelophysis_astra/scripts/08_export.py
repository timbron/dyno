"""Export the baked game meshes (three LODs, static until the rig exists) to one .glb."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy

from coelo_shape import ROOT

bpy.ops.wm.open_mainfile(filepath=str(ROOT / "source" / "coelophysis_skinned.blend"))
names = ["LOD%d_%s" % (i, part) for i in range(3) for part in ("Body", "Jaw")]
for coll in bpy.data.collections:
    coll.hide_viewport = coll.hide_render = False
bpy.context.view_layer.update()
bpy.ops.object.select_all(action="DESELECT")
for name in names:
    obj = bpy.data.objects[name]
    obj.hide_viewport = False
    obj.hide_set(False)
    if obj.parent:
        world = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = world
    obj.select_set(True)
    for mat in obj.data.materials:
        mat.use_backface_culling = True  # closed meshes: single-sided in Godot
    print(name, len(obj.data.polygons), [round(v, 3) for v in obj.location],
          [m.name for m in obj.data.materials])
bpy.ops.export_scene.gltf(filepath=str(ROOT / "coelophysis.glb"), export_format="GLB",
                          use_selection=True, export_yup=True, export_tangents=True,
                          export_animations=False)
