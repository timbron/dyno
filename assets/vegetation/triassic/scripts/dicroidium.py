"""Dicroidium seed-fern tree: ginkgo-like habit, forked leaves in tufts on short shoots, flaking bark."""
from common import *
from conifer import Hi

SEED = 8
H = 22.0
SPRAY = [(0.0, 0.5, 0.5, 1.0), (0.5, 0.5, 1.0, 1.0), (0.5, 0.0, 1.0, 0.5)]
BOUGH = (0.0, 0.0, 0.5, 0.5)


# ---------- textures ----------

def bark(n=1024):
    """Smooth grey-brown bark that sheds in flakes and leaves paler patches. Tile = 1.4 m."""
    warp = [tile_noise((n, n), (6, 6), s, 4) - 0.5 for s in (1, 2)]
    yy, xx = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    rng = np.random.default_rng(4)
    pts = rng.random((150, 2)) * n
    best = np.full((n, n), 1e9)
    sec = np.full((n, n), 1e9)
    idx = np.zeros((n, n), int)
    wy, wx = yy + warp[0] * 150, xx + warp[1] * 110
    for i, (py, px) in enumerate(pts):
        dy = (wy - py + n / 2) % n - n / 2
        dx = (wx - px + n / 2) % n - n / 2
        d = np.hypot(dy * 0.55, dx)                     # flakes are taller than wide
        closer = d < best
        sec = np.where(closer, best, np.minimum(sec, d))
        idx[closer] = i
        best = np.minimum(best, d)
    edge = np.clip((sec - best) / 7, 0, 1)
    level = rng.choice([0.0, 0.5, 1.0], 150, p=[0.25, 0.30, 0.45])[idx]      # 0 freshly bare, 1 old bark
    fine = tile_noise((n, n), (40, 20), 7, 3)
    lent = np.clip(tile_noise((n, n), (64, 9), 11, 2) * 3 - 1.9, 0, 1)
    old, midc, bare = hexrgb("#6E6254"), hexrgb("#8B7C66"), hexrgb("#A99C80")
    c = np.where((level == 0)[..., None], bare, np.where((level == 0.5)[..., None], midc, old))
    c = c * (0.80 + 0.36 * fine[..., None]) * (1 - 0.25 * lent[..., None])
    c = c * (1 - 0.42 * ((1 - edge) * (level > 0))[..., None])
    h = level * edge * 1.1 + fine * (0.25 + 0.5 * level) - 0.3 * lent
    return save(c, "dicroidium_bark_albedo.png"), \
        save(height_to_normal(ndimage.gaussian_filter(h, 1.3, mode="wrap"), 4.5), "dicroidium_bark_normal.png")


