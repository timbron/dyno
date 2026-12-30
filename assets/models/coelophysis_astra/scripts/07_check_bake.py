"""Numerical audit of the final atlases and consolidated game meshes.

Run:
    python3 07_check_bake.py
    python3 07_check_bake.py --lod 0

Checks positive-area UV intersections, UV bounds, zero-area charts, texture
coverage and dimensions, tangent-normal statistics, material bindings,
triangle limits, bilateral symmetry and actual wattle/parent intersections.
"""
import sys
import json
import argparse
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy
import numpy as np
from PIL import Image
from mathutils.bvhtree import BVHTree
from scipy.spatial import cKDTree
from scipy.ndimage import distance_transform_edt

from coelo_shape import ROOT, HIP, JAW_PIVOT
from coelo_atlas import SIZES, PADS, signed_area, overlap_pairs, raster

SKINNED = ROOT / "source" / "coelophysis_skinned.blend"
TEXTURES = ROOT / "textures"


def parse_args():
    argv = sys.argv[1:]
    if "--" in argv:
        argv = argv[argv.index("--")+1:]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lod", choices=(0, 1, 2), type=int)
    return parser.parse_args(argv)


def arrays(obj):
    me = obj.data
    if any(p.loop_total != 3 for p in me.polygons):
        raise RuntimeError(obj.name+" contains non-triangular faces.")
    v = np.empty(len(me.vertices)*3, np.float32)
    f = np.empty(len(me.loops), np.int32)
    me.vertices.foreach_get("co", v)
    me.loops.foreach_get("vertex_index", f)
    v = v.reshape(-1, 3).astype(float)
    m = np.asarray(obj.matrix_world, float)
    v = v@m[:3, :3].T+m[:3, 3]

    layer = me.uv_layers.get("UVMap")
    if layer is None:
        raise RuntimeError("Missing UVMap on "+obj.name)
    uv = np.empty(len(me.loops)*2, np.float32)
    if hasattr(layer, "uv"):
        layer.uv.foreach_get("vector", uv)
    else:
        layer.data.foreach_get("uv", uv)

    charts = np.empty(len(me.polygons), np.int32)
    me.attributes["AstraChart"].data.foreach_get("value", charts)
    return v, f.reshape(-1, 3), uv.reshape(-1, 3, 2).astype(float), charts


def mesh_parts(obj, v, f):
    inventory = json.loads(obj["parts_json"])
    result = {}
    for item in inventory:
        a, b = item["vertex_start"], item["face_start"]
        pv = v[a:a+item["vertices"]]
        pf = f[b:b+item["triangles"]]-a
        if pf.min() < 0 or pf.max() >= len(pv):
            raise RuntimeError("Invalid component index range: "+item["name"])
        result[item["name"]] = (pv, pf)
    return result


def topology(v, f):
    e = np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    faces = np.tile(np.arange(len(f)), 3)
    direction = e[:, 0] < e[:, 1]
    e.sort(axis=1)
    keys = e[:, 0].astype(np.int64)*len(v)+e[:, 1]
    order = np.argsort(keys)
    k = keys[order]
    first = np.r_[0, np.flatnonzero(k[1:] != k[:-1])+1]
    counts = np.diff(np.r_[first, len(k)])
    pairs = first[counts == 2]
    a, b = order[pairs], order[pairs+1]

    p, q, r = (v[f[:, i]] for i in range(3))
    nn = np.cross(q-p, r-p)
    ar = np.linalg.norm(nn, axis=1)
    nn /= np.maximum(ar[:, None], 1e-24)
    dot = np.einsum("ij,ij->i", nn[faces[a]], nn[faces[b]])
    angles = np.degrees(np.arccos(np.clip(dot, -1., 1.)))
    return {
        "nonmanifold": int(np.count_nonzero(counts != 2)),
        "inconsistent": int(np.count_nonzero(direction[a] == direction[b])),
        "zero_area": int(np.count_nonzero(ar < 2e-13)),
        "folds": int(np.count_nonzero(angles > 150.0001)),
        "max_dihedral": float(angles.max(initial=0.)),
    }


