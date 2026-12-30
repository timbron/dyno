"""Numerical audit of the saved game asset.

Run: python3 03_check.py
Returns nonzero if a required geometric or budget check fails.
Intentional skin/accessory penetration is reported separately from
self-intersection within any individual closed volume.
"""
import sys
import time
from pathlib import Path
from collections import Counter, defaultdict

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.spatial import cKDTree
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

from coelo_shape import (
    BLEND, HIGH, HIP, JAW_PIVOT, HEAD_START, SNOUT, TAIL,
    BODY, region_labels
)


def arrays(obj):
    me = obj.data
    me.calc_loop_triangles()
    coords = np.empty(len(me.vertices)*3, np.float32)
    me.vertices.foreach_get("co", coords)
    v = coords.reshape(-1, 3).astype(np.float64)
    matrix = np.array(obj.matrix_world, np.float64)
    v = v@matrix[:3, :3].T+matrix[:3, 3]
    triangles = np.empty(len(me.loop_triangles)*3, np.int32)
    me.loop_triangles.foreach_get("vertices", triangles)
    return v, triangles.reshape(-1, 3)


def bvh(v, f):
    return BVHTree.FromPolygons(
        [Vector(p) for p in v.tolist()], f.tolist(),
        all_triangles=True, epsilon=0.0)


def component_info(v, f):
    a = np.r_[f[:, 0], f[:, 1], f[:, 2]]
    b = np.r_[f[:, 1], f[:, 2], f[:, 0]]
    graph = coo_matrix((np.ones(len(a), np.uint8), (a, b)),
                       shape=(len(v), len(v))).tocsr()
    n, ids = connected_components(graph, directed=False)
    return n, np.bincount(ids, minlength=n).tolist()


def audit_surface(v, f):
    p0, p1, p2 = (v[f[:, i]] for i in range(3))
    cross = np.cross(p1-p0, p2-p0)
    area2 = np.linalg.norm(cross, axis=1)
    normals = cross/np.maximum(area2[:, None], 1e-24)
    edges = np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    face_ids = np.tile(np.arange(len(f), dtype=np.int32), 3)
    direction = edges[:, 0] < edges[:, 1]
    lo = np.minimum(edges[:, 0], edges[:, 1]).astype(np.int64)
    hi = np.maximum(edges[:, 0], edges[:, 1])
    key = lo*len(v)+hi
    order = np.argsort(key)
    keys = key[order]
    start = np.r_[0, np.flatnonzero(keys[1:] != keys[:-1])+1]
    counts = np.diff(np.r_[start, len(keys)])
    pairs = start[counts == 2]
    e0, e1 = order[pairs], order[pairs+1]
    inconsistent = int(np.count_nonzero(direction[e0] == direction[e1]))
    dots = np.einsum("ij,ij->i",
                     normals[face_ids[e0]], normals[face_ids[e1]])
    angles = np.degrees(np.arccos(np.clip(dots, -1., 1.)))
    folded = np.flatnonzero(angles > 150.0001)
    fold_examples = [
        (int(face_ids[e0[i]]), int(face_ids[e1[i]]), round(float(angles[i]), 2))
        for i in folded[:8]]
    signed_volume = float(np.einsum("ij,ij->", p0, np.cross(p1, p2))/6.)
    components, sizes = component_info(v, f)
    tree = bvh(v, f)
    overlaps = []
    for i, j in tree.overlap(tree):
        if i >= j:
            continue
        # Any pair sharing a topological vertex has an intended intersection.
        if (f[i, 0] in f[j] or f[i, 1] in f[j] or f[i, 2] in f[j]):
            continue
        overlaps.append((int(i), int(j)))
    used = np.zeros(len(v), bool)
    used[f.ravel()] = True
    return {
        "boundary": int(np.count_nonzero(counts == 1)),
        "nonmanifold": int(np.count_nonzero(counts != 2)),
        "multi_face_edges": int(np.count_nonzero(counts > 2)),
        "zero_area": int(np.count_nonzero(area2 < 2e-13)),
        "folds": len(folded),
        "max_dihedral": float(angles.max(initial=0.)),
        "inconsistent": inconsistent,
        "self_intersections": len(overlaps),
        "components": components,
        "component_sizes": sizes,
        "unused_vertices": int(np.count_nonzero(~used)),
        "negative_volume": int(signed_volume <= 0.),
        "volume": signed_volume,
        "fold_examples": fold_examples,
        "overlap_examples": overlaps[:8],
        "tree": tree,
    }


