"""Petriellaea: knee-high evergreen shrub of the polar forest floor, with thin wedge-shaped lobed leaves."""
from treekit import *

SPRIG = [(0.0, 0.0, 0.5, 1.0), (0.5, 0.0, 1.0, 1.0)]
SW, SH = 0.34, 0.68


def blade(hi, p, d, L, tone):
    """Wedge without a stalk, cut into three or four spreading lobes."""
    rng = hi.rng
    d = norm(d)
    s = norm(np.cross(d, [0, 0, 1.0]) + rng.normal(0, 0.25, 3))
    col = hexrgb("#3B5A3C") * (1 - tone) + hexrgb("#6F9058") * tone
    lobes = rng.integers(3, 5)
    q = np.linspace(0, 1, 8)
    for k in range(lobes):
        a = np.interp(k, [0, lobes - 1], [-0.46, 0.46])
        spread = a * np.clip((q - 0.15) / 0.85, 0, 1)
        pts = p + np.outer(q * L * (1 - 0.25 * abs(a)), d) + np.outer(np.sin(spread) * q * L * 1.05, s) + [0, 0, 0.0006 * k]
        hi.ribbon(pts, s, L * np.array([0.02, 0.05, 0.085, 0.11, 0.115, 0.10, 0.075, 0.02]),
                  np.outer(np.linspace(0.75, 1.12, 8), col), ridge=0.001, mid=0.93)


def sprig(seed):
    hi = Leafy(seed)
    rng = hi.rng
    for st in range(4):
        x0, lean, h = rng.uniform(-0.03, 0.03), (st - 1.5) * 0.062 + rng.normal(0, 0.012), rng.uniform(0.42, 0.58)
        q = np.linspace(0, 1, 8)
        path = np.stack([x0 + lean * q ** 1.3, q * h, 0.02 * st + 0 * q], 1)
        hi.ribbon(path, [1.0, 0, 0], 0.0034 * (1.2 - q), np.tile(hexrgb("#6E5B3E"), (8, 1)))
        for i in range(11):
            f = (i + 1.5) / 12
            p, sg = path[int(f * 7)] * 0.5 + path[min(int(f * 7) + 1, 7)] * 0.5, 1 if i % 2 else -1
            a = sg * math.radians(rng.uniform(14, 48) * (1 - 0.45 * f))
            blade(hi, p, flat_dir(a, rng.uniform(-0.1, 0.5)), 0.085 * rng.uniform(0.85, 1.25), rng.uniform(0.1, 0.9))
        blade(hi, path[-1], flat_dir(0), 0.085, 0.9)
    v, f, c = hi.arrays()
    v[:, 0] = np.clip(v[:, 0], -SW / 2 + .004, SW / 2 - .004)
    return v, f, c


def textures(n=1024):
    q = n // 2
    rgb, al, nm = np.zeros((n, n, 3)), np.zeros((n, n)), np.zeros((n, n, 3))
    for i in range(2):
        a, nn = bake_card(*sprig(401 + i), (SW, SH), (q, n), f"sprig{i}")
        rgb[:, i * q:(i + 1) * q], al[:, i * q:(i + 1) * q], nm[:, i * q:(i + 1) * q] = a[..., :3], a[..., 3], nn[..., :3]
    return finish("petriellaea", rgb, al, nm, 0.7)


def build(lod, mat):
    b, rng = Builder(), np.random.default_rng(3)
    for i in range([19, 15, 8][lod]):
        a, r = i * 2.39996, 0.145 * math.sqrt(i)
        foot, out, ph = np.array([math.cos(a) * r, math.sin(a) * r, -0.01]), np.array([math.cos(a), math.sin(a), 0]), rng.random()
        L = rng.uniform(0.42, 0.74) * (1 - 0.15 * r) * [1, 1, 1.15][lod]
        d = norm(np.array([0, 0, 1.0]) + out * (0.20 + 1.25 * r))
        yaw = rng.random() * 3.14
        for c in range([3, 2, 1][lod]):
            an = yaw + c * math.pi / [3, 2, 1][lod]
            card(b, foot, d, norm([math.cos(an), math.sin(an), 0.3]), L, L * 0.5 * [1.15, 1.25, 1.7][lod], SPRIG[(i + c) % 2], [2, 1, 1][lod],
                 [0.02, ph, 0.1, 0.45], [0.16, ph, 1.0, 1.0], bend=rng.uniform(0.2, 0.9), fold=[0.2, 0, 0][lod],
                 centre=np.array([0, 0, -0.1]), normal_mix=0.7, halves=lod == 0)
    return b.object(f"Petriellaea_LOD{lod}", [mat])


if __name__ == "__main__":
    reset()
    a, n = textures()
    reset()
    m = pbr_material("Petriellaea", a, n, cutout=True, rough=0.7)
    export([build(i, m) for i in range(3)], "tri_petriellaea")
