"""Deterministic seam-aware UV charts and CPU atlas rasterization.

No external UV package is required. Conformal initialization, local/global
rigidity refinement, validation and recursive geodesic subdivision operate
on the actual reduced triangles. Charts never share atlas space.
"""
from dataclasses import dataclass
import math
import numpy as np
from scipy.sparse import coo_matrix, csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.sparse.linalg import spsolve, factorized
from scipy.spatial import ConvexHull

from coelo_shape import profile, region_labels

SIZES = (2048, 1024, 512)
PADS = (9, 5, 3)


def unit(v):
    return v/np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-20)


def cross2(a, b):
    return a[..., 0]*b[..., 1]-a[..., 1]*b[..., 0]


def signed_area(uv):
    return .5*cross2(uv[:, 1]-uv[:, 0], uv[:, 2]-uv[:, 0])


def overlap_pairs(uv, epsilon=1e-10, first_only=False):
    """Positive-area overlap test using 2D separating axes.

    Shared edges and point contacts are not overlaps. Coordinates can be
    normalized UVs or arbitrary planar chart coordinates.
    """
    uv = np.asarray(uv, np.float64)
    count = len(uv)
    if count < 2:
        return []
    ar = signed_area(uv)
    flip = ar < 0.
    if np.any(flip):
        uv = uv.copy()
        uv[flip] = uv[flip][:, [0, 2, 1]]

    lo, hi = uv.min(axis=1), uv.max(axis=1)
    order = np.argsort(lo[:, 0], kind="stable")
    starts = lo[order, 0]
    stop = np.searchsorted(starts, hi[order, 0]-epsilon, side="left")
    found = []

    for base in range(0, count, 384):
        ids = np.arange(base, min(count, base+384))
        lengths = np.maximum(0, stop[ids]-ids-1)
        if not lengths.sum():
            continue
        row = np.repeat(ids, lengths)
        offsets = np.repeat(np.cumsum(lengths)-lengths, lengths)
        col = row+1+np.arange(len(row))-offsets
        a, b = order[row], order[col]
        valid = ((hi[a, 1] > lo[b, 1]+epsilon)
                 & (hi[b, 1] > lo[a, 1]+epsilon))
        a, b = a[valid], b[valid]
        if not len(a):
            continue

        for reverse in (False, True):
            if not len(a):
                break
            for j in range(3):
                if not len(a):
                    break
                left, right = (b, a) if reverse else (a, b)
                p = uv[left, j]
                e = uv[left, (j+1) % 3]-p
                delta = uv[right]-p[:, None, :]
                side = cross2(e[:, None, :], delta)
                ok = side.max(axis=1) > (
                    epsilon*np.maximum(np.linalg.norm(e, axis=1), 1e-20))
                a, b = a[ok], b[ok]

        if len(a):
            found.extend(zip(a.tolist(), b.tolist()))
            if first_only:
                return found[:1]
    return found


def edge_adjacency(f):
    """Face neighbours and corresponding oriented edge corner numbers."""
    nf = len(f)
    start = f.reshape(-1)
    end = np.roll(f, -1, axis=1).reshape(-1)
    n = int(f.max())+1
    key = np.minimum(start, end).astype(np.int64)*n+np.maximum(start, end)
    order = np.argsort(key)
    k = key[order]
    ix = np.flatnonzero(k[1:] == k[:-1])
    l, r = order[ix], order[ix+1]
    return l//3, r//3, l % 3, r % 3


def graph_matrix(a, b, n, weight=None):
    if weight is None:
        weight = np.ones(len(a), np.float64)
    return coo_matrix((np.r_[weight, weight],
                       (np.r_[a, b], np.r_[b, a])),
                      shape=(n, n)).tocsr()


def components(graph):
    n, lab = connected_components(graph, directed=False)
    if n == 1:
        return [np.arange(graph.shape[0])]
    return [np.flatnonzero(lab == k) for k in range(n)]


