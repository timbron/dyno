"""Shared leaf-drawing and tree-building parts for the Triassic trees.

A tree is described by a dict (see ginkgo.py). One plan feeds every detail level, so nothing jumps
at a switch. Foliage atlas: two sprays on top, a third bottom right, a whole bough bottom left.
"""
from common import *
from conifer import Hi

SPRAY = [(0.0, 0.5, 0.5, 1.0), (0.5, 0.5, 1.0, 1.0), (0.5, 0.0, 1.0, 0.5)]
BOUGH = (0.0, 0.0, 0.5, 0.5)


class Leafy(Hi):
    """Hi with ribbons: a strip with a raised or sunken midline."""

    def ribbon(self, pts, side, hw, cols, ridge=0.002, mid=0.82):
        pts, hw = np.asarray(pts, float), np.asarray(hw, float)
        cols = np.broadcast_to(np.asarray(cols, float), (len(pts), 3))
        n = len(pts)
        o = hw[:, None] * np.broadcast_to(side, (n, 3))
        v = np.vstack([pts - o, pts + [0, 0, ridge], pts + o])
        f = []
        for a in (0, n):
            for i in range(n - 1):
                f += [(a + i, a + n + i, a + n + i + 1), (a + i, a + n + i + 1, a + i + 1)]
        self.put(v, f, np.clip(np.vstack([cols, cols * mid, cols * 1.07]), 0, 1))


def flat_dir(a, z=0.0):
    return np.array([math.sin(a), math.cos(a), z])


def spray(seed, tuft, length=1.05, shoots=9, reach=(0.10, 0.38), wood="#7A6B57", angle=(42, 66), half=0.69,
          r0=0.015, tip_leaves=True):
    """Branchlet rooted bottom centre. tuft(hi, point, direction) draws the leaves, or nothing."""
    hi = Leafy(seed)
    rng = hi.rng
    tip = np.array([rng.uniform(-0.05, 0.05), length, 0.0])
    hi.stick(np.zeros(3), tip, r0, r0 * 0.4, wood)
    if tip_leaves:
        tuft(hi, tip, np.array([0, 1.0, 0]))
    for i in range(shoots):
        f = (i + 1.1) / (shoots + 1)
        sg = -1 if i % 2 else 1
        a = sg * math.radians(rng.uniform(*angle))
        ln = rng.uniform(*reach) * (1 - 0.35 * f)
        r = tip * f
        e = r + flat_dir(a, rng.uniform(-0.05, 0.25)) * ln
        hi.stick(r, e, r0 * 0.6, r0 * 0.35, wood)
        tuft(hi, e, e - r)
    v, f, c = hi.arrays()
    v[:, 0] = np.clip(v[:, 0], -half, half)
    v[:, 1] = np.clip(v[:, 1], 0, 2 * half + 0.03)
    return v, f, c


def bough(seed, tuft, wood="#85775F", branches=13, top_y=2.9, reach=(0.9, 1.45, 0.45)):
    """Leafy bough 3.6 m across, for the far level."""
    hi = Leafy(seed)
    rng = hi.rng
    top = np.array([0.1, top_y, 0])
    hi.stick(np.zeros(3), top, 0.045, 0.015, wood)
    for i in range(branches):
        f = (i + 1.2) / (branches + 0.5)
        sg = -1 if i % 2 else 1
        a = sg * math.radians(rng.uniform(38, 66) * (1 - 0.35 * f))
        ln = np.interp(f, [0, 0.35, 1], reach) * rng.uniform(0.85, 1.1)
        d, r = flat_dir(a), top * f
        hi.stick(r, r + d * ln, 0.018, 0.008, wood)
        for k in (0.34, 0.68, 1.0):
            tuft(hi, r + d * ln * k + np.array([rng.normal(0, 0.1), rng.normal(0, 0.1), rng.uniform(0, 0.3)]), d)
    v, f, c = hi.arrays()
    v[:, 0] = np.clip(v[:, 0], -1.78, 1.78)
    v[:, 1] = np.clip(v[:, 1], 0, 3.57)
    return v, f, c


