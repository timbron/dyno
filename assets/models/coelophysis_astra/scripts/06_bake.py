"""Build the final three game atlases and the two-object-per-LOD blend.

Normal workflow:
    python3 01_sculpt.py
    python3 02_lods.py
    python3 02_wattles.py
    python3 03_check.py
    python3 06_bake.py
    python3 07_check_bake.py

Individual iteration:
    python3 06_bake.py --lod 0

02_wattles.py is also invoked automatically on a stage-one source.
Individual LOD bakes preserve previously baked levels.

The CPU baker rasterizes the game UVs directly, interpolates Blender's
MikkTSpace loop tangents, projects to the matching high-resolution solid,
and integrates the rest-space detail field. No Cycles bake operator or
per-object material compilation is needed.
"""
import sys
import os
import json
import time
import argparse
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
            "NUMEXPR_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(key, "1")

import bpy
import numpy as np
from PIL import Image
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.ndimage import distance_transform_edt
from scipy.spatial import cKDTree

from coelo_shape import BLEND, HIGH, ROOT, HIP, JAW_PIVOT
from coelo_skin import field
from coelo_atlas import SIZES, PADS, atlas, raster, unit

TEXTURES = ROOT / "textures"
SKINNED = ROOT / "source" / "coelophysis_skinned.blend"
BATCH = 48000


def parse_args():
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--")+1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lod", type=int, choices=(0, 1, 2))
    return parser.parse_args(argv)