def initial_cuts(v, f, part):
    a, b, ca, cb = edge_adjacency(f)
    cent = v[f].mean(axis=1)
    tri = v[f]
    normals = unit(np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0]))
    x, y, z = np.abs(cent[:, 0]), cent[:, 1], cent[:, 2]
    labels = np.zeros(len(f), np.int32)
    density = np.ones(len(f), float)
    special = np.zeros(len(a), bool)

    if part == "Body":
        region = region_labels(cent)
        labels[y < -.265] = 1
        labels[y < -.805] = 2
        labels[(y >= -.265) & (y < .440)] = 3
        labels[(y >= .440) & (y < .791)] = 4
        labels[y >= .791] = 5

        legs = (z < .373) & (y < .222) & (x > .025)
        arms = (z < .431) & (y > .240) & (y < .457) & (x > .059)
        feet = region == "feet"
        hands = region == "hands"
        labels[legs] = 6
        labels[arms] = 7
        labels[feet] = 8
        labels[hands] = 9
        labels[(labels >= 6) & (cent[:, 0] < 0.)] += 10

        density[y >= .791] = 2.
        density[feet | hands] = 1.5

        # Use the actual existing sagittal edges as a ventral opening.
        va = f[a, ca]
        vb = f[a, (ca+1) % 3]
        mid = .5*(v[va]+v[vb])
        seam = (np.abs(v[va, 0]) < 1e-7) & (np.abs(v[vb, 0]) < 1e-7)
        centre = profile(mid[:, 1])[:, 0]
        special |= seam & (mid[:, 2] < centre)

        # Open the long limb tubes along their medial surfaces.
        leg_axis = np.interp(z,
                             [.02, .135, .185, .235, .280, .320, .370],
                             [.000, -.034, .011, .068, .121, .091, .039])
        arm_axis = np.interp(z,
                             [.19, .273, .315, .339, .394, .433],
                             [.360, .337, .311, .304, .342, .371])
        leg_side = y > leg_axis
        arm_side = y > arm_axis
        special |= (legs[a] & legs[b] & (leg_side[a] != leg_side[b])
                    & (np.abs(mid[:, 0]) < .077))
        special |= (arms[a] & arms[b] & (arm_side[a] != arm_side[b])
                    & (np.abs(mid[:, 0]) < .098))

    elif part == "Mandible":
        density[:] = 2.
        # The slit runs through the oral floor and inner margin.
        labels = (normals[:, 2] > .48).astype(np.int32)
        va = f[a, ca]
        vb = f[a, (ca+1) % 3]
        special |= ((np.abs(v[va, 0]) < 1e-7)
                    & (np.abs(v[vb, 0]) < 1e-7)
                    & (normals[a, 2] > 0.))
    elif part.startswith("Eye."):
        density[:] = 2.25
        sign = 1. if part.endswith(".R") else -1.
        labels = (normals[:, 0]*sign > .04).astype(np.int32)
    elif part.startswith("Wattle_") or part == "Dentary_Frill":
        density[:] = 1.42
        labels = (cent[:, 0] >= 0.).astype(np.int32)
    elif "_Claw_" in part:
        density[:] = 1.40
        labels = (normals[:, 0] > 0.).astype(np.int32)
    else:
        density[:] = 1.05
        labels = (normals[:, 0] > 0.).astype(np.int32)

    keep = (labels[a] == labels[b]) & ~special
    a, b, ca, cb = a[keep], b[keep], ca[keep], cb[keep]

    # Split vertices along the selected seams by linking triangle corners,
    # rather than by duplicating the exported geometric vertices.
    i0 = 3*a+ca
    i1 = 3*a+(ca+1) % 3
    j0 = 3*b+cb
    j1 = 3*b+(cb+1) % 3
    same = f[a, ca] == f[b, cb]
    link0 = np.where(same, j0, j1)
    link1 = np.where(same, j1, j0)
    cg = graph_matrix(np.r_[i0, i1], np.r_[link0, link1], len(f)*3)
    nv, ids = connected_components(cg, directed=False)
    split = ids.reshape(-1, 3)
    vertices = np.empty((nv, 3), float)
    vertices[split.ravel()] = v[f.ravel()]
    weights = np.maximum(np.linalg.norm(cent[a]-cent[b], axis=1), 1e-8)
    graph = graph_matrix(a, b, len(f), weights)
    return vertices, split, graph, density


