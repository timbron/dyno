"""Export the armature, three skinned meshes and six named glTF animations.

Run: python3 08_export.py

Blender's glTF exporter writes the actual meshes, skin, bind matrices,
MikkTSpace tangents, PBR materials and embedded textures. The animation
channels are then sampled directly from the evaluated Blender actions and
written into that GLB, avoiding action-slot/NLA naming ambiguities.

The exported skeleton's rest matrices determine the joint coordinate
conversion. No hard-coded guess about a Blender-to-glTF bone roll is used.
"""
import sys
import json
import struct
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy
import numpy as np
from scipy.spatial.transform import Rotation

from coelo_rig import (
    RIGGED, GLB, WORK, SK, CLIPS, LOOPS, DURATIONS, FPS,
    WALK_SPEED, RUN_SPEED, enable_lods, activate_action, set_time
)

JSON_CHUNK = 0x4E4F534A
BIN_CHUNK = 0x004E4942
YUP = np.array([
    [1., 0., 0., 0.],
    [0., 0., 1., 0.],
    [0., -1., 0., 0.],
    [0., 0., 0., 1.]
])


def read_glb(path):
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or length != len(data):
        raise RuntimeError("Invalid GLB header.")
    offset = 12
    doc = None
    blob = None
    while offset < len(data):
        size, kind = struct.unpack_from("<II", data, offset)
        offset += 8
        chunk = data[offset:offset+size]
        offset += size
        if kind == JSON_CHUNK:
            doc = json.loads(chunk.rstrip(b"\x00 \t\r\n").decode("utf8"))
        if kind == BIN_CHUNK:
            blob = bytearray(chunk)
    if doc is None or blob is None:
        raise RuntimeError("Missing GLB JSON or binary chunk.")
    return doc, blob


def write_glb(path, doc, blob):
    doc["buffers"][0]["byteLength"] = len(blob)
    text = json.dumps(doc, ensure_ascii=False, separators=(",", ":"),
                      allow_nan=False).encode("utf8")
    text += b" "*((-len(text)) % 4)
    blob += b"\x00"*((-len(blob)) % 4)
    length = 12+8+len(text)+8+len(blob)
    temporary = path.with_suffix(".building.glb")
    with temporary.open("wb") as stream:
        stream.write(struct.pack("<4sII", b"glTF", 2, length))
        stream.write(struct.pack("<II", len(text), JSON_CHUNK))
        stream.write(text)
        stream.write(struct.pack("<II", len(blob), BIN_CHUNK))
        stream.write(blob)
    temporary.replace(path)


def gltf_matrix(node):
    if "matrix" in node:
        return np.asarray(node["matrix"], float).reshape(4, 4).T
    result = np.eye(4)
    rotation = Rotation.from_quat(
        node.get("rotation", [0., 0., 0., 1.])).as_matrix()
    scale = np.asarray(node.get("scale", [1., 1., 1.]))
    result[:3, :3] = rotation@np.diag(scale)
    result[:3, 3] = node.get("translation", [0., 0., 0.])
    return result


def global_matrices(doc):
    nodes = doc["nodes"]
    parent = np.full(len(nodes), -1, int)
    for i, node in enumerate(nodes):
        for child in node.get("children", []):
            if parent[child] != -1:
                raise RuntimeError("GLB node has more than one parent.")
            parent[child] = i
    local = np.array([gltf_matrix(n) for n in nodes])
    global_rest = np.empty_like(local)
    done = np.zeros(len(nodes), bool)

    def visit(i):
        if done[i]:
            return
        p = parent[i]
        if p >= 0:
            visit(p)
            global_rest[i] = global_rest[p]@local[i]
        else:
            global_rest[i] = local[i]
        done[i] = True

    for i in range(len(nodes)):
        visit(i)
    return parent, local, global_rest


