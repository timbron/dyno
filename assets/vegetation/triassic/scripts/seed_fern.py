"""Seed-fern shrub (Lepidopteris, Ptilozamites): woody stems with leathery, fern-like leaves."""
from treekit import *

LEAF = [(0.0, 0.5, 0.25, 1.0), (0.25, 0.5, 0.5, 1.0), (0.5, 0.5, 0.75, 1.0)]
BUSH, STEM = (0.0, 0.0, 0.5, 0.5), (0.76, 0.99)
LW, LL = 0.21, 0.42


def leaf(seed):
    """Twice divided, with blunt thick leaflets; small ones also sit on the midrib between branches."""
    hi = Leafy(seed)
    rng = hi.rng
    lo, hc, new = hexrgb("#4A5E3E"), hexrgb("#7D8C58"), hexrgb("#A3A767")
    L, pairs = LL - 0.02, 11
    for i in range(pairs):
        f = i / (pairs - 1)
        y = 0.065 + (L - 0.085) * f ** 0.95
        reach = 0.092 * np.interp(f, [0, .2, .5, .85, 1], [0.6, 1, .9, .45, .15])
        for sg in (-1, 1):
            a = math.radians(np.interp(f, [0, 1], [74, 40]) + rng.normal(0, 4))
            d = np.array([sg * math.sin(a), math.cos(a), 0])
            root, tone = np.array([0, y, 0.001 * (i % 2)]), rng.uniform(0.1, 0.9)
            base = (lo * (1 - tone) + hc * tone) * (1 - 0.25 * f) + new * 0.25 * f
            m = max(int(reach / 0.0105), 2)
            hi.ribbon(root + np.outer([0, 1], d * reach) + [0, 0, 0.003], [-d[1], d[0], 0], [0.0018, 0.0008], np.tile(new * 0.8, (2, 1)))
            for j in range(m + 1):
                q = (j + 0.5) / (m + 0.5)
                p = root + d * reach * min(q, 1)
                for s2 in ((-1, 1) if j < m else (0,)):
                    nrm = np.array([-d[1], d[0], 0]) * s2
                    dd = norm(nrm + d * (0.45 if s2 else 1))
                    ln = 0.0165 * np.interp(q, [0, .3, 1], [0.8, 1, .6]) * np.interp(f, [0, .4, 1], [.9, 1, .6])
                    k = np.linspace(0, 1, 5)
                    hi.ribbon(p + np.outer(k * ln, dd) + np.outer(0.004 * np.sin(k * 2.5), [0, 0, 1]), np.array([-dd[1], dd[0], 0]),
                              0.0052 * np.array([0.8, 1.05, 1.0, 0.75, 0.2]), np.outer([0.7, .95, 1.02, 1.08, 1.12], base * rng.uniform(.9, 1.1)),
                              ridge=0.0025, mid=0.95)
    ys = np.linspace(0, L, 12)
    hi.ribbon(np.stack([0.006 * np.sin(ys * 9), ys, 0 * ys + 0.005], 1), [1.0, 0, 0], np.interp(ys, [0, L], [0.0055, 0.0012]),
              np.tile(hexrgb("#8C7B4E"), (12, 1)) * (0.85 + 0.3 * (np.arange(12) % 2))[:, None])
    return hi.arrays()


def bush():
    """A leafy stem end seen from above, for the far level."""
    V, F, C, k, rng = [], [], [], 0, np.random.default_rng(9)
    for i in range(16):
        v, f, c = leaf(310 + i % 3)
        a, t, s = i * 2.39996, math.radians(8 + 50 * i / 16), 1.0 - 0.02 * i
        y = v[:, 1] * s * math.cos(t)
        V.append(np.stack([v[:, 0] * s * math.cos(a) - y * math.sin(a), v[:, 0] * s * math.sin(a) + y * math.cos(a) + 0.43,
                           v[:, 1] * math.sin(t) + i * 0.01 + v[:, 2]], 1))
        F.append(f + k), C.append(c * (0.72 + 0.35 * i / 16))
        k += len(v)
    return np.concatenate(V), np.concatenate(F), np.clip(np.concatenate(C), 0, 1)


def textures(n=2048):
    q, e = n // 2, n // 4
    rgb, al, nm = np.zeros((n, n, 3)), np.zeros((n, n)), np.full((n, n, 3), (0.5, 0.5, 1.0))
    for i, (geo, wh, res, x, y) in enumerate([(leaf(301 + j), (LW, LL), (e, q), j * e, 0) for j in range(3)] +
                                             [(bush(), (0.86, 0.86), (q, q), 0, q)]):
        a, nn = bake_card(*geo, wh, res, f"seedfern{i}")
        sl = np.s_[y:y + res[1], x:x + res[0]]
        rgb[sl], al[sl], nm[sl] = a[..., :3], a[..., 3], nn[..., :3]
    g = tile_noise((n, e), (48, 12), 6, 4)[..., None]
    rgb[q:, -e:], al[q:, -e:] = (hexrgb("#4B3E31") * (1 - g) + hexrgb("#8D7C66") * g)[q:], 1.0
    nm[q:, -e:] = height_to_normal(g[..., 0] * 3, 2.0)[q:]
    return finish("seed_fern", rgb, al, nm, 0.75)


