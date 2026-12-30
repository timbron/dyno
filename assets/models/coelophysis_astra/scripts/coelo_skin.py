"""Coelophysis astra -- stage 2, tangent-oriented plumage and integument.

field(position, normal, part, footprint) returns:
    color:      float32, display-referred sRGB in [0,1]
    height:     float32, physical relief in metres
    roughness:  float32, perceptual roughness in [0,1]

Pigment placement remains in anatomical rest space. Fine surface detail
uses a partition of overlapping, metric, orthonormal tangent charts.
Surface normals control chart weights, never the phase of a lattice.

Consequently, no projection becomes edge-on at the breast, fronts of
limbs, knees, forehead or other strongly curved areas. Limb plumage
follows the actual skeletal axes, with independent blended joint frames.

The same deterministic field is used for every atlas resolution.
"""
import numpy as np

from coelo_shape import (
    profile, oral_line, EYE, HIP, KNEE, ANKLE,
    SHOULDER, ELBOW, WRIST
)

TAU = np.float32(2.*np.pi)
F = np.float32
SKIN_REVISION = 3


def sat(x):
    return np.clip(x, 0., 1.)


def smooth(a, b, x):
    t = sat((x-a)/(b-a))
    return t*t*(3.-2.*t)


def bell(x):
    return np.exp(-np.minimum(x*x, 45.))


def mix(a, b, t):
    a = np.asarray(a, np.float32)
    b = np.asarray(b, np.float32)
    return a+(b-a)*np.asarray(t, np.float32)[..., None]


def hash2(a, b, seed=0):
    a = np.asarray(a, np.int64).astype(np.uint32)
    b = np.asarray(b, np.int64).astype(np.uint32)
    with np.errstate(over="ignore"):
        h = a*np.uint32(0x8DA6B343) ^ b*np.uint32(0xD8163841)
        h ^= np.uint32((int(seed)*0xCB1AB31F) & 0xffffffff)
        h ^= h >> np.uint32(16)
        h *= np.uint32(0x7FEB352D)
        h ^= h >> np.uint32(15)
        h *= np.uint32(0x846CA68B)
        h ^= h >> np.uint32(16)
    return (h >> np.uint32(8)).astype(np.float32)*np.float32(1./16777216.)


def noise2(u, v, seed=0):
    i = np.floor(u)
    j = np.floor(v)
    x, y = u-i, v-j
    x = x*x*(3.-2.*x)
    y = y*y*(3.-2.*y)
    a = hash2(i, j, seed)
    b = hash2(i+1., j, seed)
    c = hash2(i, j+1., seed)
    d = hash2(i+1., j+1., seed)
    return (a+(b-a)*x)*(1.-y)+(c+(d-c)*x)*y


def footprint_array(footprint, length):
    a = np.asarray(footprint, np.float32)
    if a.ndim == 0:
        return np.full(length, float(a), np.float32)
    return np.broadcast_to(a, (length,)).astype(np.float32, copy=False)


# -------------------------------------------------------------------------
# Fixed metric tangent charts
# -------------------------------------------------------------------------

def _unit(a):
    a = np.asarray(a, np.float64)
    return a/max(float(np.linalg.norm(a)), 1e-15)


def _axis(a, b):
    return _unit(np.asarray(b, float)-np.asarray(a, float))


# Thirteen unoriented tangent planes: three axial, six edge-diagonal and
# four corner-diagonal. Taking abs(dot) covers both normal hemispheres.
#
# The nearest plane always has a large normal alignment. Unlike a simple
# side/top projection, the cover explicitly includes the frontal planes.
_CHART_N = np.asarray([
    (1., 0., 0.),
    (0., 1., 0.),
    (0., 0., 1.),
    (1., 1., 0.),
    (1., -1., 0.),
    (1., 0., 1.),
    (1., 0., -1.),
    (0., 1., 1.),
    (0., 1., -1.),
    (1., 1., 1.),
    (1., 1., -1.),
    (1., -1., 1.),
    (1., -1., -1.),
], dtype=np.float64)

_CHART_N /= np.linalg.norm(_CHART_N, axis=1)[:, None]
_CHART_N = _CHART_N.astype(np.float32)

# Fixed offsets decorrelate adjacent charts. They are in metres and are
# deliberately independent of the normal, footprint and LOD.
_CHART_OFFSETS = np.asarray([
    (0.0000, 0.0000),
    (0.0317, 0.0179),
    (-0.0037, 0.0019),
    (0.0531, -0.0283),
    (-0.0372, 0.0437),
    (0.0194, 0.0713),
    (-0.0523, -0.0161),
    (0.0649, 0.0364),
    (-0.0776, 0.0258),
    (0.0281, -0.0617),
    (-0.0467, 0.0862),
    (0.0832, -0.0407),
    (-0.0094, -0.0761),
], dtype=np.float32)


def _make_frames(flow, fallback=(0., 0., 1.), isotropic=False):
    """Build a fixed orthonormal frame on each tangent chart.

    The first coordinate follows the orthogonal projection of flow onto
    the chart. Nearly normal incidence is handled by an independent
    anatomical fallback. All axes are normalized before use.

    For scale cells, a small fixed rotation breaks the repeated alignment
    of staggered rows with the global coordinate axes.
    """
    flow = _unit(flow)
    fallback = _unit(fallback)
    frames = []
    rotations = (
        .163, -.277, .213, -.349, .251, .379, -.193,
        .302, -.407, .179, -.237, .345, -.316
    )
    for i, q0 in enumerate(_CHART_N):
        q = _unit(q0)
        projected = flow-q*np.dot(flow, q)
        length = np.linalg.norm(projected)
        if length < .205:
            projected = fallback-q*np.dot(fallback, q)
            if np.linalg.norm(projected) < .205:
                alternative = np.eye(3)[np.argmin(np.abs(q))]
                projected = alternative-q*np.dot(alternative, q)

        u = _unit(projected)
        v = _unit(np.cross(q, u))

        if isotropic:
            angle = rotations[i]
            co, si = np.cos(angle), np.sin(angle)
            u, v = co*u+si*v, -si*u+co*v

        frames.append((u, v))
    return np.asarray(frames, dtype=np.float32)


_FEMUR = _axis(HIP, KNEE)
_TIBIA = _axis(KNEE, ANKLE)
_HUMERUS = _axis(SHOULDER, ELBOW)
_ULNA = _axis(ELBOW, WRIST)
_KNEE_FLOW = _unit(_FEMUR+_TIBIA)
_ELBOW_FLOW = _unit(_HUMERUS+_ULNA)

# The feather function has its highlighted tips at decreasing U.
# Coordinates therefore point toward the proximal/root end of plumage.
_FRAMES = {
    "tail": _make_frames((0., 1., .074), (0., 0., 1.)),
    "back": _make_frames((0., 1., .218), (0., 0., 1.)),
    "neck": _make_frames((0., 1., .930), (0., 0., 1.)),
    "nape": _make_frames((0., 1., .158), (0., 0., 1.)),
    "femur": _make_frames(-_FEMUR, -_KNEE_FLOW),
    "knee": _make_frames(-_KNEE_FLOW, (0., 1., 0.)),
    "tibia": _make_frames(-_TIBIA, -_KNEE_FLOW),
    "humerus": _make_frames(-_HUMERUS, -_ELBOW_FLOW),
    "elbow": _make_frames(-_ELBOW_FLOW, (0., 1., 0.)),
    "ulna": _make_frames(-_ULNA, -_ELBOW_FLOW),
    "cells": _make_frames((0., 1., .11), (0., 0., 1.), True),
    "mottle": _make_frames((.12, .94, .31), (0., 0., 1.), True),
}