def differential(v, f):
    p = v[f]
    e1 = p[:, 1]-p[:, 0]
    e2 = p[:, 2]-p[:, 0]
    length = np.linalg.norm(e1, axis=1)
    area2 = np.linalg.norm(np.cross(e1, e2), axis=1)
    length = np.maximum(length, 1e-14)
    dx = np.einsum("ij,ij->i", e1, e2)/length
    dy = np.maximum(area2/length, 1e-14)
    gx = np.column_stack((-1./length, 1./length, np.zeros(len(f))))
    gy = np.column_stack(((dx/length-1.)/dy,
                          -dx/length/dy, 1./dy))
    rows = np.repeat(np.arange(len(f)), 3)
    shape = (len(f), len(v))
    gx = csr_matrix((gx.ravel(), (rows, f.ravel())), shape=shape)
    gy = csr_matrix((gy.ravel(), (rows, f.ravel())), shape=shape)
    return gx, gy, area2*.5


def lscm_arap(v, f):
    """Free-boundary conformal coordinates, followed by rigid refinement."""
    nv = len(v)
    gx, gy, area = differential(v, f)
    if len(f) == 1:
        p = v[f[0]]
        e = p[1]-p[0]
        d = max(np.linalg.norm(e), 1e-15)
        q = np.array([[0., 0.], [d, 0.],
                      [np.dot(e, p[2]-p[0])/d, 2.*area[0]/d]])
        result = np.empty((nv, 2), float)
        result[f[0]] = q
        return result, 1., 1.

    # Two independent boundary pins remove the similarity null space.
    edges = np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    edges.sort(axis=1)
    key = edges[:, 0].astype(np.int64)*nv+edges[:, 1]
    keys, first, cnt = np.unique(key, return_index=True, return_counts=True)
    boundary = np.unique(edges[first[cnt == 1]])
    if len(boundary) < 2:
        return None, 0., np.inf
    a = int(boundary[0])
    b = int(boundary[np.argmax(np.linalg.norm(v[boundary]-v[a], axis=1))])
    a = int(boundary[np.argmax(np.linalg.norm(v[boundary]-v[b], axis=1))])
    if a == b:
        return None, 0., np.inf

    zmat = gx+1j*gy
    conformal = (zmat.conjugate().T@zmat.multiply(area[:, None])).tocsc()
    fix = np.array([a, b], int)
    free = np.setdiff1d(np.arange(nv), fix)
    target = np.array([0., np.linalg.norm(v[a]-v[b])], complex)
    q = np.zeros(nv, complex)
    q[fix] = target
    try:
        q[free] = spsolve(conformal[free][:, free],
                          -(conformal[free][:, fix]@target))
    except Exception:
        return None, 0., np.inf
    if not np.isfinite(q).all():
        return None, 0., np.inf
    uv = np.column_stack((q.real, q.imag))
    ratio = abs(signed_area(uv[f]).sum())/max(area.sum(), 1e-20)
    if ratio < 1e-11:
        return None, 0., np.inf
    uv /= math.sqrt(ratio)

    # The ARAP global system is constant during all local rotations.
    lap = (gx.T@gx.multiply(area[:, None])+
           gy.T@gy.multiply(area[:, None])).tocsc()
    free = np.arange(1, nv)
    try:
        solve = factorized(lap[free][:, free])
    except Exception:
        return None, 0., np.inf
    uv -= uv[0]
    best, quality = None, np.inf
    best_min, best_max = 0., np.inf

    for iteration in range(8):
        dx = gx@uv
        dy = gy@uv
        determinant = cross2(dx, dy)
        trace = np.sum(dx*dx+dy*dy, axis=1)
        disc = np.sqrt(np.maximum(trace*trace-4.*determinant**2, 0.))
        small = np.sqrt(np.maximum((trace-disc)*.5, 0.))
        large = np.sqrt(np.maximum((trace+disc)*.5, 0.))
        if np.min(determinant) > 1e-7:
            score = np.sum(
                area*((small-1.)**2+(large-1.)**2))/area.sum()
            score += .007*(max(0., .65-small.min())**2+
                           max(0., large.max()-1.55)**2)
            if score < quality:
                best = uv.copy()
                best_min, best_max = float(small.min()), float(large.max())
                quality = score

        if iteration == 7:
            break
        co = dx[:, 0]+dy[:, 1]
        si = dx[:, 1]-dy[:, 0]
        norm = np.maximum(np.sqrt(co*co+si*si), 1e-14)
        co, si = co/norm, si/norm
        rhs = (gx.T@(area[:, None]*np.column_stack((co, si)))+
               gy.T@(area[:, None]*np.column_stack((-si, co))))
        uv[free, 0] = solve(rhs[free, 0])
        uv[free, 1] = solve(rhs[free, 1])

    return best, best_min, best_max