def leaf(hi, base, d, up, L, detail=1.0):
    """Petiole, fork in the lower third at about 36 degrees, blunt broad-based leaflets on both arms."""
    rng = hi.rng
    d = norm(d)
    s = norm(np.cross(d, up))
    u = norm(np.cross(s, d))
    lo, mi, tp = hexrgb("#435A35"), hexrgb("#6B8049"), hexrgb("#92A05E")
    tone = np.clip(rng.normal(0.5, 0.22), 0, 1)
    col = lo * (1 - tone) + mi * tone
    droop = rng.uniform(0.15, 0.45)

    def pt(fwd, side):
        r = math.hypot(fwd, side)
        return base + d * fwd + s * side - u * droop * r * r / L

    def pinn(p, ax, out, ln, w, k):
        """Rhombic leaflet: wide base, rounded tip."""
        q = np.array([0, 0.45, 0.82, 1.0])
        ww = w * np.array([0.92, 1.0, 0.72, 0.28])
        cen = p + np.outer(q * ln, out) + np.outer(q * q * ln * 0.25, ax)
        v = np.vstack([cen - np.outer(ww, ax), cen + np.outer(ww, ax)])
        m = len(q)
        cc = np.outer(np.tile([0.70, 0.95, 1.05, 1.12], 2), col * k + (tp - col) * 0.15)
        cc[m:] *= 1.07
        hi.put(v, [t for i in range(m - 1) for t in ((i, m + i, m + i + 1), (i, m + i + 1, i + 1))], np.clip(cc, 0, 1))
    fork = 0.30 * L
    half = math.radians(rng.uniform(18, 23))
    n0, n1 = (2, int(9 * detail)) if detail >= 1 else (1, 6)
    for i in range(n0):                                  # below the fork
        f = 0.15 * L + i * 0.075 * L
        for sg in (-1, 1):
            o = norm(s * sg + d * 0.3)
            pinn(pt(f, 0), d, o, 0.060 * L, 0.034 * L, rng.uniform(0.9, 1.1))
    for arm in (-1, 1):
        prev = pt(fork, 0)
        pw = (L - fork) / n1
        for i in range(n1 + 1):
            t = (i + 0.5) / (n1 + 1)
            bow = half * (1 + 0.35 * math.sin(t * 2.4))
            ln = (L - fork) * t
            p = pt(fork + ln * math.cos(bow), arm * ln * math.sin(bow))
            ax = norm(p - prev + 1e-6)
            for sg in (-1, 1):
                outer = sg == arm
                o = norm(np.cross(u, ax) * -sg + ax * 0.55)
                size = np.interp(t, [0, 0.15, 0.5, 0.85, 1], [0.6, 0.85, 1.0, 0.72, 0.45]) * (1.0 if outer else 0.72)
                pinn(p, ax, o, 0.108 * L * size, pw * 0.50, rng.uniform(0.88, 1.12))
            prev = p
        pinn(prev, norm(np.cross(u, ax)), ax, 0.10 * L, 0.040 * L, 1.1)
        hi.stick(pt(fork, 0), pt(fork + (L - fork) * 0.9 * math.cos(half * 1.2), arm * (L - fork) * 0.9 * math.sin(half * 1.2)),
                 0.0035 * L / 0.25, 0.0015, "#7F7A4A")
    hi.stick(base, pt(fork, 0), 0.005 * L / 0.25, 0.0035, "#7F7448")


def tuft(hi, p, d, n, L, detail=1.0):
    """Leaves spread from the end of a short shoot."""
    rng = hi.rng
    a0 = math.atan2(d[0], d[1])
    for i in range(n):
        a = a0 + np.interp(i, [0, max(n - 1, 1)], [-1.45, 1.45]) + rng.normal(0, 0.16)
        dd = np.array([math.sin(a), math.cos(a), rng.uniform(-0.25, 0.45)])
        leaf(hi, p + [0, 0, rng.uniform(0, 0.05)], dd, norm(np.array([0, 0, 1.0]) + rng.normal(0, 0.28, 3)),
             L * rng.uniform(0.82, 1.12), detail)


def spray_geometry(seed):
    """Branchlet 1.4 m long, rooted bottom centre, with alternate short shoots."""
    hi = Hi(seed)
    rng = hi.rng
    tip = np.array([rng.uniform(-0.05, 0.05), 1.05, 0.0])
    hi.stick(np.zeros(3), tip, 0.015, 0.006, "#7A6B57")
    tuft(hi, tip, np.array([0, 1.0, 0]), 5, 0.33)
    for i in range(9):
        f = (i + 1.1) / 10
        sg = -1 if i % 2 else 1
        r = tip * f
        a = sg * math.radians(rng.uniform(42, 66))
        ln = rng.uniform(0.10, 0.38) * (1 - 0.35 * f)
        e = r + np.array([math.sin(a), math.cos(a), rng.uniform(-0.05, 0.25)]) * ln
        hi.stick(r, e, 0.009, 0.006, "#7A6B57")
        tuft(hi, e, e - r, 4, 0.33)
    v, f, c = hi.arrays()
    v[:, 0] = np.clip(v[:, 0], -0.69, 0.69)
    return v, f, c


