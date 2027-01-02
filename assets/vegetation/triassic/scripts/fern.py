"""Cladophlebis-type osmundaceous ground fern: a patch of crowns with arching, twice-divided fronds."""
from common import *

SEED = 17
FW, FL = 0.40, 0.80                                   # baked frond card, metres
FRONDS = [(i * 0.25, 0.5, (i + 1) * 0.25, 1.0) for i in range(4)]   # 3 green, 1 dying
ROSETTE = (0.0, 0.0, 0.5, 0.5)
CROZIER = (0.5, 0.0, 0.75, 0.5)
CROWN = (0.76, 0.99)                                  # matted rootstock, tiles in V


class Geo:
    def __init__(self):
        self.v, self.f, self.c, self.k = [], [], [], 0

    def strip(self, c, side, w, col):
        """Ribbon along points c with half-width w, darker on the midrib line."""
        n = len(c)
        o = np.outer(w, side)
        z = np.array([0, 0, 0.0012])
        self.v.append(np.vstack([c - o, c + z, c + o]))
        for a in (0, n):
            self.f.append(np.array([t for i in range(n - 1) for t in
                                    ((a + i, a + n + i, a + n + i + 1), (a + i, a + n + i + 1, a + i + 1))]) + self.k)
        self.c.append(np.clip(np.vstack([col, col * 0.80, col * 1.06]), 0, 1))
        self.k += 3 * n

    def arrays(self):
        return np.concatenate(self.v), np.concatenate(self.f), np.concatenate(self.c)


def frond_geometry(seed, dead=False, fine=True):
    """Pinnae in near-opposite pairs, each cut into sickle-shaped pinnules that point to the tip."""
    rng = np.random.default_rng(seed)
    g = Geo()
    lo, hi, new = hexrgb("#3F5430"), hexrgb("#637A45"), hexrgb("#8C9C58")
    rib = hexrgb("#7D6B41")
    if dead:
        lo, hi, new, rib = hexrgb("#6E5233"), hexrgb("#96744A"), hexrgb("#A88A58"), hexrgb("#5E4629")
    L = FL - 0.02
    mid = lambda y: np.array([0.016 * math.sin(y / L * 2.6 + seed), y, 0.0])
    pairs = 21 if fine else 13
    for i in range(pairs):
        f = i / (pairs - 1)
        y = 0.13 + (L - 0.145) * f ** 0.93
        reach = 0.185 * np.interp(f, [0, 0.12, 0.3, 0.6, 0.85, 1], [0.62, 0.88, 1.0, 0.80, 0.42, 0.10])
        for sg in (-1, 1):
            if dead and rng.random() < 0.12:
                continue
            a = math.radians(np.interp(f, [0, 1], [84, 46]) + rng.normal(0, 3))
            d = np.array([sg * math.sin(a), math.cos(a), 0])
            root = mid(y + 0.004 * sg)
            curl = rng.uniform(0.02, 0.10)
            z = 0.002 * (i % 2)
            tone = rng.uniform(0.15, 0.85)
            base = (lo * (1 - tone) + hi * tone) * (1 - 0.22 * f) + new * 0.22 * f
            n = max(int(reach / (0.0088 if fine else 0.014)), 3)
            pt = lambda q: root + d * reach * q + np.array([0, 1, 0]) * curl * reach * q * q + [0, 0, z]
            for j in range(n):
                q = (j + 0.7) / (n + 0.4)
                p = pt(q)
                ln = (0.0205 if fine else 0.024) * np.interp(q, [0, 0.15, 0.6, 1], [0.85, 1, 0.82, 0.25]) * \
                    np.interp(f, [0, 0.3, 0.8, 1], [0.85, 1, 0.8, 0.4])
                for s2 in (-1, 1):
                    nrm = np.array([-d[1], d[0], 0]) * s2
                    k = np.linspace(0, 1, 5)
                    c = p + np.outer(k * ln, norm(nrm + d * 0.30)) + np.outer(k ** 2 * ln * 0.38, d)
                    c[:, 2] += 0.003 * np.sin(k * 3)
                    w = (0.0046 if fine else 0.0068) * np.array([1.0, 1.0, 0.86, 0.58, 0.10])
                    col = np.outer(np.array([0.72, 0.92, 1.0, 1.06, 1.12]), base * rng.uniform(0.9, 1.1))
                    g.strip(c, d, w, col)
            q = np.linspace(0, 1, 6)
            g.strip(np.array([pt(x) for x in q]) + [0, 0, 0.003], np.array([-d[1], d[0], 0]),
                    0.0011 * (1.25 - q), np.tile(rib * 1.1, (6, 1)))
    ys = np.linspace(0, L, 16)
    g.strip(np.array([mid(y) for y in ys]) + [0, 0, 0.005], np.array([1.0, 0, 0]),
            np.interp(ys, [0, L], [0.0052, 0.0010]), np.tile(rib, (16, 1)))
    return g.arrays()


