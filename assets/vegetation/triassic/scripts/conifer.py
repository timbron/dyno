"""Araucarioxylon-type conifer (Chinle Formation). Upswept irregular limbs, foliage tufted at the ends."""
from common import *

SEED = 21
H = 28.0
# Foliage atlas rects (u0, v0, u1, v1)
TUFT = [(0.0, 0.5, 0.5, 1.0), (0.5, 0.5, 1.0, 1.0)]
LIMB = (0.0, 0.0, 1.0, 0.5)      # a whole limb seen from above, rooted at u = 0


# ---------- textures ----------

def bark(n=1024):
    """Thin overlapping lens-shaped scales with shallow lengthwise furrows. Tile = 1.2 m."""
    rng = np.random.default_rng(3)
    h = np.zeros((n, n))
    tone = np.full((n, n), 0.5)
    for _ in range(1900):
        w, l = rng.uniform(24, 46), rng.uniform(60, 130)
        cx, cy = rng.random(2) * n
        t, lift = rng.random(), rng.uniform(0.5, 1.0)
        ys, xs = np.mgrid[-int(l):int(l) + 1, -int(w):int(w) + 1]
        prof = np.abs(xs) / w + (ys / l) ** 2
        inside = prof < 1 - 0.10 * np.sin(ys * 0.05 + t * 9) ** 2
        iy, ix = (ys + int(cy)) % n, (xs + int(cx)) % n
        hh = lift * (0.25 + 0.75 * (ys / l * 0.5 + 0.5)) * np.clip((1 - prof) * 3.2, 0.12, 1)
        h[iy[inside], ix[inside]] = hh[inside]
        tone[iy[inside], ix[inside]] = t
    fur = tile_noise((n, n), (3, 24), 5, 4)
    fine = tile_noise((n, n), (24, 96), 6, 3)
    h = h * 1.0 - 1.1 * np.clip(0.42 - fur, 0, 1) * 3 + 0.25 * fine
    hn = (h - h.min()) / (h.max() - h.min())
    base, dark, worn = hexrgb("#6B5647"), hexrgb("#3F332B"), hexrgb("#8C7461")
    c = base * np.ones((n, n, 1))
    c = c * (1 - (tone * 0.85)[..., None]) + worn * (tone * 0.85)[..., None]
    k = np.clip((0.66 - hn) * 2.6, 0, 0.92)[..., None]
    c = c * (1 - k) + dark * k
    lich = np.clip(tile_noise((n, n), (5, 5), 9) * 3.2 - 1.95, 0, 0.35)[..., None]
    c = c * (1 - lich) + hexrgb("#8E9080") * lich
    c = c * (0.86 + 0.28 * fine[..., None])
    return save(c, "conifer_bark_albedo.png"), \
        save(height_to_normal(ndimage.gaussian_filter(h, 1.0, mode="wrap"), 5.0), "conifer_bark_normal.png")


class Hi:
    """High-detail spray geometry, baked down to cards."""

    def __init__(self, seed):
        self.v, self.f, self.c, self.k = [], [], [], 0
        self.rng = np.random.default_rng(seed)

    def put(self, v, f, c):
        self.v.append(v)
        self.f.append(np.asarray(f) + self.k)
        self.c.append(np.tile(c, (len(v), 1)) if np.ndim(c) == 1 else c)
        self.k += len(v)

    def leafy(self, a, b, leaf=0.035, dens=210, bow=0.0, tip=0.5, wide=0.0058):
        """A shoot from a to b clothed in spiral, forward-pointing awl leaves."""
        rng = self.rng
        a, b = np.asarray(a, float), np.asarray(b, float)
        L = np.linalg.norm(b - a)
        n = max(int(L * dens), 6)
        d = (b - a) / L
        s, u = frame(d)
        t = np.linspace(0, 1, n)
        P = a + np.outer(t, b - a) + np.outer(np.sin(t * math.pi) * bow * L, s)
        g1, g2, g3 = hexrgb("#36472A"), hexrgb("#55683A"), hexrgb("#7E8A4B")
        shade = rng.uniform(-0.1, 0.1)
        for i in range(n):
            ang = i * 2.39996
            o = s * math.cos(ang) + u * math.sin(ang)
            ld = norm(d * 0.95 + o * 0.75)
            ln = leaf * rng.uniform(0.75, 1.15) * (1 - 0.35 * t[i] ** 4)
            side = norm(np.cross(ld, o)) * wide
            p = P[i]
            v = np.array([p - side, p + side, p + ld * ln * 0.6 + side * 0.8 + o * ln * 0.05,
                          p + ld * ln * 0.6 - side * 0.8 + o * ln * 0.05, p + ld * ln + d * ln * 0.12])
            m = np.clip(rng.random() * 0.6 + shade + 0.25, 0, 1)
            c = g1 * (1 - m) + g2 * m
            y = np.clip((t[i] - 0.55) * 2, 0, 1) * tip
            c = c * (1 - y) + g3 * y
            self.put(v, [(0, 1, 2), (0, 2, 3), (3, 2, 4)], c * np.array([[.75], [.75], [1], [1], [1.12]]))
        self.stick(a, b, 0.0035, 0.002)

    def stick(self, a, b, r0, r1, col="#6A5443"):
        d = norm(np.asarray(b, float) - a)
        s = np.cross([0, 0, 1.0], d)
        z = np.array([0, 0, 1.0])
        v = np.array([a - s * r0, a + z * r0, a + s * r0, b - s * r1, b + z * r1, b + s * r1])
        c = hexrgb(col)
        self.put(v, [(0, 1, 4), (0, 4, 3), (1, 2, 5), (1, 5, 4)], c)

    def arrays(self):
        return np.concatenate(self.v), np.concatenate(self.f), np.concatenate(self.c)


