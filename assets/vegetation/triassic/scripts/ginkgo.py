"""Ginkgo relative (Sphenobaiera / Baiera type): strap-split leaves in tufts on short shoots.

Writes two foliage textures, leafy and bare, so a scene can change season by swapping material.
"""
from treekit import *

TREE = dict(name="Ginkgo", seed=14, height=14.0, top=12.4, radius=0.25, flare=0.10, weave=0.45, limbs=15, z0=3.0,
            length=([0, .25, .6, .85, 1], [3.6, 4.3, 3.6, 2.4, 1.5]), rise=([0, .5, .85, 1], [26, 40, 58, 80]), lift=0.22,
            limb_r=(0.030, 0.016), fork=1.35, sub=[1.5, 1.3, 0.8], tilt=(-0.3, 0.9), sub_r=0.022, second=0.95, card=1.30,
            bough=(1.5, 0.45), droop=(0.1, 0.45), centre=7.4, spread=[4.8, 4.8, 6.2], jitter=0.35, outward=0.6)


def leaf(hi, base, d, up, L, broad=1.0):
    """Wedge with no stalk to speak of, split into two and then four parallel-veined straps."""
    rng = hi.rng
    d = norm(d)
    s = norm(np.cross(d, up))
    u = np.cross(s, d)
    tone = np.clip(rng.normal(0.5, 0.2), 0, 1)
    col = hexrgb("#4C6036") * (1 - tone) + hexrgb("#7A874C") * tone
    half, droop = math.radians(rng.uniform(9, 14)), rng.uniform(0.05, 0.35)
    q = np.linspace(0, 1, 8)
    for a in (-1, 1):
        for b in (-1, 1):
            split = np.clip((q - 0.52) / 0.48, 0, 1)
            ang = a * half * np.clip(q / 0.3, 0, 1) + b * math.radians(8) * split
            x = np.cumsum(np.sin(ang)) * L / 8 + b * 0.016 * L * np.clip(q / 0.35, 0, 1)
            y = np.cumsum(np.cos(ang)) * L / 8 - L / 8
            pts = base + np.outer(y, d) + np.outer(x, s) - np.outer(droop * (y / L) ** 2 * L, u) + u * 0.001 * (a + 2 * b)
            w = L * 0.027 * broad * np.array([0.35, 0.7, 1.0, 1.15, 1.2, 1.15, 0.95, 0.35])
            hi.ribbon(pts, s, w, np.outer(np.linspace(0.78, 1.12, 8), col), ridge=0.0012, mid=0.9)


def tuft(n, L, broad=1.0):
    def draw(hi, p, d):
        rng = hi.rng
        a0 = math.atan2(d[0], d[1])
        hi.stick(p - norm(d) * 0.03, p, 0.008, 0.008, "#6E604E")
        for i in range(n):
            a = a0 + np.interp(i, [0, n - 1], [-1.75, 1.75]) + rng.normal(0, 0.15)
            leaf(hi, p, flat_dir(a, rng.uniform(-0.3, 0.5)), norm(np.array([0, 0, 1.0]) + rng.normal(0, 0.3, 3)),
                 L * rng.uniform(0.8, 1.12), broad)
    return draw


if __name__ == "__main__":
    reset()
    furrowed_bark()
    for name, near, far in (("ginkgo_foliage", tuft(8, 0.23), tuft(8, 0.36, 1.25)), ("ginkgo_bare", no_leaves, no_leaves)):
        atlas(name, [spray(s, near, shoots=12, half=0.60) for s in (51, 52, 53)], bough(54, far), width=1.22, n=2048 if near is not no_leaves else 1024)
    reset()
    export_tree(TREE, "tri_ginkgo", existing("furrowed_bark"), existing("ginkgo_foliage"))