class TangentCover:
    """Sparse, smooth partition of unity over suitable tangent planes.

    Each active plane has abs(dot(surface_normal, chart_normal)) > .79.
    Thus neither direction of a sampled lattice can collapse into a
    contour line on the surface.

    The same cover can be reused for several fields at the same points.
    """

    __slots__ = ("count", "ids", "charts", "weights", "gain")

    def __init__(self, nx, ny, nz):
        nx = np.asarray(nx, np.float32)
        ny = np.asarray(ny, np.float32)
        nz = np.asarray(nz, np.float32)
        self.count = len(nx)

        if not self.count:
            self.ids = np.empty(0, np.int32)
            self.charts = np.empty(0, np.int32)
            self.weights = np.empty(0, np.float32)
            self.gain = np.empty(0, np.float32)
            return

        length = np.sqrt(nx*nx+ny*ny+nz*nz)
        valid = length > 1e-8
        inv = 1./np.maximum(length, 1e-8)
        nx = np.where(valid, nx*inv, 1.)
        ny = np.where(valid, ny*inv, 0.)
        nz = np.where(valid, nz*inv, 0.)

        id_parts = []
        chart_parts = []
        weight_parts = []

        for j, (a, b, c) in enumerate(_CHART_N):
            alignment = np.abs(nx*a+ny*b+nz*c)
            selected = np.flatnonzero(alignment > .790)
            if not len(selected):
                continue
            d = alignment[selected]-.790
            w = d*d*d
            id_parts.append(selected.astype(np.int32))
            chart_parts.append(np.full(len(selected), j, np.int32))
            weight_parts.append(w.astype(np.float32))

        if not id_parts:
            raise RuntimeError("Empty tangent-chart cover.")

        ids = np.concatenate(id_parts)
        charts = np.concatenate(chart_parts)
        weights = np.concatenate(weight_parts)

        sums = np.bincount(ids, weights=weights, minlength=self.count)
        if np.any(sums <= 0.):
            raise RuntimeError("Incomplete tangent-chart cover.")

        weights = (weights/sums[ids]).astype(np.float32)
        energy = np.bincount(ids, weights=weights*weights,
                             minlength=self.count).astype(np.float32)

        # Modest variance compensation where several independent charts
        # overlap. This prevents visible low-contrast seams between charts.
        gain = np.minimum(1.34, np.maximum(energy, .12)**-.28)

        self.ids = ids
        self.charts = charts
        self.weights = weights
        self.gain = gain

    def coordinates(self, x, y, z, frame, origin=None):
        if isinstance(frame, str):
            frame = _FRAMES[frame]
        ids = self.ids
        k = self.charts
        xx = np.asarray(x, np.float32)[ids]
        yy = np.asarray(y, np.float32)[ids]
        zz = np.asarray(z, np.float32)[ids]
        if origin is not None:
            xx = xx-F(origin[0])
            yy = yy-F(origin[1])
            zz = zz-F(origin[2])

        u = (xx*frame[k, 0, 0]+yy*frame[k, 0, 1]+zz*frame[k, 0, 2]
             +_CHART_OFFSETS[k, 0])
        v = (xx*frame[k, 1, 0]+yy*frame[k, 1, 1]+zz*frame[k, 1, 2]
             +_CHART_OFFSETS[k, 1])
        return u, v

    def blend(self, values, mean=None):
        values = np.asarray(values, np.float32)
        result = np.bincount(
            self.ids, weights=values*self.weights,
            minlength=self.count).astype(np.float32)
        if mean is not None:
            result = F(mean)+(result-F(mean))*self.gain
        return result


# -------------------------------------------------------------------------
# Plumage
# -------------------------------------------------------------------------

def stroke_layer(u, v, seed):
    """Staggered lanceolate feather strokes with individually bent tips."""
    row = np.floor(v)
    shift = hash2(row, row*0., seed)
    q = u+.91*shift
    col = np.floor(q)
    along = q-col
    across = v-row
    r = hash2(col, row, seed+1)
    s = hash2(col, row, seed+2)
    bend = (.32*(r-.5)*(along-.36)
            +.093*np.sin(along*4.7+s*TAU))
    centre = .5+.24*(s-.5)+bend
    shape = np.maximum(np.sin(np.pi*along), 0.)
    width = (.30+.17*r)*(.19+.81*shape**.50)
    core = sat(1.-np.abs(across-centre)/np.maximum(width, .035))
    core = core*core*(3.-2.*core)
    ends = smooth(.005, .165, along)*(1.-smooth(.72, .998, along))
    tip = 1.-smooth(.08, .73, along)
    return core*ends, r, tip


def feather_plane(u, v, fp, seed):
    """Metric 2D feather field evaluated on a nondegenerate tangent chart."""
    aa = 1./np.sqrt(1.+(fp/.00145)**2.5)
    aa_tuft = 1./np.sqrt(1.+(fp/.0049)**3)

    coarse = noise2(u*25., v*85., seed)-.5
    bend = noise2(u*46.+.21, v*174., seed+3)-.5
    u = u+.00135*coarse
    v = v+.00094*bend+.00140*coarse

    a, ar, _ = stroke_layer(u/.0275, v/.0069, seed+10)
    b, br, _ = stroke_layer((u+.0102)/.0228,
                            (v+.0029)/.0055, seed+20)
    tuft = np.maximum(a*(.64+.36*ar), b*(.49+.37*br))
    tuft = .245+(tuft-.245)*aa_tuft

    fine_u = u+.00135*tuft
    fine_v = v+.00032*np.sin(318.*u+65.*v)+.00047*tuft
    c, cr, ct = stroke_layer(fine_u/.0131, fine_v/.00186, seed+30)
    d, dr, dt = stroke_layer((fine_u+.0057)/.0103,
                             (fine_v+.00072)/.00151, seed+40)

    light = np.maximum(c*(.28+.72*cr), d*(.24+.61*dr))
    tip = np.maximum(c*ct*(.35+.65*cr), d*dt*(.33+.67*dr))
    split = np.maximum(c*(1.-cr), .89*d*(1.-dr))
    strand = .17+(light-.17)*aa
    tip = .075+(tip-.075)*aa
    split = .135+(split-.135)*aa

    comb = noise2(fine_u*61., fine_v*684., seed+57)-.5
    comb = comb*aa
    directional = (1.50*comb+.64*(strand-.17)
                   -.54*(split-.135)+.39*bend)
    clump = .86*coarse+.76*(tuft-.245)+.34*bend
    return tuft, strand, tip, split, directional, clump


_FEATHER_MEANS = (.295, .218, .092, .170, .0, .035)


def _feather_zone(x, y, z, nx, ny, nz, fp, frame, seed, origin=None):
    cover = TangentCover(nx, ny, nz)
    u, v = cover.coordinates(x, y, z, frame, origin)
    channels = feather_plane(u, v, fp[cover.ids], seed)
    result = []
    for j, value in enumerate(channels):
        blended = cover.blend(value, _FEATHER_MEANS[j])
        if j < 4:
            blended = sat(blended)
        result.append(blended)
    return result


def _joint_distance(x, y, z, pivot, axis):
    return ((x-F(pivot[0]))*F(axis[0])
            +(y-F(pivot[1]))*F(axis[1])
            +(z-F(pivot[2]))*F(axis[2]))