def append_accessor(doc, blob, data, kind):
    array = np.ascontiguousarray(data, dtype="<f4")
    if not np.isfinite(array).all():
        raise RuntimeError("Non-finite animation samples.")
    blob.extend(b"\x00"*((-len(blob)) % 4))
    offset = len(blob)
    raw = array.tobytes()
    blob.extend(raw)
    views = doc.setdefault("bufferViews", [])
    view_id = len(views)
    views.append({
        "buffer": 0,
        "byteOffset": offset,
        "byteLength": len(raw),
    })
    accessor = {
        "bufferView": view_id,
        "byteOffset": 0,
        "componentType": 5126,
        "count": len(array),
        "type": kind,
    }
    if kind == "SCALAR":
        accessor["min"] = [float(array.min())]
        accessor["max"] = [float(array.max())]
    accessors = doc.setdefault("accessors", [])
    result = len(accessors)
    accessors.append(accessor)
    return result


def export_geometry(rig, objects, path):
    if rig.animation_data is not None:
        rig.animation_data.action = None
    rig.data.pose_position = 'REST'
    for level, obj in enumerate(objects):
        coll = bpy.data.collections["LOD%d" % level]
        coll.hide_render = False
        coll.hide_viewport = False
        obj.hide_render = False
        obj.hide_viewport = False
        obj.hide_set(False)
        for mat in obj.data.materials:
            mat.use_backface_culling = True

    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    rig.hide_set(False)
    rig.select_set(True)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.context.scene.frame_set(1)

    try:
        operator = bpy.ops.export_scene.gltf
        properties = set(operator.get_rna_type().properties.keys())
    except Exception as exc:
        raise RuntimeError("Blender's glTF exporter is unavailable.") from exc

    requested = {
        "filepath": str(path),
        "export_format": 'GLB',
        "use_selection": True,
        "export_yup": True,
        "export_apply": False,
        "export_animations": False,
        "export_skins": True,
        "export_def_bones": True,
        "export_rest_position_armature": True,
        "export_armature_object_remove": False,
        "export_all_influences": False,
        "export_influence_nb": 4,
        "export_texcoords": True,
        "export_normals": True,
        "export_tangents": True,
        "export_materials": 'EXPORT',
        "export_image_format": 'AUTO',
        "export_extras": False,
        "export_cameras": False,
        "export_lights": False,
        "export_morph": False,
        "export_unused_images": False,
        "export_unused_textures": False,
        "export_vertex_color": 'NONE',
        "export_attributes": False,
        "export_draco_mesh_compression_enable": False,
        "export_meshopt_compression_enable": False,
    }
    kwargs = {k: v for k, v in requested.items() if k in properties}
    result = operator(**kwargs)
    if 'FINISHED' not in result or not path.is_file():
        raise RuntimeError("Blender glTF geometry export failed.")
    rig.data.pose_position = 'POSE'
    bpy.context.view_layer.update()