def ensure_assembly():
    spec = importlib.util.spec_from_file_location(
        "_astra_wattles", HERE / "02_wattles.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.ensure(open_source=True)


def extract_source(level):
    collection = bpy.data.collections["LOD%d" % level]
    collection.hide_viewport = False
    jaw = bpy.data.objects["LOD%d_Mandible" % level]
    jaw.rotation_mode = 'XYZ'
    jaw.rotation_euler.x = 0.
    bpy.context.view_layer.update()

    body_parts, jaw_parts = [], []
    for obj in collection.objects:
        if obj.type != 'MESH':
            continue
        me = obj.data
        me.calc_loop_triangles()
        v = np.empty(len(me.vertices)*3, np.float32)
        f = np.empty(len(me.loop_triangles)*3, np.int32)
        me.vertices.foreach_get("co", v)
        me.loop_triangles.foreach_get("vertices", f)
        v = v.reshape(-1, 3).astype(float)
        matrix = np.asarray(obj.matrix_world, float)
        v = v@matrix[:3, :3].T+matrix[:3, 3]
        name = str(obj["anatomical_part"])
        part = {
            "name": name,
            "v": v,
            "f": f.reshape(-1, 3),
            "family": str(obj.get("surface_family", "skin")),
        }
        if obj == jaw or obj.parent == jaw:
            jaw_parts.append(part)
        else:
            body_parts.append(part)
    body_parts.sort(key=lambda p: (p["name"] != "Body", p["name"]))
    jaw_parts.sort(key=lambda p: (p["name"] != "Mandible", p["name"]))
    if not body_parts or not jaw_parts:
        raise RuntimeError("Missing independent body/jaw assemblies.")
    total = sum(len(p["f"]) for p in body_parts+jaw_parts)
    limit = (15000, 6000, 2000)[level]
    if not .97*limit <= total <= limit:
        raise RuntimeError("Invalid LOD%d source budget: %d" % (level, total))
    return body_parts, jaw_parts


def make_mesh(name, v, f, uv):
    v = np.ascontiguousarray(v, np.float32)
    f = np.ascontiguousarray(f, np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    me.loops.add(len(f)*3)
    me.loops.foreach_set("vertex_index", f.ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start",
                            np.arange(0, 3*len(f), 3, dtype=np.int32))
    me.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
    me.update(calc_edges=True)
    layer = me.uv_layers.new(name="UVMap")
    if hasattr(layer, "uv"):
        layer.uv.foreach_set("vector",
                             np.ascontiguousarray(uv, np.float32).ravel())
    else:
        layer.data.foreach_set("uv",
                               np.ascontiguousarray(uv, np.float32).ravel())
    me.uv_layers.active = layer
    me.update()
    return me


def build_object(collection, name, parts, uv, charts, offset, pivot):
    vertices, triangles = [], []
    part_indices = []
    inventory = []
    voff = 0
    foff = 0
    for index, p in enumerate(parts):
        v, f = p["v"], p["f"]
        vertices.append(v)
        triangles.append(f+voff)
        part_indices.extend([index]*len(f))
        inventory.append({
            "name": p["name"], "family": p["family"],
            "vertex_start": voff, "vertices": len(v),
            "face_start": foff, "triangles": len(f)
        })
        voff += len(v)
        foff += len(f)

    v = np.vstack(vertices)
    f = np.vstack(triangles).astype(np.int32)
    me = make_mesh(name, v-np.asarray(pivot), f, uv[offset:offset+len(f)])
    attr = me.attributes.new(name="AstraPart", type='INT', domain='FACE')
    attr.data.foreach_set("value", np.asarray(part_indices, np.int32))
    attr = me.attributes.new(name="AstraChart", type='INT', domain='FACE')
    attr.data.foreach_set(
        "value", np.ascontiguousarray(charts[offset:offset+len(f)], np.int32))
    obj = bpy.data.objects.new(name, me)
    collection.objects.link(obj)
    obj.location = pivot
    obj["parts_json"] = json.dumps(inventory, separators=(",", ":"))
    obj["triangle_count"] = len(f)
    obj["baked_game_mesh"] = True

    # Genuine MikkTSpace, as used by Blender's glTF exporter.
    me.calc_tangents(uvmap="UVMap")
    tangents = np.empty(len(me.loops)*3, np.float32)
    signs = np.empty(len(me.loops), np.float32)
    me.loops.foreach_get("tangent", tangents)
    me.loops.foreach_get("bitangent_sign", signs)
    normals = np.empty(len(me.vertices)*3, np.float32)
    me.vertices.foreach_get("normal", normals)
    normals = normals.reshape(-1, 3)
    tangents = tangents.reshape(-1, 3, 3)
    signs = signs.reshape(-1, 3)
    if not np.isfinite(tangents).all():
        raise RuntimeError("Non-finite MikkTSpace tangents on "+name)
    me.free_tangents()

    return obj, {
        "position": v[f].astype(np.float32),
        "normal": normals[f],
        "tangent": tangents,
        "sign": signs,
    }


def combine_buffers(body, jaw):
    return {k: np.concatenate((body[k], jaw[k]), axis=0) for k in body}


def vertex_normals(v, f):
    """Area-weighted smooth normals of the displaced high surface."""
    result = np.zeros((len(v), 3), np.float64)
    for start in range(0, len(f), 140000):
        tri = f[start:start+140000]
        a, b, c = (v[tri[:, j]] for j in range(3))
        n = np.cross(b-a, c-a)
        for j in range(3):
            np.add.at(result, tri[:, j], n)
    return unit(result).astype(np.float32)


class HighProjection:
    """Closest-surface transfer restricted to a single named high solid.

    The main high body uses an oriented, local tangent-plane reconstruction
    from its dense mesh samples. Small independent parts use exact nearest
    triangular surface projection with barycentric high vertex normals.
    """

    def __init__(self, v, f, dense=False):
        self.v = np.asarray(v, np.float32)
        self.f = np.asarray(f, np.int32)
        self.n = vertex_normals(self.v, self.f)
        self.dense = dense
        if dense:
            self.kd = cKDTree(self.v, leafsize=24, balanced_tree=True)
            self.tree = None
        else:
            self.tree = BVHTree.FromPolygons(
                self.v.tolist(), self.f.tolist(), all_triangles=True,
                epsilon=0.)
            self.kd = None

    def sample(self, p, low_normal):
        if not len(p):
            return p, low_normal
        if self.dense:
            distance, ix = self.kd.query(p, k=9, workers=4)
            hv = self.v[ix]
            hn = self.n[ix]
            d = hv-p[:, None, :]
            alignment = np.sum(hn*low_normal[:, None, :], axis=2)
            normal_distance = np.sum(d*low_normal[:, None, :], axis=2)
            lateral2 = np.maximum(
                np.sum(d*d, axis=2)-normal_distance**2, 0.)
            spacing2 = np.maximum(
                np.mean(lateral2[:, :5], axis=1, keepdims=True), 1.5e-8)
            weight = np.exp(-.84*lateral2/spacing2)
            weight *= np.clip((alignment-.10)/.72, 0., 1.)**2
            weight /= 1.+(distance/.006)**2
            sumw = weight.sum(axis=1)
            good = sumw > 1e-7
            weight /= np.maximum(sumw[:, None], 1e-12)
            normal = unit(np.sum(hn*weight[:, :, None], axis=1))
            delta = np.sum(normal_distance*weight, axis=1)
            pos = p+low_normal*delta[:, None]
            reliable = (good & (np.abs(delta) < .012)
                        & (np.sum(normal*low_normal, axis=1) > .16))
            normal[~reliable] = low_normal[~reliable]
            pos[~reliable] = p[~reliable]
            return pos.astype(np.float32), normal.astype(np.float32)

        coords = np.empty_like(p)
        face = np.full(len(p), -1, np.int32)
        for i, q in enumerate(p.tolist()):
            hit = self.tree.find_nearest(Vector(q))
            if hit is not None and hit[0] is not None:
                coords[i] = hit[0]
                face[i] = hit[2]
            else:
                coords[i] = q
        valid = face >= 0
        ff = self.f[np.maximum(face, 0)]
        a, b, c = (self.v[ff[:, j]] for j in range(3))
        e1, e2, delta = b-a, c-a, coords-a
        d00 = np.sum(e1*e1, axis=1)
        d01 = np.sum(e1*e2, axis=1)
        d11 = np.sum(e2*e2, axis=1)
        d20 = np.sum(delta*e1, axis=1)
        d21 = np.sum(delta*e2, axis=1)
        denom = np.maximum(d00*d11-d01*d01, 1e-28)
        wb = (d11*d20-d01*d21)/denom
        wc = (d00*d21-d01*d20)/denom
        w = np.stack((1.-wb-wc, wb, wc), axis=1)
        w = np.clip(w, 0., 1.)
        w /= np.maximum(np.sum(w, axis=1)[:, None], 1e-10)
        normal = unit(np.sum(self.n[ff]*w[:, :, None], axis=1))
        valid &= np.sum(normal*low_normal, axis=1) > .15
        normal[~valid] = low_normal[~valid]
        coords[~valid] = p[~valid]
        return coords, normal


class HighArchive:
    def __init__(self, path):
        self.path = path
        self.data = np.load(path, allow_pickle=False)
        names = self.data["part_names"].tolist()
        self.index = {name: i for i, name in enumerate(names)}
        self.cache = {}

    def get(self, name):
        if name in self.cache:
            return self.cache[name]
        if name == "Body":
            obj = HighProjection(self.data["high_vertices"],
                                 self.data["high_faces"], dense=True)
        else:
            if name not in self.index:
                raise RuntimeError("Missing matching high surface: "+name)
            i = self.index[name]
            obj = HighProjection(self.data["part_%03d_v" % i],
                                 self.data["part_%03d_f" % i])
        self.cache[name] = obj
        return obj

    def close(self):
        self.data.close()


def srgb_to_linear(c):
    return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)


def linear_to_srgb(c):
    c = np.clip(c, 0., 1.)
    return np.where(c <= .0031308, 12.92*c, 1.055*c**(1./2.4)-.055)


def interpolate(data, face, w):
    return np.einsum("nij,ni->nj", data[face], w, optimize=False)


def face_footprints(position, uv, size):
    e1 = position[:, 1]-position[:, 0]
    e2 = position[:, 2]-position[:, 0]
    a = (uv[:, 1]-uv[:, 0])*size
    b = (uv[:, 2]-uv[:, 0])*size
    determinant = a[:, 0]*b[:, 1]-a[:, 1]*b[:, 0]
    determinant = np.maximum(determinant, 1e-15)
    du = (e1*b[:, 1:2]-e2*a[:, 1:2])/determinant[:, None]
    dv = (-e1*b[:, 0:1]+e2*a[:, 0:1])/determinant[:, None]
    footprint = np.sqrt(.5*(np.sum(du*du, axis=1)+np.sum(dv*dv, axis=1)))
    return np.clip(footprint, .00006, .012).astype(np.float32)


def sample_detail(p, n, tangent, bitangent, footprint, part):
    """Four-point area integration and physical tangent derivatives.

    Samples are taken on a small tangent-plane diamond. Opposite samples
    provide centred height derivatives in metres/metre, not UV units.
    This works identically on rotated, mirrored and differently scaled charts.
    """
    count = len(p)
    delta = np.maximum(footprint*.335, .000075).astype(np.float32)
    offsets = delta[:, None]
    t = tangent*offsets
    b = bitangent*offsets
    sample_points = np.concatenate((p+t, p-t, p+b, p-b), axis=0)
    sample_normals = np.tile(n, (4, 1))
    sample_fp = np.tile(footprint, 4)
    colors, heights, roughness = field(
        sample_points, sample_normals, part, sample_fp)
    colors = colors.reshape(4, count, 3)
    heights = heights.reshape(4, count)
    roughness = roughness.reshape(4, count)
    color = linear_to_srgb(srgb_to_linear(colors).mean(axis=0))
    slope_t = (heights[0]-heights[1])/(2.*delta)
    slope_b = (heights[2]-heights[3])/(2.*delta)
    return color, roughness.mean(axis=0), slope_t, slope_b


def bake_arrays(parts, uv, buffers, high, level):
    size = SIZES[level]
    pixels, face, bary = raster(uv, size, conservative=True)
    if not len(pixels):
        raise RuntimeError("No painted texels.")
    print("  Raster samples: %s" % f"{len(pixels):,}", flush=True)

    n = size*size
    color = np.zeros((n, 3), np.uint8)
    normal = np.zeros((n, 3), np.uint8)
    orm = np.zeros((n, 3), np.uint8)
    filled = np.zeros(n, bool)
    fp = face_footprints(buffers["position"], uv.astype(float), size)
    boundaries = np.cumsum([len(p["f"]) for p in parts])
    part_index = np.searchsorted(boundaries, face, side="right")
    order = np.argsort(part_index, kind="stable")
    group_starts = np.r_[0, np.flatnonzero(
        part_index[order][1:] != part_index[order][:-1])+1, len(order)]

    for first, last in zip(group_starts[:-1], group_starts[1:]):
        ids = order[first:last]
        name = parts[int(part_index[ids[0]])]["name"]
        projection = high.get(name)
        if name in ("Body", "Mandible"):
            print("  Projecting %s: %s texels" %
                  (name, f"{len(ids):,}"), flush=True)

        for start in range(0, len(ids), BATCH):
            block = ids[start:start+BATCH]
            f = face[block]
            w = bary[block]
            target = pixels[block]
            p = interpolate(buffers["position"], f, w)
            ln = unit(interpolate(buffers["normal"], f, w))
            tangent = interpolate(buffers["tangent"], f, w)
            tangent -= ln*np.sum(ln*tangent, axis=1)[:, None]

            degenerate = np.linalg.norm(tangent, axis=1) < 1e-7
            if np.any(degenerate):
                ref = np.tile([0., 0., 1.], (degenerate.sum(), 1))
                nlocal = ln[degenerate]
                ref[np.abs(nlocal[:, 2]) > .85] = [0., 1., 0.]
                tangent[degenerate] = np.cross(ref, nlocal)
            tangent = unit(tangent)
            sign = np.sign(np.sum(buffers["sign"][f]*w, axis=1))
            sign[sign == 0.] = 1.
            bitangent = unit(np.cross(ln, tangent))*sign[:, None]

            hp, hn = projection.sample(p, ln)
            # Restrict the normal correction at rare back-facing nearest
            # points, preserving a valid positive-Z tangent-space normal.
            alignment = np.sum(hn*ln, axis=1)
            reliability = np.clip((alignment-.18)/.48, 0., 1.)
            hn = unit(ln+(hn-ln)*reliability[:, None])

            # The color field follows the high surface. The differential
            # frame is projected onto that same surface before integration.
            ht = unit(tangent-hn*np.sum(hn*tangent, axis=1)[:, None])
            hb = unit(np.cross(hn, ht))*sign[:, None]
            c, rough, st, sb = sample_detail(
                hp, hn, ht, hb, fp[f], name)

            micro = unit(hn-ht*st[:, None]-hb*sb[:, None])
            tx = np.sum(micro*tangent, axis=1)
            ty = np.sum(micro*bitangent, axis=1)
            tz = np.maximum(np.sum(micro*ln, axis=1), .075)
            tnormal = unit(np.column_stack((tx, ty, tz)))

            if not (np.isfinite(c).all() and np.isfinite(tnormal).all()
                    and np.isfinite(rough).all()):
                raise RuntimeError("Non-finite baked field on "+name)
            color[target] = np.clip(np.rint(c*255.), 1, 255).astype(np.uint8)
            normal[target] = np.clip(np.rint((tnormal*.5+.5)*255.),
                                     0, 255).astype(np.uint8)
            orm[target, 0] = 255
            orm[target, 1] = np.clip(np.rint(rough*255.), 1, 255).astype(np.uint8)
            orm[target, 2] = 0
            filled[target] = True

    if not filled[pixels].all():
        raise RuntimeError("Unfilled raster samples.")

    # Nearest valid samples extend through the full empty atlas. Each
    # chart's guaranteed independent margin is PADS[level] texels.
    valid = filled.reshape(size, size)
    nearest = distance_transform_edt(
        ~valid, return_distances=False, return_indices=True)
    lookup = (nearest[0]*size+nearest[1]).reshape(-1)
    maps = {}
    for channel, values in (("color", color), ("normal", normal), ("orm", orm)):
        maps[channel] = values[lookup].reshape(size, size, 3)
    return maps


def write_maps(maps, level):
    paths = {}
    TEXTURES.mkdir(parents=True, exist_ok=True)
    for channel, pixels in maps.items():
        path = TEXTURES / ("coelophysis_lod%d_%s.png" % (level, channel))
        # Pillow uses a top-left origin; Blender UVs use bottom-left.
        image = Image.fromarray(np.ascontiguousarray(pixels[::-1]))
        tmp = path.with_suffix(".building.png")
        image.save(tmp, format="PNG", compress_level=3)
        tmp.replace(path)
        paths[channel] = path
    return paths


def load_image(path, srgb):
    existing = bpy.data.images.get(path.name)
    if existing is not None and existing.users == 0:
        bpy.data.images.remove(existing)
    image = bpy.data.images.load(str(path), check_existing=False)
    image.name = path.name
    image.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
    image.alpha_mode = 'NONE'
    image.filepath = "//../textures/"+path.name
    return image


def baked_material(level, paths):
    mat = bpy.data.materials.new("Coelophysis_Astra_LOD%d" % level)
    mat.use_nodes = True
    mat.diffuse_color = (.19, .15, .085, 1.)
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    out.location = (620, 40)
    bs = nodes.new("ShaderNodeBsdfPrincipled")
    bs.location = (300, 40)
    bs.inputs["Metallic"].default_value = 0.
    if "Specular IOR Level" in bs.inputs:
        bs.inputs["Specular IOR Level"].default_value = .35
    links.new(bs.outputs["BSDF"], out.inputs["Surface"])
    uv = nodes.new("ShaderNodeUVMap")
    uv.uv_map = "UVMap"
    uv.location = (-880, 50)

    textures = {}
    for channel, y in (("color", 360), ("normal", 0), ("orm", -360)):
        tex = nodes.new("ShaderNodeTexImage")
        tex.name = "Astra_"+channel
        tex.label = {
            "color": "Base Color | sRGB",
            "normal": "OpenGL tangent normal | Non-Color",
            "orm": "AO / Roughness / Metallic | Non-Color"
        }[channel]
        tex.image = load_image(paths[channel], channel == "color")
        tex.location = (-620, y)
        tex.extension = 'EXTEND'
        tex.interpolation = 'Linear'
        links.new(uv.outputs["UV"], tex.inputs["Vector"])
        textures[channel] = tex

    links.new(textures["color"].outputs["Color"], bs.inputs["Base Color"])
    normal = nodes.new("ShaderNodeNormalMap")
    normal.location = (-145, -25)
    normal.space = 'TANGENT'
    normal.uv_map = "UVMap"
    normal.inputs["Strength"].default_value = 1.
    links.new(textures["normal"].outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], bs.inputs["Normal"])

    separate = nodes.new("ShaderNodeSeparateColor")
    separate.mode = 'RGB'
    separate.location = (-145, -350)
    links.new(textures["orm"].outputs["Color"], separate.inputs["Color"])
    links.new(separate.outputs[1], bs.inputs["Roughness"])
    links.new(separate.outputs[2], bs.inputs["Metallic"])

    mat["atlas_resolution"] = SIZES[level]
    mat["texture_normal_convention"] = "OpenGL +Y"
    mat["texture_orm"] = "R=AO(1), G=roughness, B=metallic(0)"
    return mat