def measure_width(v, f, y):
    # Linearly intersect triangles with a transverse measurement plane.
    pts = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        a = v[f[:, i]]
        b = v[f[:, j]]
        ok = ((a[:, 1] <= y) & (b[:, 1] > y)
              | (b[:, 1] <= y) & (a[:, 1] > y))
        a, b = a[ok], b[ok]
        if len(a):
            t = (y-a[:, 1])/(b[:, 1]-a[:, 1])
            pts.append(a+(b-a)*t[:, None])
    if not pts:
        return np.nan
    p = np.vstack(pts)
    p = p[(p[:, 2] > .32) & (p[:, 2] < .5)]
    return float(np.ptp(p[:, 0])) if len(p) else np.nan


def symmetry_error(v):
    if not len(v):
        return float("inf")
    mirror = v*[-1., 1., 1.]
    return float(cKDTree(v).query(mirror, k=1, workers=1)[0].max())


def part_region(name):
    if name.startswith("Pes"):
        return "feet"
    if name.startswith("Manus"):
        return "hands"
    return "head"


def point_inside(tree, point):
    # Used only for distinguishing embedded accessories from stray pieces.
    hit = tree.find_nearest(Vector(point))
    if hit is None or hit[0] is None:
        return False
    position, normal, _, _ = hit
    return (Vector(point)-position).dot(normal) <= 1e-7


def attachment_test(parts):
    body = parts["Body"]
    jaw = parts["Mandible"]
    stray = []
    embeds = []
    near = []
    for name, record in parts.items():
        if name == "Body":
            continue
        parent = jaw if name.startswith("Dentary") else body
        pv, pf, tree = record["v"], record["f"], record["stats"]["tree"]
        parent_tree = parent["stats"]["tree"]
        overlap = tree.overlap(parent_tree)
        if overlap:
            embeds.append((name, len(overlap)))
            continue
        centre = pv.mean(axis=0)
        if point_inside(parent_tree, centre):
            embeds.append((name, "contained"))
            continue
        # Test all attachment vertices for wholly embedded root caps.
        nearest = 1e9
        embedded = False
        for p in pv:
            result = parent_tree.find_nearest(Vector(p))
            if result is None or result[0] is None:
                continue
            pos, norm, _, distance = result
            nearest = min(nearest, float(distance))
            if (Vector(p)-pos).dot(norm) < -1e-7:
                embedded = True
                break
        if embedded:
            embeds.append((name, "root inside"))
        elif nearest <= .00035:
            near.append((name, round(nearest*1000, 4)))
        else:
            stray.append((name, round(nearest*1000, 4)))
    return stray, embeds, near