def oriented_box(tri):
    """Rotate a chart into its minimum-area bounding rectangle."""
    p = tri.reshape(-1, 2)
    try:
        hull = ConvexHull(p)
        boundary = p[hull.vertices]
        e = np.roll(boundary, -1, axis=0)-boundary
        angles = np.unique(np.round(
            np.remainder(np.arctan2(e[:, 1], e[:, 0]), np.pi/2.), 7))
    except Exception:
        angles = np.array([0.])
    best = None
    for angle in angles:
        cs, sn = math.cos(angle), math.sin(angle)
        matrix = np.array([[cs, -sn], [sn, cs]])
        q = p@matrix
        size = np.ptp(q, axis=0)
        score = float(size[0]*size[1])
        if best is None or score < best[0]:
            best = (score, q-q.min(axis=0), size)
    return best[1].reshape(-1, 3, 2), best[2]


@dataclass
class Chart:
    faces: np.ndarray
    coordinates: np.ndarray
    size: np.ndarray
    density: float
    part: str


def split_geodesic(ids, graph):
    sub = graph[ids][:, ids].tocsr()
    groups = components(sub)
    if len(groups) > 1:
        return [ids[k] for k in groups]
    a = int(np.argmax(dijkstra(sub, directed=False, indices=0)))
    da = dijkstra(sub, directed=False, indices=a)
    b = int(np.argmax(da))
    db = dijkstra(sub, directed=False, indices=b)
    left = da <= db
    if left.all() or not left.any():
        left = np.arange(len(ids)) < len(ids)//2
    return [ids[left], ids[~left]]


def part_charts(v, f, part, offset):
    sv, sf, graph, density = initial_cuts(v, f, part)
    result = []
    stack = [(group, 0) for group in components(graph)]
    while stack:
        ids, depth = stack.pop()
        if not len(ids):
            continue
        # Each descendant must be connected after the cut.
        sub = graph[ids][:, ids]
        groups = components(sub)
        if len(groups) > 1:
            stack.extend((ids[g], depth+1) for g in groups)
            continue

        subset = sf[ids]
        vv, inverse = np.unique(subset.ravel(), return_inverse=True)
        ff = inverse.reshape(-1, 3)
        uv, minimum, maximum = lscm_arap(sv[vv], ff)
        valid = uv is not None
        if valid:
            tri = uv[ff]
            valid = (np.isfinite(tri).all()
                     and np.min(signed_area(tri)) > 1e-16)
        if valid and len(ids) > 3:
            valid = minimum > .42 and maximum < 2.10
        if valid:
            valid = not overlap_pairs(tri, epsilon=1e-11, first_only=True)

        if valid:
            tri, size = oriented_box(tri)
            fill = signed_area(tri).sum()/max(np.prod(size), 1e-20)
            if len(ids) > 100 and fill < .39 and depth < 5:
                valid = False

        if not valid and len(ids) > 1:
            split = split_geodesic(ids, graph)
            if any(len(g) >= len(ids) for g in split):
                split = np.array_split(ids, 2)
            stack.extend((g, depth+1) for g in split if len(g))
            continue
        if not valid:
            raise RuntimeError("Invalid irreducible triangle in "+part)

        result.append(Chart(
            ids+offset, tri, np.maximum(size, 1e-10),
            float(np.max(density[ids])), part))
    return result