def bough_geometry(seed):
    """Leafy bough 3.6 m across, for the far level. Rooted bottom centre."""
    hi = Hi(seed)
    rng = hi.rng
    top = np.array([0.1, 2.9, 0])
    hi.stick(np.zeros(3), top, 0.045, 0.015, "#85775F")
    for i in range(13):
        f = (i + 1.2) / 13.5
        sg = -1 if i % 2 else 1
        r = top * f
        a = sg * math.radians(rng.uniform(38, 66) * (1 - 0.35 * f))
        ln = np.interp(f, [0, 0.35, 1], [0.9, 1.45, 0.45]) * rng.uniform(0.85, 1.1)
        dr = np.array([math.sin(a), math.cos(a), 0])
        hi.stick(r, r + dr * ln, 0.018, 0.008, "#85775F")
        for k in (0.34, 0.68, 1.0):
            e = r + dr * ln * k + np.array([rng.normal(0, 0.12), rng.normal(0, 0.12), rng.uniform(0, 0.3)])
            tuft(hi, e, dr, 5, 0.42, detail=0.6)
    v, f, c = hi.arrays()
    v[:, 0] = np.clip(v[:, 0], -1.78, 1.78)
    v[:, 1] = np.clip(v[:, 1], 0, 3.57)
    return v, f, c


def foliage(n=2048):
    q = n // 2
    rgb, al, nm = np.zeros((n, n, 3)), np.zeros((n, n)), np.zeros((n, n, 3))

    def put(geo, w, x, y, name):
        a, nn = bake_card(*geo, (w, w), (q, q), name)
        sl = np.s_[y:y + q, x:x + q]
        rgb[sl], al[sl], nm[sl] = a[..., :3], a[..., 3], nn[..., :3]
        print("coverage", name, round(float((a[..., 3] > .4).mean()), 2))
    put(spray_geometry(41), 1.42, 0, 0, "spray0")
    put(spray_geometry(42), 1.42, q, 0, "spray1")
    put(spray_geometry(43), 1.42, q, q, "spray2")
    put(bough_geometry(44), 3.6, 0, q, "bough")
    rgb, nm = dilate(mute(rgb), al), soften(dilate(nm, al), 0.6)
    return save(np.dstack([rgb, al]), "dicroidium_foliage_albedo.png"), save(nm, "dicroidium_foliage_normal.png")


# ---------- tree ----------

TOP = 18.8


def trunk_point(z):
    t = z / TOP
    return np.array([0.55 * math.sin(t * 3.4) - 0.15 * t, 0.45 * (math.sin(t * 4.3 + 0.8) - math.sin(0.8)), z])


def trunk_radius(z):
    t = np.clip(z / TOP, 0, 1)
    return 0.37 * (1 - 0.30 * t - 0.56 * t ** 1.8) + 0.17 * math.exp(-max(z, 0) / 0.5)


def bez(p, d, L, lift, side, k):
    t = np.linspace(0, 1, k)
    s = norm(np.cross(d, [0, 0, 1]) + 1e-6)
    return p + np.outer(t * L, d) + np.outer(t ** 2 * L * lift, [0, 0, 1.0]) + np.outer(np.sin(t * math.pi) * L * side, s)