def check_lod(level):
    coll = bpy.data.collections["LOD%d" % level]
    limit = (15000, 6000, 2000)[level]
    print("\n"+"="*78)
    print("LOD%d -- maximum %s triangles" % (level, f"{limit:,}"))
    print("="*78)
    allv = []
    total = 0
    totals = Counter()
    regions = Counter()
    parts = {}
    bad = []
    report = []
    component_list = []
    failures = []
    raw_polys = 0
    non_triangles = 0
    max_angle = 0.
    for obj in sorted(coll.objects, key=lambda x: x.name):
        if obj.type != 'MESH':
            continue
        name = obj.get("anatomical_part", obj.name)
        v, f = arrays(obj)
        allv.append(v)
        total += len(f)
        raw_polys += len(obj.data.polygons)
        non_triangles += sum(1 for p in obj.data.polygons if p.loop_total != 3)
        if name == "Body":
            labels, count = np.unique(region_labels(v[f].mean(axis=1)),
                                      return_counts=True)
            regions.update(dict(zip(labels.tolist(), count.tolist())))
        else:
            regions[part_region(name)] += len(f)
        stats = audit_surface(v, f)
        parts[name] = {"obj": obj, "v": v, "f": f, "stats": stats}
        component_list.append((name, stats["components"], len(v), len(f)))
        max_angle = max(max_angle, stats["max_dihedral"])
        for key in ("boundary", "nonmanifold", "multi_face_edges", "zero_area",
                    "folds", "inconsistent", "self_intersections",
                    "unused_vertices", "negative_volume"):
            totals[key] += stats[key]
        issues = [k+"="+str(stats[k]) for k in
                  ("boundary", "nonmanifold", "zero_area", "folds",
                   "inconsistent", "self_intersections", "unused_vertices",
                   "negative_volume") if stats[k] != 0]
        if stats["components"] != 1:
            issues.append("components="+str(stats["component_sizes"]))
        if issues:
            bad.append((name, ", ".join(issues)))
            if stats["fold_examples"]:
                report.append((name, "folded face pairs", stats["fold_examples"]))
            if stats["overlap_examples"]:
                report.append((name, "BVH overlap pairs", stats["overlap_examples"]))

    v = np.vstack(allv)
    low, high = v.min(axis=0), v.max(axis=0)
    length = float(high[1]-low[1])
    height = float(high[2]-low[2])
    sym = symmetry_error(v)
    body = parts["Body"]
    body_sym = symmetry_error(body["v"])
    width = measure_width(body["v"], body["f"], .265)
    hip = np.asarray(coll.get("hip_joint_m", (np.nan,)*3), float)
    jaw = parts["Mandible"]["obj"]
    pivot = np.asarray(jaw.matrix_world.translation, float)
    head_start = float(coll.get("head_start_y_m", np.nan))
    head_length = float(body["v"][:, 1].max()-head_start)
    feet = body["v"][(body["v"][:, 1] < .17) & (body["v"][:, 2] < .08)]
    min_foot = float(feet[:, 2].min()) if len(feet) else np.inf
    claw_tips = [float(a["v"][:, 2].min()) for n, a in parts.items()
                 if n.startswith("Pes_Claw") and "_03." not in n]
    stray, embedded, near = attachment_test(parts)

    print("Triangles: %s (%0.2f%%), source polygons %s, nontriangles %d" %
          (f"{total:,}", 100.*total/limit, f"{raw_polys:,}", non_triangles))
    print("Region accounting (all closed accessory solids included):")
    for lab in ("head", "hands", "feet", "neck", "arms",
                "hindlimbs", "trunk", "tail"):
        print("  %-12s %6d  %5.1f%%" %
              (lab, regions[lab], 100.*regions[lab]/total))
    print("  Head + hands + feet: %.1f%%" %
          (100.*sum(regions[k] for k in ("head", "hands", "feet"))/total))
    print("Bounds minimum:", np.round(low, 7))
    print("Bounds maximum:", np.round(high, 7))
    print("Horizontal length %.6f m; standing height %.6f m" %
          (length, height))
    print("Ribcage transverse measurement at y=.265: %.6f m" % width)
    print("Hip landmark:", np.round(hip, 7),
          "| right hip inside skin:", point_inside(body["stats"]["tree"], hip))
    print("Cranial posterior landmark y=%.6f; measured head length %.6f m" %
          (head_start, head_length))
    print("Jaw hinge:", np.round(pivot, 7),
          "| closed X angle %.4f degrees" % np.degrees(jaw.rotation_euler.x))
    print("Skin plantar minimum: %.8f m; forward claw minima:" % min_foot,
          np.round(claw_tips, 8))
    print("Symmetry nearest mirrored vertex max: %.10g m; body %.10g m" %
          (sym, body_sym))
    print("Topology totals:")
    for k in ("boundary", "nonmanifold", "multi_face_edges",
              "zero_area", "unused_vertices", "inconsistent",
              "negative_volume", "folds", "self_intersections"):
        print("  %-26s %d" % (k, totals[k]))
    print("Maximum adjacent-face dihedral: %.4f degrees" % max_angle)
    print("Closed-volume inventory: %d mesh objects, %d connected shells" %
          (len(parts), sum(x[1] for x in component_list)))
    for name, count, vertices, faces in component_list:
        if count != 1 or name in ("Body", "Mandible"):
            print("  %-24s %d component(s), %d vertices, %d tris" %
                  (name, count, vertices, faces))
    print("Independent accessory inventory:")
    groups = defaultdict(list)
    for name in parts:
        if name not in ("Body", "Mandible"):
            groups[name.split("_")[0].split(".")[0]].append(name)
    for kind, names in sorted(groups.items()):
        print("  %s (%d): %s" % (kind, len(names), ", ".join(sorted(names))))
    print("Intentional articulated/embedded contacts:", len(embedded))
    print("Near contacts <=0.35 mm:", near or "none")
    print("Loose or detached components (distance mm):", stray or "none")
    for name, issue in bad:
        print("  DEFECT:", name, issue)
    for line in report:
        print(" ", *line)

    if not (.97*limit <= total <= limit):
        failures.append("triangle budget")
    if non_triangles:
        failures.append("non-triangulated polygons")
    if sum(regions.values()) != total:
        failures.append("region accounting")
    if bad:
        failures.append("invalid closed surface(s)")
    if stray:
        failures.append("detached accessory or jaw")
    if not np.all(np.isfinite(v)):
        failures.append("non-finite vertex")
    if abs(length-2.4) > .0005:
        failures.append("horizontal length")
    if abs(float(high[1])-SNOUT) > .0005 or abs(float(low[1])-TAIL) > .0005:
        failures.append("snout/tail endpoint")
    if abs(head_length-.25) > .0005 or abs(head_start-HEAD_START) > 1e-6:
        failures.append("head length")
    if not np.isfinite(width) or not (.134 < width < .169):
        failures.append("ribcage width")
    if not np.allclose(hip, HIP, atol=1e-6):
        failures.append("hip landmark")
    if not point_inside(body["stats"]["tree"], hip):
        failures.append("hip joint outside skin")
    if not np.allclose(pivot, JAW_PIVOT, atol=1e-6):
        failures.append("jaw pivot")
    if abs(jaw.rotation_euler.x) > 1e-6:
        failures.append("jaw not closed")
    if np.min(low[2]) < -.00001 or abs(min_foot) > .00010:
        failures.append("ground/sole")
    if len(claw_tips) != 6 or max(abs(t) for t in claw_tips) > .0001:
        failures.append("forward claw contacts")
    if sym > 2e-6 or body_sym > 2e-6:
        failures.append("bilateral symmetry")
    if not all("Eye."+side in parts for side in ("L", "R")):
        failures.append("missing eye")
    for side in ("L", "R"):
        if sum(n.startswith("Manus_Claw") and n.endswith(side)
               for n in parts) != 3:
            failures.append("three manual claws "+side)
        if sum(n.startswith("Pes_Claw") and n.endswith(side)
               for n in parts) != 4:
            failures.append("four pedal claws "+side)
    if not any(name.startswith("Maxillary") for name in parts):
        failures.append("missing upper teeth")
    if level != 2 and not any(name.startswith("Dentary") for name in parts):
        failures.append("missing lower teeth")
    if level == 0:
        focus = sum(regions[r] for r in ("head", "hands", "feet"))
        if focus <= total*.50:
            failures.append("LOD0 focal-region allocation <=50%")

    print("LOD%d: %s" % (level, "FAIL: "+", ".join(failures)
                           if failures else "PASS"))
    return not failures