def feathers(x, y, z, nx, ny, nz, centre, fp, thigh, arm):
    """Blend anatomical growth fields, not their lattice coordinates.

    In particular the phase of a femoral lattice is never linearly
    interpolated into the phase of the tibial lattice. Such interpolation
    produces high-frequency radial contour artefacts around a joint.
    """
    count = len(x)
    channels = [np.zeros(count, np.float32) for _ in range(6)]
    energy = np.zeros(count, np.float32)
    total = np.zeros(count, np.float32)

    def contribute(weight, frame, seed, origin=None):
        selected = np.flatnonzero(weight > 1e-5)
        if not len(selected):
            return
        values = _feather_zone(
            x[selected], y[selected], z[selected],
            nx[selected], ny[selected], nz[selected], fp[selected],
            frame, seed, origin)
        w = weight[selected].astype(np.float32, copy=False)
        for out, value in zip(channels, values):
            out[selected] += w*value
        total[selected] += w
        energy[selected] += w*w

    # Extend growth orientation around the entire leg and arm, not only
    # the lateral pigment mask. Consequently the anterior and medial
    # surfaces also inherit their actual skeletal flow.
    leg_tube = (smooth(.013, .036, x)
                *smooth(-.112, -.048, y)
                *(1.-smooth(.163, .219, y))
                *(1.-smooth(.315, .379, z)))
    arm_tube = (smooth(.041, .070, x)
                *smooth(.228, .276, y)
                *(1.-smooth(.415, .475, y))
                *(1.-smooth(.382, .452, z)))

    leg_weight = sat(np.maximum(thigh, leg_tube))
    arm_weight = sat(np.maximum(arm, arm_tube))*(1.-leg_weight)
    body_weight = np.maximum(0., 1.-leg_weight-arm_weight)

    # Successive fixed growth frames follow the level tail, the thorax,
    # the ascending cervical column, then the upper neck and skull.
    tail_weight = 1.-smooth(-.330, -.075, y)
    cervical = smooth(.406, .552, y)
    nape = smooth(.618, .733, y)
    back_weight = (1.-tail_weight)*(1.-cervical)
    lower_neck_weight = cervical*(1.-nape)
    nape_weight = cervical*nape

    contribute(body_weight*tail_weight, "tail", 14)
    contribute(body_weight*back_weight, "back", 14)
    contribute(body_weight*lower_neck_weight, "neck", 14)
    contribute(body_weight*nape_weight, "nape", 14)

    # The bisector distance follows the bend of the joint rather than
    # imposing a horizontal transition across the whole animal.
    dk = _joint_distance(x, y, z, KNEE, _KNEE_FLOW)
    proximal = 1.-smooth(-.031, -.002, dk)
    distal = smooth(.002, .031, dk)
    joint = np.maximum(0., 1.-proximal-distal)
    contribute(leg_weight*proximal, "femur", 172, HIP)
    contribute(leg_weight*joint, "knee", 207, KNEE)
    contribute(leg_weight*distal, "tibia", 237, KNEE)

    de = _joint_distance(x, y, z, ELBOW, _ELBOW_FLOW)
    proximal = 1.-smooth(-.021, -.001, de)
    distal = smooth(.001, .021, de)
    joint = np.maximum(0., 1.-proximal-distal)
    contribute(arm_weight*proximal, "humerus", 317, SHOULDER)
    contribute(arm_weight*joint, "elbow", 351, ELBOW)
    contribute(arm_weight*distal, "ulna", 397, ELBOW)

    inv = 1./np.maximum(total, 1e-8)
    gain = np.minimum(1.23, np.maximum(energy*inv*inv, .15)**-.24)
    for j, value in enumerate(channels):
        mu = F(_FEATHER_MEANS[j])
        value[:] = mu+(value*inv-mu)*gain
        if j < 4:
            np.clip(value, 0., 1., out=value)

    tuft, strand, tips, split, comb, clump = channels
    grain = noise2(y*12.+x*7., z*15.-x*5., 8)-.5
    intensity = (
        27.5+35.*tuft+66.*strand+40.*tips-22.*split+
        14.*clump+14.*grain)
    intensity = np.clip(intensity, 19., 149.)
    color = np.column_stack((
        intensity*1.042+1.5,
        intensity*.985+1.0,
        intensity*.906+.7
    )).astype(np.float32)

    dorsal = (1.-smooth(.005, .022, x))*smooth(.28, .84, nz)
    dorsal *= 1.-smooth(.765, .84, y)
    color *= (1.-.32*dorsal)[:, None]

    aa = 1./np.sqrt(1.+(fp/.00155)**2.5)
    height = (.00061*(tuft-.245)+.00019*clump
              +.000285*(strand-.17)*aa
              +.000125*(tips-.075)*aa
              -.000125*(split-.135)*aa)
    return color, height, tuft, strand, tips, split, comb, clump


# -------------------------------------------------------------------------
# Scale lattice
# -------------------------------------------------------------------------

def _scale_plane(u, v, fp, size, seed):
    """Softly irregular hexagonal packing of approximately circular scales.

    Coordinates are metric and the pitch is constant within one lattice.
    Neighbouring candidate rows compete by actual two-dimensional distance,
    preventing artificial horizontal clipping at staggered row boundaries.
    """
    pitch = F(size)
    a = u/pitch
    b = v/pitch

    # Long-wavelength warping breaks ruler-straight cell rows without
    # changing the physical scale or producing abrupt changes in phase.
    warp_a = noise2(a*.213, b*.227, seed+31)-.5
    warp_b = noise2(a*.244+.71, b*.194-.31, seed+32)-.5
    a = a+.235*warp_a+.043*np.sin(.94*b+.18*a)
    b = b+.235*warp_b+.039*np.sin(.79*a-.23*b)

    row_spacing = F(.89)
    row_coordinate = b/row_spacing
    nearest_row = np.floor(row_coordinate+.5)
    other_row = nearest_row+np.where(
        row_coordinate >= nearest_row, F(1.), F(-1.))

    best_distance = np.full(len(a), np.inf, np.float32)
    variation = np.zeros(len(a), np.float32)

    for row in (nearest_row, other_row):
        shift = .5*np.remainder(row, 2.)
        col = np.floor(a+shift+.5)
        r = hash2(col, row, seed)
        r2 = hash2(col, row, seed+1)
        dx = a+shift-col+.108*(r-.5)
        dy = b-row*row_spacing+.106*(r2-.5)

        # The small ellipticity is individual to each cell, not dependent
        # on its orientation relative to the camera or to a limb axis.
        rx = .493+.046*(r2-.5)
        ry = .491+.049*(r-.5)
        dist2 = (dx/rx)**2+(dy/ry)**2
        better = dist2 < best_distance
        best_distance = np.where(better, dist2, best_distance)
        variation = np.where(better, r-.5, variation)

    dist = np.sqrt(best_distance)
    value = (1.-smooth(.635, 1.037, dist))*(1.-.18*dist)
    seam = smooth(.76, 1.008, dist)

    aa = 1./np.sqrt(1.+(fp/max(float(pitch)*.49, .0001))**3)
    value = .45+(value-.45)*aa
    variation *= aa
    seam = .25+(seam-.25)*aa
    relief = ((.000173*(value-.43)+.000060*variation
               -.000074*(seam-.25))*aa)
    return value, variation, relief, seam


def _fixed_scales(x, y, z, nx, ny, nz, fp, size, seed):
    cover = TangentCover(nx, ny, nz)
    u, v = cover.coordinates(x, y, z, "cells")
    channels = _scale_plane(u, v, fp[cover.ids], size, seed)
    value = sat(cover.blend(channels[0], .45))
    variation = np.clip(cover.blend(channels[1], 0.), -.5, .5)
    relief = cover.blend(channels[2], 0.)
    seam = sat(cover.blend(channels[3], .25))
    return value, variation, relief, seam


