"""Build all three constrained game LODs and their preview materials.

Run after 01_sculpt.py: python3 02_lods.py

The dense unweighted Blender preconditioner is followed by custom regional
quadrics, link-condition checks, explicit sagittal constraints and dihedral
tests. The final exported coordinates are audited again after normalization.
"""
import sys
import time
import heapq
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from scipy.spatial import cKDTree

from coelo_shape import (
    HIGH, BLEND, HIP, JAW_PIVOT, HEAD_START, SNOUT, TAIL, EYE,
    accessories, mirror_closed, region_labels, preview_colors,
    paint_coordinates
)
from coelo_paint import make_material


def new_mesh(name, v, f):
    v = np.ascontiguousarray(v, np.float32)
    f = np.ascontiguousarray(f, np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    me.loops.add(3*len(f))
    me.loops.foreach_set("vertex_index", f.ravel())
    me.polygons.add(len(f))
    me.polygons.foreach_set("loop_start",
                            np.arange(0, 3*len(f), 3, dtype=np.int32))
    me.update(calc_edges=True)
    return me


def mesh_arrays(me):
    v = np.empty(len(me.vertices)*3, np.float32)
    me.vertices.foreach_get("co", v)
    me.calc_loop_triangles()
    f = np.empty(len(me.loop_triangles)*3, np.int32)
    me.loop_triangles.foreach_get("vertices", f)
    return v.reshape(-1, 3).astype(float), f.reshape(-1, 3)


def edge_table(f, nv):
    e = np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    e.sort(axis=1)
    key = e[:, 0].astype(np.int64)*nv+e[:, 1]
    order = np.argsort(key)
    key = key[order]
    start = np.r_[0, np.flatnonzero(key[1:] != key[:-1])+1]
    count = np.diff(np.r_[start, len(key)])
    return e[order[start]], count


def precondition(v, f):
    desired = 74000
    if len(f) <= desired:
        return v, f
    me = new_mesh("_DenseHalf", v, f)
    obj = bpy.data.objects.new("_DenseHalf", me)
    bpy.context.scene.collection.objects.link(obj)
    mod = obj.modifiers.new("Uniform dense preconditioner", 'DECIMATE')
    mod.decimate_type = 'COLLAPSE'
    mod.ratio = desired/len(f)
    mod.use_collapse_triangulate = True
    deps = bpy.context.evaluated_depsgraph_get()
    deps.update()
    evaluated = obj.evaluated_get(deps)
    reduced = evaluated.to_mesh()
    outv, outf = mesh_arrays(reduced)
    evaluated.to_mesh_clear()
    bpy.data.objects.remove(obj, do_unlink=True)
    if me.users == 0:
        bpy.data.meshes.remove(me)
    edges, counts = edge_table(outf, len(outv))
    if np.any(counts > 2):
        raise RuntimeError("Non-manifold edge from dense preconditioner")
    seam = np.unique(edges[counts == 1])
    if not len(seam):
        raise RuntimeError("Lost the sagittal boundary.")
    outv[:, 0] = np.maximum(outv[:, 0], .00000015)
    outv[seam, 0] = 0.
    print("Preconditioner: %s half triangles; %s seam vertices" %
          (f"{len(outf):,}", len(seam)), flush=True)
    return outv, outf


def initial_quadrics(v, f):
    p0, p1, p2 = (v[f[:, i]] for i in range(3))
    norm = np.cross(p1-p0, p2-p0)
    area2 = np.linalg.norm(norm, axis=1)
    norm /= np.maximum(area2[:, None], 1e-18)
    d = -np.einsum("ij,ij->i", norm, p0)
    planes = np.column_stack((norm, d))
    centres = (p0+p1+p2)/3.
    labels = region_labels(centres)
    weights = np.ones(len(f), float)
    factors = {
        "tail": .46, "trunk": .59, "neck": 1.23, "hindlimbs": 3.85,
        "arms": 3.15, "head": 5.65, "hands": 8.80, "feet": 6.80,
    }
    for label, factor in factors.items():
        weights[labels == label] = factor

    x, y, z = centres.T
    # Concentrate curvature accuracy around the eyelids, oral margin and
    # distal weight-bearing transition, not over the middle of flat flanks.
    orbit_r2 = ((y-EYE[1])/.021)**2+((z-EYE[2])/.017)**2
    weights *= 1.+1.65*np.exp(-orbit_r2)
    margin = (y > .850) & (z > .638) & (z < .660)
    weights[margin] *= 1.55
    hock = (x > .040) & (y < .015) & (z > .080) & (z < .175)
    weights[hock] *= 1.35

    mass = weights*np.clip(area2/1.2e-5, .015, 7.)**.52
    pairs = ((0, 0), (0, 1), (0, 2), (0, 3),
             (1, 1), (1, 2), (1, 3), (2, 2), (2, 3), (3, 3))
    q = np.zeros((len(v), 10), float)
    for j, (a, b) in enumerate(pairs):
        value = planes[:, a]*planes[:, b]*mass
        for corner in range(3):
            np.add.at(q[:, j], f[:, corner], value)

    edges, cnt = edge_table(f, len(v))
    bnd = edges[cnt == 1]
    for a, b in bnd:
        vec = v[b]-v[a]
        n = np.array([0., -vec[2], vec[1]])
        n /= max(np.linalg.norm(n), 1e-15)
        pp = np.r_[n, -np.dot(n, v[a])]
        # The axial silhouette remains a hard artistic priority.
        weight = 2.5 if v[a, 1] > -.2 else 1.65
        qq = np.array([pp[i]*pp[j] for i, j in pairs])*weight
        q[a] += qq
        q[b] += qq
    return q, edges


def build_directed(f, nv):
    outgoing = [dict() for _ in range(nv)]
    for a, b, c in f.tolist():
        if b in outgoing[a] or c in outgoing[b] or a in outgoing[c]:
            raise RuntimeError("Inconsistent triangle orientation at input.")
        outgoing[a][b] = c
        outgoing[b][c] = a
        outgoing[c][a] = b
    return outgoing


def quad_error(q, x, y, z):
    a, b, c, d, e, f, g, h, i, j = q
    return (x*(a*x+2.*(b*y+c*z+d))+
            y*(e*y+2.*(f*z+g))+z*(h*z+2.*i)+j)


class HalfReducer:
    """Constrained manifold edge contractions on an oriented half mesh."""

    def __init__(self, vertices, faces):
        self.nfaces = len(faces)
        self.p = [Vector(tuple(p)) for p in vertices]
        self.seam = (vertices[:, 0] == 0.).tolist()
        self.tri = build_directed(faces, len(vertices))
        quad, edges = initial_quadrics(vertices, faces)
        self.q = quad.tolist()
        self.gen = [0]*len(vertices)
        self.alive = [True]*len(vertices)
        self.heap = []
        self.serial = 0
        self.blocked = 0
        self.relax = 0
        self.push_all(edges)

    def neighbors(self, a):
        row = self.tri[a]
        return set(row).union(row.values())

    def push_all(self, edges):
        for a, b in edges.tolist():
            self.offer(a, b)

    def offer(self, a, b):
        if a == b or not self.alive[a] or not self.alive[b]:
            return
        if self.seam[b] and not self.seam[a]:
            a, b = b, a
        if self.seam[a] and self.seam[b]:
            if b in self.tri[a] and a in self.tri[b]:
                return
        pa, pb = self.p[a], self.p[b]
        qa, qb = self.q[a], self.q[b]
        q = [qa[j]+qb[j] for j in range(10)]
        x0, y0, z0 = pa
        x1, y1, z1 = pb
        dx, dy, dz = x1-x0, y1-y0, z1-z0
        length2 = dx*dx+dy*dy+dz*dz
        if self.seam[a] != self.seam[b]:
            x, y, z = x0, y0, z0
        else:
            aa, ab, ac, ad, bb, bc, bd, cc, cd, dd = q
            ax = aa*dx+ab*dy+ac*dz
            ay = ab*dx+bb*dy+bc*dz
            az = ac*dx+bc*dy+cc*dz
            den = dx*ax+dy*ay+dz*az
            num = x0*ax+y0*ay+z0*az+ad*dx+bd*dy+cd*dz
            t = min(1., max(0., -num/den)) if den > 1e-22 else .5
            x, y, z = x0+t*dx, y0+t*dy, z0+t*dz
            trace = aa+bb+cc
            reg = max(1e-10, trace*.00062)
            a0, b0, c0 = aa+reg, bb+reg, cc+reg
            rx = -ad+reg*(x0+x1)*.5
            ry = -bd+reg*(y0+y1)*.5
            rz = -cd+reg*(z0+z1)*.5
            if self.seam[a]:
                det = b0*c0-bc*bc
                if det > 1e-22:
                    xx = 0.
                    yy = (ry*c0-rz*bc)/det
                    zz = (rz*b0-ry*bc)/det
                else:
                    xx, yy, zz = x, y, z
            else:
                ca = b0*c0-bc*bc
                cb = ac*bc-ab*c0
                cc0 = ab*bc-ac*b0
                ce = a0*c0-ac*ac
                cf = ab*ac-a0*bc
                ch = a0*b0-ab*ab
                det = a0*ca+ab*cb+ac*cc0
                if abs(det) > 1e-25:
                    xx = (ca*rx+cb*ry+cc0*rz)/det
                    yy = (cb*rx+ce*ry+cf*rz)/det
                    zz = (cc0*rx+cf*ry+ch*rz)/det
                else:
                    xx, yy, zz = x, y, z
            deviation2 = (xx-x)**2+(yy-y)**2+(zz-z)**2
            if (deviation2 < .095*length2 and
                    (self.seam[a] or xx > 1.e-7)):
                x, y, z = xx, yy, zz
            if self.seam[a]:
                x = 0.
        err = max(0., quad_error(q, x, y, z))
        price = err+length2*(.000145+.000105*(q[0]+q[4]+q[7]))
        self.serial += 1
        heapq.heappush(self.heap, (price, self.serial, a, b,
                                   self.gen[a], self.gen[b], x, y, z))

    def valid(self, a, b, target):
        ra, rb = self.tri[a], self.tri[b]
        if b not in ra and a not in rb:
            return None
        na = set(ra).union(ra.values())
        nb = set(rb).union(rb.values())
        opposed = set()
        if b in ra:
            opposed.add(ra[b])
        if a in rb:
            opposed.add(rb[a])
        if na.intersection(nb) != opposed:
            return None
        if self.seam[a] and self.seam[b]:
            if len(opposed) != 1:
                return None
        elif len(opposed) != 2:
            return None

        if self.seam[a] and not self.seam[b]:
            if any(self.seam[t] and t not in na and t != a for t in nb):
                return None

        old, new, normals = [], [], []
        p = self.p
        limit = -.79335334  # 142.5 degrees, before float32 export.
        for u, other, row in ((a, b, ra), (b, a, rb)):
            for j, k in row.items():
                if j == other or k == other:
                    if u == a:
                        old.append((u, j, k))
                    continue
                old.append((u, j, k))
                if self.seam[a] and self.seam[j] and self.seam[k]:
                    return None
                p1, p2 = p[j], p[k]
                prev = (p1-p[u]).cross(p2-p[u])
                v1, v2 = p1-target, p2-target
                nn = v1.cross(v2)
                area = nn.length
                if area < 3e-12:
                    return None
                if area < .005*max(v1.length_squared, v2.length_squared,
                                    (p1-p2).length_squared):
                    if self.relax < 2:
                        return None
                prevlen = prev.length
                if prevlen > 1e-16 and nn.dot(prev) < .055*area*prevlen:
                    return None
                nn /= area

                # Crucially this includes the case where the MOVED point
                # is off the seam but the opposite edge lies on the seam.
                # That edge's neighbour is the mirror of this new triangle.
                seam_count = int(self.seam[a])+int(self.seam[j])+int(self.seam[k])
                if seam_count == 2 and 1.-2.*nn.x*nn.x < limit:
                    return None

                new.append((a, j, k))
                normals.append(nn)

        if len(new) < (2 if self.seam[a] else 3):
            return None

        spokes = {}
        for (_, j, k), nn in zip(new, normals):
            for vertex in (j, k):
                if vertex in spokes:
                    if spokes[vertex].dot(nn) < limit:
                        return None
                else:
                    spokes[vertex] = nn
            m = self.tri[k].get(j)
            if m is not None and m != a and m != b:
                adjacent = (p[j]-p[k]).cross(p[m]-p[k])
                ln = adjacent.length
                if ln > 1e-15 and adjacent.dot(nn) < limit*ln:
                    return None
        return old, new, na.union(nb)-{a, b}

    def contract(self, a, b, target, answer):
        old, new, neighbors = answer
        row = self.tri
        for i, j, k in old:
            del row[i][j]
            del row[j][k]
            del row[k][i]
        for i, j, k in new:
            row[i][j] = k
            row[j][k] = i
            row[k][i] = j
        self.nfaces -= len(old)-len(new)
        self.p[a] = target
        self.alive[b] = False
        self.gen[a] += 1
        self.gen[b] += 1
        self.q[a] = [x+y for x, y in zip(self.q[a], self.q[b])]
        for j in neighbors:
            self.offer(a, j)

    def reduce_to(self, goal):
        t0 = time.monotonic()
        while self.nfaces > goal:
            if not self.heap:
                if self.relax >= 2:
                    raise RuntimeError(
                        "Topology-constrained reducer stalled at %d, goal %d"
                        % (self.nfaces, goal))
                self.relax += 1
                for i, row in enumerate(self.tri):
                    if self.alive[i]:
                        for j in self.neighbors(i):
                            if i < j:
                                self.offer(i, j)
                continue
            _, _, a, b, ga, gb, x, y, z = heapq.heappop(self.heap)
            if (not self.alive[a] or not self.alive[b] or
                    self.gen[a] != ga or self.gen[b] != gb):
                continue
            pos = Vector((x, y, z))
            ans = self.valid(a, b, pos)
            if ans is None:
                self.blocked += 1
                continue
            self.contract(a, b, pos, ans)
        print("Reduced half: %s triangles, %.2fs, %s rejected contractions" %
              (f"{self.nfaces:,}", time.monotonic()-t0,
               f"{self.blocked:,}"), flush=True)
        return self.snapshot()

    def snapshot(self):
        alive = [i for i, a in enumerate(self.alive) if a]
        remap = {j: i for i, j in enumerate(alive)}
        v = np.array([tuple(self.p[i]) for i in alive], dtype=float)
        f = []
        for i in alive:
            for j, k in self.tri[i].items():
                if i < j and i < k:
                    f.append((remap[i], remap[j], remap[k]))
        f = np.asarray(f, np.int32)
        if len(f) != self.nfaces:
            raise RuntimeError("Half-mesh bookkeeping mismatch")
        seam = np.array([self.seam[i] for i in alive], bool)
        v[seam, 0] = 0.
        if np.any(v[~seam, 0] <= 0.):
            raise RuntimeError("A non-boundary vertex crossed the plane.")
        return v, f


def normalize_rest(v):
    v = v.copy()
    ymin, ymax = v[:, 1].min(), v[:, 1].max()
    tail = np.clip((-.95-v[:, 1])/.34, 0., 1.)
    head = np.clip((v[:, 1]-.985)/.045, 0., 1.)
    v[:, 1] += (TAIL-ymin)*tail+(SNOUT-ymax)*head
    # Pin the extrema exactly without shifting anatomical stations.
    v[np.argmin(v[:, 1]), 1] = TAIL
    v[np.argmax(v[:, 1]), 1] = SNOUT
    foot = (v[:, 2] < .030) & (v[:, 1] < .16)
    lowest = float(v[foot, 2].min())
    fade = np.clip((.030-v[foot, 2])/.022, 0., 1.)
    v[foot, 2] -= lowest*fade
    v[:, 2] = np.maximum(v[:, 2], 0.)
    return v


def folded_pairs(v, f, threshold=149.0):
    p0, p1, p2 = (v[f[:, i]] for i in range(3))
    nn = np.cross(p1-p0, p2-p0)
    area = np.linalg.norm(nn, axis=1)
    if np.any(area < 2e-13):
        raise RuntimeError("Zero-area triangle after normalization")
    nn /= area[:, None]
    edges = np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    ids = np.tile(np.arange(len(f), dtype=np.int32), 3)
    edges.sort(axis=1)
    key = edges[:, 0].astype(np.int64)*len(v)+edges[:, 1]
    order = np.argsort(key)
    sortedkey = key[order]
    if len(order) % 2 or not np.all(sortedkey[0::2] == sortedkey[1::2]):
        raise RuntimeError("Closed edge pairing failed")
    if np.any(sortedkey[1:-1:2] == sortedkey[2::2]):
        raise RuntimeError("Multi-face edge in reduced mesh")
    a, b = ids[order[::2]], ids[order[1::2]]
    dot = np.einsum("ij,ij->i", nn[a], nn[b])
    bad = np.flatnonzero(dot < np.cos(np.radians(threshold)))
    return [(int(a[i]), int(b[i]), float(dot[i])) for i in bad]


def fair_export_folds(hv, hf):
    """Conservative symmetric repair for a rare post-quantization fold.

    Candidate displacements are accepted only when they reduce the worst
    offending dihedral without reversing faces. No faces are added or removed.
    """
    hv = np.asarray(hv, float).copy()
    ids = np.flatnonzero(hv[:, 0] > 0.)
    reverse = np.r_[np.arange(len(hv)), ids]
    adjacency = [set() for _ in hv]
    for i, j, k in hf.tolist():
        adjacency[i].update((j, k))
        adjacency[j].update((i, k))
        adjacency[k].update((i, j))

    for attempt in range(12):
        v, f = mirror_closed(hv, hf)
        v = v.astype(np.float32).astype(float)
        bad = folded_pairs(v, f)
        if not bad:
            return hv
        old_score = (len(bad), -min(p[2] for p in bad))
        candidates = set()
        for i, j, _ in bad:
            candidates.update(reverse[f[i]].tolist())
            candidates.update(reverse[f[j]].tolist())
        best = None
        best_score = old_score
        for vertex in candidates:
            if abs(hv[vertex, 1]-TAIL) < 1e-7 or abs(hv[vertex, 1]-SNOUT) < 1e-7:
                continue
            neighbors = list(adjacency[vertex])
            if len(neighbors) < 2:
                continue
            centre = hv[neighbors].mean(axis=0)
            seam = hv[vertex, 0] == 0.
            if seam:
                centre[0] = 0.
            touching = np.any(hf == vertex, axis=1)
            triangles = hf[touching]
            a, b, c = (hv[triangles[:, i]] for i in range(3))
            old_n = np.cross(b-a, c-a)
            for strength in (.08, .16, .29, .46, .65):
                trial = hv.copy()
                trial[vertex] += strength*(centre-hv[vertex])
                if trial[vertex, 2] < 0.:
                    continue
                a, b, c = (trial[triangles[:, i]] for i in range(3))
                new_n = np.cross(b-a, c-a)
                if np.any(np.einsum("ij,ij->i", old_n, new_n) <= 0.):
                    continue
                tv, tf = mirror_closed(trial, hf)
                try:
                    new_bad = folded_pairs(tv.astype(np.float32).astype(float), tf)
                except RuntimeError:
                    continue
                score = (len(new_bad), -min((p[2] for p in new_bad), default=1.))
                if score < best_score:
                    best, best_score = trial, score
                if not new_bad:
                    print("Repaired a post-export fold symmetrically.", flush=True)
                    return trial
        if best is None:
            break
        hv = best

    v, f = mirror_closed(hv, hf)
    bad = folded_pairs(v.astype(np.float32).astype(float), f, 150.)
    if bad:
        raise RuntimeError("Persistent folded triangles: "+str(bad[:5]))
    return hv


def make_bvh(v, f):
    return BVHTree.FromPolygons(
        [Vector(p) for p in v.tolist()], f.tolist(),
        all_triangles=True, epsilon=0.)


def embedded(v, f, parent):
    tree = make_bvh(v, f)
    if tree.overlap(parent):
        return True
    for p in v:
        point = Vector(p)
        result = parent.find_nearest(point)
        if result is None or result[0] is None:
            continue
        loc, normal, _, _ = result
        if (point-loc).dot(normal) < -1e-7:
            return True
    return False


def seat_accessories(parts, body_v, body_f):
    """Verify root contact on the actual reduced parent surface.

    Root-only corrections, when needed at far resolution, are performed
    once on the positive-X solid. Its partner is an exact coordinate mirror.
    """
    body_tree = make_bvh(body_v, body_f)
    jaw_part = next(p for p in parts if p[0] == "Mandible")
    jaw_tree = make_bvh(jaw_part[3], jaw_part[4])
    result = []
    mirrored = {}
    for name, family, attached, v, f in parts:
        v, f = v.copy(), f.copy()
        if name == "Mandible":
            if not embedded(v, f, body_tree):
                raise RuntimeError("Mandible does not contact the cheek.")
            result.append((name, family, attached, v, f))
            continue
        if name.endswith(".L"):
            source = name[:-1]+"R"
            vv, ff = mirrored[source]
            result.append((name, family, attached,
                           vv*[-1., 1., 1.], ff[:, [0, 2, 1]]))
            continue

        parent = jaw_tree if attached else body_tree
        if not embedded(v, f, parent):
            original = v.copy()
            root = Vector(v[0])
            nearest = parent.find_nearest(root)
            if nearest is None or nearest[0] is None:
                raise RuntimeError("Could not locate parent surface for "+name)
            loc, normal, _, distance = nearest
            if distance > .009:
                raise RuntimeError("Unexpectedly distant accessory: "+name)
            target = np.asarray(loc-normal*.00070, float)
            delta = target-v[0]
            if family == "eye":
                v += delta
            else:
                tip = v[-1].copy()
                axis = tip-v[0]
                u = ((v-v[0])@axis)/max(float(np.dot(axis, axis)), 1e-15)
                root_weight = np.clip(1.-u, 0., 1.)**2
                v += root_weight[:, None]*delta
                v[-1] = tip
            if not embedded(v, f, parent):
                raise RuntimeError("Could not seat accessory: "+name)
            try:
                folds = folded_pairs(v, f, 150.)
            except RuntimeError:
                folds = [True]
            if folds:
                # A whole-solid translation is safe for non-contact parts.
                if family == "tooth":
                    v = original+delta
                else:
                    raise RuntimeError("Root seating would fold "+name)
            print("Seated %s by %.3f mm" %
                  (name, float(np.linalg.norm(delta))*1000.), flush=True)

        mirrored[name] = (v, f)
        result.append((name, family, attached, v, f))
    return result


def build_object(collection, name, family, v, f, mat,
                 pivot=None, jaw_parent=None):
    full_name = collection.name+"_"+name
    base = np.asarray(pivot, float) if pivot is not None else np.zeros(3)
    me = new_mesh(full_name, v-base, f)
    obj = bpy.data.objects.new(full_name, me)
    collection.objects.link(obj)
    if pivot is not None:
        obj.location = base
    me.materials.append(mat)
    me.polygons.foreach_set("use_smooth", np.ones(len(f), dtype=bool))
    me.update()
    normals = np.empty(len(v)*3, np.float32)
    me.vertices.foreach_get("normal", normals)
    normals = normals.reshape(-1, 3)
    colors = preview_colors(v, normals, family)
    rgba = np.ones((len(v), 4), np.float32)
    rgba[:, :3] = colors
    attr = me.color_attributes.new(
        name="AstraPreview", type='FLOAT_COLOR', domain='POINT')
    attr.data.foreach_set("color", rgba.ravel())
    me.color_attributes.active_color = attr

    if family in ("skin", "jaw"):
        for key, array in paint_coordinates(v).items():
            field = me.attributes.new(name=key, type='FLOAT', domain='POINT')
            field.data.foreach_set("value", np.ascontiguousarray(array, np.float32))

    obj["anatomical_part"] = name
    obj["surface_family"] = family
    obj["triangle_count"] = len(f)
    obj["intentional_closed_component"] = True
    if jaw_parent is not None:
        obj.parent = jaw_parent
        obj.matrix_parent_inverse.identity()
        obj.location = -Vector(JAW_PIVOT)
    if name == "Mandible":
        obj["hinge_axis"] = "local X"
        obj["closed_angle_degrees"] = 0.
        obj["open_angle_degrees"] = -30.
    return obj


def create_lod(level, half, parts, mats):
    name = "LOD%d" % level
    coll = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(coll)
    hv, hf = half
    hv = fair_export_folds(normalize_rest(hv), hf)
    v, f = mirror_closed(hv, hf)
    parts = seat_accessories(parts, v, f)

    build_object(coll, "Body", "skin", v, f, mats["skin"])
    jaw = None
    for part_name, family, attached, pv, pf in parts:
        if part_name == "Mandible":
            jaw = build_object(coll, part_name, family, pv, pf,
                               mats[family], pivot=JAW_PIVOT)
        else:
            build_object(coll, part_name, family, pv, pf, mats[family],
                         jaw_parent=jaw if attached else None)

    total = len(f)+sum(len(p[4]) for p in parts)
    coll["triangle_count"] = total
    coll["lod_index"] = level
    coll["hip_joint_m"] = list(HIP)
    coll["jaw_pivot_m"] = list(JAW_PIVOT)
    coll["head_start_y_m"] = HEAD_START
    coll["snout_y_m"] = SNOUT
    coll["model_length_m"] = SNOUT-TAIL
    coll["source_sculpt"] = str(HIGH.name)
    coll["coordinate_convention"] = "Metres; +Y anterior, +Z dorsal; X bilateral"
    tri_centres = v[f].mean(axis=1)
    labels, nums = np.unique(region_labels(tri_centres), return_counts=True)
    regions = dict(zip(labels.tolist(), nums.tolist()))
    for part_name, family, _, _, pf in parts:
        reg = ("feet" if part_name.startswith("Pes") else
               "hands" if part_name.startswith("Manus") else "head")
        regions[reg] = regions.get(reg, 0)+len(pf)
    print("%s = %s triangles: %s" %
          (name, f"{total:,}", regions), flush=True)

    # Verify the complete assembly, not just the reduced body.
    all_vertices = np.vstack([v]+[p[3] for p in parts])
    mirror = all_vertices*[-1., 1., 1.]
    err = cKDTree(all_vertices).query(mirror, workers=1)[0].max()
    print("  Complete bilateral max error %.10g m" % err, flush=True)
    if err > 2e-7:
        raise RuntimeError("Bilateral error on "+name)
    for part_name, _, _, pv, pf in parts:
        folds = folded_pairs(pv.astype(np.float32).astype(float), pf, 150.)
        if folds:
            raise RuntimeError("Folded accessory %s: %s" %
                               (part_name, folds[:4]))

    limit = (15000, 6000, 2000)[level]
    if not (.97*limit <= total <= limit):
        raise RuntimeError("Triangle budget miss on "+name)
    if level == 0:
        focus = sum(regions.get(r, 0) for r in ("head", "feet", "hands"))
        if focus <= total*.50:
            raise RuntimeError("Insufficient LOD0 focal anatomy allocation.")
    return coll


def main():
    if not HIGH.exists():
        raise FileNotFoundError("Run 01_sculpt.py first: "+str(HIGH))
    t0 = time.monotonic()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1.
    scene.unit_settings.length_unit = 'METERS'

    with np.load(HIGH, allow_pickle=False) as data:
        if int(data["format_version"][0]) < 2:
            raise RuntimeError("Rebuild the revised sculpt with 01_sculpt.py.")
        raw_v = data["half_vertices"].astype(float)
        raw_f = data["half_faces"].astype(np.int32)
    print("Master half: %s triangles" % f"{len(raw_f):,}", flush=True)
    v, f = precondition(raw_v, raw_f)
    del raw_v, raw_f
    reducer = HalfReducer(v, f)
    mats = {k: make_material(k)
            for k in ("skin", "jaw", "eye", "claw", "tooth")}
    collections = []
    for level, budget in enumerate((15000, 6000, 2000)):
        parts = list(accessories(level))
        remaining = budget-sum(len(p[4]) for p in parts)
        if remaining < 500:
            raise RuntimeError("Accessory allocation left too little body budget.")
        half = reducer.reduce_to(remaining//2)
        collections.append(create_lod(level, half, parts, mats))

    for level, coll in enumerate(collections):
        coll.hide_render = level != 0
        coll.hide_viewport = level != 0

    scene["asset"] = "Coelophysis astra"
    scene["stage"] = "01_SHAPE"
    scene["sculpt_revision"] = 2
    scene["high_archive"] = "//work/coelophysis_high.npz"
    scene["jaw_open_degrees"] = -30.
    scene["hip_joint_right"] = list(HIP)
    scene["hip_joint_left"] = [-HIP[0], HIP[1], HIP[2]]
    scene["jaw_pivot"] = list(JAW_PIVOT)
    scene["neutral_pose"] = "Symmetrical digitigrade stance, lips closed"
    scene["master_length_m"] = 2.4
    scene["free_tail_length_m"] = 1.20
    scene["head_length_m"] = .25
    scene["mirror_plane"] = "X=0"
    scene["game_axis"] = "Blender +Y faces Godot -Z"
    scene["notes"] = (
        "High archive contains the smooth source cage and displaced master. "
        "Mandible origin is its hinge; dentary teeth are its children. "
        "AstraPreview is the base pigment; Cycles adds procedural bands, "
        "iris and oral lining. This is not the final baked game skin."
    )
    bpy.context.view_layer.update()
    active = bpy.data.objects.get("LOD0_Body")
    if active:
        active.select_set(True)
        bpy.context.view_layer.objects.active = active

    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.shading.type = 'SOLID'
                space.shading.color_type = 'VERTEX'
                space.shading.show_cavity = True
                space.region_3d.view_distance = 2.2
                space.region_3d.view_location = (0., -.10, .360)
                space.clip_start = .001
                space.clip_end = 100.

    BLEND.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(BLEND), compress=True)
    print("Wrote", BLEND, flush=True)
    print("LOD build elapsed %.1fs" % (time.monotonic()-t0), flush=True)


if __name__ == "__main__":
    main()