def sample_actions(doc, blob, rig):
    parent, local_rest, global_rest = global_matrices(doc)
    nodes = doc["nodes"]
    joint_indices = set()
    for skin in doc.get("skins", []):
        joint_indices.update(skin["joints"])

    mapping = {}
    for i in joint_indices:
        name = nodes[i].get("name", "")
        if name in mapping:
            raise RuntimeError("Duplicate exported joint "+name)
        mapping[name] = i
    missing = set(SK.names)-set(mapping)
    unexpected = set(mapping)-set(SK.names)
    if missing or unexpected:
        raise RuntimeError(
            "Exported deform skeleton mismatch: missing=%s extra=%s" %
            (sorted(missing), sorted(unexpected)))

    # C maps glTF joint-local coordinates into Blender bone-local space.
    # G_rest = YUP * B_rest * C. The same C is valid for every pose.
    corrections = {}
    for name, index in mapping.items():
        blender_rest = np.asarray(
            rig.data.bones[name].matrix_local, float)
        target = YUP@blender_rest
        c = np.linalg.inv(target)@global_rest[index]
        if np.linalg.norm(c[:3, 3]) > 2e-4:
            raise RuntimeError("Rest position mismatch at "+name)
        if abs(np.linalg.det(c[:3, :3])-1.) > 5e-4:
            raise RuntimeError("Invalid joint basis at "+name)
        c[:3, :3] = Rotation.from_matrix(c[:3, :3]).as_matrix()
        c[:3, 3] = 0.
        corrections[name] = c

        bone_parent = rig.data.bones[name].parent
        if bone_parent is not None:
            if parent[index] != mapping[bone_parent.name]:
                raise RuntimeError("Unexpected glTF hierarchy at "+name)

        # Animated glTF nodes must use TRS, never a matrix property.
        node = nodes[index]
        node.pop("matrix", None)
        rest = local_rest[index]
        rotation = Rotation.from_matrix(rest[:3, :3]).as_quat()
        node["rotation"] = rotation.tolist()
        node["translation"] = rest[:3, 3].tolist()
        node["scale"] = [1., 1., 1.]

    doc["animations"] = []
    scene = bpy.context.scene
    for clip in CLIPS:
        action = bpy.data.actions.get(clip)
        if action is None:
            raise RuntimeError("Missing action "+clip)
        activate_action(rig, action)
        duration = DURATIONS[clip]
        # Fast clips also carry their half-frame poses. With whole frames only,
        # straight interpolation dips the running foot 9 mm below ground.
        step = 2 if clip in ("walk", "run", "death") else 1
        count = duration*step+1
        sample_times = np.arange(count, dtype=np.float32)/(FPS*step)
        rotations = np.empty((count, SK.count, 4), float)
        hip_locations = np.empty((count, 3), float)

        for frame_index in range(count):
            set_time(scene, 1.+frame_index/step)
            for i, name in enumerate(SK.names):
                pb = rig.pose.bones[name]
                q = pb.rotation_quaternion
                rotations[frame_index, i] = [q.x, q.y, q.z, q.w]
            hip_locations[frame_index] = rig.pose.bones["hips"].location

        time_accessor = append_accessor(doc, blob, sample_times, "SCALAR")
        anim = {
            "name": clip,
            "samplers": [],
            "channels": [],
            "extras": {
                "loop": clip in LOOPS,
                "fps": FPS,
                "ground_speed": float(action.get("ground_speed", 0.)),
            },
        }

        def channel(index, path, data, dtype):
            output = append_accessor(doc, blob, data, dtype)
            sampler = len(anim["samplers"])
            anim["samplers"].append({
                "input": time_accessor,
                "output": output,
                "interpolation": "LINEAR",
            })
            anim["channels"].append({
                "sampler": sampler,
                "target": {"node": int(index), "path": path},
            })

        for i, name in enumerate(SK.names):
            if name == "root":
                continue
            index = mapping[name]
            local = local_rest[index]
            c = corrections[name][:3, :3]
            rest_rotation = Rotation.from_matrix(local[:3, :3]).as_matrix()
            basis = Rotation.from_quat(rotations[:, i]).as_matrix()
            posed = rest_rotation@c.T@basis@c
            q = Rotation.from_matrix(posed).as_quat()
            for k in range(1, len(q)):
                if np.dot(q[k-1], q[k]) < 0.:
                    q[k] *= -1.
            if clip in LOOPS:
                if np.dot(q[-2], q[0]) < 0.:
                    raise RuntimeError("Export quaternion loop winding: "+name)
                q[-1] = q[0]
            channel(index, "rotation", q, "VEC4")

            if name == "hips":
                location = (local[:3, 3][None, :]
                            +hip_locations@(rest_rotation@c.T).T)
                if clip in LOOPS:
                    location[-1] = location[0]
                channel(index, "translation", location, "VEC3")

        doc["animations"].append(anim)
        print("  %-7s %3d samples | %.3fs | %d channels" %
              (clip, count, duration/FPS, len(anim["channels"])),
              flush=True)

    for i, node in enumerate(nodes):
        if node.get("name") == "Rig":
            node.setdefault("extras", {}).update({
                "WALK_SPEED": WALK_SPEED,
                "RUN_SPEED": RUN_SPEED,
                "fps": FPS,
                "in_place": True,
            })
        if node.get("name") in ("LOD0", "LOD1", "LOD2"):
            node.setdefault("extras", {})["lod_index"] = int(node["name"][-1])

    doc.setdefault("asset", {}).setdefault("extras", {}).update({
        "asset_name": "Coelophysis astra",
        "WALK_SPEED": WALK_SPEED,
        "RUN_SPEED": RUN_SPEED,
        "animation_fps": FPS,
        "forward": "-Z",
        "up": "+Y",
        "in_place": True,
    })