def scales(x, y, z, nx, ny, nz, fp, size, seed=81):
    """Blend independent metric scale lattices across anatomical regions.

    Dividing absolute position by a spatially varying pitch would introduce
    an enormous, position-dependent phase gradient at skin transitions.
    Instead, fixed pitches are sampled separately and their results blended.
    """
    size = np.asarray(size, np.float32)
    if size.ndim == 0:
        return _fixed_scales(
            x, y, z, nx, ny, nz, fp, float(size), seed)

    if not len(x):
        return tuple(np.empty(0, np.float32) for _ in range(4))

    size = np.broadcast_to(size, (len(x),))
    lo = float(size.min())
    hi = float(size.max())
    if hi-lo < 1e-8:
        return _fixed_scales(x, y, z, nx, ny, nz, fp, lo, seed)

    pitches = np.array([.00162, .00262, .00315, .00415], np.float32)
    size = np.clip(size, pitches[0], pitches[-1])
    result = [np.zeros(len(x), np.float32) for _ in range(4)]
    total = np.zeros(len(x), np.float32)
    energy = np.zeros(len(x), np.float32)

    for j, pitch in enumerate(pitches):
        if j == 0:
            weight = 1.-smooth(pitch, pitches[j+1], size)
        elif j == len(pitches)-1:
            weight = smooth(pitches[j-1], pitch, size)
        else:
            weight = (smooth(pitches[j-1], pitch, size)
                      *(1.-smooth(pitch, pitches[j+1], size)))

        ids = np.flatnonzero(weight > 1e-5)
        if not len(ids):
            continue
        values = _fixed_scales(
            x[ids], y[ids], z[ids], nx[ids], ny[ids], nz[ids],
            fp[ids], float(pitch), seed)
        w = weight[ids]
        for out, values_j in zip(result, values):
            out[ids] += w*values_j
        total[ids] += w
        energy[ids] += w*w

    inv = 1./np.maximum(total, 1e-8)
    gain = np.minimum(1.18, np.maximum(energy*inv*inv, .2)**-.22)
    for j, mean in enumerate((.45, 0., 0., .25)):
        result[j] = mean+(result[j]*inv-mean)*gain

    return (sat(result[0]), np.clip(result[1], -.5, .5),
            result[2], sat(result[3]))


# -------------------------------------------------------------------------
# Characteristic yellow plumage pattern
# -------------------------------------------------------------------------

def rounded_box(dx, dy, halfwidth, halfheight, corner):
    qx = np.abs(dx)-halfwidth+corner
    qy = np.abs(dy)-halfheight+corner
    return (np.sqrt(np.maximum(qx, 0.)**2+np.maximum(qy, 0.)**2)
            +np.minimum(np.maximum(qx, qy), 0.)-corner)


NECK_MARKS = [
    (.785, .6890, .0127, .0190, .08, -.12, .0015),
    (.742, .6945, .0109, .0218, .15, .17, -.0015),
    (.697, .6820, .0124, .0223, .29, -.16, .0012),
    (.650, .6560, .0116, .0248, .40, .13, -.0019),
    (.605, .6175, .0126, .0268, .48, -.13, .0014),
    (.562, .5790, .0107, .0275, .39, .20, -.0011),
    (.517, .5310, .0120, .0235, .28, -.17, .0018),
    (.470, .5007, .0105, .0223, .17, .13, -.0013),
]

TRUNK_MARKS = [
    (.407, .4800, .0101, .0224, .15, -.19, .0011),
    (.352, .4690, .0118, .0295, .04, .11, -.0019),
    (.294, .4630, .0105, .0345, .105, -.15, .0019),
    (.228, .4540, .0120, .0360, -.042, .16, -.0016),
    (.163, .4500, .0104, .0342, -.071, -.20, .0014),
    (.098, .4470, .0112, .0325, -.12, .15, -.0019),
]


def feather_bars(y, z, rows, fp, comb, clump, split, strand, seed):
    result = np.zeros(len(y), np.float32)
    for index, (cy, cz, rw, rh, tilt, taper, bend) in enumerate(rows):
        use = ((np.abs(y-cy) < rw+abs(tilt)*rh+.013)
               & (np.abs(z-cz) < rh+.014))
        if not np.any(use):
            continue
        local_fp = fp[use]
        dy = y[use]-cy
        dz = z[use]-cz
        fine = comb[use]
        broad = clump[use]
        hair = strand[use]-split[use]
        phase = F((index+1)*2.37+seed*.071)

        yy = dy+.0061*fine+.0035*broad+.0017*hair
        zz = (dz+.00175*fine+.0023*broad
              +.00085*np.sin(257.*dy+phase))
        q = zz/rh
        waviness = (.00092*np.sin(153.*zz+phase)
                    +.00054*np.sin(337.*zz-.7*phase))
        across = yy+tilt*zz+bend*(q*q-.28)+waviness
        along = zz-.26*tilt*yy
        width = rw*(1.+taper*q+.096*np.sin(134.*zz+phase))
        width = np.maximum(.55*rw, width)
        length = rh*(1.+.048*np.sin(169.*yy+.63*phase))
        corner = np.minimum(width*.69, length*.56)
        sd = rounded_box(across, along, width, length, corner)

        aa = .00073+.63*local_fp
        main = 1.-smooth(-aa, aa, sd)
        reach = (.0021+.0055*sat(.43+1.12*fine)
                 +.0023*sat(.5+broad))
        out = 1.-smooth(-aa, aa, sd-reach)
        outgoing = smooth(.235, .67, strand[use]+.44*fine)
        incoming = smooth(.31, .70, split[use]-.24*fine)
        fringe = 1.-smooth(.0005, .0084, np.abs(sd))
        pigment = np.maximum(main, out*outgoing*.97)
        pigment *= 1.-incoming*(.50+.41*fringe)
        result[use] = np.maximum(result[use], pigment)
    return result