def tuft_geometry(seed):
    """Fan of crowded shoots, about 1.2 m, rooted at the bottom centre."""
    hi = Hi(seed)
    rng = hi.rng
    for i in range(46):
        f = i / 45
        side = -1 if i % 2 else 1
        base = np.array([side * 0.01, 0.02 + 0.46 * f, rng.uniform(-0.05, 0.05)])
        ang = side * math.radians(rng.uniform(16, 74) * (1 - 0.6 * f))
        L = rng.uniform(0.42, 0.62) * (1 - 0.18 * f)
        d = np.array([math.sin(ang), math.cos(ang), rng.uniform(-0.25, 0.35)])
        d = norm(d)
        e = base + d * L
        e[1] = min(e[1], 0.94)
        e[0] = np.clip(e[0], -0.46, 0.46)
        hi.leafy(base, e, bow=side * -0.07)
        if L > 0.45:
            for q, sg in ((0.38, 1), (0.52, -1), (0.66, 1)):
                m = base + (e - base) * q
                a2 = ang + sg * math.radians(rng.uniform(24, 38))
                e2 = m + np.array([math.sin(a2), math.cos(a2), rng.uniform(-0.2, 0.3)]) * L * 0.36
                e2[0], e2[1] = np.clip(e2[0], -0.47, 0.47), min(e2[1], 0.96)
                hi.leafy(m, e2, leaf=0.030)
    hi.stick(np.array([0, 0, 0.0]), np.array([0, 0.62, 0.0]), 0.014, 0.006)
    return hi.arrays()


def limb_geometry(seed):
    """A whole 3.6 m limb from above, for the middle and far detail levels. Runs along +Y."""
    hi = Hi(seed)
    rng = hi.rng
    hi.stick(np.array([0, 0, 0.0]), np.array([0.05, 3.1, 0.0]), 0.05, 0.018, "#7A6656")
    for i in range(17):
        f = i / 16
        side = -1 if i % 2 else 1
        y = 0.75 + 2.35 * f
        reach = rng.uniform(0.35, 0.62) * (1 - 0.35 * f)
        ang = side * math.radians(rng.uniform(38, 60) * (1 - 0.5 * f))
        root = np.array([0.05 * y / 3.1, y, 0])
        tip = root + np.array([math.sin(ang), math.cos(ang), 0]) * reach * 0.6
        hi.stick(root, tip, 0.014, 0.008, "#7A6656")
        for j in range(17):
            a2 = ang * 0.75 + math.radians(rng.uniform(-62, 62))
            L = rng.uniform(0.28, 0.5)
            e = tip + np.array([math.sin(a2), math.cos(a2), rng.uniform(-0.3, 0.5)]) * L
            e[0], e[1] = np.clip(e[0], -0.86, 0.86), min(e[1], 3.44)
            hi.leafy(tip + rng.normal(0, 0.04, 3), e, leaf=0.05, dens=95, wide=0.012)
    return hi.arrays()


def foliage(n=2048):
    rgb = np.zeros((n, n, 3))
    al = np.zeros((n, n))
    nm = np.zeros((n, n, 3))
    q = n // 2
    for i, seed in enumerate((11, 12)):
        v, f, c = tuft_geometry(seed)
        a, nn = bake_card(v, f, c, (1.0, 1.0), (q, q), f"tuft{i}")
        x = i * q
        rgb[:q, x:x + q], al[:q, x:x + q], nm[:q, x:x + q] = a[..., :3], a[..., 3], nn[..., :3]
    v, f, c = limb_geometry(13)
    a, nn = bake_card(v, f, c, (1.8, 3.6), (q, n), "limb")
    # Rotate so the limb runs along +U. Normals rotate with it: image x' = y, y' = -x
    a, nn = np.rot90(a, -1), np.rot90(nn, -1)
    nr = nn[..., :3].copy()
    nr[..., 0], nr[..., 1] = nn[..., 1], 1 - nn[..., 0]
    rgb[q:], al[q:], nm[q:] = a[..., :3], a[..., 3], nr
    rgb = dilate(mute(rgb), al)
    nm = soften(dilate(nm, al), 0.55)
    pa = save(np.dstack([rgb, al]), "conifer_foliage_albedo.png")
    print("tuft coverage", (al[:q] > .4).mean(), "limb", (al[q:] > .4).mean())
    return pa, save(nm, "conifer_foliage_normal.png")