def remove_level(level):
    coll = bpy.data.collections.get("LOD%d" % level)
    if coll is None:
        return
    for obj in list(coll.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.collections.remove(coll)
    for datablocks in (bpy.data.meshes, bpy.data.materials, bpy.data.images):
        for block in list(datablocks):
            if block.users == 0:
                datablocks.remove(block)


def prepare_output(partial):
    if partial and SKINNED.is_file():
        bpy.ops.wm.open_mainfile(filepath=str(SKINNED))
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.
    scene.unit_settings.length_unit = 'METERS'
    scene["asset"] = "Coelophysis astra"
    scene["stage"] = "02_BAKED_GAME"
    scene["hip_joint_right"] = list(HIP)
    scene["hip_joint_left"] = [-HIP[0], HIP[1], HIP[2]]
    scene["jaw_pivot"] = list(JAW_PIVOT)
    scene["jaw_open_degrees"] = -30.
    scene["coordinate_convention"] = "Metres, +Y anterior, +Z dorsal"
    return scene


def build_level(scene, level, source, high):
    t = time.monotonic()
    body_parts, jaw_parts = source
    parts = body_parts+jaw_parts
    print("\nLOD%d -- %dx%d" % (level, SIZES[level], SIZES[level]), flush=True)
    remove_level(level)
    uv, charts, density = atlas(parts, level)
    coll = bpy.data.collections.new("LOD%d" % level)
    scene.collection.children.link(coll)

    body, body_buffers = build_object(
        coll, "LOD%d_Body" % level, body_parts, uv, charts, 0, (0., 0., 0.))
    body_faces = len(body.data.polygons)
    jaw, jaw_buffers = build_object(
        coll, "LOD%d_Jaw" % level, jaw_parts, uv, charts,
        body_faces, JAW_PIVOT)
    jaw.rotation_mode = 'XYZ'
    jaw["hinge_axis"] = "local X"
    jaw["open_angle_degrees"] = -30.
    jaw["closed_angle_degrees"] = 0.
    jaw["hinge_position_m"] = list(JAW_PIVOT)

    buffers = combine_buffers(body_buffers, jaw_buffers)
    del body_buffers, jaw_buffers
    maps = bake_arrays(parts, uv, buffers, high, level)
    paths = write_maps(maps, level)
    mat = baked_material(level, paths)
    body.data.materials.append(mat)
    jaw.data.materials.append(mat)

    total = len(body.data.polygons)+len(jaw.data.polygons)
    coll["triangle_count"] = total
    coll["atlas_size"] = SIZES[level]
    coll["atlas_margin"] = PADS[level]
    coll["atlas_charts"] = int(charts.max()+1)
    coll["atlas_body_pixels_per_metre"] = float(density)
    coll["atlas_coverage"] = float(
        np.abs((uv[:, 1, 0]-uv[:, 0, 0])*(uv[:, 2, 1]-uv[:, 0, 1])-
               (uv[:, 1, 1]-uv[:, 0, 1])*(uv[:, 2, 0]-uv[:, 0, 0])).sum()*.5)
    coll["jaw_pivot_m"] = list(JAW_PIVOT)
    coll["hip_joint_m"] = list(HIP)
    coll["stage2_wattles"] = 1
    print("  LOD%d: %d triangles, two objects, one material, %.1fs" %
          (level, total, time.monotonic()-t), flush=True)


def main():
    args = parse_args()
    started = time.monotonic()
    levels = [args.lod] if args.lod is not None else [0, 1, 2]
    ensure_assembly()
    source = {level: extract_source(level) for level in levels}
    scene = prepare_output(args.lod is not None)

    high = HighArchive(HIGH)
    try:
        for level in levels:
            build_level(scene, level, source[level], high)
    finally:
        high.close()

    existing = [i for i in range(3)
                if bpy.data.collections.get("LOD%d" % i) is not None]
    active = min(existing)
    for i in existing:
        coll = bpy.data.collections["LOD%d" % i]
        coll.hide_render = i != active
        coll.hide_viewport = i != active
    scene["baked_lods"] = existing
    bpy.context.view_layer.update()
    body = bpy.data.objects["LOD%d_Body" % active]
    body.select_set(True)
    bpy.context.view_layer.objects.active = body

    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.shading.type = 'SOLID'
                space.shading.color_type = 'TEXTURE'
                space.clip_start = .001
                space.clip_end = 100.
                space.region_3d.view_distance = 2.2
                space.region_3d.view_location = (0., -.10, .360)

    SKINNED.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(SKINNED), compress=True)
    print("\nWrote", SKINNED)
    print("Total bake elapsed %.1fs" % (time.monotonic()-started), flush=True)


if __name__ == "__main__":
    main()