def axial_markings(x, y, z, h, width, top, bottom, fp,
                   comb, clump, split, strand):
    neck = feather_bars(y, z, NECK_MARKS, fp, comb, clump,
                        split, strand, 17)
    trunk = feather_bars(y, z, TRUNK_MARKS, fp, comb, clump,
                         split, strand, 59)
    lateral = smooth(.16, .47, x/np.maximum(width, .001))
    main = np.maximum(neck, trunk)*lateral

    halfdepth = np.maximum(.5*(top-bottom), .003)
    tail_merge = 1.-smooth(-.855, -.540, y)
    phase = (.387-y)/.0555
    index = np.floor(phase+.5)
    zero = np.zeros_like(index)
    r1 = hash2(index, zero, 123)-.5
    r2 = hash2(index, zero, 124)-.5
    r3 = hash2(index, zero, 125)-.5
    centre_y = .387-.0555*index+.0050*r1
    dx = y-centre_y
    target = .753-.475*tail_merge+.087*r2

    rw = .0120+.0046*r1+.0019*tail_merge
    rz = np.maximum(.00165, halfdepth*(.055+.038*tail_merge))
    rz *= 1.+.30*r3
    edge_scale = np.clip(halfdepth/.032, .22, 1.)
    ddx = dx+(.0036*comb+.0028*clump)*edge_scale
    ddz = ((h-target)*halfdepth
           +(.00180*comb+.00124*clump)*edge_scale
           +dx*(.12*r3-.025))
    ddz += .00072*edge_scale*np.sin(329.*dx+r1*8.)
    corner = np.minimum(rz*.84, rw*.52)
    sd = rounded_box(ddx, ddz, rw, rz, corner)
    aa = .00044+.55*fp
    upper = 1.-smooth(-aa, aa, sd)
    upper = np.maximum(
        upper,
        (1.-smooth(-aa, aa, sd-.0021*edge_scale))
        *smooth(.34, .70, strand+.36*comb))
    upper *= 1.-.55*smooth(.31, .77, split-.19*comb)
    upper *= ((index >= 0.) & (index <= 31.)).astype(np.float32)

    phase2 = (.009-y)/.0565
    index2 = np.floor(phase2+.5)
    a = hash2(index2, zero, 142)-.5
    b = hash2(index2, zero, 143)-.5
    d = hash2(index2, zero, 144)-.5
    centre2 = .009-.0565*index2+.005*a
    dx2 = y-centre2
    t = smooth(-.685, -.105, y)
    target2 = .075+.060*b+.082*(1.-t)
    rz2 = halfdepth*(.166+.137*t)*(1.+.32*d)
    rz2 = np.maximum(rz2, .0027)
    rw2 = .0102+.0037*a+.0018*(1.-t)
    dz2 = (h-target2)*halfdepth
    dx2 += (.0048*comb+.0030*clump)*edge_scale
    dx2 += dz2*(.16+.27*b)+.00077*np.sin(212.*dz2+7.*a)
    dz2 += (.0019*comb+.0018*clump)*edge_scale
    shape2 = rounded_box(dx2, dz2, rw2, rz2,
                         np.minimum(rw2*.70, rz2*.77))
    lower = 1.-smooth(-aa, aa, shape2)
    lower = np.maximum(
        lower,
        (1.-smooth(-aa, aa, shape2-.0035*edge_scale))
        *smooth(.31, .72, strand-.31*comb))
    lower *= 1.-.61*smooth(.31, .73, split+.21*comb)
    lower *= ((index2 >= 0.) & (index2 <= 13.)).astype(np.float32)
    lower *= lateral
    return np.maximum(main, np.maximum(upper, lower))


THIGH_FLECKS = [
    (-.015, .390, .0100, .0041, -.71),
    ( .015, .396, .0078, .0034, -.92),
    ( .048, .386, .0106, .0046, -.74),
    ( .006, .367, .0105, .0044, -.69),
    ( .035, .369, .0076, .0031, -.96),
    ( .066, .361, .0093, .0040, -.78),
    ( .038, .345, .0083, .0037, -.84),
    ( .070, .340, .0114, .0047, -.69),
    ( .095, .332, .0089, .0031, -.81),
    ( .082, .314, .0077, .0035, -.60),
    ( .110, .304, .0091, .0041, -.91),
    ( .119, .283, .0071, .0030, -.31),
    ( .105, .265, .0085, .0037, .62),
    ( .081, .252, .0093, .0031, .73),
    ( .064, .234, .0105, .0038, .56),
]

ARM_FLECKS = [
    (.360, .411, .0088, .0036, .96),
    (.343, .392, .0070, .0028, .83),
    (.325, .373, .0090, .0031, .96),
    (.311, .351, .0067, .0030, .93),
    (.307, .329, .0074, .0029, -1.18),
    (.320, .308, .0083, .0033, -1.03),
]


def limb_flecks(x, y, z, nx, fp, comb, clump, strand, split):
    result = np.zeros(len(y), np.float32)
    for group, is_arm in ((THIGH_FLECKS, False), (ARM_FLECKS, True)):
        for j, (cy, cz, length, width, angle) in enumerate(group):
            xmin = .071 if is_arm else .074
            region = ((np.abs(y-cy) < length+.006)
                      & (np.abs(z-cz) < length+.006)
                      & (x > xmin) & (nx > .015))
            if not np.any(region):
                continue
            a, b = np.cos(angle), np.sin(angle)
            dy, dz = y[region]-cy, z[region]-cz
            u = a*dy+b*dz
            v = -b*dy+a*dz
            grain = comb[region]
            broad = clump[region]
            q = u/length
            phase = F(1.657*j+.79)
            u += .0029*grain+.00145*broad
            v += (.00093*grain+.00074*broad
                  +.0008*np.sin(2.6*q+phase))
            shape = np.maximum(0., 1.-np.abs(u/length)**2.4)
            w = width*(.13+.87*np.sqrt(shape))*(1.+.20*q)
            w *= 1.+.12*np.sin(5.*q+phase)
            sdf = np.maximum(np.abs(u)-length, np.abs(v)-w)
            aa = .00042+.49*fp[region]
            base = 1.-smooth(-aa, aa, sdf)
            flyaway = ((1.-smooth(-aa, aa, sdf-.0016))
                       *smooth(.26, .62, strand[region]+.25*grain))
            value = np.maximum(base, flyaway)
            value *= 1.-.54*smooth(.31, .76, split[region]-.25*grain)
            result[region] = np.maximum(result[region], value)
    return result


def yellow_pigment(tuft, strand, tips, split, comb, clump):
    tone = sat(.51+.27*(tuft-.20)+.51*(strand-.17)
               +.53*tips-.31*split+.32*comb+.15*clump)
    pigment = mix((174., 139., 29.), (248., 226., 91.), tone)
    pale = smooth(.29, .68, tips+.29*strand-.08*split)
    pigment = mix(pigment, (250., 236., 147.), pale*.72)
    shadow = smooth(.32, .67, split-.18*strand+.13*clump)
    pigment = mix(pigment, (90., 72., 23.), shadow*.54)
    return pigment


# -------------------------------------------------------------------------
# Bare skin and keratin
# -------------------------------------------------------------------------

def scutes(x, y, z, nx, ny, nz, fp):
    """Anterior metatarsal and dorsal digital shields.

    These markings are intentionally transverse to their bones. The two
    shield populations have independent phases; only their final relief
    and pigment are blended where the foot bends.
    """
    dx = x-.077
    anterior = .968*ny+.248*nz
    ankle = (smooth(.024, .046, z)*(1.-smooth(.122, .160, z))
             *(1.-smooth(.012, .050, y))
             *smooth(.40, .81, anterior)
             *(1.-smooth(.0065, .0125, np.abs(dx))))
    toe = ((1.-smooth(.020, .040, z))*smooth(.011, .034, y)
           *smooth(.32, .83, nz))

    w = noise2(z*56.+x*18., y*82., 263)-.5
    axial = z-.226*y
    along = (axial/.0078+.122*np.sin(axial*108.)
             +.092*np.sin(axial*237.+.67)
             +.29*w+.065*np.sin(228.*x+56.*z))
    along += .10*(dx/.009)**2

    toe_warp = noise2(y*101., x*140., 264)-.5
    toe_phase = ((y+.19*z)/.0057+.26*toe_warp
                 +.095*np.sin(192.*y+172.*x))

    def shield(phase, seed):
        row = np.floor(phase+.5)
        rnd = hash2(row, np.floor(x/.018), seed)
        dist = np.abs(phase-row)
        crease = 1.-smooth(.025, .100+.033*rnd, dist)
        bevel = smooth(.065, .23, dist)*(1.-smooth(.35, .51, dist))
        return crease, bevel, rnd

    ga, ba, ra = shield(along, 267)
    gt, bt, rt = shield(toe_phase, 267)
    blend = toe/np.maximum(ankle+toe, 1e-7)
    crease = ga+(gt-ga)*blend
    bevel = ba+(bt-ba)*blend
    rnd = ra+(rt-ra)*blend
    aa = 1./np.sqrt(1.+(fp/.0026)**4)
    mask = np.maximum(ankle, toe)*aa
    return mask, crease, bevel, rnd


