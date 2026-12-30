"""Create the shared deform skeleton and one skinned game mesh per LOD.

Run:
    python3 09_rig.py

Input:  ../source/coelophysis_skinned.blend
Output: ../source/coelophysis_rigged.blend
"""
import sys
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy
import numpy as np
from mathutils import Vector
from scipy.spatial import cKDTree

from coelo_rig import (
    SOURCE, RIGGED, SK, FPS, HIP, JAW_PIVOT,
    WALK_SPEED, RUN_SPEED, part_inventory, part_weights,
    mesh_positions, mesh_faces, read_weights, frame
)


def read_source(obj):
    me = obj.data
    if any(poly.loop_total != 3 for poly in me.polygons):
        raise RuntimeError(obj.name+": source is not triangulated")
    if len(me.materials) != 1:
        raise RuntimeError(obj.name+": expected one atlas material")

    v = mesh_positions(obj)
    f = mesh_faces(obj)
    layer = me.uv_layers.get("UVMap")
    if layer is None:
        raise RuntimeError("Missing UVMap on "+obj.name)
    uv = np.empty(len(me.loops)*2, np.float32)
    if hasattr(layer, "uv"):
        layer.uv.foreach_get("vector", uv)
    else:
        layer.data.foreach_get("uv", uv)
    uv = uv.reshape(-1, 2)

    normals = np.empty(len(me.loops)*3, np.float32)
    me.corner_normals.foreach_get("vector", normals)
    normals = normals.reshape(-1, 3).astype(float)
    m = np.asarray(obj.matrix_world, float)
    normals = normals@np.linalg.inv(m[:3, :3])
    normals /= np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1e-15)

    me.calc_tangents(uvmap="UVMap")
    tangent = np.empty(len(me.loops)*3, np.float32)
    signs = np.empty(len(me.loops), np.float32)
    me.loops.foreach_get("tangent", tangent)
    me.loops.foreach_get("bitangent_sign", signs)
    me.free_tangents()
    tangent = tangent.reshape(-1, 3).astype(float)@m[:3, :3].T
    tangent /= np.maximum(np.linalg.norm(tangent, axis=1)[:, None], 1e-15)

    charts = np.empty(len(f), np.int32)
    if me.attributes.get("AstraChart") is not None:
        me.attributes["AstraChart"].data.foreach_get("value", charts)
    else:
        charts.fill(-1)

    return {
        "v": v, "f": f, "uv": uv, "normals": normals,
        "tangent": tangent, "signs": signs,
        "charts": charts,
        "parts": part_inventory(obj),
        "material": me.materials[0],
    }


def create_armature(scene):
    data = bpy.data.armatures.new("Rig")
    arm = bpy.data.objects.new("Rig", data)
    scene.collection.objects.link(arm)
    arm.show_in_front = True
    arm.data.display_type = 'OCTAHEDRAL'
    arm.data.pose_position = 'POSE'
    arm["asset"] = "Coelophysis astra"
    arm["walk_speed"] = WALK_SPEED
    arm["run_speed"] = RUN_SPEED
    arm["WALK_SPEED"] = WALK_SPEED
    arm["RUN_SPEED"] = RUN_SPEED
    arm["fps"] = FPS
    arm["hip_height"] = float(HIP[2])
    arm["jaw_pivot"] = list(JAW_PIVOT)
    arm["forward"] = "+Y"
    arm["rig_version"] = 1

    bpy.context.view_layer.objects.active = arm
    arm.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    bones = []
    for i, name in enumerate(SK.names):
        bone = data.edit_bones.new(name)
        bone.head = Vector(SK.h[i])
        bone.tail = Vector(SK.t[i])
        if SK.parent[i] >= 0:
            bone.parent = bones[SK.parent[i]]
        bone.use_connect = False
        bone.use_deform = True

        # Local Y follows the bone. Local X is the projected anatomical
        # lateral direction, yielding consistent hinge axes on both sides.
        basis = frame(SK.vec[i])
        bone.align_roll(Vector(basis[:, 2]))
        bones.append(bone)
    bpy.ops.object.mode_set(mode='OBJECT')

    for name in SK.names:
        pb = arm.pose.bones[name]
        pb.rotation_mode = 'QUATERNION'
        pb.location = (0., 0., 0.)
        pb.rotation_quaternion = (1., 0., 0., 0.)
        pb.scale = (1., 1., 1.)

    for i, name in enumerate(SK.names):
        bone = data.bones[name]
        if np.linalg.norm(np.asarray(bone.head_local)-SK.h[i]) > 2e-6:
            raise RuntimeError("Incorrect bone origin: "+name)
        if abs(bone.length-SK.length[i]) > 2e-6:
            raise RuntimeError("Incorrect bone length: "+name)
        if not bone.use_deform:
            raise RuntimeError("Unexpected non-deforming bone: "+name)

    print("Rig: %d deform bones, no control bones or constraints." % SK.count)
    print("  Hip landmarks:", tuple(HIP))
    print("  Jaw pivot:", tuple(JAW_PIVOT))
    for name in ("thigh_R", "shin_R", "metatarsus_R",
                 "upper_arm_R", "forearm_R"):
        print("  %-18s %.6f m" % (name, SK.length[SK[name]]))
    return arm