# ---------- tree ----------

def trunk_point(z):
    t = z / H
    return np.array([0.35 * math.sin(t * 2.6) - 0.1 * t, 0.28 * math.sin(t * 3.7 + 1) - 0.28 * math.sin(1), z])


def trunk_radius(z):
    t = z / H
    return 0.52 * (1 - 0.42 * t - 0.56 * t ** 4) + 0.20 * math.exp(-max(z, 0) / 0.55)


def plan():
    """Limbs shared by every detail level, so nothing jumps when the level changes."""
    rng = np.random.default_rng(SEED)
    limbs = []
    z, az = 4.4, 0.0
    while z < H - 0.7:
        t = z / H
        live = t > 0.40 and not (t < 0.52 and rng.random() < 0.45)
        az += 2.39996 + rng.normal(0, 0.5)
        prof = np.interp(t, [0.38, 0.5, 0.66, 0.85, 0.95, 1.0], [1.3, 2.1, 2.35, 1.9, 1.1, 0.5])
        L = prof * rng.uniform(0.62, 1.22)
        el = math.radians(np.interp(t, [0.4, 0.8, 1.0], [24, 36, 62]) + rng.normal(0, 6))
        if not live:
            L = rng.uniform(0.35, 1.7)
            el = math.radians(rng.uniform(15, 40))
        limbs.append(dict(z=z, az=az, L=L, el=el, live=live, phase=rng.random(),
                          bend=rng.normal(0, 0.22), seed=int(rng.integers(1e9))))
        z += rng.uniform(0.7, 1.3) if t < 0.40 else np.interp(t, [0.4, 0.55, 0.9, 1], [0.42, 0.30, 0.23, 0.17]) * rng.uniform(0.4, 1.6)
    return limbs


def limb_path(l, k):
    r = trunk_radius(l["z"])
    d = np.array([math.cos(l["az"]) * math.cos(l["el"]), math.sin(l["az"]) * math.cos(l["el"]), math.sin(l["el"])])
    s = np.array([-math.sin(l["az"]), math.cos(l["az"]), 0])
    t = np.linspace(0, 1, k)
    p0 = trunk_point(l["z"]) + d * r * 0.55
    # Sags a little under its weight, then turns up at the tip
    lift = -0.10 * np.sin(t * math.pi) + 0.16 * t ** 3
    return p0 + np.outer(t * l["L"], d) + np.outer(l["bend"] * t ** 2 * l["L"], s) + np.outer(lift * l["L"], [0, 0, 1.0])


def at(path, t):
    x = t * (len(path) - 1)
    i = min(int(x), len(path) - 2)
    return path[i] * (1 - x + i) + path[i + 1] * (x - i), norm(path[i + 1] - path[i])


def crown_ao(p, z):
    r = math.hypot(*(p - trunk_point(min(z, H)))[:2])
    return float(np.clip(0.38 + 0.24 * r + 0.25 * (p[2] / H) ** 2, 0, 1))