def speckles(u, v, fp, cell, seed, density=.45):
    u = u/cell
    v = v/cell
    j = np.floor(v)
    u = u+.47*hash2(j, j*0., seed)
    i = np.floor(u)
    rarity = hash2(i, j, seed+1)
    size = hash2(i, j, seed+2)
    cx = .50+.48*(hash2(i, j, seed+3)-.5)
    cy = .50+.48*(hash2(i, j, seed+4)-.5)
    dx = u-i-cx
    dy = v-j-cy
    r = np.sqrt(dx*dx+dy*dy)
    radius = .072+.209*size**1.7
    aa = .035+np.minimum(.245, fp/(cell*1.75))
    shape = 1.-smooth(radius-aa, radius+aa, r)
    return shape*smooth(1.-density-.08, 1.-density+.06, rarity)


def red_skin(x, y, z, nx, ny, nz, fp, wattle=False):
    """Tangent-mapped vascular skin shared by throat and wattles."""
    cover = TangentCover(nx, ny, nz)
    u, v = cover.coordinates(x, y, z, "mottle")
    local_fp = fp[cover.ids]

    large_plane = noise2(u*57., v*69., 431)
    small_plane = noise2(u*182.+3.7, v*199., 438)
    broken_plane = noise2(u*348., v*319., 441)

    large = sat(cover.blend(large_plane, .5))
    small = sat(cover.blend(small_plane, .5))
    broken = sat(cover.blend(broken_plane, .5))

    size = .0025 if wattle else .00275
    pebble, rnd, height, mortar = scales(
        x, y, z, nx, ny, nz, fp, size, 453)
    blood = sat(.46+1.14*(large-.5)+.71*(small-.5)
                +.32*(broken-.5)+.27*rnd)
    red = mix((130., 36., 32.), (224., 97., 51.), blood)
    red = mix(red, (236., 130., 62.),
              sat((small-.51)*2.10)*pebble*.69)

    bright = (smooth(.17, .415, rnd)*smooth(.39, .76, pebble)
              *smooth(.27, .63, large))
    red = mix(red, (246., 164., 67.), bright*.91)
    flecks = speckles(u+.21*v, v, local_fp, .0044, 468, .29)
    flecks = sat(cover.blend(flecks, .025))
    red = mix(red, (239., 151., 66.), flecks*.77)
    dark = speckles(u, v+.12*u, local_fp, .00355, 480, .23)
    dark = sat(cover.blend(dark, .019))
    red = mix(red, (66., 27., 26.), dark*.82)

    fold = np.abs(noise2(u*105.+1.7*small_plane,
                         v*72.+.68*large_plane, 489)-.49)
    crease_plane = ((1.-smooth(.009, .049, fold))
                    *smooth(.31, .66, broken_plane))
    crease = sat(cover.blend(crease_plane, .045))
    crease *= 1./np.sqrt(1.+(fp/.00135)**3)
    red *= (1.+.155*(pebble-.44)-.18*mortar-.21*crease)[:, None]
    height = (height*1.34+.000105*(small-.5)
              +.000090*(large-.5)-.000105*crease)
    rough = .545+.063*rnd+.044*mortar-.035*pebble
    return red, height, rough


def wattle_field(x, y, z, nx, ny, nz, fp, part):
    from coelo_shape import jaw_dimensions
    if part == "Dentary_Frill":
        base = jaw_dimensions(y)[0]
        exposed = .035
    elif part == "Wattle_Long":
        base = np.full(len(y), float(profile(.723)[2]))
        exposed = .075
    elif part == "Wattle_Short":
        base = np.full(len(y), float(profile(.698)[2]))
        exposed = .0255
    else:
        base = profile(y)[:, 2]
        exposed = .009
    below = np.asarray(base, np.float32)-z
    t = sat(below/exposed)
    c, height, roughness = red_skin(
        x, y, z, nx, ny, nz, fp, True)

    warmth = noise2(94.*y+27.*x, 138.*z, 534)
    c = mix(c, (222., 117., 55.),
            sat(.10+.28*t+.19*(warmth-.5)))
    root = 1.-smooth(-.0015, .005, below)
    c = mix(c, (124., 44., 34.), root*.39)
    c = mix(c, (154., 43., 36.),
            smooth(.77, 1., t)*(.16+.31*(1.-warmth)))

    if part == "Dentary_Frill":
        phase = (y-.851)/.013+.106*np.sin(z*248.+y*83.)
        folds = 1.-smooth(.015, .102, np.abs(phase-np.floor(phase+.5)))
        folds *= 1.-smooth(.006, .025, below)
        c = mix(c, (100., 31., 26.), folds*.40)
        height -= folds*.00014
    elif part in ("Wattle_Long", "Wattle_Short"):
        grooves = .5+.5*np.sin(705.*z+148.*y+5.*warmth)
        c *= (1.-.085*grooves)[:, None]
        height += .000044*(grooves-.5)
    return c, height, roughness