def material_check(mat, level, failures):
    tree = mat.node_tree
    if not tree:
        failures.append("missing material node graph")
        return
    for channel in ("color", "normal", "orm"):
        node = tree.nodes.get("Astra_"+channel)
        if node is None or node.image is None:
            failures.append("missing material image "+channel)
            continue
        image = node.image
        expected = "sRGB" if channel == "color" else "Non-Color"
        if image.colorspace_settings.name != expected:
            failures.append("wrong colorspace for "+channel)
        actual_path = Path(bpy.path.abspath(image.filepath)).resolve()
        target = (TEXTURES/("coelophysis_lod%d_%s.png" %
                           (level, channel))).resolve()
        if actual_path != target:
            failures.append("incorrect relative path "+channel)
        if not actual_path.is_file():
            failures.append("missing PNG "+channel)


def check_wattles(parts, level, failures):
    expected = ["Dentary_Frill", "Wattle_Long"]
    if level < 2:
        expected.extend(("Wattle_Throat", "Wattle_Short"))

    def tree(name):
        v, f = parts[name]
        return BVHTree.FromPolygons(v.tolist(), f.tolist(),
                                    all_triangles=True, epsilon=0.)

    body = tree("Body")
    jaw = tree("Mandible")
    for name in expected:
        if name not in parts:
            failures.append("missing "+name)
            continue
        parent = jaw if name == "Dentary_Frill" else body
        child = tree(name)
        contacts = child.overlap(parent)
        if not contacts:
            failures.append("detached "+name)
        print("  %-20s %s, parent=%s, %d triangle contacts" %
              (name, "EMBEDDED" if contacts else "DETACHED",
               "Jaw" if name == "Dentary_Frill" else "Body", len(contacts)))
        v, f = parts[name]
        if np.ptp(v[:, 0]) < .0025:
            failures.append(name+" too thin")
        for i, j in child.overlap(child):
            if i >= j or np.intersect1d(f[i], f[j]).size:
                continue
            failures.append(name+" self-intersection")
            break


def check_margin(uv, charts, size, pixels, faces, level, failures):
    # Each chart has its own disjoint packing rectangle. Rectangles are
    # more conservative than the true curved island boundaries.
    n = int(charts.max())+1
    low = np.full((n, 2), np.inf)
    high = np.full((n, 2), -np.inf)
    np.minimum.at(low, charts, uv.min(axis=1)*size)
    np.maximum.at(high, charts, uv.max(axis=1)*size)
    present = np.isfinite(low[:, 0])
    low, high = low[present], high[present]

    if len(low):
        outer = min(float(low.min()), float((size-high).min()))
    else:
        outer = 0.
    if outer < PADS[level]-.1:
        failures.append("atlas border padding")

    if len(low) > 1:
        dx = np.maximum(low[:, None, 0]-high[None, :, 0],
                        low[None, :, 0]-high[:, None, 0])
        dy = np.maximum(low[:, None, 1]-high[None, :, 1],
                        low[None, :, 1]-high[:, None, 1])
        gap = np.maximum(dx, dy)
        np.fill_diagonal(gap, np.inf)
        minimum_gap = float(gap.min())
    else:
        minimum_gap = np.inf
    if minimum_gap < 2*PADS[level]-.1:
        failures.append("insufficient inter-island padding")

    represented = np.unique(charts[faces])
    no_samples = n-len(represented)
    print("  UV charts %d, minimum border %.2f px, "
          "minimum rectangular separation %.2f px" %
          (n, outer, minimum_gap))
    print("  Charts without conservative raster samples:", no_samples)
    if no_samples:
        failures.append("unpainted UV chart")


