"""Laurozamites powellii (bennettitalean) as a forking shrub with rosettes at the forks and tips."""
from common import *

SEED = 5
LEAVES = [(i * 0.1875, 0.5, (i + 1) * 0.1875, 1.0) for i in range(4)]   # 4 strips, 384 x 1024 px
ROSETTE = (0.0, 0.0, 0.5, 0.5)
CONE = (0.5, 0.0, 0.75, 0.5)
BARK = (0.76, 0.99)              # tiles in V


def quad_strip(vs, fs, cs, k, left, right, cl):
    n = len(left)
    vs.append(np.vstack([left, right]))
    fs.append(np.array([t for i in range(n - 1) for t in ((i, n + i, n + i + 1), (i, n + i + 1, i + 1))]) + k)
    cs.append(cl)
    return k + 2 * n


def leaf_geometry(seed, L=0.305, W=0.092, dead=False):
    """Stiff midrib, about 17 pairs of parallel-sided leaflets with blunt squared tips."""
    rng = np.random.default_rng(seed)
    vs, fs, cs, k = [], [], [], 0
    g_top, g_dark, g_new = hexrgb("#5A7044"), hexrgb("#3E5231"), hexrgb("#8A9A58")
    if dead:
        g_top, g_dark, g_new = hexrgb("#8A6F47"), hexrgb("#6A5236"), hexrgb("#9C8358")
    mid = lambda y: np.array([0.012 * math.sin(y / L * 2.2 + seed) * y / L, y, 0.0])
    pairs = 17
    for i in range(pairs):
        f = i / (pairs - 1)
        y = 0.052 + (L - 0.066) * f
        ln = (W / 2) * np.interp(f, [0, 0.12, 0.45, 0.8, 1], [0.55, 0.85, 1.0, 0.82, 0.42])
        w = 0.0054
        for sg in (-1, 1):
            ang = math.radians(np.interp(f, [0, 1], [80, 52]) + rng.normal(0, 2.5))
            d = np.array([sg * math.sin(ang), math.cos(ang), 0.0])
            s = np.array([-d[1], d[0], 0]) * sg
            q = np.array([0, 0.12, 0.35, 0.65, 0.88, 0.97, 1.0])
            wid = w * np.array([0.72, 0.98, 1.0, 1.0, 0.98, 0.84, 0.5])       # blunt, squared
            arch = 0.010 * np.sin(q * math.pi * 0.85) - 0.006 * q
            root = mid(y) + [0, 0, 0.001 * (i % 2) + 0.0006 * i / pairs]
            c = root + np.outer(q * ln, d) + np.outer(arch, [0, 0, 1])
            tone = np.clip(rng.random() * 0.75 + 0.1, 0, 1)
            base = g_dark * (1 - tone) + g_top * tone
            # Five strips across give parallel veins
            for a in range(6):
                x0, x1 = -1 + a / 3, -1 + (a + 1) / 3
                zc = lambda x: np.outer(0.0016 * (1 - x * x) * np.ones(len(q)), [0, 0, 1])
                v = 0.86 if a % 2 else 1.08
                col = np.stack([np.clip(base * v * (0.80 + 0.28 * qq) * (1 - 0.35 * max(0, qq - 0.93) / 0.07) +
                                        (g_new - base) * 0.25 * f, 0, 1) for qq in q])
                k = quad_strip(vs, fs, cs, k, c + np.outer(wid * x0, s) + zc(x0), c + np.outer(wid * x1, s) + zc(x1),
                               np.vstack([col, col]))
    # Midrib and petiole
    ys = np.linspace(0, L - 0.012, 14)
    c = np.array([mid(y) for y in ys])
    r = np.interp(ys, [0, L], [0.0042, 0.0014])
    rib = hexrgb("#8B8A57") if not dead else hexrgb("#7A5F3C")
    for x0, x1, m in ((-1, 0, 0.9), (0, 1, 1.1)):
        z0, z1 = (0.003, 0.008) if x0 < 0 else (0.008, 0.003)
        k = quad_strip(vs, fs, cs, k, c + np.outer(r * x0, [1, 0, 0]) + [0, 0, z0],
                       c + np.outer(r * x1, [1, 0, 0]) + [0, 0, z1], np.tile(rib * m, (28, 1)))
    return np.concatenate(vs), np.concatenate(fs), np.concatenate(cs)