def face_field(x, y, z, nx, ny, nz, fp, width, h, jaw):
    q = x/np.maximum(width, .0004)
    lip = z-np.asarray(oral_line(y), np.float32)
    plate, rnd, height, mortar = scales(
        x, y, z, nx, ny, nz, fp, .00197, 102)

    cover = TangentCover(nx, ny, nz)
    u, v = cover.coordinates(x, y, z, "mottle")
    local_fp = fp[cover.ids]

    # Large tonal structure remains in anatomical coordinates. Smaller
    # variation and stipple use the same nondegenerate tangent cover as
    # the facial scales, including the front of the muzzle.
    broad = noise2(35.*y+10.*x, 46.*z-9.*x, 605)
    patches = sat(cover.blend(noise2(71.*u, 83.*v, 612), .5))
    fine = sat(cover.blend(noise2(208.*u, 221.*v, 619), .5))

    cheek = 1.-smooth(.854, .971, y)
    c = mix((129., 138., 194.), (104., 151., 181.), cheek)
    tonal = (1.+.155*(broad-.5)+.118*(patches-.5)
             +.078*(fine-.5)+.103*rnd+.115*(plate-.44)
             -.077*(mortar-.24))
    c *= tonal[:, None]

    cheek_light = (bell((y-.876)/.045)*bell((z-.657)/.015)
                   *smooth(.29, .73, q))
    c = mix(c, (157., 183., 199.), cheek_light*.46)

    violet = (bell((z-(.664-.111*(y-.921)))/.0095)
              *smooth(.875, .910, y)*(1.-smooth(.982, 1.034, y)))
    c = mix(c, (91., 87., 141.), violet*(.24+.25*patches))

    if not jaw:
        band_axis = .688-.160*(y-.878)
        shadow = (bell((z-band_axis)/.0076)
                  *smooth(.872, .904, y)*(1.-smooth(.999, 1.035, y))
                  *smooth(.40, .74, q))
        c = mix(c, (65., 70., 112.), shadow*(.36+.20*patches))

        ridge = (smooth(.874, .931, y)*smooth(.40, .86, h)
                 *(1.-smooth(.42, .86, q)))
        ridge_color = mix((128., 117., 107.), (175., 160., 137.),
                          sat(.29+.48*broad+.28*plate))
        c = mix(c, ridge_color, ridge*.94)
        border = (smooth(.901, .938, y)
                  *bell((h-.635)/.106)*smooth(.40, .76, q))
        c = mix(c, (53., 49., 56.), border*.77)

    density = noise2(y*48.+x*12., z*57.-x*9., 631)
    clear = smooth(.30, .66, density)
    a = speckles(u+.12*v, v-.11*u, local_fp, .00385, 645, .40)
    b = speckles(u-.09*v, v+.064*u, local_fp, .0064, 660, .20)
    a = sat(cover.blend(a, .030))
    b = sat(cover.blend(b, .016))
    dot = np.maximum(a*(.17+.83*clear), b*(.12+.82*clear))
    dot *= 1.-.62*smooth(.82, .99, h)
    c = mix(c, (24., 28., 42.), dot*.91)

    if not jaw:
        ey = (y-EYE[1])/.0146
        ez = (z-EYE[2]+.001*ey)/.0111
        radial = np.sqrt(ey*ey+ez*ez)
        angle = np.arctan2(ez, ey)
        angular_warp = .39*np.sin(5.*angle+.9)+.27*np.sin(9.*angle)
        dotted = .5+.5*np.cos(17.*angle+angular_warp+.3)
        ring_r = 1.075+.031*np.sin(7.*angle+.4)
        ring = bell((radial-ring_r)/.173)*smooth(.49, .79, q)
        strength = .22+.61*smooth(.17, .78, dotted)
        strength *= .81+.17*np.sin(3.*angle+.2)
        c = mix(c, (28., 34., 43.), ring*strength)
        lid = bell((radial-.824)/.143)*smooth(.42, .70, q)
        c = mix(c, (22., 28., 34.), lid*.84)

        ear = np.sqrt(((y-.816)/.0054)**2+((z-.667)/.0084)**2)
        ear = (1.-smooth(.50, 1.13, ear))*smooth(.45, .78, q)
        c = mix(c, (21., 24., 27.), ear*.91)

        naris = np.sqrt(((y-1.0195)/.0059)**2+
                        ((z-.6698)/.00275)**2)
        c = mix(c, (12., 14., 18.),
                (1.-smooth(.50, 1.07, naris))*smooth(.35, .73, q))

    row = (y-.874)/.0065+.085*np.sin(245.*y+1.1)
    index = np.floor(row+.5)
    rand = hash2(index, index*0., 677)
    mark = bell((row-index)/(.122+.079*rand))
    mark_height = (-.0030 if jaw else .0038)+.0008*(rand-.5)
    labial = (mark*bell((lip-mark_height)/(.00195+.0015*rand))
              *smooth(.858, .887, y)*(1.-smooth(1.034, 1.047, y))
              *smooth(.45, .76, q))
    c = mix(c, (23., 25., 33.), labial*.91)
    line = (bell((lip-(.0014 if not jaw else .0004))/.00165)
            *smooth(.856, .881, y)*(1.-smooth(1.038, 1.047, y))
            *smooth(.57, .78, q))
    c = mix(c, (20., 19., 24.), line*.91)

    if jaw:
        depth = .0135-.0034*smooth(.974, 1.034, y)
        oral = (smooth(.850, .873, y)*(1.-smooth(1.025, 1.0395, y))
                *(1.-smooth(.65, .754, q))*smooth(-depth, -depth+.004, lip))
        oral *= smooth(-.05, .42, nz)
        tongue = 1.-smooth(.23, .53, q)
        tissue = mix((105., 39., 39.), (164., 72., 68.), tongue)
        tissue = mix(tissue, (55., 18., 23.), 1.-smooth(.854, .899, y))
    else:
        oral = (smooth(.848, .875, y)*(1.-smooth(1.028, 1.042, y))
                *(1.-smooth(.62, .76, q))
                *(1.-smooth(.0065, .0100, lip))
                *smooth(-.45, .34, -nz))
        tissue = mix((104., 40., 42.), (51., 17., 21.),
                     1.-smooth(.855, .905, y))

    c = mix(c, tissue, oral)
    rough = .607+.044*rnd+.026*mortar
    rough += (.395-rough)*oral
    return c, height*(1.-oral*.88), rough


def face_transition(x, y, z, nx, ny, nz, fp, comb, clump):
    """Sloping feather boundary with tangent-mapped nuchal overhangs."""
    slope = smooth(.637, .720, z)
    line = .8005+.0530*slope
    line += .0060*(1.-smooth(.629, .643, z))
    line += .0027*np.sin(142.*z+27.*x)
    line += .0036*clump+.0033*comb

    cover = TangentCover(nx, ny, nz)
    u, v = cover.coordinates(x, y, z, "nape")
    ids = cover.ids

    # The transverse filament coordinate comes from a valid local
    # tangent chart even at the crown and the frontal edge of the head.
    v = v/.00170
    row = np.floor(v)
    cell = hash2(row, row*0., 715)
    adjacent = hash2(row, row*0., 716)
    reach = .0050+.0150*cell
    reach *= .71+.29*slope[ids]
    across = v-row-.5+.135*np.sin(u*335.+adjacent*TAU)
    t = (y[ids]-line[ids])/np.maximum(reach, .001)
    width = .38*(1.-.66*sat(t))
    filament = 1.-smooth(width*.50, width+.10, np.abs(across))
    filament *= smooth(.05, .24, adjacent)
    filament *= 1.-smooth(.72, 1.03, t)
    filament *= smooth(-.62, -.03, t)
    aa = 1./np.sqrt(1.+(fp[ids]/.00165)**3)
    filament *= aa
    filament = sat(cover.blend(filament, .055))

    edge_offset = cover.blend((cell-.5)*aa, 0.)
    boundary = line+.0053*edge_offset
    face = smooth(boundary-.0020-fp*.4, boundary+.0026+fp*.4, y)
    return face*(1.-.96*filament), filament


# -------------------------------------------------------------------------
# Public field interface used by the source preview and CPU texture baker
# -------------------------------------------------------------------------