def check_level(level):
    print("\n"+"="*72)
    print("LOD%d" % level)
    failures = []
    coll = bpy.data.collections.get("LOD%d" % level)
    if coll is None:
        print("FAIL: Missing baked LOD.")
        return False
    coll.hide_viewport = False
    bpy.context.view_layer.update()
    objects = sorted(coll.objects, key=lambda o: o.name)
    expected = {"LOD%d_Body" % level, "LOD%d_Jaw" % level}
    if set(o.name for o in objects) != expected:
        failures.append("not exactly the two game objects")
    body = bpy.data.objects["LOD%d_Body" % level]
    jaw = bpy.data.objects["LOD%d_Jaw" % level]

    if not np.allclose(np.asarray(jaw.matrix_world.translation),
                       JAW_PIVOT, atol=1e-6):
        failures.append("jaw origin")
    if abs(jaw.rotation_euler.x) > 1e-6:
        failures.append("jaw not closed")
    if not np.allclose(np.asarray(body.matrix_world.translation),
                       0., atol=1e-7):
        failures.append("body origin")
    if not np.allclose(coll["hip_joint_m"], HIP, atol=1e-6):
        failures.append("hip landmark")

    if len(body.data.materials) != 1 or len(jaw.data.materials) != 1:
        failures.append("material count")
    elif body.data.materials[0] != jaw.data.materials[0]:
        failures.append("body and jaw do not share material")
    else:
        material_check(body.data.materials[0], level, failures)

    parts = {}
    all_v, all_uv, all_charts = [], [], []
    total = 0
    for obj in (body, jaw):
        v, f, uv, charts = arrays(obj)
        stats = topology(v, f)
        if any(stats[k] for k in
               ("nonmanifold", "inconsistent", "zero_area", "folds")):
            failures.append(obj.name+" topology")
        print("  %s: %d triangles; %s" % (obj.name, len(f), stats))
        total += len(f)
        all_v.append(v)
        all_uv.append(uv)
        all_charts.append(charts)
        local_parts = mesh_parts(obj, v, f)
        if obj == jaw and "Dentary_Frill" not in local_parts:
            failures.append("frill is not attached to jaw")
        parts.update(local_parts)

    v = np.vstack(all_v)
    uv = np.vstack(all_uv)
    charts = np.concatenate(all_charts)
    limit = (15000, 6000, 2000)[level]
    if not .97*limit <= total <= limit:
        failures.append("triangle budget")
    symmetry = cKDTree(v).query(v*[-1., 1., 1.], workers=1)[0].max()
    length = np.ptp(v[:, 1])
    if symmetry > 2e-6:
        failures.append("symmetry")
    if abs(length-2.4) > .0005:
        failures.append("horizontal length")
    if abs(v[:, 2].min()) > .0001:
        failures.append("ground contact")
    print("  Total %d/%d; length %.6f m; symmetry %.8g m" %
          (total, limit, length, symmetry))
    check_wattles(parts, level, failures)

    if not np.isfinite(uv).all():
        failures.append("non-finite UV")
    if uv.min() < -1e-7 or uv.max() > 1.+1e-7:
        failures.append("UV outside unit square")
    area = signed_area(uv)
    negative = int(np.count_nonzero(area <= 1e-15))
    if negative:
        failures.append("degenerate or flipped UV faces")
    overlap = overlap_pairs(uv, epsilon=2e-8)
    if overlap:
        failures.append("positive-area UV overlap")
    print("  UV coverage %.2f%%; flipped/degenerate %d; overlaps %d" %
          (100.*area.sum(), negative, len(overlap)))
    if overlap:
        print("  First overlapping triangle pairs:", overlap[:12])

    size = SIZES[level]
    pixels, faces, _ = raster(uv, size, conservative=True)
    check_margin(uv, charts, size, pixels, faces, level, failures)
    inside, _, _ = raster(uv, size, conservative=False)
    if not len(inside):
        failures.append("empty UV raster")
        inside = pixels

    maps = {}
    for channel in ("color", "normal", "orm"):
        path = TEXTURES/("coelophysis_lod%d_%s.png" % (level, channel))
        if not path.is_file():
            failures.append("missing "+channel)
            continue
        with Image.open(path) as image:
            if image.size != (size, size):
                failures.append("incorrect size "+channel)
                continue
            if image.mode != "RGB":
                failures.append("not RGB "+channel)
            maps[channel] = np.asarray(
                image.convert("RGB"), dtype=np.uint8)[::-1].reshape(-1, 3)
        print("  %-7s %dx%d  %d bytes" %
              (channel, size, size, path.stat().st_size))

    if len(maps) == 3:
        col = maps["color"][pixels]
        packed = maps["orm"][pixels]
        normals = maps["normal"][inside].astype(np.float64)/255.
        black = int(np.count_nonzero(np.max(col, axis=1) == 0))
        unfilled = int(np.count_nonzero(packed[:, 0] != 255))
        zero_rough = int(np.count_nonzero(packed[:, 1] == 0))
        metallic = int(np.count_nonzero(packed[:, 2] != 0))
        if black or unfilled or zero_rough or metallic:
            failures.append("black/unfilled/invalid ORM texels")
        decoded = normals*2.-1.
        lengths = np.linalg.norm(decoded, axis=1)
        mean = normals.mean(axis=0)
        invalid = int(np.count_nonzero(
            (lengths < .975) | (lengths > 1.025) | (decoded[:, 2] <= 0.)))
        if invalid:
            failures.append("invalid tangent normals")
        if (abs(mean[0]-.5) > .11 or abs(mean[1]-.5) > .11
                or mean[2] < .83):
            failures.append("unexpected normal-map mean")
        print("  Covered pixels %s; black %d; unfilled %d; "
              "zero roughness %d; metallic %d" %
              (f"{len(inside):,}", black, unfilled, zero_rough, metallic))
        print("  Normal mean:", np.round(mean, 5),
              "| decoded length %.5f..%.5f | invalid %d" %
              (lengths.min(), lengths.max(), invalid))
        print("  Roughness range %.3f..%.3f" %
              (packed[:, 1].min()/255., packed[:, 1].max()/255.))

        # Check the actual dilation region as well as the island interior.
        mask = np.zeros(size*size, bool)
        mask[pixels] = True
        dist = distance_transform_edt(~mask.reshape(size, size)).ravel()
        margin = (dist > 0.) & (dist <= PADS[level]-1)
        missing_margin = int(np.count_nonzero(
            np.max(maps["color"][margin], axis=1) == 0))
        print("  Dilation through %d px: %d unfilled texels" %
              (PADS[level]-1, missing_margin))
        if missing_margin:
            failures.append("missing dilation")

    print("LOD%d: %s" % (
        level, "FAIL -- "+", ".join(failures) if failures else "PASS"))
    return not failures


def main():
    args = parse_args()
    t0 = time.monotonic()
    if not SKINNED.is_file():
        raise FileNotFoundError("Run 06_bake.py first.")
    bpy.ops.wm.open_mainfile(filepath=str(SKINNED))
    levels = [args.lod] if args.lod is not None else [0, 1, 2]
    results = []
    for level in levels:
        try:
            results.append(check_level(level))
        except Exception:
            import traceback
            traceback.print_exc()
            results.append(False)
    if args.lod is None:
        allowed = {"LOD%d_%s" % (level, suffix)
                   for level in range(3) for suffix in ("Body", "Jaw")}
        extra = [o.name for o in bpy.data.objects if o.name not in allowed]
        if extra:
            print("FAIL: unexpected objects in final asset:", extra)
            results.append(False)
    print("\nOVERALL:", "PASS" if all(results) else "FAIL",
          "| elapsed %.1fs" % (time.monotonic()-t0), flush=True)
    if not all(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