def rosette_geometry():
    """One crown from above, for the far level."""
    V, F, C, k = [], [], [], 0
    rng = np.random.default_rng(6)
    for i in range(13):
        v, f, c = frond_geometry(70 + i % 4, fine=False)
        v = v * rng.uniform(0.74, 0.92)
        a = i * 2 * math.pi / 13 + rng.normal(0, 0.10)
        r = v[:, 1]
        v = np.stack([v[:, 0] * math.cos(a) - r * 0.86 * math.sin(a), v[:, 0] * math.sin(a) + r * 0.86 * math.cos(a),
                      0.25 * np.sin(np.clip(r / 0.7, 0, 1) * 2.4) + v[:, 2] + 0.012 * (i % 3)], 1)
        v[:, 1] += 0.66
        V.append(v), F.append(f + k), C.append(c * np.interp(r, [0, 0.45], [0.55, 1.05])[:, None])
        k += len(v)
    return np.concatenate(V), np.concatenate(F), np.clip(np.concatenate(C), 0, 1)


def crozier_geometry():
    """Young frond still coiled at the tip."""
    g = Geo()
    c0, c1 = hexrgb("#7A6A3C"), hexrgb("#8E9A56")
    t = np.linspace(0, 1, 60)
    stem = np.stack([0.010 * np.sin(t[:30] * 5), 0.20 * t[:30] / t[29], np.zeros(30)], 1)
    th = np.linspace(0, 4.6 * math.pi / 2 * 1.5, 50)
    r = 0.030 * np.exp(-0.17 * th)
    cen = stem[-1] + [0.030, 0.0, 0]
    coil = np.stack([cen[0] - r * np.cos(th), cen[1] + r * np.sin(th), 0.002 * th], 1)
    p = np.vstack([stem, coil[1:]])
    tan = norm(np.gradient(p, axis=0))
    w = np.interp(np.arange(len(p)), [0, 30, len(p)], [0.0050, 0.0052, 0.0022])
    mix = np.linspace(0, 1, len(p))[:, None]
    col = c0 * (1 - mix) + c1 * mix
    for i in range(0, len(p) - 1):
        s = np.array([-tan[i][1], tan[i][0], 0])
        g.strip(p[[i, i + 1]], s, w[[i, i + 1]], col[[i, i + 1]])
        if i % 2 == 0 and i > 8:
            g.strip(np.array([p[i], p[i] + s * (w[i] + 0.006) + tan[i] * 0.004]), tan[i], np.array([0.002, 0.0006]),
                    np.tile(hexrgb("#9A7C4C"), (2, 1)))
    return g.arrays()