def plan():
    """Limbs, side branches and leafy ends, shared by every level."""
    rng = np.random.default_rng(SEED)
    limbs, subs, ends, boughs = [], [], [], []
    n = 19
    az = 0.6
    for i in range(n):
        f = i / (n - 1)
        z = 5.4 + (TOP - 0.3 - 5.4) * f ** 0.95
        az += 2.39996 + rng.normal(0, 0.28)
        L = np.interp(f, [0, 0.25, 0.55, 0.85, 1], [5.2, 6.0, 5.4, 3.7, 2.4]) * rng.uniform(0.88, 1.14)
        el = math.radians(np.interp(f, [0, 0.5, 0.85, 1], [14, 27, 50, 78]) + rng.normal(0, 6))
        d = np.array([math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)])
        ph = rng.random()
        path = bez(trunk_point(z), d, L, 0.13, rng.normal(0, 0.09), 7)
        r0 = 0.050 + 0.020 * L
        limbs.append(dict(path=path, r=r0, phase=ph, id=i))
        m = int(round(L * 1.0)) + 1
        for j in range(m):
            g = np.interp(j, [0, m - 1], [0.32, 0.97])
            x = g * 6
            k = min(int(x), 5)
            p = path[k] * (1 - x + k) + path[k + 1] * (x - k)
            t = norm(path[k + 1] - path[k])
            sg = 1 if (j + i) % 2 else -1
            sd = norm(np.cross(t, [0, 0, 1])) * sg
            tilt = rng.uniform(-0.35, 1.0)                # round the limb, not in one flat layer
            dd = norm(t * 0.50 + sd * rng.uniform(0.7, 1.1) + [0, 0, tilt])
            if j == m - 1:
                dd = t
            ln = np.interp(g, [0.3, 0.6, 1], [2.7, 2.3, 1.2]) * rng.uniform(0.8, 1.15) * min(1, L / 4.5 + 0.2)
            sp = bez(p, dd, ln, 0.12, rng.normal(0, 0.06), 4)
            subs.append(dict(path=sp, r=0.022 + 0.010 * ln, phase=(ph + rng.uniform(-.08, .08)) % 1, limb=i))
            o = norm((sp[-1] - [0, 0, 9.5]) * [1, 1, 0.8])
            ends.append((sp[-1], norm(norm(sp[-1] - sp[-2]) * 0.6 + o * 0.7 + rng.normal(0, 0.3, 3)), subs[-1]["phase"], 1.0))
            if ln > 1.15:
                ends.append((sp[2] * 0.6 + sp[1] * 0.4, norm(dd * 0.3 - sd * 0.6 + rng.normal(0, 0.5, 3) + [0, 0, 0.45]), subs[-1]["phase"], 0.95))
            if j % 3 != i % 3 or j == m - 1:
                boughs.append((p - dd * 0.2, norm(dd * 0.9 + t * 0.25), ph, ln))
    return limbs, subs, ends, boughs


