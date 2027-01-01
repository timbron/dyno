"""Shared helpers for the Dyno plant builders (Blender 5.3, run with the bpy module).

Vertex colour on every mesh (for the foliage shader):
  R sway weight (0 rooted, 1 free tip)   G phase per branch   B leaf flutter   A ambient occlusion
"""
import math
import os
import tempfile

import bpy
import numpy as np
from PIL import Image
from scipy import ndimage

OUT = os.environ.get("PLANT_OUT", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TEX = os.path.join(OUT, "textures")
SRC = os.path.join(OUT, "source")
TMP = tempfile.mkdtemp(prefix="dyno_plants_")
for d in (OUT, TEX, SRC):
    os.makedirs(d, exist_ok=True)


def hexrgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)]) / 255.0


def lin(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def norm(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.where(n < 1e-9, 1, n)


def rot(v, axis, ang):
    """Rotate vectors v about axis by ang (radians)."""
    axis = norm(axis)
    v = np.asarray(v, float)
    c, s = math.cos(ang), math.sin(ang)
    return v * c + np.cross(axis, v) * s + np.outer(v @ axis, axis).reshape(v.shape) * (1 - c)


def frame(d, up=(0, 0, 1)):
    """Side and up vectors for a direction."""
    d = norm(d)
    up = np.asarray(up, float)
    if abs(d @ up) > 0.95:
        up = np.array([1.0, 0, 0])
    s = norm(np.cross(d, up))
    return s, norm(np.cross(s, d))


class Builder:
    def __init__(self):
        self.v, self.n, self.uv, self.c, self.f, self.m = [], [], [], [], [], []
        self.count = 0

    def add(self, v, n, uv, c, tris, mat=0):
        v = np.asarray(v, float)
        c = np.asarray(c, float)
        if c.ndim == 1:
            c = np.tile(c, (len(v), 1))
        self.v.append(v)
        self.n.append(np.asarray(n, float))
        self.uv.append(np.asarray(uv, float))
        self.c.append(c)
        self.f.append(np.asarray(tris, int) + self.count)
        self.m.append(np.full(len(tris), mat))
        self.count += len(v)

    @property
    def tris(self):
        return sum(len(f) for f in self.f)

    def object(self, name, mats):
        v = np.concatenate(self.v)
        f = np.concatenate(self.f)
        me = bpy.data.meshes.new(name)
        me.from_pydata(v.tolist(), [], f.tolist())
        idx = f.reshape(-1)
        uv = me.uv_layers.new(name="UVMap")
        uv.data.foreach_set("uv", np.concatenate(self.uv)[idx].astype("f").ravel())
        col = me.color_attributes.new("Wind", "FLOAT_COLOR", "POINT")
        col.data.foreach_set("color", np.concatenate(self.c).astype("f").ravel())
        me.color_attributes.active_color = col
        for m in mats:
            me.materials.append(m)
        me.polygons.foreach_set("material_index", np.concatenate(self.m).astype("i"))
        me.polygons.foreach_set("use_smooth", np.ones(len(f), dtype=bool))
        me.update()
        me.normals_split_custom_set_from_vertices(norm(np.concatenate(self.n)).tolist())
        ob = bpy.data.objects.new(name, me)
        bpy.context.scene.collection.objects.link(ob)
        return ob


def tube(b, pts, radii, sides, uvrect, vcoords, col, mat=0, cap=False, lobes=None):
    """Swept tube. uvrect = (u0, u1); vcoords = V per ring; col = colour per ring or single."""
    pts = np.asarray(pts, float)
    k = len(pts)
    t = np.gradient(pts, axis=0)
    t = norm(t)
    s, u = frame(t[0])
    ang = np.linspace(0, 2 * math.pi, sides + 1)
    V, N, UV, C = [], [], [], []
    col = np.asarray(col, float)
    for i in range(k):
        s = norm(s - t[i] * (s @ t[i]))
        u = np.cross(t[i], s)
        ring = np.outer(np.cos(ang), s) + np.outer(np.sin(ang), u)
        r = radii[i] * np.ones(sides + 1)
        if lobes is not None:
            r = r * lobes(i, ang)
        V.append(pts[i] + ring * r[:, None])
        N.append(ring)
        UV.append(np.stack([uvrect[0] + (uvrect[1] - uvrect[0]) * ang / (2 * math.pi),
                            np.full(sides + 1, vcoords[i])], 1))
        C.append(np.tile(col if col.ndim == 1 else col[i], (sides + 1, 1)))
    T = []
    w = sides + 1
    for i in range(k - 1):
        for j in range(sides):
            a, bb, c, d = i * w + j, i * w + j + 1, (i + 1) * w + j + 1, (i + 1) * w + j
            T += [(a, bb, c), (a, c, d)] if radii[i + 1] > 1e-5 else [(a, bb, d)]
    V, N, UV, C = map(np.concatenate, (V, N, UV, C))
    b.add(V, N, UV, C, T, mat)
    if cap:
        base = (k - 1) * w
        cv = np.vstack([V[base:base + sides], pts[-1]])
        b.add(cv, np.tile(t[-1], (len(cv), 1)),
              np.vstack([UV[base:base + sides], [np.mean(uvrect), vcoords[-1]]]),
              np.tile(C[-1], (len(cv), 1)),
              [(j, (j + 1) % sides, sides) for j in range(sides)], mat)


def card(b, base, d, up, length, width, rect, segs, col0, col1, bend=0.0, fold=0.0,
         centre=None, mat=0, halves=True, normal_mix=0.7):
    """Leaf or spray card. rect = (u0, v0, u1, v1), base of the plant part at v0.
    bend curves the tip down (radians), fold lifts the edges."""
    s, u = frame(d, up)
    xs = np.array([-0.5, 0, 0.5]) if halves else np.array([-0.5, 0.5])
    pos = np.asarray(base, float).copy()
    dd = norm(d)
    V, N, UV, C = [], [], [], []
    for i in range(segs + 1):
        f = i / segs
        for x in xs:
            p = pos + s * x * width + u * abs(x) * 2 * fold * width * 0.5
            V.append(p)
            n = norm(u - s * np.sign(x) * fold)
            if centre is not None:
                n = norm(n * (1 - normal_mix) + norm(p - centre) * normal_mix)
            N.append(n)
            UV.append((rect[0] + (rect[2] - rect[0]) * (x + 0.5), rect[1] + (rect[3] - rect[1]) * f))
            C.append(np.asarray(col0) * (1 - f) + np.asarray(col1) * f)
        pos = pos + dd * length / segs
        dd = rot(dd, s, -bend / segs)
        u = np.cross(s, dd)
    w = len(xs)
    T = []
    for i in range(segs):
        for j in range(w - 1):
            a = i * w + j
            T += [(a, a + 1, a + w + 1), (a, a + w + 1, a + w)]
    b.add(V, N, UV, C, T, mat)


# ---------- textures ----------

def dilate(rgb, alpha, thr=0.4):
    """Fill colour outwards from opaque texels so mip-maps do not pick up black edges."""
    _, (iy, ix) = ndimage.distance_transform_edt(alpha < thr, return_indices=True)
    return rgb[iy, ix]


def soften(nm, k):
    """Blend a normal map towards flat."""
    v = (nm * 2 - 1) * [k, k, 1]
    return norm(v) * 0.5 + 0.5


def mute(rgb, k=0.80):
    """Pull saturation down: the project palette has no saturated greens."""
    g = (rgb @ np.array([0.30, 0.59, 0.11]))[..., None]
    return g + (rgb - g) * k


def save(arr, name, folder=TEX):
    p = os.path.join(folder, name)
    Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype("uint8")).save(p, optimize=True)
    return p


def height_to_normal(h, strength, wrap=("wrap", "wrap")):
    gx = np.gradient(np.pad(h, 1, mode="wrap"), axis=1)[1:-1, 1:-1]
    gy = np.gradient(np.pad(h, 1, mode="wrap"), axis=0)[1:-1, 1:-1]
    n = norm(np.dstack([-gx * strength, gy * strength, np.ones_like(h)]))
    return n * 0.5 + 0.5


def tile_noise(shape, scale, seed, octaves=4):
    """Tileable value noise. scale = (cells_y, cells_x)."""
    rng = np.random.default_rng(seed)
    out = np.zeros(shape)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        cy, cx = int(scale[0] * 2 ** o), int(scale[1] * 2 ** o)
        if cy > shape[0] or cx > shape[1]:
            break
        g = rng.random((cy, cx))
        y = np.arange(shape[0]) * cy / shape[0]
        x = np.arange(shape[1]) * cx / shape[1]
        out += amp * ndimage.map_coordinates(g, np.meshgrid(y, x, indexing="ij"), order=1, mode="grid-wrap")
        tot += amp
        amp *= 0.5
    return out / tot


# ---------- Blender scene ----------

def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for m in ("io_scene_gltf2", "cycles"):
        bpy.ops.preferences.addon_enable(module=m)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.device = "CPU"
    s.render.threads_mode = "AUTO"
    s.unit_settings.system = "METRIC"


def emission_material(mode):
    """Bake helper: 'albedo' (vertex colour x AO) or 'normal' (view-space normal)."""
    m = bpy.data.materials.new("bake_" + mode)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(em.outputs[0], out.inputs[0])
    if mode == "albedo":
        a = nt.nodes.new("ShaderNodeVertexColor")
        a.layer_name = "Col"
        ao = nt.nodes.new("ShaderNodeAmbientOcclusion")
        ao.inputs["Distance"].default_value = 0.05
        ao.samples = 6
        nt.links.new(a.outputs[0], ao.inputs["Color"])
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs["Factor"].default_value = 0.6
        nt.links.new(a.outputs[0], mix.inputs["A"])
        nt.links.new(ao.outputs["Color"], mix.inputs["B"])
        nt.links.new(mix.outputs["Result"], em.inputs[0])
    else:
        g = nt.nodes.new("ShaderNodeNewGeometry")
        ma = nt.nodes.new("ShaderNodeVectorMath")
        ma.operation = "MULTIPLY_ADD"
        ma.inputs[1].default_value = (0.5, 0.5, 0.5)
        ma.inputs[2].default_value = (0.5, 0.5, 0.5)
        nt.links.new(g.outputs["Normal"], ma.inputs[0])
        nt.links.new(ma.outputs[0], em.inputs[0])
    return m


def bake_card(verts, tris, cols, wh, res, name, samples=24):
    """Render high-detail geometry (lying in XY, facing +Z) to RGBA albedo and normal arrays.
    wh = size in metres, geometry spans x -w/2..w/2, y 0..h."""
    sc = bpy.context.scene
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(verts).tolist(), [], np.asarray(tris).tolist())
    ca = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    c4 = np.hstack([lin(np.clip(cols, 0, 1)), np.ones((len(cols), 1))])
    ca.data.foreach_set("color", c4.astype("f").ravel())
    ob = bpy.data.objects.new(name, me)
    sc.collection.objects.link(ob)
    cam = bpy.data.objects.new("bakecam", bpy.data.cameras.new("bakecam"))
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = max(wh)
    cam.location = (0, wh[1] / 2, 5)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.render.resolution_x, sc.render.resolution_y = res
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGBA"
    sc.cycles.use_denoising = False
    sc.cycles.samples = samples
    res_out = []
    for mode in ("albedo", "normal"):
        me.materials.clear()
        me.materials.append(emission_material(mode))
        sc.view_settings.view_transform = "Standard" if mode == "albedo" else "Raw"
        sc.render.filepath = os.path.join(TMP, f"{name}_{mode}.png")
        bpy.ops.render.render(write_still=True)
        res_out.append(np.asarray(Image.open(sc.render.filepath).convert("RGBA")) / 255.0)
    bpy.data.objects.remove(ob)
    bpy.data.objects.remove(cam)
    return res_out