def rosette_geometry():
    """A whole leafy shoot from above, for the far detail level."""
    V, F, C, k = [], [], [], 0
    rng = np.random.default_rng(4)
    for ring, (n, tilt) in enumerate(((11, 14), (9, 34), (6, 62))):
        for i in range(n):
            v, f, c = leaf_geometry(50 + i % 5)
            v = v * rng.uniform(0.92, 1.1)
            a = (i + 0.5 * ring) / n * 2 * math.pi + rng.normal(0, 0.1)
            t = math.radians(tilt + rng.normal(0, 5))
            v = np.stack([v[:, 0], v[:, 1] * math.cos(t) - v[:, 2] * math.sin(t),
                          v[:, 1] * math.sin(t) + v[:, 2] * math.cos(t)], 1)
            v = np.stack([v[:, 0] * math.cos(a) - v[:, 1] * math.sin(a),
                          v[:, 0] * math.sin(a) + v[:, 1] * math.cos(a), v[:, 2] + ring * 0.02], 1)
            v[:, 1] += 0.36
            V.append(v), F.append(f + k), C.append(c * (0.82 + 0.12 * ring))
            k += len(v)
    return np.concatenate(V), np.concatenate(F), np.concatenate(C)


def cone_geometry():
    """Small ovoid cone wrapped in narrow bracts."""
    vs, fs, cs, k = [], [], [], 0
    rng = np.random.default_rng(8)
    a0, a1 = hexrgb("#6B5A36"), hexrgb("#A08350")
    for i in range(80):
        f = i / 79
        x = rng.uniform(-1, 1)
        y0 = 0.004 + 0.052 * f
        rr = 0.018 * math.sin(math.pi * min(0.18 + 0.75 * y0 / 0.075, 1))
        z = math.sqrt(max(0, 1 - x * x)) * rr + 0.004 * (1 - f)
        q = np.linspace(0, 1, 5)
        c = np.stack([x * rr * (1 + 0.25 * q * (1 - f)), y0 + 0.024 * q, z + 0.004 * np.sin(q * 2)], 1)
        w = 0.0026 * np.array([0.8, 1, 0.9, 0.6, 0.1])
        col = np.stack([a0 * (1 - qq) + a1 * qq for qq in q]) * rng.uniform(0.8, 1.1)
        k = quad_strip(vs, fs, cs, k, c - np.outer(w, [1, 0, 0]), c + np.outer(w, [1, 0, 0]), np.vstack([col, col]))
    return np.concatenate(vs), np.concatenate(fs), np.concatenate(cs)


