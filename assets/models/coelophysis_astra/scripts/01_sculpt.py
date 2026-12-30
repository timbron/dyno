"""Sample the smooth master and archive the separate high-only relief.

Run: python3 01_sculpt.py
"""
import sys
import time
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import numpy as np
from scipy.sparse import coo_matrix

from coelo_shape import (
    WORK, HIGH, Field, accessories, displacement, mirror_closed, TAIL, SNOUT
)


def marching_cubes():
    try:
        from skimage.measure import marching_cubes as mc
    except ImportError:
        print("Installing scikit-image for the surface extractor...", flush=True)
        subprocess.check_call([
            sys.executable, "-m", "pip", "install",
            "--disable-pip-version-check", "scikit-image>=0.25"
        ])
        from skimage.measure import marching_cubes as mc
    return mc


def adjacency(v, f):
    a = np.concatenate((f[:, 0], f[:, 1], f[:, 2]))
    b = np.concatenate((f[:, 1], f[:, 2], f[:, 0]))
    row = np.concatenate((a, b))
    col = np.concatenate((b, a))
    mat = coo_matrix((np.ones(len(row), np.float32), (row, col)),
                     shape=(len(v), len(v))).tocsr()
    mat.data[:] = 1.
    inv = (1./np.maximum(np.asarray(mat.sum(axis=1)).ravel(), 1.)).astype(np.float32)
    return mat, inv


def boundary_edges(f):
    e = np.vstack((f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]))
    e.sort(axis=1)
    key = e[:, 0].astype(np.int64)*(int(f.max())+1)+e[:, 1]
    order = np.argsort(key)
    k = key[order]
    start = np.r_[0, np.flatnonzero(k[1:] != k[:-1])+1]
    counts = np.diff(np.r_[start, len(k)])
    if np.any(counts > 2):
        raise RuntimeError("Non-manifold marching-cubes edge")
    return e[order[start[counts == 1]]]


def smooth_half(v, f):
    seam = v[:, 0] < 1e-8
    mat, inv = adjacency(v, f)
    # The dense master is lightly faired without erasing the lid contours.
    for k in (.46, .36, -.30, .40, -.33, .37, -.32):
        avg = (mat@v)*inv[:, None]
        v += k*(avg-v)
        v[seam, 0] = 0.
    v[:, 0] = np.maximum(v[:, 0], 0.)
    return v


def normals(v, f):
    out = np.zeros_like(v, dtype=np.float64)
    for p in range(0, len(f), 160000):
        ff = f[p:p+160000]
        a, b, c = (v[ff[:, j]] for j in range(3))
        n = np.cross(b-a, c-a)
        for j in range(3):
            np.add.at(out, ff[:, j], n)
    out /= np.maximum(np.linalg.norm(out, axis=1)[:, None], 1e-20)
    return out


def sample(scale, mc):
    start = time.monotonic()
    field = Field(scale)
    print("Grid:", field.a.shape,
          "%.0f MiB" % (field.a.nbytes/2**20), flush=True)
    field.anatomy()
    if not np.isfinite(field.a).all():
        raise RuntimeError("Non-finite sample in implicit field")
    print("Implicit anatomy evaluated in %.1fs" % (time.monotonic()-start),
          flush=True)

    vv, ff, _, _ = mc(
        field.a, level=.00000013, spacing=(1., 1., 1.),
        gradient_direction="ascent", allow_degenerate=False, method="lewiner"
    )
    axes = (field.x, field.y, field.z)
    del field
    v = np.empty_like(vv, dtype=np.float64)
    for j, a in enumerate(axes):
        v[:, j] = np.interp(vv[:, j], np.arange(len(a)), a)
    del vv
    f = np.asarray(ff, np.int32)
    boundary = boundary_edges(f)
    if not len(boundary):
        raise RuntimeError("Expected an open sagittal boundary.")
    if np.max(v[boundary.ravel(), 0]) > 2e-6:
        raise RuntimeError("Sculpt reached an outer lattice boundary.")
    v[boundary.ravel(), 0] = 0.
    v = smooth_half(v, f)

    # Correct only the terminal zones, preserving the metric landmarks
    # through the supporting pelvis, ribcage, neck and cranium.
    ymin, ymax = v[:, 1].min(), v[:, 1].max()
    tail_mask = np.clip((-.95-v[:, 1])/.34, 0., 1.)
    snout_mask = np.clip((v[:, 1]-.985)/.045, 0., 1.)
    v[:, 1] += (TAIL-ymin)*tail_mask+(SNOUT-ymax)*snout_mask
    feet = (v[:, 1] < .17) & (v[:, 2] < .020)
    fade = np.clip((.020-v[feet, 2])/.013, 0., 1.)
    v[feet, 2] -= v[feet, 2].min()*fade
    v[np.abs(v[:, 0]) < 1e-9, 0] = 0.
    return v, f


def main():
    t0 = time.monotonic()
    WORK.mkdir(parents=True, exist_ok=True)
    mc = marching_cubes()
    acc = list(accessories(-1))
    extra = sum(len(p[4]) for p in acc)
    budget = 2_500_000
    scale = 1.0
    for attempt in range(5):
        hv, hf = sample(scale, mc)
        count = 2*len(hf)+extra
        print("High estimate: %s body + %s parts = %s triangles" %
              (f"{2*len(hf):,}", f"{extra:,}", f"{count:,}"), flush=True)
        if count <= budget:
            break
        scale *= np.sqrt((count-extra)/(budget*.955-extra))
        del hv, hf
        print("Increasing lattice pitch to %.3f" % scale, flush=True)
    else:
        raise RuntimeError("Could not fit high sculpt budget.")

    v, f = mirror_closed(hv, hf)
    n = normals(v, f)
    ids = np.flatnonzero(hv[:, 0] > 0.)
    mid = len(hv)
    seam = np.flatnonzero(hv[:, 0] == 0.)
    n[seam, 0] = 0.
    n[seam] /= np.maximum(np.linalg.norm(n[seam], axis=1)[:, None], 1e-15)
    n[mid:] = n[ids]*[-1., 1., 1.]

    # Displace only the positive half, then duplicate it exactly.
    for p in range(0, mid, 150000):
        sl = slice(p, min(p+150000, mid))
        v[sl] += n[sl]*displacement(v[sl])[:, None]
    v[mid:] = v[ids]*[-1., 1., 1.]
    v[seam, 0] = 0.
    del n

    if not np.isfinite(v).all():
        raise RuntimeError("Non-finite vertex in displaced high mesh")

    data = {
        "format_version": np.array([2], np.int32),
        "half_vertices": hv.astype(np.float32),
        "half_faces": hf.astype(np.int32),
        "high_vertices": v.astype(np.float32),
        "high_faces": f.astype(np.int32),
        "lattice_pitch_multiplier": np.array([scale], np.float64),
        "part_names": np.asarray([x[0] for x in acc]),
        "part_families": np.asarray([x[1] for x in acc]),
        "part_jaw": np.asarray([x[2] for x in acc], np.uint8),
    }
    for i, (_, _, _, pv, pf) in enumerate(acc):
        data["part_%03d_v" % i] = pv.astype(np.float32)
        data["part_%03d_f" % i] = pf.astype(np.int32)

    tmp = HIGH.with_suffix(".building.npz")
    np.savez(tmp, **data)
    tmp.replace(HIGH)
    print("Wrote", HIGH, flush=True)
    print("Closed high total: %s triangles | %.1f MiB | %.1fs" %
          (f"{count:,}", HIGH.stat().st_size/2**20,
           time.monotonic()-t0), flush=True)


if __name__ == "__main__":
    main()