def pbr_material(name, albedo, normal, cutout=False, rough=0.85, nstrength=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    p = nt.nodes["Principled BSDF"]
    p.inputs["Roughness"].default_value = rough
    p.inputs["Metallic"].default_value = 0.0
    t = nt.nodes.new("ShaderNodeTexImage")
    t.image = bpy.data.images.load(albedo)
    nt.links.new(t.outputs["Color"], p.inputs["Base Color"])
    if cutout:
        g = nt.nodes.new("ShaderNodeMath")
        g.operation = "GREATER_THAN"
        g.inputs[1].default_value = 0.4
        nt.links.new(t.outputs["Alpha"], g.inputs[0])
        nt.links.new(g.outputs[0], p.inputs["Alpha"])
    if normal:
        ni = nt.nodes.new("ShaderNodeTexImage")
        ni.image = bpy.data.images.load(normal)
        ni.image.colorspace_settings.name = "Non-Color"
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.inputs["Strength"].default_value = nstrength
        nt.links.new(ni.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], p.inputs["Normal"])
    m.use_backface_culling = not cutout
    return m


def export(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.gltf(
        filepath=os.path.join(OUT, name + ".glb"), export_format="GLB", use_selection=True,
        export_apply=True, export_yup=True, export_vertex_color="ACTIVE",
        export_all_vertex_colors=False, export_tangents=False, export_image_format="NONE",
        export_animations=False)
    for o in objs:                    # open the .blend on the full-detail model only
        hide = not o.name.endswith("LOD0")
        o.hide_viewport = o.hide_render = hide
    # Textures live once, in textures/. The .blend links to them by relative path.
    bpy.context.preferences.filepaths.save_version = 0
    path = os.path.join(SRC, name + ".blend")
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    bpy.ops.file.make_paths_relative()
    bpy.ops.wm.save_as_mainfile(filepath=path, compress=True)
    print(name, {o.name: len(o.data.polygons) for o in objs},
          os.path.getsize(os.path.join(OUT, name + ".glb")) // 1024, "KB")
