"""Dryland conifer (Cheirolepidiaceae, Brachyphyllum foliage): low, wind-bent, scale-leaved."""
from treekit import *

TREE = dict(name="DrylandConifer", seed=45, height=6.2, top=5.2, radius=0.19, flare=0.10, weave=0.28, lean=1.1, wind=0.45,
            limbs=17, z0=1.0, length=([0, .3, .65, 1], [1.9, 2.3, 1.8, 0.9]), rise=([0, .5, .85, 1], [16, 28, 42, 70]),
            lift=0.10, limb_r=(0.022, 0.020), fork=1.9, sub=[0.8, 0.7, 0.45], tilt=(-0.1, 0.8), sub_r=0.018, second=0.62,
            card=0.92, bough=(1.0, 0.45), droop=(-0.1, 0.3), centre=3.0, spread=[2.9, 2.6, 3.0], flute=0.35, jitter=0.3)


def scaly(k):
    """Cord-like shoots covered in tight scales, forking like a cypress."""
    def draw(hi, p, d):
        rng = hi.rng
        a0 = math.atan2(d[0], d[1])

        def cord(a, ang, L, r, depth):
            n = max(int(L / (r * 1.15)), 4)
            dd = flat_dir(ang, rng.uniform(-0.1, 0.25))
            tone = rng.uniform(0.1, 0.9)
            base = hexrgb("#4C5A3A") * (1 - tone) + hexrgb("#7D8757") * tone
            for i in range(n):                          # a lozenge per scale, alternating
                c = a + dd * L * (i + 0.5) / n
                s = np.array([dd[1], -dd[0], 0])
                rr = r * (1 - 0.35 * i / n)
                off = s * rr * 0.45 * (1 if i % 2 else -1)
                v = np.array([c + off - dd * rr * 1.3, c + off + s * rr, c + off + dd * rr * 1.5 + [0, 0, rr], c + off - s * rr,
                              c + off + [0, 0, rr * 0.9]])
                hi.put(v, [(0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4)],
                       np.clip(np.outer([0.62, 0.9, 1.2, 0.9, 1.05], base * rng.uniform(0.88, 1.12)), 0, 1))
            if depth:
                for j in range(5):
                    t, sg = 0.18 + 0.16 * j, 1 if j % 2 else -1
                    cord(a + dd * L * t, ang + sg * rng.uniform(0.45, 0.8), L * rng.uniform(0.42, 0.62) * (1 - 0.4 * t), r * 0.85,
                         depth - 1)
        for off in (-0.95, -0.3, 0.35, 1.0):
            cord(p, a0 + off + rng.normal(0, 0.1), 0.24 * k * rng.uniform(0.85, 1.15), 0.0098 * k ** 0.6, 1)
    return draw


if __name__ == "__main__":
    reset()
    atlas("dryland_conifer_foliage", [spray(s, scaly(1.35), length=1.0, shoots=12, reach=(0.06, 0.34), wood="#77685A")
                                      for s in (81, 82, 83)], bough(84, scaly(2.9), "#77685A"))
    reset()
    export_tree(TREE, "tri_dryland_conifer", existing("conifer_bark"), existing("dryland_conifer_foliage"), rough=0.85)