def create_joined_mesh(level, arm):
    name = "LOD%d" % level
    collection = bpy.data.collections[name]
    collection.hide_viewport = False
    body_obj = bpy.data.objects[name+"_Body"]
    jaw_obj = bpy.data.objects[name+"_Jaw"]
    jaw_obj.rotation_euler.x = 0.
    bpy.context.view_layer.update()
    body = read_source(body_obj)
    jaw = read_source(jaw_obj)
    if body["material"] != jaw["material"]:
        raise RuntimeError(name+": body and jaw must share their atlas")

    nv = len(body["v"])
    nf = len(body["f"])
    v = np.vstack((body["v"], jaw["v"]))
    f = np.vstack((body["f"], jaw["f"]+nv))
    uv = np.vstack((body["uv"], jaw["uv"]))
    normal = np.vstack((body["normals"], jaw["normals"]))
    tangent = np.vstack((body["tangent"], jaw["tangent"]))
    signs = np.r_[body["signs"], jaw["signs"]]
    chart_ids = np.r_[body["charts"], jaw["charts"]]

    parts = []
    for source, v_offset, f_offset in ((body, 0, 0), (jaw, nv, nf)):
        for item in source["parts"]:
            copy = dict(item)
            copy["vertex_start"] += v_offset
            copy["face_start"] += f_offset
            parts.append(copy)

    weights = np.zeros((len(v), SK.count), float)
    part_ids = np.full(len(f), -1, np.int32)
    for part_index, item in enumerate(parts):
        a = item["vertex_start"]
        b = a+item["vertices"]
        c = item["face_start"]
        d = c+item["triangles"]
        weights[a:b] = part_weights(item["name"], v[a:b])
        part_ids[c:d] = part_index

    if np.any(part_ids < 0):
        raise RuntimeError(name+": incomplete component inventory")
    if not np.isfinite(weights).all():
        raise RuntimeError(name+": non-finite weights")
    if np.any(np.count_nonzero(weights > 0., axis=1) > 4):
        raise RuntimeError(name+": excessive influences")
    if np.max(np.abs(weights.sum(axis=1)-1.)) > 1e-7:
        raise RuntimeError(name+": weights do not sum to one")

    me = bpy.data.meshes.new(name+"_Skin")
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", np.ascontiguousarray(v, np.float32).ravel())
    me.loops.add(len(f)*3)
    me.loops.foreach_set("vertex_index", np.ascontiguousarray(f, np.int32).ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start",
                            np.arange(0, len(f)*3, 3, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
    me.update(calc_edges=True)

    layer = me.uv_layers.new(name="UVMap")
    values = np.ascontiguousarray(uv, np.float32).ravel()
    if hasattr(layer, "uv"):
        layer.uv.foreach_set("vector", values)
    else:
        layer.data.foreach_set("uv", values)
    me.uv_layers.active = layer
    me.materials.append(body["material"])

    attr = me.attributes.new(name="AstraPart", type='INT', domain='FACE')
    attr.data.foreach_set("value", part_ids)
    attr = me.attributes.new(name="AstraChart", type='INT', domain='FACE')
    attr.data.foreach_set("value", np.asarray(chart_ids, np.int32))
    me.update()

    # Preserve explicit split normals, if provided by the source. Otherwise
    # retain Blender's unaltered smooth-normal calculation. Disjoint shells
    # and all original loop indices are preserved, without welding.
    if body_obj.data.has_custom_normals or jaw_obj.data.has_custom_normals:
        me.normals_split_custom_set(normal.tolist())
        me.update()

    new_normal = np.empty(len(me.loops)*3, np.float32)
    me.corner_normals.foreach_get("vector", new_normal)
    new_normal = new_normal.reshape(-1, 3)
    n_dot = np.einsum("ij,ij->i", normal, new_normal)
    if np.min(n_dot) < .9998:
        me.normals_split_custom_set(normal.tolist())
        me.update()
        me.corner_normals.foreach_get("vector", new_normal.ravel())
        n_dot = np.einsum("ij,ij->i", normal, new_normal)
    if np.min(n_dot) < .999:
        raise RuntimeError(name+": split-normal preservation failed")

    me.calc_tangents(uvmap="UVMap")
    new_tangent = np.empty(len(me.loops)*3, np.float32)
    new_signs = np.empty(len(me.loops), np.float32)
    me.loops.foreach_get("tangent", new_tangent)
    me.loops.foreach_get("bitangent_sign", new_signs)
    me.free_tangents()
    new_tangent = new_tangent.reshape(-1, 3)
    t_dot = np.einsum("ij,ij->i", tangent, new_tangent)
    if not np.isfinite(new_tangent).all():
        raise RuntimeError(name+": non-finite tangent")
    if np.count_nonzero(new_signs != signs):
        raise RuntimeError(name+": tangent handedness changed")
    if np.min(t_dot) < .995:
        raise RuntimeError(name+": MikkTSpace mismatch")

    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    obj["parts_json"] = json.dumps(parts, separators=(",", ":"))
    obj["triangle_count"] = len(f)
    obj["lod_index"] = level
    obj["skin"] = "Rig"
    obj["walk_speed"] = WALK_SPEED
    obj["run_speed"] = RUN_SPEED

    for i, bone in enumerate(SK.names):
        group = obj.vertex_groups.new(name=bone)
        indices = np.flatnonzero(weights[:, i] > 0.)
        if not len(indices):
            continue
        rigid = indices[weights[indices, i] > 1.-1e-8]
        if len(rigid):
            group.add(rigid.tolist(), 1., 'REPLACE')
        for j in indices[weights[indices, i] <= 1.-1e-8]:
            group.add([int(j)], float(weights[j, i]), 'REPLACE')

    obj.parent = arm
    obj.matrix_parent_inverse.identity()
    obj.location = (0., 0., 0.)
    obj.rotation_euler = (0., 0., 0.)
    obj.scale = (1., 1., 1.)
    modifier = obj.modifiers.new("Rig", 'ARMATURE')
    modifier.object = arm
    modifier.use_vertex_groups = True
    modifier.use_bone_envelopes = False
    # Match glTF/Godot linear-blend skinning rather than Blender-only DQ.
    modifier.use_deform_preserve_volume = False

    for old in (body_obj, jaw_obj):
        old_mesh = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        if old_mesh.users == 0:
            bpy.data.meshes.remove(old_mesh)

    bpy.context.view_layer.update()
    actual = read_weights(obj)
    sum_error = float(np.max(np.abs(actual.sum(axis=1)-1.)))
    influences = np.count_nonzero(actual > 0., axis=1)
    distance, match = cKDTree(v).query(v*[-1., 1., 1.])
    difference = np.abs(actual-actual[match][:, SK.left_right])
    symmetry_error = float(difference.max())
    if distance.max() > 2e-6 or symmetry_error > 2e-5:
        raise RuntimeError(name+": weight symmetry error %.9g" % symmetry_error)
    if sum_error > 2e-6 or influences.min() < 1 or influences.max() > 4:
        raise RuntimeError(name+": stored weight validation failed")

    limit = (15000, 6000, 2000)[level]
    if not .97*limit <= len(f) <= limit:
        raise RuntimeError(name+": triangle budget violation")

    evaluated = mesh_positions(obj, bpy.context.evaluated_depsgraph_get())
    rest_error = np.max(np.linalg.norm(evaluated-v, axis=1))
    if rest_error > 4e-6:
        raise RuntimeError(name+": bind-pose drift %.9g" % rest_error)

    print("%s: %d vertices, %d triangles, %d shells" %
          (name, len(v), len(f), len(parts)))
    print("  Influence histogram 1..4:", np.bincount(influences,
                                                     minlength=5)[1:5])
    print("  Weight sum error %.3g | symmetry %.3g | bind drift %.3g m" %
          (sum_error, symmetry_error, rest_error))
    print("  Split normal minimum dot %.8f | tangent minimum dot %.8f" %
          (float(n_dot.min()), float(t_dot.min())))
    return obj


def main():
    start = time.monotonic()
    if not SOURCE.is_file():
        raise FileNotFoundError(str(SOURCE))
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.render.fps_base = 1.
    scene.frame_start = 1
    scene.frame_end = 121
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.

    for i in range(3):
        coll = bpy.data.collections["LOD%d" % i]
        coll.hide_viewport = False
        coll.hide_render = i != 0
    bpy.context.view_layer.update()

    arm = create_armature(scene)
    objects = [create_joined_mesh(i, arm) for i in range(3)]
    for i in range(3):
        coll = bpy.data.collections["LOD%d" % i]
        coll.hide_viewport = i != 0
        coll.hide_render = i != 0

    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    bpy.context.view_layer.objects.active = arm
    scene["stage"] = "03_RIGGED"
    scene["WALK_SPEED"] = WALK_SPEED
    scene["RUN_SPEED"] = RUN_SPEED
    scene["rig_bone_count"] = SK.count
    scene["jaw_pivot"] = list(JAW_PIVOT)
    scene["bind_pose"] = "Anatomical rest, +Y anterior, +Z dorsal"
    scene.frame_set(1)

    RIGGED.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(RIGGED), compress=True)
    print("WALK_SPEED = %.3f m/s; RUN_SPEED = %.3f m/s" %
          (WALK_SPEED, RUN_SPEED))
    print("09_rig: PASS — %d bones, %d game meshes, %.1fs" %
          (SK.count, len(objects), time.monotonic()-start))
    print("Wrote", RIGGED, flush=True)


if __name__ == "__main__":
    main()