def field(position, normal, part="Body", footprint=.00055):
    p = np.asarray(position, np.float32)
    n = np.asarray(normal, np.float32)
    if p.ndim != 2 or p.shape[1] != 3 or n.shape != p.shape:
        raise ValueError("field expects matching N x 3 positions and normals.")
    count = len(p)
    if not count:
        return (np.empty((0, 3), np.float32),
                np.empty(0, np.float32), np.empty(0, np.float32))

    fp = footprint_array(footprint, count)

    # Reflect both position and normal into the same anatomical half.
    # Every directional chart, bone frame and procedural seed is therefore
    # evaluated identically on exact left/right counterparts.
    x, y, z = np.abs(p[:, 0]), p[:, 1], p[:, 2]
    nx = np.where(p[:, 0] < 0., -n[:, 0], n[:, 0])
    nx = np.where(p[:, 0] == 0., np.abs(nx), nx)
    ny, nz = n[:, 1], n[:, 2]
    hgt = np.zeros(count, np.float32)

    if part.startswith("Eye."):
        u = y-F(EYE[1]+.00055)
        v = z-F(EYE[2]-.00025)
        r = np.sqrt((u/.0106)**2+(v/.0102)**2)
        angle = np.arctan2(v, u)
        streak = (.5+.27*np.sin(37.*angle+4.*r)
                  +.16*np.sin(59.*angle-9.*r))
        c = mix((113., 19., 27.), (196., 52., 55.),
                sat(.38+.55*streak-.24*r))
        c = mix(c, (38., 13., 19.), smooth(.86, 1.12, r))
        pupil = np.sqrt((u/.00462)**2+(v/.00536)**2)
        aa = np.minimum(.28, .028+fp/.009)
        c = mix(c, (5., 4., 7.), 1.-smooth(1.-aa, 1.+aa, pupil))
        rough = np.full(count, .157, np.float32)

    elif part == "Dentary_Frill" or part.startswith("Wattle_"):
        c, hgt, rough = wattle_field(x, y, z, nx, ny, nz, fp, part)

    elif part.startswith(("Maxillary_", "Dentary_")):
        c = mix((183., 154., 109.), (231., 216., 175.),
                sat(.45+.33*nz+.13*np.sin(246.*y)))
        rough = np.full(count, .34, np.float32)

    elif "_Claw_" in part:
        growth = .5+.5*np.cos(1000.*z+128.*y+23.*x)
        c = mix((26., 20., 18.), (76., 60., 46.),
                sat(.43+.16*growth+.18*nz))
        rough = .385+.075*growth
        hgt = (growth-.5)*.000025

    elif part == "Mandible":
        centre, top, bot, width = profile(y).T.astype(np.float32)
        h = (z-centre)/np.maximum(centre-bot, .0005)
        c, hgt, rough = face_field(
            x, y, z, nx, ny, nz, fp, width, h, True)

    else:
        centre, top, bot, width = profile(y).T.astype(np.float32)
        h = np.where(z >= centre,
                     (z-centre)/np.maximum(top-centre, .0005),
                     (z-centre)/np.maximum(centre-bot, .0005))
        h = np.clip(h, -2., 1.5)

        thigh = (smooth(.023, .060, x)*smooth(-.113, -.060, y)
                 *(1.-smooth(.147, .205, y))
                 *(1.-smooth(.387, .447, z))
                 *smooth(.188, .229, z))
        arm = (smooth(.042, .071, x)*smooth(.237, .282, y)
               *(1.-smooth(.413, .468, y))
               *(1.-smooth(.401, .455, z)))
        limb = np.maximum(thigh, arm)

        coat, coat_h, tuft, strand, tips, split, comb, clump = feathers(
            x, y, z, nx, ny, nz, centre, fp, thigh, arm)

        bars = axial_markings(
            x, y, z, h, width, top, bot, fp,
            comb, clump, split, strand)
        flecks = limb_flecks(x, y, z, nx, fp, comb, clump, strand, split)
        paint = np.maximum(bars, flecks)
        pigment = yellow_pigment(tuft, strand, tips, split, comb, clump)
        coat = mix(coat, pigment, sat(paint))
        coat_h += .000048*paint*(tuft-.25)

        edge_noise = (.0066*comb+.0070*clump
                      +.0046*(strand-.17)-.0027*(split-.135))
        overhang = np.maximum(0., strand+.57*tuft-.27)
        edge_noise += .0095*overhang

        leg_window = 1.-smooth(.193, .248, y)
        lower_leg = leg_window*(1.-smooth(.194, .219, z+edge_noise))
        lower_arm = arm*(1.-smooth(.276, .297, z+edge_noise*.76))
        distal = np.maximum(lower_leg, lower_arm)

        radius = np.maximum(centre-bot, .012)
        belly_limit = -.393-edge_noise/radius
        belly = ((1.-smooth(belly_limit-.057, belly_limit+.044, h))
                 *smooth(-.425, -.172, y)
                 *(1.-smooth(.735, .815, y))
                 *(1.-limb))
        belly = np.maximum(
            belly, (1.-smooth(.036, .061, x))*leg_window
            *smooth(.220, .300, z)*(1.-smooth(.319, .373, z)))

        throat_edge = (-.435+.202*smooth(.490, .688, y)
                       -.82*edge_noise/radius+.030*clump)
        throat_window = smooth(.382, .582, y)*(1.-smooth(.788, .842, y))
        throat = ((1.-smooth(throat_edge-.075, throat_edge+.050, h))
                  *throat_window)

        bare = np.maximum(np.maximum(belly, distal), throat)
        c = coat.copy()
        hgt = coat_h.copy()
        rough = (.851+.037*clump-.029*tips+.019*split).astype(np.float32)
        exposed = bare > .0001

        if np.any(exposed):
            r = exposed
            size = .00415-.00153*distal[r]-.00100*throat[r]
            scale, rnd, scale_h, mortar = scales(
                x[r], y[r], z[r], nx[r], ny[r], nz[r], fp[r], size, 81)

            # Low-frequency colour variation is retained in anatomical
            # coordinates; the smaller mottling is tangent-oriented so
            # it cannot become contour lines on the breast or feet.
            broad = noise2(y[r]*41.+x[r]*22., z[r]*39.-x[r]*13., 750)
            cover = TangentCover(nx[r], ny[r], nz[r])
            mu, mv = cover.coordinates(x[r], y[r], z[r], "mottle")
            mottled = sat(cover.blend(
                noise2(mu*123., mv*105., 759), .5))

            skin = mix((109., 83., 73.), (172., 148., 130.),
                       sat(.35+.47*scale+.37*rnd+.33*(broad-.5)))
            red_brown = mix((91., 57., 46.), (157., 111., 85.),
                            sat(.29+.55*scale+.32*rnd+.36*(broad-.5)))
            skin = mix(skin, red_brown, distal[r])
            skin *= (1.+.115*(mottled-.5)
                     -.175*mortar+.070*(scale-.42))[:, None]
            scale_h *= 1.25
            scale_h += .000065*(mottled-.5)
            skin_rough = .616+.049*rnd+.037*mortar

            scute_mask, groove, bevel, plate_random = scutes(
                x[r], y[r], z[r], nx[r], ny[r], nz[r], fp[r])
            scute_mask *= lower_leg[r]
            shield = mix((105., 69., 56.), (150., 106., 82.),
                         sat(.42+.29*plate_random+.20*bevel+
                             .16*(mottled-.5)))
            shield = mix(shield, (65., 42., 35.), groove*.77)
            skin = mix(skin, shield, scute_mask*.86)
            scale_h += scute_mask*(.000084*bevel-.000195*groove)
            skin_rough -= .044*scute_mask

            hot = throat[r] > .001
            if np.any(hot):
                ids = np.flatnonzero(r)[hot]
                red, red_h, red_rough = red_skin(
                    x[ids], y[ids], z[ids], nx[ids], ny[ids], nz[ids],
                    fp[ids], False)
                t = throat[ids]
                skin[hot] = mix(skin[hot], red, t)
                scale_h[hot] += (red_h-scale_h[hot])*t
                skin_rough[hot] += (red_rough-skin_rough[hot])*t

            amount = bare[r]
            c[r] = mix(coat[r], skin, amount)
            hgt[r] = coat_h[r]+(scale_h-coat_h[r])*amount
            rough[r] += (skin_rough-rough[r])*amount

        cranial = y > .770
        if np.any(cranial):
            idx = np.flatnonzero(cranial)
            face, flyaway = face_transition(
                x[idx], y[idx], z[idx], nx[idx], ny[idx], nz[idx],
                fp[idx], comb[idx], clump[idx])
            use = face > .0001
            ids = idx[use]
            if len(ids):
                fc, fh, fr = face_field(
                    x[ids], y[ids], z[ids],
                    nx[ids], ny[ids], nz[ids], fp[ids],
                    width[ids], h[ids], False)
                t = face[use]
                c[ids] = mix(c[ids], fc, t)
                hgt[ids] += (fh-hgt[ids])*t
                rough[ids] += (fr-rough[ids])*t

            over = flyaway*face
            hgt[idx] += .000145*over

            ear = np.sqrt(((y[idx]-.816)/.0053)**2+
                          ((z[idx]-.667)/.0081)**2)
            ear_mask = ((1.-smooth(.53, 1.14, ear))
                        *smooth(.45, .76, x[idx]/np.maximum(width[idx], .0005)))
            c[idx] = mix(c[idx], (16., 19., 23.), ear_mask*.93)

    return (np.clip(np.asarray(c, np.float32)/255., .008, .995),
            np.asarray(hgt, np.float32),
            np.clip(np.asarray(rough, np.float32), .10, .95))
