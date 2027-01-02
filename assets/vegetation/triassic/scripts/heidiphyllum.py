"""Strap-leaf conifer (Heidiphyllum leaves, Telemachus cones): narrow deciduous tree, and a thicket."""
from treekit import *

TREE = dict(name="Heidiphyllum", seed=23, height=13.5, top=12.9, radius=0.19, flare=0.07, weave=0.12, limbs=34, z0=1.7,
            length=([0, .15, .5, .85, 1], [2.0, 2.35, 1.75, 0.9, 0.5]), rise=([0, .5, .85, 1], [2, 14, 34, 75]), lift=0.14,
            limb_r=(0.014, 0.014), fork=1.4, sub=[0.75, 0.6, 0.4], tilt=(-0.4, 0.5), sub_r=0.013, second=9, card=1.12,
            bough=(1.25, 0.5), droop=(0.1, 0.5), centre=6.0, spread=[2.9, 2.9, 7.2], fine_limbs=True, outward=0.5,
            crowd=1.05, wrap=1)
WOOD = "#6F5C49"


def whorl(n, L, w=0.0085):
    """Dense false whorl of strap leaves with parallel veins on a short shoot."""
    def draw(hi, p, d):
        rng = hi.rng
        a0 = math.atan2(d[0], d[1])
        lo, hi_c = hexrgb("#425D38"), hexrgb("#788B52")
        for i in range(n):
            a = a0 + np.interp(i, [0, n - 1], [-2.3, 2.3]) + rng.normal(0, 0.18)
            dd = norm(flat_dir(a, rng.uniform(-0.2, 0.7)))
            s = norm(np.cross(dd, norm(np.array([0, 0, 1.0]) + rng.normal(0, 0.35, 3))))
            ln, q = L * rng.uniform(0.72, 1.1), np.linspace(0, 1, 6)
            tone = rng.uniform(0.1, 0.9)
            pts = p + np.outer(q * ln, dd) - np.outer(q ** 2 * ln * rng.uniform(0.0, 0.3), [0, 0, 1])
            hi.ribbon(pts, s, w * L / 0.16 * np.array([0.45, 0.8, 1.0, 1.05, 0.85, 0.2]),
                      np.outer(np.linspace(0.78, 1.12, 6), lo * (1 - tone) + hi_c * tone), ridge=0.001, mid=0.88)
    return draw


def twig(seed, draw):
    return spray(seed, draw, length=0.90, shoots=24, reach=(0.05, 0.30), half=0.56, wood=WOOD, angle=(50, 80), r0=0.011)


def thicket(lod, mats):
    """Young plants crowding a bank: many thin stems, 2 to 3.6 m."""
    b, rng = Builder(), np.random.default_rng(31)
    centre = np.array([0, 0, 0.9])
    for i in range(13):
        a, r = i * 2.39996, 0.28 * math.sqrt(i) + 0.05
        root = np.array([math.cos(a) * r, math.sin(a) * r, -0.05])
        h, lean = rng.uniform(2.0, 3.5) * (1 - 0.14 * r), rng.uniform(0.10, 0.30)
        q = np.linspace(0, 1, 5)
        path = root + np.outer(q * h, [0, 0, 1]) + np.outer(q ** 1.6 * h * lean, [math.cos(a), math.sin(a), 0])
        ph = rng.random()
        info = lambda p, fl, dk=1.0: np.array([0.05 + 0.30 * (max(p[2], 0) / 3.5) ** 1.5 + 0.1 * fl, ph, fl,
                                               np.clip((0.52 + 0.17 * p[2]) * dk, 0.42, 1)])
        ks = [[0, 1, 2, 3, 4], [0, 2, 4], [0, 4]][lod]
        if lod < 2 or i % 2 == 0:
            tube(b, path[ks], 0.024 * (1 - 0.7 * np.array(ks) / 4), [5, 3, 3][lod], (0, 0.2), np.array(ks) / 4 * 2,
                 np.array([info(p, 0) for p in path[ks]]), 0)
        n = [12, 8, 3][lod]
        for j in range(n):
            g = np.interp(j, [0, n - 1], [0.16, 0.94])
            x = g * 4
            k = min(int(x), 3)
            p, t = path[k] * (1 - x + k) + path[k + 1] * (x - k), norm(path[k + 1] - path[k])
            az = a + j * 2.39996 + rng.normal(0, 0.3)
            out = np.array([math.cos(az), math.sin(az), 0])
            d = t if j == n - 1 else norm(t * 0.45 + out * rng.uniform(0.8, 1.2) + [0, 0, rng.uniform(-0.1, 0.35)])
            size = (0.78 if lod < 2 else 1.15) * rng.uniform(0.75, 1.10) * (1 - 0.25 * g)
            for c in range([2, 2, 1][lod]):
                up = rot(np.array([norm(out * 0.3 + [0, 0, 1.0])]), d, c * 1.3 + rng.normal(0, 0.5))[0]
                card(b, p - d * 0.1, d, up, size, size, SPRAY[(i + j + c) % 3], [2, 1, 1][lod], info(p, 0.2, 0.75),
                     info(p + d * size, 1), bend=rng.uniform(0.3, 0.9), fold=0.25, centre=centre, mat=1, halves=lod == 0,
                     normal_mix=0.6)
    return b.object(f"HeidiphyllumThicket_LOD{lod}", mats)


if __name__ == "__main__":
    reset()
    for name, near, far in (("heidiphyllum_foliage", whorl(15, 0.17), whorl(15, 0.36, 0.0095)),
                            ("heidiphyllum_bare", no_leaves, no_leaves)):
        atlas(name, [twig(s, near) for s in (61, 62, 63)], bough(64, far, WOOD, branches=17), width=1.14, n=2048 if near is not no_leaves else 1024)
    bark, leaves = existing("furrowed_bark"), existing("heidiphyllum_foliage")
    reset()
    export_tree(TREE, "tri_heidiphyllum", bark, leaves)
    reset()
    mats = [pbr_material("ThicketBark", *bark), pbr_material("ThicketFoliage", *leaves, cutout=True)]
    export([thicket(i, mats) for i in range(3)], "tri_heidiphyllum_thicket")