def textures(n=2048):
    rgb, al, nm = np.zeros((n, n, 3)), np.zeros((n, n)), np.full((n, n, 3), (0.5, 0.5, 1.0))
    q = n // 2

    def put(geo, wh, res, x, y, name):
        a, nn = bake_card(*geo, wh, res, name)
        sl = np.s_[y:y + res[1], x:x + res[0]]
        rgb[sl], al[sl], nm[sl] = a[..., :3], a[..., 3], nn[..., :3]
    for i in range(4):
        put(leaf_geometry(20 + i, dead=i == 3), (0.12, 0.32), (384, q), i * 384, 0, f"leaf{i}")
    put(rosette_geometry(), (0.72, 0.72), (q, q), 0, q, "rosette")
    put(cone_geometry(), (0.0425, 0.085), (512, q), q, q, "cone")
    rgb, nm = dilate(mute(rgb), al), soften(dilate(nm, al), 0.8)
    # Bark column: rows of elongated rectangular leaf-base scars, tileable in V
    w = n // 4
    u, v = np.meshgrid((np.arange(w) + .5) / w, (n - .5 - np.arange(n)) / n)
    wob = tile_noise((n, w), (12, 4), 15, 3) - 0.5
    rowf = v * 34 + wob * 1.5
    row = np.floor(rowf).astype(int)
    jit = np.random.default_rng(2).uniform(-0.35, 0.35, 64)
    x = (u * 6 + 0.5 * (row % 2) + jit[row % 34] + wob * 0.9) % 1 - 0.5
    y = rowf % 1 - 0.5
    noise = tile_noise((n, w), (32, 8), 14)
    d = np.hypot(x / 0.47, y / 0.46) ** 1.5 + 0.7 * (noise - 0.5)
    plate = np.clip((1.0 - d) / 0.45, 0, 1)
    scar = 0.7 * np.clip((0.42 - np.hypot(x / 0.75, (y - 0.12) / 0.38)) / 0.25, 0, 1)
    c = hexrgb("#4A3D31") * (1 - plate[..., None]) + hexrgb("#7A6855") * plate[..., None]
    c = c * (1 - 0.45 * scar[..., None]) * (0.8 + 0.4 * noise[..., None])
    h = plate * (1.4 + 0.9 * (0.5 - y)) - 0.7 * scar + 0.5 * noise
    rgb[:, -w:], al[:, -w:] = c, 1.0
    nm[:, -w:] = height_to_normal(ndimage.gaussian_filter(h, 1.2, mode="wrap"), 4.0)
    return save(np.dstack([rgb, al]), "shrub_albedo.png"), save(nm, "shrub_normal.png")


def plan():
    """Forking skeleton. A cone ends each shoot and side shoots take over, so stems fork again and again."""
    rng = np.random.default_rng(SEED)
    segs, heads = [], []
    lens = [0.35, 0.285, 0.235, 0.185]

    def grow(p, d, level, r, phase):
        L = lens[level] * rng.uniform(0.85, 1.2)
        q = np.linspace(0, 1, 4)
        side = norm(np.cross(d, [0, 0, 1]) + 1e-6)
        path = p + np.outer(q * L, d) + np.outer(np.sin(q * math.pi) * L * 0.05, side) + np.outer(0.10 * q ** 2 * L, [0, 0, 1])
        r1 = r * 0.80
        segs.append((path, r, r1, level, phase))
        e, ed = path[-1], norm(path[-1] - path[-2])
        if level == 3:
            heads.append(dict(p=e, d=ed, n=13, size=1.0, tip=True, phase=phase, cone=rng.random() < 0.3))
            return
        if level >= 1:
            heads.append(dict(p=e, d=ed, n=7, size=0.92, tip=False, phase=phase, cone=rng.random() < 0.5))
        n = 3 if (level == 1 and rng.random() < 0.45) else 2
        spin = rng.random() * 6.28
        half = math.radians(rng.uniform(50, 78) / 2)
        s, u = frame(ed)
        for i in range(n):
            a = spin + i * 2 * math.pi / n
            nd = norm(ed * math.cos(half) + (s * math.cos(a) + u * math.sin(a)) * math.sin(half))
            nd[2] = max(nd[2], 0.12)
            grow(e, norm(nd), level + 1, r1, (phase + rng.uniform(-0.1, 0.1)) % 1)
    for i in range(4):
        a = i * 1.571 + rng.normal(0, 0.25)
        tilt = math.radians(rng.uniform(28, 44))
        d = np.array([math.cos(a) * math.sin(tilt), math.sin(a) * math.sin(tilt), math.cos(tilt)])
        grow(np.array([math.cos(a) * 0.07, math.sin(a) * 0.07, -0.03]), d, 0, 0.028, rng.random())
    return segs, heads