def validate(doc, blob):
    names = [a["name"] for a in doc.get("animations", [])]
    if names != list(CLIPS):
        raise RuntimeError("Wrong animation names: "+str(names))
    mesh_nodes = [n for n in doc["nodes"] if "mesh" in n]
    if len(mesh_nodes) != 3:
        raise RuntimeError("Expected three exported game meshes.")
    for node in mesh_nodes:
        name = node.get("name", "")
        if name not in ("LOD0", "LOD1", "LOD2"):
            raise RuntimeError("Unexpected mesh node "+name)
        if "skin" not in node:
            raise RuntimeError("Unskinned mesh "+name)
        level = int(name[-1])
        mesh = doc["meshes"][node["mesh"]]
        triangles = 0
        for primitive in mesh["primitives"]:
            attrs = primitive["attributes"]
            required = {"POSITION", "NORMAL", "TANGENT", "TEXCOORD_0",
                        "JOINTS_0", "WEIGHTS_0"}
            if not required.issubset(attrs):
                raise RuntimeError("%s missing attributes %s" %
                                   (name, sorted(required-set(attrs))))
            if "JOINTS_1" in attrs or "WEIGHTS_1" in attrs:
                raise RuntimeError(name+": more than four influences exported")
            if primitive.get("mode", 4) != 4:
                raise RuntimeError(name+": primitive is not triangles")
            triangles += doc["accessors"][primitive["indices"]]["count"]//3
            mat = doc["materials"][primitive["material"]]
            mat["doubleSided"] = False
            if "normalTexture" not in mat:
                raise RuntimeError("Missing tangent normal texture on "+name)
            pbr = mat.get("pbrMetallicRoughness", {})
            if "baseColorTexture" not in pbr or "metallicRoughnessTexture" not in pbr:
                raise RuntimeError("Missing PBR atlas on "+name)
        limit = (15000, 6000, 2000)[level]
        if not .97*limit <= triangles <= limit:
            raise RuntimeError(name+": exported triangle count "+str(triangles))
        print("  %s: %d triangles, skin %d, tangents and PBR present" %
              (name, triangles, node["skin"]))

    for image in doc.get("images", []):
        if "bufferView" not in image or "uri" in image:
            raise RuntimeError("External texture dependency in GLB.")
    for animation in doc["animations"]:
        for channel in animation["channels"]:
            node = doc["nodes"][channel["target"]["node"]]
            if node.get("name") == "root":
                raise RuntimeError("Root motion exported.")
            if channel["target"]["path"] == "translation":
                if node.get("name") != "hips":
                    raise RuntimeError("Non-hip translation exported.")
        for sampler in animation["samplers"]:
            if sampler.get("interpolation") != "LINEAR":
                raise RuntimeError("Unexpected sampler interpolation.")
    if len(doc.get("buffers", [])) != 1:
        raise RuntimeError("GLB must contain a single embedded binary buffer.")


def main():
    started = time.monotonic()
    if not RIGGED.is_file():
        raise FileNotFoundError("Run 09_rig.py and 10_animate.py first.")
    bpy.ops.wm.open_mainfile(filepath=str(RIGGED))
    scene = bpy.context.scene
    scene.render.fps = FPS
    scene.render.fps_base = 1.
    rig = bpy.data.objects["Rig"]
    objects = enable_lods(bpy)
    WORK.mkdir(parents=True, exist_ok=True)
    temp = WORK/"coelophysis_export_geometry.glb"
    if temp.exists():
        temp.unlink()
    print("Exporting deform skeleton and PBR game meshes...", flush=True)
    export_geometry(rig, objects, temp)
    doc, blob = read_glb(temp)
    print("Sampling named actions at 30 fps (half frames for fast clips)...", flush=True)
    sample_actions(doc, blob, rig)
    validate(doc, blob)
    write_glb(GLB, doc, blob)
    final_doc, final_blob = read_glb(GLB)
    if final_doc["buffers"][0]["byteLength"] > len(final_blob):
        raise RuntimeError("Truncated final GLB binary.")
    temp.unlink(missing_ok=True)
    print("Wrote", GLB)
    print("WALK_SPEED %.3f | RUN_SPEED %.3f" % (WALK_SPEED, RUN_SPEED))
    print("08_export: PASS — %.2f MiB, %.1fs" %
          (GLB.stat().st_size/2**20, time.monotonic()-started), flush=True)


if __name__ == "__main__":
    main()