def prune_rectangles(rects):
    if not len(rects):
        return np.empty((0, 4), int)
    r = np.unique(np.asarray(rects, dtype=np.int32), axis=0)
    good = (r[:, 2] > r[:, 0]) & (r[:, 3] > r[:, 1])
    r = r[good]
    if len(r) < 2:
        return r
    contained = np.zeros(len(r), bool)
    for start in range(0, len(r), 96):
        a = r[start:start+96]
        inside = ((a[:, None, 0] >= r[None, :, 0])
                  & (a[:, None, 1] >= r[None, :, 1])
                  & (a[:, None, 2] <= r[None, :, 2])
                  & (a[:, None, 3] <= r[None, :, 3]))
        inside[np.arange(len(a)), start+np.arange(len(a))] = False
        contained[start:start+len(a)] = inside.any(axis=1)
    return r[~contained]


def pack_trial(charts, size, pad, scale):
    boxes = np.array([
        np.ceil(c.size*c.density*scale).astype(int)+2*pad+1
        for c in charts], dtype=np.int32)
    if np.max(boxes) > size or np.sum(boxes[:, 0]*boxes[:, 1]) > size*size:
        return None
    order = np.lexsort((-boxes.min(axis=1), -boxes.max(axis=1)))
    free = np.array([[0, 0, size, size]], dtype=np.int32)
    result = [None]*len(charts)

    for index in order:
        if not len(free):
            return None
        fw = free[:, 2]-free[:, 0]
        fh = free[:, 3]-free[:, 1]
        best = None
        for rot in (False, True):
            w, h = boxes[index]
            if rot:
                w, h = h, w
            good = (fw >= w) & (fh >= h)
            if not np.any(good):
                continue
            dv, du = fw-w, fh-h
            cost = (np.minimum(dv, du).astype(np.int64)*(size+1)
                    +np.maximum(dv, du))
            cost[~good] = np.iinfo(np.int64).max
            i = int(np.argmin(cost))
            score = int(cost[i])
            if best is None or score < best[0]:
                best = (score, i, rot, int(w), int(h))
        if best is None:
            return None
        _, i, rot, w, h = best
        x0, y0 = map(int, free[i, :2])
        x1, y1 = x0+w, y0+h
        result[index] = (x0, y0, rot)
        hit = ((free[:, 0] < x1) & (free[:, 2] > x0)
               & (free[:, 1] < y1) & (free[:, 3] > y0))
        cut = free[hit]
        remain = free[~hit]
        new = [remain]
        for axis, bound, edge in (
                (0, x1, 0), (2, x0, 2), (1, y1, 1), (3, y0, 3)):
            q = cut.copy()
            q[:, axis] = bound
            ok = (q[:, 2] > q[:, 0]) & (q[:, 3] > q[:, 1])
            if axis < 2:
                ok &= cut[:, axis] < bound
            else:
                ok &= cut[:, axis] > bound
            if np.any(ok):
                new.append(q[ok])
        free = prune_rectangles(np.vstack(new))
    return result


def pack(charts, level, face_count):
    size, pad = SIZES[level], PADS[level]
    weighted_area = sum(
        float(c.size[0]*c.size[1])*c.density**2 for c in charts)
    upper = size/math.sqrt(max(weighted_area, 1e-12))
    lower = 0.
    best = None
    for _ in range(13):
        trial = (upper+lower)*.5
        placement = pack_trial(charts, size, pad, trial)
        if placement is None:
            upper = trial
        else:
            lower = trial
            best = placement
    if best is None or lower < 1.:
        raise RuntimeError("Atlas packing failed at resolution %d" % size)

    uv = np.full((face_count, 3, 2), np.nan, float)
    chart_ids = np.empty(face_count, np.int32)
    for number, (c, placement) in enumerate(zip(charts, best)):
        x, y, rot = placement
        p = c.coordinates*c.density*lower
        if rot:
            p = np.stack((p[..., 1], p[..., 0].max()-p[..., 0]), axis=-1)
        p += [x+pad+.5, y+pad+.5]
        uv[c.faces] = p/size
        chart_ids[c.faces] = number
    uv = uv.astype(np.float32)
    if not np.isfinite(uv).all() or uv.min() < 0. or uv.max() > 1.:
        raise RuntimeError("Non-finite or out-of-range UVs")
    if np.min(signed_area(uv.astype(float))) <= 0.:
        raise RuntimeError("Flipped or degenerate UV face")
    overlap = overlap_pairs(uv, epsilon=2e-8, first_only=True)
    if overlap:
        raise RuntimeError("UV intersection after packing: "+str(overlap))
    coverage = float(signed_area(uv.astype(float)).sum())
    print("  UV: %d charts, %.1f%% coverage, %.1f body px/m, "
          "head x2, digits x1.5, margin %d px" %
          (len(charts), coverage*100., lower, pad), flush=True)
    return uv, chart_ids, lower