def atlas(name, sprays, boughs, n=2048, width=1.42, soft=0.6, calm=0.8):
    """Bake three sprays and a bough. The normal map is half size."""
    q = n // 2
    rgb, al, nm = np.zeros((n, n, 3)), np.zeros((n, n)), np.zeros((n, n, 3))
    for i, (geo, w, x, y) in enumerate(((sprays[0], width, 0, 0), (sprays[1], width, q, 0), (sprays[2], width, q, q),
                                        (boughs, 3.6, 0, q))):
        a, nn = bake_card(*geo, (w, w), (q, q), f"{name}{i}")
        sl = np.s_[y:y + q, x:x + q]
        rgb[sl], al[sl], nm[sl] = a[..., :3], a[..., 3], nn[..., :3]
    print(name, "coverage", round(float((al[:q] > .4).mean()), 2), round(float((al[q:, :q] > .4).mean()), 2))
    return finish(name, rgb, al, nm, soft, calm)


def finish(name, rgb, al, nm, soft=0.6, calm=0.8):
    rgb, nm = dilate(mute(rgb, calm), al), soften(dilate(nm, al), soft)
    p = save(np.dstack([rgb, al]), name + "_albedo.png")
    small = Image.fromarray((np.clip(nm, 0, 1) * 255).astype("uint8")).resize((nm.shape[1] // 2, nm.shape[0] // 2),
                                                                               Image.LANCZOS)
    pn = os.path.join(TEX, name + "_normal.png")
    small.save(pn, optimize=True)
    return p, pn


def furrowed_bark(name="furrowed_bark", n=1024):
    """Long interlaced ridges, as on old ginkgos. Shared by three trees. Tile = 1.4 m."""
    warp, warp2 = (tile_noise((n, n), (5, 7), s, 5) - 0.5 for s in (21, 25))
    yy, xx = np.meshgrid(np.arange(n) / n, np.arange(n) / n, indexing="ij")
    wave = warp * 0.085
    k = 11
    ridge = np.abs(np.sin(np.pi * k * (xx + wave))) ** 0.7
    cross = np.abs(np.sin(np.pi * k * (xx + warp2 * 0.085) + 1.1)) ** 0.7
    fine, grain = tile_noise((n, n), (24, 64), 22, 3), tile_noise((n, n), (8, 128), 23, 3)
    h = np.minimum(ridge, 0.30 + cross) * (0.70 + 0.6 * fine)
    t = np.clip((h - 0.25) * 1.5, 0, 1)[..., None]
    c = hexrgb("#3B332B") * (1 - t) + hexrgb("#857867") * t
    lich = np.clip(tile_noise((n, n), (6, 6), 24) * 3 - 1.8, 0, 0.3)[..., None]
    c = (c * (1 - lich) + hexrgb("#8C9078") * lich) * (0.78 + 0.4 * grain[..., None])
    nm = height_to_normal(ndimage.gaussian_filter(h + 0.25 * grain, 1.2, mode="wrap"), 6.0)
    return save(c, name + "_albedo.png"), save(nm, name + "_normal.png")


# ---------- trees ----------

def bez(p, d, L, lift, side, k):
    t = np.linspace(0, 1, k)
    s = norm(np.cross(d, [0, 0, 1]) + 1e-6)
    return p + np.outer(t * L, d) + np.outer(t ** 2 * L * lift, [0, 0, 1.0]) + np.outer(np.sin(t * math.pi) * L * side, s)


def trunk_point(P, z):
    t, w = z / P["top"], P["weave"]
    return np.array([w * math.sin(t * 3.4) - 0.27 * w * t + P.get("lean", 0) * max(t, 0) ** 1.6,
                     0.8 * w * (math.sin(t * 4.3 + 0.8) - math.sin(0.8)), z])


def trunk_radius(P, z):
    t = np.clip(z / P["top"], 0, 1)
    return P["radius"] * (1 - 0.30 * t - 0.58 * t ** 1.8) + P["flare"] * math.exp(-max(z, 0) / (1.5 * P["radius"] + 0.05))


def plan(P):
    rng = np.random.default_rng(P["seed"])
    limbs, subs, ends, boughs = [], [], [], []
    az, n = rng.random() * 6, P["limbs"]
    mid = np.array([*trunk_point(P, P["top"] * 0.5)[:2], P["centre"] * 0.9])
    for i in range(n):
        f = i / (n - 1)
        z = P["z0"] + (P["top"] * 0.985 - P["z0"]) * f ** P.get("crowd", 0.95)
        az += 2.39996 + rng.normal(0, 0.28)
        L = np.interp(f, *P["length"]) * rng.uniform(0.86, 1.14)
        el = math.radians(np.interp(f, *P["rise"]) + rng.normal(0, 5))
        d = np.array([math.cos(az) * math.cos(el) + P.get("wind", 0), math.sin(az) * math.cos(el), math.sin(el)])
        d, ph = norm(d), rng.random()
        path = bez(trunk_point(P, z), d, L, P["lift"], rng.normal(0, 0.08), 7)
        limbs.append(dict(path=path, r=P["limb_r"][0] + P["limb_r"][1] * L, phase=ph))
        m = max(int(round(L * P["fork"])) + 1, 2)
        for j in range(m):
            g = np.interp(j, [0, m - 1], [P.get("inner", 0.32), 0.97])
            x = g * 6
            k = min(int(x), 5)
            p, t = path[k] * (1 - x + k) + path[k + 1] * (x - k), norm(path[k + 1] - path[k])
            sd = norm(np.cross(t, [0, 0, 1])) * (1 if (j + i) % 2 else -1)
            dd = t if j == m - 1 else norm(t * P.get("sweep", 0.5) + sd * rng.uniform(0.7, 1.1) +
                                           [0, 0, rng.uniform(*P["tilt"])])
            ln = np.interp(g, [0.3, 0.6, 1], P["sub"]) * rng.uniform(0.8, 1.15) * min(1, 0.35 + L / P["length"][1][0] * 0.7)
            sp = bez(p, dd, ln, P.get("sub_lift", 0.12), rng.normal(0, 0.06), 4)
            s_ph = (ph + rng.uniform(-.08, .08)) % 1
            subs.append(dict(path=sp, r=P["sub_r"] * (0.6 + 0.4 * ln), phase=s_ph))
            o = norm((sp[-1] - mid) * [1, 1, 0.8])
            jit = P.get("jitter", 0.3)
            ends.append((sp[-1], norm(norm(sp[-1] - sp[-2]) * 0.6 + o * P.get("outward", 0.7) + rng.normal(0, jit, 3)),
                         s_ph, 1.0))
            if ln > P["second"]:
                ends.append((sp[2] * 0.6 + sp[1] * 0.4, norm(dd * 0.3 - sd * 0.6 + rng.normal(0, 0.45, 3) +
                                                             [0, 0, P.get("up", 0.45)]), s_ph, 0.95))
            if j % 3 != i % 3 or j == m - 1:
                boughs.append((p - dd * 0.2, norm(dd * 0.9 + t * 0.25), ph, ln))
    return limbs, subs, ends, boughs


def build(P, lod, mats):
    b = Builder()
    limbs, subs, ends, boughs = plan(P)
    H, top = P["height"], P["top"]
    centre = np.array([*trunk_point(P, top * 0.6)[:2], P["centre"]])

    def info(p, flut, dark=1.0):
        r, t = math.hypot(p[0], p[1]), np.clip(p[2] / H, 0, 1)
        q = np.linalg.norm((p - centre) / P["spread"])
        return lambda ph: np.array([min(0.30 * t ** 2 + 0.05 * r + 0.12 * flut, 1), ph, flut,
                                    np.clip((0.30 + 0.72 * q) * dark, 0.3, 1)])
    zs = np.concatenate([[-0.03 * H * 0.6], np.array([0.005, 0.02, 0.05]) * H, np.linspace(0.12 * H, top, 10)]) if lod == 0 \
        else np.concatenate([[-0.02 * H, 0.02 * H], np.linspace(0.14 * H, top, [0, 5, 3][lod])])
    tc = np.array([[0.30 * (max(z, 0) / H) ** 2, 0.5, 0, np.interp(z / H, [0, .05, .27, .4, 1], [0.6, 1, 0.95, 0.65, 0.75])]
                   for z in zs])

    def lobes(i, ang):
        k = P.get("flute", 0.2) * math.exp(-max(zs[i], 0) / (2.2 * P["radius"])) if lod < 2 else 0
        return 1 + k * np.cos(5 * ang + 0.4) + 0.4 * k * np.cos(3 * ang)
    tube(b, [trunk_point(P, z) for z in zs], [trunk_radius(P, z) for z in zs], [12, 7, 4][lod], (0, P.get("wrap", 2)),
         np.array(zs) / 1.4, tc, 0, lobes=lobes)
    for l in limbs:
        ks = [[0, 1, 2, 3, 4, 5, 6], [0, 3, 6], [0, 4]][lod]
        if P.get("fine_limbs") and lod == 0:
            ks = [0, 2, 4, 6]
        p = l["path"][ks]
        cc = np.array([info(x, 0, 1.1)(l["phase"]) for x in p])
        cc[0, 0] = 0.30 * (p[0][2] / H) ** 2
        tube(b, p, l["r"] * (1 - 0.78 * np.array(ks) / 6), [6, 4, 3][lod], (0, 0.5), np.array(ks) / 6 * 3.0, cc, 0)
    if lod < 2:
        for s in subs:
            ks = [[0, 1, 2, 3], [0, 3]][lod]
            p = s["path"][ks]
            tube(b, p, s["r"] * (1 - 0.7 * np.array(ks) / 3), [4, 3][lod], (0, 0.25), np.array(ks) / 3 * 1.4,
                 np.array([info(x, 0, 1.1)(s["phase"]) for x in p]), 0)
        for i, (p, d, ph, sc) in enumerate(ends):
            rng = np.random.default_rng(7000 + i)
            size = P["card"] * sc * rng.uniform(0.88, 1.12)
            for j in range(P.get("fans", 3)):
                dd = norm(d + rng.normal(0, P.get("fan_jitter", 0.36), 3) + [0, 0, -0.05])
                roll = [0.0, 1.0, -1.0][j] + rng.normal(0, 0.2)
                if lod == 1 and j == 2:
                    continue
                up = rot(np.array([[0, 0, 1.0]]), dd, roll)[0]
                card(b, p - dd * 0.42 * size, dd, up, size, size * [1, 1.1][lod], SPRAY[(i + j) % 3], [2, 1][lod],
                     info(p, 0.25, 0.80)(ph), info(p + dd * size, 1.0)(ph), bend=rng.uniform(*P["droop"]), fold=0.22,
                     centre=centre, mat=1, halves=lod == 0, normal_mix=0.75)
    else:
        for i, (p, d, ph, ln) in enumerate(boughs):
            rng = np.random.default_rng(9000 + i)
            size = P["bough"][0] + P["bough"][1] * ln
            for j in range(2 if i % 3 == 0 else 1):
                roll = [0.45, 1.5][j] * (1 if i % 2 else -1)
                d = norm(d + rng.normal(0, 0.22, 3))
                up = rot(np.array([[0, 0, 1.0]]), d, roll)[0]
                card(b, p - d * 0.14 * size, d, up, size, size * [1, 0.9][j], BOUGH, 1, info(p, 0.25, 0.85)(ph),
                     info(p + d * size, 1.0, 0.95)(ph), fold=0.2, centre=centre, mat=1, halves=j == 0, normal_mix=0.8)
    return b.object(f"{P['name']}_LOD{lod}", mats)


def collider(P, height=4.0):
    b = Builder()
    h = min(height, P["top"] * 0.5)
    tube(b, [[0, 0, 0], trunk_point(P, h)], [trunk_radius(P, 0.3) + 0.05, trunk_radius(P, h) + 0.03], 8, (0, 1), [0, 1],
         np.zeros(4))
    return b.object("Trunk-convcolonly", [])


def export_tree(P, file, bark, leaves, rough=0.75):
    mats = [pbr_material(P["name"] + "Bark", *bark, rough=0.92),
            pbr_material(P["name"] + "Foliage", *leaves, cutout=True, rough=rough)]
    export([build(P, i, mats) for i in range(3)] + [collider(P)], file)


def no_leaves(hi, p, d, *_):
    """Bare season: only the knob of the short shoot and a few twigs."""
    rng = hi.rng
    a0 = math.atan2(d[0], d[1])
    for _ in range(3):
        hi.stick(p, p + flat_dir(a0 + rng.normal(0, 0.6)) * rng.uniform(0.05, 0.16), 0.0055, 0.002, "#6E604E")


def existing(name):
    return os.path.join(TEX, name + "_albedo.png"), os.path.join(TEX, name + "_normal.png")