def check_high():
    if not HIGH.exists():
        print("HIGH: FAIL -- archive missing", HIGH)
        return False
    with np.load(HIGH, allow_pickle=False) as data:
        triangles = len(data["high_faces"])
        count = len(data["part_names"])
        triangles += sum(len(data["part_%03d_f" % i]) for i in range(count))
        v = data["high_vertices"]
        finite = np.isfinite(v).all()
        print("\nHIGH archive:", HIGH)
        print("  %s total triangles, %s accessory volumes, finite=%s" %
              (f"{triangles:,}", count, finite))
        ok = 0 < triangles <= 2500000 and finite
        print("HIGH budget and finite coordinates:", "PASS" if ok else "FAIL")
        return bool(ok)


def main():
    t0 = time.monotonic()
    if not BLEND.exists():
        raise FileNotFoundError("Run 02_lods.py first.")
    bpy.ops.wm.open_mainfile(filepath=str(BLEND))
    scene = bpy.context.scene
    for coll in scene.collection.children:
        if coll.name in ("LOD0", "LOD1", "LOD2"):
            coll.hide_viewport = False
    bpy.context.view_layer.update()
    result = []
    for level in range(3):
        try:
            result.append(check_lod(level))
        except Exception:
            import traceback
            traceback.print_exc()
            print("LOD%d: FAIL -- audit exception" % level)
            result.append(False)
    result.append(check_high())
    print("\n"+"="*78)
    print("OVERALL:", "PASS" if all(result) else "FAIL",
          "| elapsed %.1fs" % (time.monotonic()-t0))
    print("="*78, flush=True)
    if not all(result):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