def atlas(parts, level):
    charts = []
    offset = 0
    for part in parts:
        charts.extend(part_charts(part["v"], part["f"], part["name"], offset))
        offset += len(part["f"])
    return pack(charts, level, offset)


def raster(uv, size, conservative=True):
    """Texture rasterizer returning winning face and barycentric coordinates.

    Rows here are bottom-up, as in Blender UV space. Conservative samples
    also populate the edges of subpixel triangles before general dilation.
    """
    tri = np.asarray(uv, float)*size-.5
    n = size*size
    owner = np.full(n, -1, np.int32)
    weights = np.zeros((n, 3), np.float32)
    best = np.full(n, -np.inf, np.float32)
    pad = .80 if conservative else 0.
    lo = np.maximum(0, np.ceil(tri.min(axis=1)-pad).astype(int))
    hi = np.minimum(size-1, np.floor(tri.max(axis=1)+pad).astype(int))
    dims = np.maximum(hi-lo+1, 0)
    counts = dims[:, 0]*dims[:, 1]
    cumulative = np.cumsum(counts)
    start = 0
    while start < len(tri):
        origin = cumulative[start-1] if start else 0
        end = max(start+1, int(np.searchsorted(
            cumulative, origin+350000, side="right")))
        end = min(end, len(tri))
        ids = np.arange(start, end)
        amount = counts[ids]
        if not amount.sum():
            start = end
            continue
        face = np.repeat(ids, amount)
        index = np.arange(len(face))-np.repeat(np.cumsum(amount)-amount, amount)
        px = lo[face, 0]+index % dims[face, 0]
        py = lo[face, 1]+index//dims[face, 0]
        p = np.column_stack((px, py))
        t = tri[face]
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        area = cross2(b-a, c-a)
        if np.any(np.abs(area) < 1e-15):
            raise RuntimeError("Degenerate atlas triangle during rasterization")
        wb = cross2(p-a, c-a)/area
        wc = cross2(b-a, p-a)/area
        wa = 1.-wb-wc
        bary = np.column_stack((wa, wb, wc))
        inside = bary.min(axis=1) >= -1e-7
        score = np.where(inside, 1.+bary.min(axis=1), -1e8)
        if conservative:
            outside = np.flatnonzero(~inside)
            if len(outside):
                q = t[outside]
                target = p[outside]
                shortest = np.full(len(q), np.inf)
                closest = np.zeros((len(q), 3), float)
                for j in range(3):
                    k = (j+1) % 3
                    e = q[:, k]-q[:, j]
                    u = np.clip(
                        np.sum((target-q[:, j])*e, axis=1)/
                        np.maximum(np.sum(e*e, axis=1), 1e-17), 0., 1.)
                    delta = target-(q[:, j]+e*u[:, None])
                    d2 = np.sum(delta*delta, axis=1)
                    choose = d2 < shortest
                    shortest[choose] = d2[choose]
                    closest[choose] = 0.
                    closest[choose, j] = 1.-u[choose]
                    closest[choose, k] = u[choose]
                keep = shortest <= .80**2
                use = outside[keep]
                bary[use] = closest[keep]
                score[use] = -shortest[keep]
        ok = score > -1e6
        pix = (py[ok]*size+px[ok]).astype(np.int32)
        face, bary = face[ok], bary[ok]
        score = score[ok].astype(np.float32)
        if len(pix):
            np.maximum.at(best, pix, score)
            take = score >= best[pix]
            owner[pix[take]] = face[take]
            weights[pix[take]] = bary[take]
        start = end

    pixels = np.flatnonzero(owner >= 0).astype(np.int32)
    return pixels, owner[pixels], weights[pixels]