def textures(n=2048):
    rgb, al, nm = np.zeros((n, n, 3)), np.zeros((n, n)), np.full((n, n, 3), (0.5, 0.5, 1.0))
    q = n // 2

    def put(geo, wh, res, x, y, name):
        a, nn = bake_card(*geo, wh, res, name)
        sl = np.s_[y:y + res[1], x:x + res[0]]
        rgb[sl], al[sl], nm[sl] = a[..., :3], a[..., 3], nn[..., :3]
    for i in range(4):
        put(frond_geometry(30 + i, dead=i == 3), (FW, FL), (n // 4, q), i * n // 4, 0, f"frond{i}")
    put(rosette_geometry(), (1.32, 1.32), (q, q), 0, q, "fernrosette")
    put(crozier_geometry(), (0.13, 0.26), (n // 4, q), q, q, "crozier")
    print("frond coverage", (al[:q, :n // 4] > .4).mean(), "rosette", (al[q:, :q] > .4).mean())
    rgb, nm = dilate(mute(rgb), al), soften(dilate(nm, al), 0.7)
    w = n // 4
    fib = tile_noise((n, w), (16, 48), 3, 3)
    c = hexrgb("#33281F") * (1 - fib[..., None]) + hexrgb("#75593C") * fib[..., None]
    rgb[:, -w:][q:], al[:, -w:][q:] = c[q:], 1.0
    nm[:, -w:][q:] = height_to_normal(fib * 3, 2.0)[q:]
    return save(np.dstack([rgb, al]), "fern_albedo.png"), save(nm, "fern_normal.png")


def plan():
    """Crowns, shared by every level."""
    rng = np.random.default_rng(SEED)
    out = []
    for i, (r, s) in enumerate(((0.0, 1.0), (0.50, 0.88), (0.56, 0.78), (0.47, 0.94), (0.62, 0.66))):
        a = i * 1.62 + rng.normal(0, 0.15)
        out.append(dict(p=np.array([math.cos(a) * r, math.sin(a) * r, 0.0]), s=s, phase=rng.random(),
                        spin=rng.random() * 6.28, lean=np.array([math.cos(a), math.sin(a), 0]) * 0.18 * (r > 0)))
    return out


def build(lod, mat):
    b = Builder()
    centre = np.array([0, 0, -0.25])
    for ci, cr in enumerate(plan()):
        rng = np.random.default_rng(300 + ci)
        p0, s, ph = cr["p"], cr["s"], cr["phase"]
        if lod == 2:
            c = np.array([0.22, ph, 0.5, 0.92])
            fwd = np.array([math.cos(cr["spin"]), math.sin(cr["spin"]), 0])
            w = 1.34 * s
            card(b, p0 - fwd * w / 2 + [0, 0, 0.34 * s], fwd, norm(cr["lean"] + [0, 0, 1]), w, w, ROSETTE, 1, c, c,
                 fold=-0.30, centre=centre, normal_mix=0.6)
        n = [11, 8, 3][lod]
        for i in range(n):
            a = cr["spin"] + i * (2.39996 if lod < 2 else 2.094)
            inner = 1 - i / max(n - 1, 1)
            out = np.array([math.cos(a), math.sin(a), 0])
            el = math.radians(47 + 34 * inner + rng.normal(0, 5)) if lod < 2 else math.radians(58)
            d = norm(out * math.cos(el) + np.array([0, 0, math.sin(el)]) + cr["lean"])
            L = 0.82 * s * rng.uniform(0.84, 1.10) * (1 if lod < 2 else 0.9)
            base = p0 + out * 0.025 + [0, 0, 0.035 * s]
            dead = lod < 2 and i == n - 1 and ci % 2 == 0
            if dead:
                d = norm(out + [0, 0, 0.35])
            c0 = np.array([0.02, ph, 0.05, 0.42])
            c1 = np.array([0.42, (ph + 0.13 * i) % 1, 1.0, 1.0])
            card(b, base, d, norm(np.array([0, 0, 1.0]) - out * 0.6 + rng.normal(0, 0.12, 3)), L, L * FW / FL *
                 [1, 1.12, 1.5][lod], FRONDS[3] if dead else FRONDS[(i + ci) % 3], [5, 3, 1][lod], c0, c1,
                 bend=[1.35, 1.35, 0][lod] * rng.uniform(0.75, 1.2), fold=[0.24, 0, 0][lod], centre=centre,
                 normal_mix=0.35, halves=lod == 0)
        if lod == 0:
            tube(b, [p0 + [0, 0, -0.03], p0 + [0, 0, 0.03], p0 + [0, 0, 0.065]], [0.05 * s, 0.045 * s, 0.018 * s], 6,
                 CROWN, [0.05, 0.16, 0.24], np.array([0, ph, 0, 0.55]), cap=True)
            for j in range(2):
                a = cr["spin"] + 1 + j * 2.6
                d = norm(np.array([math.cos(a) * 0.25, math.sin(a) * 0.25, 1]))
                for t in range(2):
                    c = np.array([0.1, ph, 0.1, 0.8])
                    up = rot(np.array([[math.cos(a), math.sin(a), 0]]), d, t * math.pi / 2)[0]
                    card(b, p0 + [0, 0, 0.03], d, up, 0.30 * s, 0.15 * s, CROZIER, 1, c, c, halves=False)
    return b.object(f"Fern_LOD{lod}", [mat])


if __name__ == "__main__":
    reset()
    a, n = textures()
    reset()
    m = pbr_material("Fern", a, n, cutout=True, rough=0.75)
    export([build(i, m) for i in range(3)], "tri_fern")