def build(lod, mats):
    b = Builder()
    sides, segs = [(16, 18), (8, 8), (4, 3)][lod]
    zs = np.concatenate([[-0.4, 0.15, 0.6, 1.6], np.linspace(3.2, H, segs - 3)]) if lod == 0 else \
        np.concatenate([[-0.4, 0.8], np.linspace(3.0, H, segs - 1)])
    pts = np.array([trunk_point(z) for z in zs])
    rad = np.array([trunk_radius(z) for z in zs])
    rad[-1] = 0.0
    tc = np.array([[0.35 * (z / H) ** 2, 0.5, 0, np.interp(z, [0, 1, 11, 16, H], [0.6, 1, 1, 0.55, 0.7])] for z in zs])

    def lobes(i, ang):
        k = 0.30 * math.exp(-max(zs[i], 0) / 0.5) if lod < 2 else 0
        return 1 + k * np.cos(5 * ang + 0.6) + 0.35 * k * np.cos(3 * ang)
    tube(b, pts, rad, sides, (0, 3), zs / 1.2, tc, 0, lobes=lobes)
    for li, l in enumerate(plan()):
        rng = np.random.default_rng(l["seed"])
        sway0, tipsway = 0.35 * (l["z"] / H) ** 2, 0.35 * (l["z"] / H) ** 2 + 0.35 * l["L"] / 4
        r0 = 0.028 + 0.017 * l["L"]
        if not l["live"]:
            if lod == 2 or (lod == 1 and l["L"] < 0.7):
                continue
            p = limb_path(l, 3 if lod == 0 else 2)
            tube(b, p, np.linspace(r0 * 1.2, r0 * 0.6, len(p)), 5 if lod == 0 else 3, (0, 0.4),
                 np.linspace(0, l["L"] / 1.2, len(p)), np.array([sway0, l["phase"], 0, 1.0]), 0, cap=lod == 0)
            continue
        path = limb_path(l, 5)
        tip = l["z"] + l["L"]
        centre = trunk_point(min(l["z"], H)) - [0, 0, 0.6]
        cinfo = lambda p, w: np.array([sway0 + (tipsway - sway0) * w, l["phase"], w, crown_ao(p, l["z"])])
        if lod < 2:
            ks = np.arange(5) if lod == 0 else np.array([0, 4])
            tube(b, path[ks], np.linspace(r0, r0 * 0.35, len(ks)), 5 if lod == 0 else 3, (0, 0.4), ks / 4 * l["L"] / 1.2,
                 np.stack([cinfo(path[i], i / 4) * [1, 1, 1, 0] + [0, 0, 0, 0.8] for i in ks]), 0)
            nt = int(np.clip(round(l["L"] * 2.0), 2, 5))
            for k in range(nt):
                f = 1.0 if k == nt - 1 else np.interp(k, [0, max(nt - 1, 1)], [0.50, 0.96]) + rng.normal(0, 0.03)
                p, d = at(path, min(f, 1.0))
                if k < nt - 1:                          # side shoots alternate left and right
                    side = norm(np.cross(d, [0, 0, 1])) * (1 if k % 2 else -1)
                    d = norm(d * 0.65 + side * rng.uniform(0.5, 0.9) + [0, 0, rng.uniform(0.1, 0.45)])
                size = rng.uniform(0.80, 1.08) * (0.72 + 0.28 * min(l["L"] / 2, 1))
                for j in range(3):                      # three fans per tuft: one flat, two tilted
                    dd = norm(d + rng.normal(0, 0.16, 3))
                    up = rot(np.array([[0, 0, 1.0]]), dd, [0.0, 1.05, -1.05][j] + rng.normal(0, 0.15))[0]
                    c0, c1 = cinfo(p, f * 0.8), cinfo(p + dd * size, 1.0)
                    c0[3] *= 0.72
                    bend = rng.uniform(0.1, 0.5)
                    if lod == 1 and j == 2:         # same tufts, two fans instead of three
                        continue
                    card(b, p - dd * 0.06, dd, up, size, size * (1 if lod == 0 else 1.12), TUFT[(li + j + k) % 2],
                         2 - lod, c0, c1, bend=bend, fold=0.35, centre=centre, mat=1)
        else:
            # Whole-limb cards. The atlas limb runs along U, so swap axes through a custom rect.
            d = norm(path[-1] - path[0])
            length = l["L"] + 0.62
            width = 1.75 + 0.42 * l["L"]
            if li % 7 == 6:
                continue
            rolls = [0.15, 1.3] if li % 2 else [-0.15]
            for j, roll in enumerate(rolls):
                up = rot(np.array([[0, 0, 1.0]]), d, roll + rng.normal(0, 0.12))[0]
                n0 = len(b.uv)
                c0, c1 = cinfo(path[0], 0.2), cinfo(path[-1], 1.0)
                c0[3] *= 0.7
                c1[3] *= 0.8
                card(b, path[0], d, up, length, width * (1 if j == 0 else 0.8), (0, 0, 1, 1), 1,
                     c0, c1, bend=-0.15, fold=0.25, centre=centre, mat=1, halves=True)
                uv = b.uv[n0]
                flip = (li + j) % 2
                b.uv[n0] = np.stack([uv[:, 1], 0.5 * (uv[:, 0] if flip else 1 - uv[:, 0])], 1)
    return b.object(f"Conifer_LOD{lod}", mats)


def collider():
    b = Builder()
    tube(b, [[0, 0, 0], [0, 0, 6.0]], [0.62, 0.50], 8, (0, 1), [0, 1], np.zeros(4))
    return b.object("Trunk-convcolonly", [])


if __name__ == "__main__":
    reset()
    ba, bn = bark()
    fa, fn = foliage()
    reset()
    mats = [pbr_material("ConiferBark", ba, bn, rough=0.92),
            pbr_material("ConiferFoliage", fa, fn, cutout=True, rough=0.75)]
    export([build(i, mats) for i in range(3)] + [collider()], "tri_conifer")
