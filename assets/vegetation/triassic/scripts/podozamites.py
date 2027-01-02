"""Broad-leaf conifer (Podozamites): flattened shoots of wide, parallel-veined leaves."""
from treekit import *

TREE = dict(name="Podozamites", seed=37, height=17.0, top=15.8, radius=0.30, flare=0.12, weave=0.25, limbs=24, z0=3.4,
            length=([0, .2, .55, .85, 1], [3.3, 3.9, 3.2, 1.9, 1.0]), rise=([0, .5, .85, 1], [6, 20, 42, 78]), lift=0.06,
            limb_r=(0.026, 0.016), fork=1.25, sub=[1.5, 1.2, 0.7], tilt=(-0.5, 0.35), sub_r=0.020, second=1.05, card=1.42,
            bough=(1.7, 0.45), droop=(0.45, 1.0), centre=8.6, spread=[4.3, 4.3, 7.6], sub_lift=-0.06, up=0.1, jitter=0.25)


def shoot(hi, a, b, leaf, wide=1.0):
    """Shoot with leaves set out to both sides; the whole shoot was dropped in autumn."""
    rng = hi.rng
    a, b = np.asarray(a, float), np.asarray(b, float)
    L, d = np.linalg.norm(b - a), norm(b - a)
    side = norm(np.cross(d, [0, 0, 1.0]))
    hi.stick(a, b, 0.0055, 0.0025, "#77703F")
    n = max(int(L / (leaf * 0.19)), 4)
    lo, hc, new = hexrgb("#3D5A34"), hexrgb("#6B8446"), hexrgb("#97A558")
    for i in range(n):
        t, sg = (i + 0.6) / n, 1 if i % 2 else -1
        ang = math.radians(np.interp(t, [0, 1], [66, 26]) + rng.normal(0, 5))
        dd = norm(d * math.cos(ang) + side * sg * math.sin(ang) + [0, 0, rng.uniform(-0.15, 0.3)])
        s = norm(np.cross(dd, [0, 0, 1.0]) + rng.normal(0, 0.12, 3))
        ln = leaf * rng.uniform(0.85, 1.1) * np.interp(t, [0, 0.2, 0.75, 1], [0.7, 1, 0.95, 0.65])
        q, tone = np.linspace(0, 1, 8), rng.uniform(0.1, 0.9)
        col = (lo * (1 - tone) + hc * tone) * (1 - 0.3 * t) + new * 0.3 * t
        pts = a + (b - a) * t + np.outer(q * ln, dd) - np.outer(q ** 2 * ln * 0.18, [0, 0, 1])
        hi.ribbon(pts, s, leaf * 0.125 * wide * np.array([0.14, 0.6, 0.92, 1.0, 0.95, 0.74, 0.42, 0.04]),
                  np.outer(np.linspace(0.76, 1.10, 8), col), ridge=0.0022, mid=0.86)


def tuft(leaf, reach, wide=1.0):
    def draw(hi, p, d):
        a0 = math.atan2(d[0], d[1])
        for off in (-0.75, 0.05, 0.8):
            a = a0 + off + hi.rng.normal(0, 0.12)
            shoot(hi, p, p + flat_dir(a, hi.rng.uniform(-0.15, 0.25)) * reach * hi.rng.uniform(0.8, 1.1), leaf, wide)
    return draw


if __name__ == "__main__":
    reset()
    atlas("podozamites_foliage", [spray(s, tuft(0.115, 0.36), shoots=9, reach=(0.06, 0.32)) for s in (71, 72, 73)],
          bough(74, tuft(0.19, 0.55, 1.2)))
    reset()
    export_tree(TREE, "tri_podozamites", existing("furrowed_bark"), existing("podozamites_foliage"), rough=0.6)
