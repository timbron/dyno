"""Stage 2 organic accessory assembly.

Run after 01_sculpt.py and 02_lods.py, before 03_check.py.
06_bake.py also invokes ensure() automatically.

The stage-one body and mandible are retained without further reduction.
Accessory triangle reservations keep the complete assembly inside each
game budget. This script supports both freshly rebuilt sources and an
in-place update of the previous wattle revision.
"""
import sys
import json
import math
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree

import coelo_shape as shape
from coelo_shape import (
    BLEND, HIGH, EYE, EYE_R, JAW_PIVOT, CLAWS, profile,
    jaw_dimensions, orient_closed, bilateral, bezier_solid
)
from coelo_skin import SKIN_REVISION

VERSION = 2
SHELL_NAMES = (
    "Dentary_Frill", "Wattle_Throat", "Wattle_Long", "Wattle_Short"
)


def load_lod_tools():
    spec = importlib.util.spec_from_file_location(
        "_astra_lod_tools", HERE / "02_lods.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def arrays(obj):
    me = obj.data
    me.calc_loop_triangles()
    v = np.empty(len(me.vertices)*3, np.float32)
    f = np.empty(len(me.loop_triangles)*3, np.int32)
    me.vertices.foreach_get("co", v)
    me.loop_triangles.foreach_get("vertices", f)
    v = v.reshape(-1, 3).astype(float)
    m = np.asarray(obj.matrix_world, float)
    return v@m[:3, :3].T+m[:3, 3], f.reshape(-1, 3)


def make_tree(v, f):
    return BVHTree.FromPolygons(v.tolist(), f.tolist(),
                                all_triangles=True, epsilon=0.)


def smooth(a, b, x):
    t = np.clip((x-a)/(b-a), 0., 1.)
    return t*t*(3.-2.*t)


def capped_rings(rings):
    """Closed longitudinal loft with individually capped convex ends."""
    rings = np.asarray(rings, float)
    count, sides, _ = rings.shape
    v = rings.reshape(-1, 3)
    v = np.vstack((v, rings[0].mean(axis=0), rings[-1].mean(axis=0)))
    first, last = len(v)-2, len(v)-1
    faces = []
    for i in range(count-1):
        for j in range(sides):
            a = i*sides+j
            b = i*sides+(j+1) % sides
            c, d = b+sides, a+sides
            if (i+j) & 1:
                faces.extend(((a, b, d), (b, c, d)))
            else:
                faces.extend(((a, b, c), (a, c, d)))
    for j in range(sides):
        k = (j+1) % sides
        faces.append((first, k, j))
        offset = (count-1)*sides
        faces.append((last, offset+j, offset+k))
    v[np.abs(v[:, 0]) < 1e-12, 0] = 0.
    return orient_closed(v, np.asarray(faces, np.int32))


# Exposed silhouette coordinates: longitudinal Y and depth in millimetres.
# Several consecutive stations are deliberately spent around each hanging
# tip and valley. The two largest fleshy folds have different inclinations,
# widths and round-off radii; the rear transitions through broad scallops.
JAW_PROFILE = np.array([
    [.8480, 1.5],
    [.8535, 4.0],
    [.8595, 5.2],
    [.8665, 3.6],
    [.8745, 6.5],
    [.8800, 6.0],
    [.8850, 4.8],
    [.8900, 8.2],
    [.8940, 11.9],
    [.8975, 12.4],
    [.9020, 9.6],
    [.9050, 10.7],
    [.9090, 17.0],
    [.9130, 28.0],
    [.9160, 33.4],
    [.9185, 35.0],
    [.9210, 34.1],
    [.9235, 28.8],
    [.9265, 18.0],
    [.9295, 12.7],
    [.9320, 14.1],
    [.9350, 21.5],
    [.9385, 25.0],
    [.9415, 23.6],
    [.9475, 8.3],
    [.9540, 1.7],
], dtype=np.float64)

THROAT_PROFILE = np.array([
    [.7540, 1.6],
    [.7610, 6.9],
    [.7665, 7.6],
    [.7730, 4.0],
    [.7805, 8.8],
    [.7865, 8.2],
    [.7960, 4.8],
    [.8050, 1.6],
], dtype=np.float64)

_JAW_DEPTH = PchipInterpolator(JAW_PROFILE[:, 0], JAW_PROFILE[:, 1])
_THROAT_DEPTH = PchipInterpolator(THROAT_PROFILE[:, 0], THROAT_PROFILE[:, 1])


def hem_drift(y, jaw):
    """Longitudinal flesh sweep, with mirrored lateral fullness.

    Y is the visible hem position. Root locations are offset in Y so that
    the lappets hang at different angles. The X centre stays exactly zero.
    """
    if jaw:
        gate = smooth(.848, .860, y)*(1.-smooth(.944, .954, y))
        large = .0042*np.exp(-((y-.918)/.0135)**2)
        small = -.0020*np.exp(-((y-.939)/.0082)**2)
        wave = .00078*np.sin((y-.855)*135.)
        return gate*(large+small+wave)
    gate = smooth(.754, .763, y)*(1.-smooth(.796, .805, y))
    return gate*(.0015*np.sin((y-.756)*128.)+.0006)


def sheet_section(y, depth, level, jaw, sides):
    """Convex cross-section with full roots and a thinner rounded hem."""
    shift = float(hem_drift(y, jaw))
    root_y = y-shift
    if jaw:
        skin_root = float(jaw_dimensions(root_y, max(0, level))[0])
        skin_hem = float(jaw_dimensions(y, max(0, level))[0])
        insertion = .00735 if level < 2 else .0090
        root_radius = (.00396+.00042*math.sin((y-.850)*99.)
                       +.00028*math.cos((y-.848)*171.))
        terminal = .00158+.00020*math.cos((y-.852)*143.)
        terminal += .00023*math.exp(-((y-.9185)/.0048)**2)
        terminal += .00014*math.exp(-((y-.9385)/.0043)**2)
    else:
        skin_root = float(profile(root_y)[2])
        skin_hem = float(profile(y)[2])
        insertion = .0075
        root_radius = .0036+.0003*math.sin((y-.755)*167.)
        terminal = .00167+.00014*math.sin((y-.755)*129.)

    terminal = max(terminal, .00135)
    upper = skin_root+insertion
    lower = skin_hem-depth
    total = upper-lower

    if sides == 4:
        # The hem is thicker than 2.5 mm even on the far shell.
        r = root_radius*.91
        t = max(.00138, terminal)
        x = np.array([r, t, -t, -r])
        z = np.array([upper, lower, lower, upper])
        yy = np.array([root_y, y, y, root_y])
        return np.column_stack((x, yy, z))

    # Rounded longitudinal shoulder and hem. The broad root is buried
    # inside the parent, so only the taper and rounded edges are visible.
    shoulder_drop = min(.00225, total*.22)
    hem_rise = min(.00157+.00016*math.sin((y-.850)*105.), total*.17)
    root = root_radius
    ridge = max(.00140, terminal)

    x = np.array([0., root, ridge, 0., -ridge, -root])
    z = np.array([upper, upper-shoulder_drop,
                  lower+hem_rise, lower,
                  lower+hem_rise, upper-shoulder_drop])
    amount = (upper-z)/max(total, .0001)
    yy = root_y+shift*amount
    ring = np.column_stack((x, yy, z))

    if sides == 6:
        return ring

    # High-only rounded bevels. Two samples around each cross-sectional
    # corner keep the high projection continuous across the transition.
    dense = []
    for j in range(6):
        before = ring[(j-1) % 6]
        point = ring[j]
        after = ring[(j+1) % 6]
        dense.append(.17*before+.83*point)
        dense.append(.83*point+.17*after)
    dense = np.asarray(dense, float)
    dense[np.abs(dense[:, 0]) < 1e-12, 0] = 0.
    return dense


def frill(level, jaw):
    stations = JAW_PROFILE if jaw else THROAT_PROFILE
    fn = _JAW_DEPTH if jaw else _THROAT_DEPTH

    if level == -1:
        n = 115 if jaw else 47
        ys = np.unique(np.r_[stations[:, 0],
                             np.linspace(stations[0, 0], stations[-1, 0], n)])
        sides = 12
    elif level == 0:
        ys = stations[:, 0]
        sides = 6 if jaw else 4
    elif level == 1:
        indices = ([0, 2, 3, 4, 6, 9, 11, 12, 14,
                    15, 16, 18, 19, 21, 22, 23, 24, 25]
                   if jaw else [0, 2, 3, 4, 5, 7])
        ys = stations[indices, 0]
        sides = 4
    elif level == 2 and jaw:
        ys = stations[[0, 4, 10, 15, 19, 25], 0]
        sides = 4
    else:
        raise ValueError("Invalid frill resolution")

    depths = fn(ys)*.001
    rings = [
        sheet_section(float(y), float(d), level, jaw, sides)
        for y, d in zip(ys, depths)
    ]
    v, f = capped_rings(rings)
    if level >= 0:
        v, f = shape._accessory_margin(v, f, mirror_self=True)
    return v, f


def strand(level, long):
    """Hanging fleshy cords, with a thicker root and rounded distal bulb."""
    if long:
        y0 = .723
        exposed = .075
        ctrl = np.array([
            [0., .0000, .00450],
            [.09, -.0006, .00510],
            [.18, -.0019, .00475],
            [.38, -.0057, .00395],
            [.62, -.0098, .00360],
            [.76, -.0137, .00380],
            [.88, -.0184, .00438],
            [.944, -.0210, .00410],
            [.980, -.0222, .00285],
            [1., -.0228, .00000],
        ])
        if level == -1:
            ts = np.linspace(.032, .989, 39)
        elif level == 0:
            ts = np.array([.059, .195, .485, .756, .901, .975])
        elif level == 1:
            ts = np.array([.095, .535, .938])
        else:
            ts = np.array([.10, .875])
    else:
        y0 = .698
        exposed = .0255
        ctrl = np.array([
            [0., .0000, .00370],
            [.17, -.0003, .00415],
            [.37, -.0017, .00358],
            [.67, -.0033, .00294],
            [.85, -.0042, .00335],
            [.95, -.0053, .00276],
            [1., -.0057, .00000],
        ])
        if level == -1:
            ts = np.linspace(.065, .98, 25)
        elif level == 0:
            ts = np.array([.10, .355, .775, .945])
        elif level == 1:
            ts = np.array([.12, .53, .922])
        else:
            raise ValueError("Short strand is omitted at LOD2.")

    sides = {-1: 16, 0: 6, 1: 6, 2: 4}[level]
    surface = float(profile(y0)[2])
    root_z = surface+.009
    tip_z = surface-exposed
    fn = PchipInterpolator(ctrl[:, 0], ctrl[:, 1:], axis=0)
    rings = []
    for t in ts:
        back, radius = fn(t)
        angle = np.arange(sides)*2.*np.pi/sides+np.pi/2.
        # Slight lateral compression and a curved longitudinal silhouette.
        # The extreme +/-X coordinates are always exact mirror partners.
        x = radius*.97*np.cos(angle)
        y = y0+back+radius*np.sin(angle)
        z = np.full(sides, root_z+(tip_z-root_z)*t)
        x[np.abs(x) < 1e-12] = 0.
        rings.append(np.column_stack((x, y, z)))

    v, f = shape._loft(
        rings, (0., y0, root_z), (0., y0+ctrl[-1, 1], tip_z))
    v[np.abs(v[:, 0]) < 1e-12, 0] = 0.
    if level >= 0:
        v, f = shape._accessory_margin(v, f, mirror_self=True)
    return v, f


def wattles(level):
    v, f = frill(level, True)
    yield "Dentary_Frill", True, v, f
    if level != 2:
        v, f = frill(level, False)
        yield "Wattle_Throat", False, v, f
    v, f = strand(level, True)
    yield "Wattle_Long", False, v, f
    if level != 2:
        v, f = strand(level, False)
        yield "Wattle_Short", False, v, f


def economical_eye(level):
    sides, ts = {
        0: (16, [.89, 1.50, 1.94, 2.32, 2.65, 2.91]),
        1: (10, [.96, 1.65, 2.19, 2.64]),
        2: (8, [1.50, 2.38]),
    }[level]
    axis = shape._unit([1., .060, .005])
    ex = shape._unit(np.cross([0., 0., 1.], axis))
    ey = shape._unit(np.cross(axis, ex))
    centre = np.asarray(EYE, float)
    phi = np.arange(sides)*2.*np.pi/sides
    radial = np.cos(phi)[:, None]*ex+np.sin(phi)[:, None]*ey
    rings = [
        centre-EYE_R*math.cos(t)*axis+EYE_R*math.sin(t)*radial
        for t in ts
    ]
    return shape._loft(rings, centre-EYE_R*axis, centre+EYE_R*axis)


def replace_geometry(obj, world_v, f, tools):
    inverse = np.asarray(obj.matrix_world.inverted(), float)
    v = np.asarray(world_v)@inverse[:3, :3].T+inverse[:3, 3]
    old = obj.data
    me = tools.new_mesh(obj.name+"_S2", v, f)
    me.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
    me.update()
    obj.data = me
    obj["triangle_count"] = len(f)
    if old.users == 0:
        bpy.data.meshes.remove(old)


def preview_material():
    name = "Astra | Stage 2 source preview"
    existing = bpy.data.materials.get(name)
    if existing is not None:
        return existing
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bs = nt.nodes.get("Principled BSDF")
    col = nt.nodes.new("ShaderNodeVertexColor")
    col.layer_name = "AstraPreview"
    col.location = (-420, 90)
    nt.links.new(col.outputs["Color"], bs.inputs["Base Color"])
    rough = nt.nodes.new("ShaderNodeAttribute")
    rough.attribute_name = "AstraRoughness"
    rough.location = (-420, -160)
    nt.links.new(rough.outputs["Fac"], bs.inputs["Roughness"])
    if "Specular IOR Level" in bs.inputs:
        bs.inputs["Specular IOR Level"].default_value = .35
    return mat


def set_preview(obj, mat):
    from coelo_skin import field
    v, _ = arrays(obj)
    me = obj.data
    n = np.empty(len(v)*3, np.float32)
    me.vertices.foreach_get("normal", n)
    n = n.reshape(-1, 3).astype(float)
    matrix = np.asarray(obj.matrix_world, float)
    n = n@np.linalg.inv(matrix[:3, :3])
    n /= np.maximum(np.linalg.norm(n, axis=1)[:, None], 1e-15)
    part = obj.get("anatomical_part", obj.name)
    color, _, roughness = field(v, n, part, .00075)
    color = np.asarray(color, np.float32)
    linear = np.where(color <= .04045, color/12.92,
                      ((color+.055)/1.055)**2.4)
    rgba = np.ones((len(v), 4), np.float32)
    rgba[:, :3] = linear
    attr = me.color_attributes.get("AstraPreview")
    if attr is None:
        attr = me.color_attributes.new(
            name="AstraPreview", type='FLOAT_COLOR', domain='POINT')
    attr.data.foreach_set("color", rgba.ravel())
    me.color_attributes.active_color = attr
    rough = me.attributes.get("AstraRoughness")
    if rough is None:
        rough = me.attributes.new(
            name="AstraRoughness", type='FLOAT', domain='POINT')
    rough.data.foreach_set("value", np.asarray(roughness, np.float32))
    me.materials.clear()
    me.materials.append(mat)


def append_high():
    """Append fresh solids or replace a superseded wattle revision."""
    with np.load(HIGH, allow_pickle=False) as archive:
        names = archive["part_names"].tolist()
        version = (int(archive["stage2_wattles"][0])
                   if "stage2_wattles" in archive.files else 0)
        if version == VERSION and all(n in names for n in SHELL_NAMES):
            return
        data = {k: archive[k] for k in archive.files}

    names = list(data["part_names"].tolist())
    families = list(data["part_families"].tolist())
    parents = list(data["part_jaw"].tolist())
    count = len(data["high_faces"])
    count += sum(
        len(data["part_%03d_f" % i])
        for i, name in enumerate(names) if name not in SHELL_NAMES)

    high_parts = list(wattles(-1))
    if count+sum(len(p[3]) for p in high_parts) > 2_500_000:
        high_parts = list(wattles(0))

    for name, attached, v, f in high_parts:
        if name in names:
            i = names.index(name)
            families[i] = "wattle"
            parents[i] = int(attached)
        else:
            i = len(names)
            names.append(name)
            families.append("wattle")
            parents.append(int(attached))
        data["part_%03d_v" % i] = v.astype(np.float32)
        data["part_%03d_f" % i] = f.astype(np.int32)
        count += len(f)

    if count > 2_500_000:
        raise RuntimeError("Insufficient high-archive headroom for wattles.")
    data["part_names"] = np.asarray(names)
    data["part_families"] = np.asarray(families)
    data["part_jaw"] = np.asarray(parents, np.uint8)
    data["stage2_wattles"] = np.array([VERSION], np.int32)

    tmp = HIGH.with_suffix(".s2-building.npz")
    np.savez(tmp, **data)
    tmp.replace(HIGH)
    print("High archive including revised wattles: %s triangles" %
          f"{count:,}", flush=True)


def check_solid(name, v, f, tools):
    _, counts = tools.edge_table(f, len(v))
    if not np.all(counts == 2):
        raise RuntimeError(name+": open or non-manifold solid")
    if tools.folded_pairs(v.astype(np.float32).astype(float), f, 150.):
        raise RuntimeError(name+": excessive dihedral")
    tree = make_tree(v, f)
    for a, b in tree.overlap(tree):
        if a >= b or np.intersect1d(f[a], f[b]).size:
            continue
        raise RuntimeError("%s: self-intersection %d/%d" % (name, a, b))
    if name in SHELL_NAMES:
        err = cKDTree(v).query(v*[-1., 1., 1.])[0].max()
        if err > 2e-7:
            raise RuntimeError(name+": asymmetric shell")
        if np.ptp(v[:, 0]) < .0025:
            raise RuntimeError(name+": insufficient thickness")
    return tree


def reserve_accessory_budget(level, prefix, tools):
    """Idempotent reservation without touching approved body topology."""
    for suffix, (v, f) in zip(("R", "L"), bilateral(*economical_eye(level))):
        obj = bpy.data.objects[prefix+"Eye."+suffix]
        check_solid(obj.name, v, f, tools)
        replace_geometry(obj, v, f, tools)

    if level == 0:
        for i in range(19):
            right = bpy.data.objects[prefix+"Dentary_%02d.R" % i]
            v, f = arrays(right)
            if len(v) == 10:
                # Fresh 02_lods.py source: remove the intermediate ring.
                v, f = shape._loft([v[1:5]], v[0], v[-1])
                v, f = shape._accessory_margin(v, f)
            elif len(v) == 6:
                # Already reserved by this or a previous accessory revision.
                pass
            else:
                raise RuntimeError("Unexpected lower tooth topology: "+
                                   right.name)
            for suffix, (pv, pf) in zip(("R", "L"), bilateral(v, f)):
                obj = bpy.data.objects[
                    prefix+"Dentary_%02d.%s" % (i, suffix)]
                check_solid(obj.name, pv, pf, tools)
                replace_geometry(obj, pv, pf, tools)

    if level == 1:
        for i, spec in enumerate(CLAWS):
            v, f = bezier_solid(spec, 5, 2, .84)
            v, f = shape._accessory_margin(v, f)
            if i < 3:
                v[:-1, 2] = np.maximum(v[:-1, 2], .00015)
                v[-1, 2] = 0.
            stem = ("Pes_Claw_%02d" % i if i < 4
                    else "Manus_Claw_%02d" % (i-4))
            for suffix, (pv, pf) in zip(("R", "L"), bilateral(v, f)):
                obj = bpy.data.objects[prefix+stem+"."+suffix]
                check_solid(obj.name, pv, pf, tools)
                replace_geometry(obj, pv, pf, tools)


def install_wattles(level, prefix, coll, jaw, tools):
    # Remove only the prior secondary solids, not the jaw, teeth or body.
    for name in SHELL_NAMES:
        old = bpy.data.objects.get(prefix+name)
        if old is not None:
            old_mesh = old.data
            bpy.data.objects.remove(old, do_unlink=True)
            if old_mesh.users == 0:
                bpy.data.meshes.remove(old_mesh)

    for name, attached, v, f in wattles(level):
        check_solid(name, v, f, tools)
        obj = bpy.data.objects.new(prefix+name,
                                   tools.new_mesh(prefix+name, v, f))
        coll.objects.link(obj)
        obj.data.polygons.foreach_set("use_smooth", np.ones(len(f), bool))
        obj.data.update()
        obj["anatomical_part"] = name
        obj["surface_family"] = "wattle"
        obj["triangle_count"] = len(f)
        obj["intentional_closed_component"] = True
        obj["skin_attachment"] = "Mandible" if attached else "Body"
        obj["wattle_revision"] = VERSION
        if attached:
            obj.parent = jaw
            obj.matrix_parent_inverse.identity()
            obj.location = -Vector(JAW_PIVOT)


def process_level(level, tools, mat):
    prefix = "LOD%d_" % level
    coll = bpy.data.collections["LOD%d" % level]
    jaw = bpy.data.objects[prefix+"Mandible"]
    body = bpy.data.objects[prefix+"Body"]
    coll.hide_viewport = False
    jaw.rotation_mode = 'XYZ'
    jaw.rotation_euler.x = 0.
    bpy.context.view_layer.update()

    reserve_accessory_budget(level, prefix, tools)
    install_wattles(level, prefix, coll, jaw, tools)
    bpy.context.view_layer.update()

    body_tree = make_tree(*arrays(body))
    jaw_tree = make_tree(*arrays(jaw))
    expected = {"Dentary_Frill", "Wattle_Long"}
    if level < 2:
        expected.update(("Wattle_Short", "Wattle_Throat"))
    embedded = []

    total = 0
    allv = []
    for obj in coll.objects:
        if obj.type != 'MESH':
            continue
        part = obj.get("anatomical_part", "")
        v, f = arrays(obj)
        total += len(f)
        allv.append(v)
        if part in SHELL_NAMES:
            tree = check_solid(part, v, f, tools)
            parent = jaw_tree if part == "Dentary_Frill" else body_tree
            contacts = tree.overlap(parent)
            if not contacts:
                raise RuntimeError("%s is not embedded in its parent." % obj.name)
            embedded.append(part)
            print("  EMBEDDED %-26s -> %-10s %d contacts, %d triangles" %
                  (part, "Mandible" if part == "Dentary_Frill" else "Body",
                   len(contacts), len(f)))
            obj["embedded"] = True
        set_preview(obj, mat)

    if set(embedded) != expected:
        raise RuntimeError("Unexpected wattle inventory on LOD%d" % level)
    limit = (15000, 6000, 2000)[level]
    if not .97*limit <= total <= limit:
        raise RuntimeError("LOD%d triangle budget: %d" % (level, total))

    allv = np.vstack(allv)
    err = cKDTree(allv).query(allv*[-1., 1., 1.])[0].max()
    if err > 2e-6:
        raise RuntimeError("LOD%d symmetry error: %g" % (level, err))

    coll["triangle_count"] = total
    coll["embedded_wattles"] = json.dumps(sorted(embedded))
    coll["stage2_wattles"] = VERSION
    coll["skin_revision"] = SKIN_REVISION
    print("LOD%d: %d triangles, symmetry %.3g m" %
          (level, total, err), flush=True)


def ensure(open_source=True, force=False):
    if not BLEND.is_file() or not HIGH.is_file():
        raise FileNotFoundError("Run 01_sculpt.py and 02_lods.py first.")
    if open_source:
        bpy.ops.wm.open_mainfile(filepath=str(BLEND))

    scene = bpy.context.scene
    complete = True
    for i in range(3):
        coll = bpy.data.collections["LOD%d" % i]
        expected = ("Dentary_Frill", "Wattle_Long")
        if i < 2:
            expected += ("Wattle_Throat", "Wattle_Short")
        complete &= (
            coll.get("stage2_wattles", 0) == VERSION
            and coll.get("skin_revision", 0) == SKIN_REVISION
            and all(bpy.data.objects.get("LOD%d_%s" % (i, p))
                    is not None for p in expected))

    append_high()
    if complete and not force:
        print("Organic wattles and skin preview already assembled.",
              flush=True)
        return

    tools = load_lod_tools()
    mat = preview_material()
    for level in range(3):
        process_level(level, tools, mat)

    for level in range(3):
        coll = bpy.data.collections["LOD%d" % level]
        coll.hide_viewport = level != 0
        coll.hide_render = level != 0

    scene["stage"] = "02_SKIN_SOURCE"
    scene["stage2_wattles"] = VERSION
    scene["skin_revision"] = SKIN_REVISION
    scene["high_archive"] = "//../work/coelophysis_high.npz"
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND), compress=True)
    print("Wrote", BLEND, flush=True)


if __name__ == "__main__":
    ensure(force=True)