def build(lod, mat):
    b, rng = Builder(), np.random.default_rng(12)
    centre, tips = np.array([0, 0, 0.35]), []

    def info(p, fl, ph):
        return np.array([0.03 + 0.26 * max(p[2], 0) ** 1.4 + 0.10 * fl, ph, fl, np.clip(0.25 + 0.62 * np.linalg.norm(p - [0, 0, .15]), .35, 1)])

    def stem(p, d, L, r, depth, ph):
        q = np.linspace(0, 1, 4)
        path = p + np.outer(q * L, d) + np.outer(0.12 * q ** 2 * L, [0, 0, 1])
        ks = [0, 1, 2, 3] if lod == 0 else [0, 3]
        if lod < 2 or depth == 1:
            tube(b, path[ks], r * (1 - 0.35 * q[ks]), [6, 3, 3][lod], STEM, q[ks] * L * 0.8, np.array([info(x, 0, ph) for x in path[ks]]))
        e, ed = path[-1], norm(path[-1] - path[-2])
        if depth == 0:
            tips.append((e, ed, ph, 1.0))
            return
        tips.append((e, ed, ph, 0.9))
        for i in range(rng.integers(2, 4)):
            s, u = frame(ed)
            a, h = rng.random() * 6.28, math.radians(rng.uniform(22, 42))
            nd = ed * math.cos(h) + (s * math.cos(a) + u * math.sin(a)) * math.sin(h)
            nd[2] = max(nd[2], 0.25)
            stem(e, norm(nd), L * rng.uniform(0.6, 0.85), r * 0.65, depth - 1, (ph + rng.normal(0, .07)) % 1)
    for i in range(6):
        a, t = i * 1.047 + rng.normal(0, .2), math.radians(rng.uniform(16, 40))
        stem(np.array([math.cos(a) * .08, math.sin(a) * .08, -.03]), np.array([math.cos(a) * math.sin(t), math.sin(a) * math.sin(t), math.cos(t)]),
             rng.uniform(0.42, 0.62), 0.022, 1, rng.random())
    for ti, (p, d, ph, full) in enumerate(tips):
        r2 = np.random.default_rng(500 + ti)
        s, u = frame(d)
        if lod == 2 and full < 1.0:
            continue
        if lod == 2:
            up = norm(d + [0, 0, .7])
            fwd = norm(np.cross(up, [math.cos(ti * 2.4), math.sin(ti * 2.4), 0]))
            w, c = 0.84, info(p, .5, ph)
            card(b, p - fwd * w / 2 + up * 0.08, fwd, up, w, w, BUSH, 1, c, c, fold=-0.25, centre=centre)
            dd = norm(d + [0, 0, .5])
            card(b, p, dd, norm(s + u * r2.normal()), .42, .22, LEAF[ti % 3], 1, c * [1, 1, 1, .7], c, centre=centre, halves=False)
            continue
        n = [10, 6][lod] if full == 1.0 else [7, 4][lod]
        for i in range(n):
            a, old = i * 2.39996 + r2.random() * .4, 1 - i / (n - 1)
            out = s * math.cos(a) + u * math.sin(a)
            h = math.radians((14 if full == 1.0 else 48) + (58 if full == 1.0 else 40) * old + r2.normal(0, 5))
            dd = norm(d * math.cos(h) + out * math.sin(h))
            L, base = LL * r2.uniform(.85, 1.12), p - d * 0.22 * old
            c0, c1 = info(base, .05, ph), info(base + dd * L, 1.0, ph)
            c0[3] *= .65
            card(b, base, dd, norm(d + [0, 0, .5] - out * .2), L, L * .5 * [1, 1.2][lod], LEAF[(i + ti) % 3], [3, 1][lod], c0, c1,
                 bend=r2.uniform(.3, .8), fold=[.22, 0][lod], centre=centre, normal_mix=.45, halves=lod == 0)
    return b.object(f"SeedFern_LOD{lod}", [mat])


if __name__ == "__main__":
    reset()
    a, n = textures()
    reset()
    m = pbr_material("SeedFern", a, n, cutout=True, rough=0.65)
    export([build(i, m) for i in range(3)], "tri_seed_fern")