def build(lod, mat):
    b = Builder()
    segs, heads = plan()
    top = max(h["p"][2] for h in heads)
    centre = np.array([0, 0, 0.25])

    def info(p, flut):
        t = np.clip(p[2] / 1.2, 0, 1)
        r = np.linalg.norm(p - [0, 0, 0.1])
        return np.array([0.30 * t ** 1.4 + 0.12 * flut, 0, flut, np.clip(0.18 + 0.76 * r, 0.3, 1)])
    for path, r0, r1, level, ph in segs:
        if lod == 2 and level > 0:
            continue
        pts = path if lod == 0 else path[[0, -1]]
        c = np.stack([info(p, 0) for p in pts])
        c[:, 1] = ph
        c[:, 3] = np.clip(c[:, 3], 0.55, 1)      # keep the scarred bark readable
        tube(b, pts, np.linspace(r0, r1, len(pts)), [6, 3, 3][lod], BARK,
             np.linspace(0, 1, len(pts)) * np.linalg.norm(path[-1] - path[0]) * 1.7, c)
    for hi, h in enumerate(heads):
        rng = np.random.default_rng(1000 + hi)
        p, d = h["p"], h["d"]
        s, u = frame(d)
        if lod == 2:
            if h["tip"] or hi % 2 == 0:       # one tilted rosette disc per head
                up = norm(d + [0, 0, 0.8])
                fwd = norm(np.cross(up, [math.cos(hi * 2.4), math.sin(hi * 2.4), 0]))
                w = 0.58 * h["size"]
                c = info(p, 0.5)
                c[3] = min(1.0, c[3] * 0.95)
                c[1] = h["phase"]
                card(b, p - fwd * w / 2 + up * 0.09, fwd, up, w, w, ROSETTE, 1, c, c, fold=-0.28,
                     centre=centre, normal_mix=0.8)
                if h["tip"]:                    # upright leaves keep the height and the ragged top
                    for j in range(3):
                        a = hi * 1.3 + j * 2.094
                        dd = norm(d + (s * math.cos(a) + u * math.sin(a)) * 0.45 + [0, 0, 0.35])
                        c1 = info(p + dd * 0.3, 0.8)
                        c1[1] = h["phase"]
                        card(b, p, dd, norm(d + rng.normal(0, 0.4, 3)), 0.32, 0.155, LEAVES[(hi + j) % 3], 1, c, c1,
                             centre=centre, normal_mix=0.45, halves=False)
            continue
        n = h["n"] if lod == 0 else (8 if h["tip"] else 4)
        for i in range(n):
            a = i * 2.39996 + rng.random() * 0.5
            out = s * math.cos(a) + u * math.sin(a)
            old = i / max(n - 1, 1)            # older leaves sit wider
            ang = math.radians((12 + 60 * old if h["tip"] else 48 + 32 * old) + rng.normal(0, 5))
            dd = norm(d * math.cos(ang) + out * math.sin(ang))
            if dd[2] < -0.25:
                dd = norm(dd * [1, 1, 0.2])
            L = 0.30 * h["size"] * rng.uniform(0.86, 1.12)
            W = L * 0.375 * (1.0 if lod == 0 else 1.25)
            base = p + d * 0.02 * (1 - old) - d * 0.03 * old
            up = norm(d * 1.0 + [0, 0, 0.5] - out * 0.15)
            c0, c1 = info(base, 0.05), info(base + dd * L, 1.0)
            c0[1] = c1[1] = h["phase"]
            c0[3] *= 0.62
            dead = (not h["tip"]) and old > 0.9 and hi % 3 == 0
            rect = LEAVES[3] if dead else LEAVES[(i + hi) % 3]
            card(b, base, dd, up, L, W, rect, 2 if lod == 0 else 1, c0, c1,
                 bend=rng.uniform(0.12, 0.42), fold=0.28 if lod == 0 else 0, centre=centre, normal_mix=0.45,
                 halves=lod == 0)
        if h["cone"] and lod == 0:
            c = info(p, 0.1)
            c[1] = h["phase"]
            for j in range(3):
                up = rot(np.array([s]), d, j * math.pi / 3)[0]
                card(b, p, d, up, 0.084, 0.042, CONE, 1, c, c, halves=False)
    return b.object(f"Shrub_LOD{lod}", [mat])


if __name__ == "__main__":
    reset()
    a, n = textures()
    reset()
    m = pbr_material("Shrub", a, n, cutout=True, rough=0.62)
    export([build(i, m) for i in range(3)], "tri_shrub")