def build(lod, mats):
    b = Builder()
    limbs, subs, ends, boughs = plan()
    centre = np.array([0, 0, 10.5])

    def info(p, flut, dark=1.0):
        r = math.hypot(p[0], p[1])
        t = np.clip(p[2] / H, 0, 1)
        sway = 0.30 * t ** 2 + 0.05 * r
        q = np.linalg.norm((p - centre) / [7.5, 7.5, 9.5])
        return lambda ph: np.array([min(sway + 0.12 * flut, 1), ph, flut, np.clip((0.30 + 0.72 * q) * dark, 0.3, 1)])
    zs = {0: [-0.4, 0.1, 0.5, 1.2, 2.6, 4.2, 5.8, 7.6, 9.4, 11.4, 13.4, 15.4, 17.2, TOP],
          1: [-0.4, 0.5, 2.6, 5.8, 9.4, 13.4, TOP], 2: [-0.4, 5.8, 12.0, TOP]}[lod]
    tc = np.array([[0.30 * (z / H) ** 2, 0.5, 0, np.interp(z, [0, 1, 6, 9, H], [0.6, 1, 0.95, 0.65, 0.75])] for z in zs])

    def lobes(i, ang):                                   # fluted foot
        k = 0.26 * math.exp(-max(zs[i], 0) / 0.8) if lod < 2 else 0
        return 1 + k * np.cos(6 * ang + 0.4) + 0.4 * k * np.cos(4 * ang)
    tube(b, [trunk_point(z) for z in zs], [trunk_radius(z) for z in zs], [14, 8, 4][lod], (0, 2),
         np.array(zs) / 1.4, tc, 0, lobes=lobes)
    for l in limbs:
        ks = [[0, 1, 2, 3, 4, 5, 6], [0, 3, 6], [0, 4]][lod]
        p = l["path"][ks]
        cc = np.array([info(x, 0, 1.1)(l["phase"]) for x in p])
        cc[0, 0] = 0.30 * (p[0][2] / H) ** 2
        tube(b, p, l["r"] * (1 - 0.78 * np.array(ks) / 6), [7, 4, 3][lod], (0, 0.5),
             np.array(ks) / 6 * 4.0, cc, 0)
    if lod < 2:
        for s in subs:
            ks = [[0, 1, 2, 3], [0, 3]][lod]
            p = s["path"][ks]
            tube(b, p, s["r"] * (1 - 0.7 * np.array(ks) / 3), [4, 3][lod], (0, 0.25), np.array(ks) / 3 * 1.4,
                 np.array([info(x, 0, 1.1)(s["phase"]) for x in p]), 0)
        for i, (p, d, ph, sc) in enumerate(ends):
            rng = np.random.default_rng(7000 + i)
            size = 1.95 * sc * rng.uniform(0.88, 1.12)
            for j in range(3):
                dd = norm(d + rng.normal(0, 0.38, 3) + [0, 0, -0.05])
                roll = [0.0, 1.0, -1.0][j] + rng.normal(0, 0.2)
                if lod == 1 and j == 2:
                    continue
                up = rot(np.array([[0, 0, 1.0]]), dd, roll)[0]
                c0, c1 = info(p, 0.25, 0.80)(ph), info(p + dd * size, 1.0)(ph)
                card(b, p - dd * 0.42 * size, dd, up, size, size * [1, 1.1][lod], SPRAY[(i + j) % 3], [2, 1][lod], c0, c1,
                     bend=rng.uniform(0.25, 0.6), fold=0.22, centre=centre, mat=1, halves=lod == 0, normal_mix=0.75)
    else:
        for i, (p, d, ph, ln) in enumerate(boughs):
            rng = np.random.default_rng(9000 + i)
            size = 2.1 + 0.45 * ln
            for j in range(2 if i % 3 == 0 else 1):
                roll = [0.45, 1.5][j] * (1 if i % 2 else -1)
                d = norm(d + rng.normal(0, 0.22, 3))
                up = rot(np.array([[0, 0, 1.0]]), d, roll)[0]
                card(b, p - d * 0.35, d, up, size, size * [1, 0.9][j], BOUGH, 1, info(p, 0.25, 0.85)(ph),
                     info(p + d * size, 1.0, 0.95)(ph), fold=0.2, centre=centre, mat=1, halves=j == 0, normal_mix=0.8)
    return b.object(f"Dicroidium_LOD{lod}", mats)


def collider():
    b = Builder()
    tube(b, [[0, 0, 0], trunk_point(5.0)], [0.46, 0.36], 8, (0, 1), [0, 1], np.zeros(4))
    return b.object("Trunk-convcolonly", [])


def bare(n=1024):
    """The same sprays after leaf fall, for the dark polar winter. Same layout as the leafy texture."""
    from treekit import atlas, no_leaves, spray, bough
    atlas("dicroidium_bare", [spray(i, no_leaves, shoots=11) for i in (46, 47, 48)], bough(49, no_leaves), n=n)


if __name__ == "__main__":
    reset()
    ba, bn = bark()
    fa, fn = foliage()
    bare()
    reset()
    mats = [pbr_material("DicroidiumBark", ba, bn, rough=0.9),
            pbr_material("DicroidiumFoliage", fa, fn, cutout=True, rough=0.72)]
    export([build(i, mats) for i in range(3)] + [collider()], "tri_dicroidium")
