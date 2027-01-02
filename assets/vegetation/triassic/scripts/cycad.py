"""Cycad or bennettite with comb leaves (Pterophyllum, Ctenis), and a broad-leaved plant
(Anthrophyopsis) that shares its texture."""
from treekit import *

COMB = [(0.0, 0.5, 0.25, 1.0), (0.25, 0.5, 0.5, 1.0)]
BROAD, DEAD = [(0.5, 0.5, 0.75, 1.0)], (0.75, 0.5, 1.0, 1.0)
TOPS, TOPS_BROAD, TRUNK = (0.0, 0.0, 0.5, 0.5), (0.5, 0.0, 0.75, 0.25), (0.76, 0.99)
CW, CL = 0.46, 0.92


def comb(seed, dead=False, L=0.90):
    """Stiff midrib with strap leaflets set square to it, blunt at the tip."""
    hi = Leafy(seed)
    rng = hi.rng
    lo, hc = (hexrgb("#6B5230"), hexrgb("#9A7B48")) if dead else (hexrgb("#33532F"), hexrgb("#66834A"))
    n = 33
    for i in range(n):
        f = i / (n - 1)
        y = 0.11 + (L - 0.15) * f
        ln = 0.215 * np.interp(f, [0, .12, .45, .8, 1], [0.45, 0.8, 1.0, 0.78, 0.30])
        for sg in (-1, 1):
            if dead and rng.random() < 0.2:
                continue
            a = math.radians(np.interp(f, [0, .6, 1], [88, 70, 34]) + rng.normal(0, 2.5))
            d, q = np.array([sg * math.sin(a), math.cos(a), 0.12]), np.linspace(0, 1, 7)
            s = norm(np.cross(d, [0, 0, 1.0]) + [0, 0, 0.35 * sg])
            tone = rng.uniform(0.1, 0.9)
            pts = np.array([0, y, 0.002 * (i % 2)]) + np.outer(q * ln, d) - np.outer(q ** 2 * 0.02, [0, 0, 1])
            hi.ribbon(pts, s, 0.0096 * np.array([0.9, 1, 1, 1, 0.95, 0.85, 0.45]),
                      np.outer(np.linspace(0.74, 1.12, 7), lo * (1 - tone) + hc * tone), ridge=0.002, mid=0.86)
    ys = np.linspace(0, L - 0.02, 12)
    rib = hexrgb("#8F8A50") if not dead else hexrgb("#76592F")
    hi.ribbon(np.stack([0 * ys, ys, 0 * ys + 0.007], 1), [1.0, 0, 0], np.interp(ys, [0, L], [0.011, 0.003]), np.tile(rib, (12, 1)))
    return hi.arrays()


def broad(seed, L=0.62):
    """Banana-like blade with a strong midrib, arching side veins and a few splits at the edge."""
    hi = Leafy(seed)
    rng = hi.rng
    lo, hc = hexrgb("#3E6134"), hexrgb("#7C9450")
    n = 64
    q = np.linspace(0, 1, n)
    half = 0.135 * np.interp(q, [0, .06, .3, .62, .88, 1], [0.05, 0.5, 0.95, 1.0, 0.62, 0.02])
    cuts = {sg: rng.choice(np.arange(12, 56), 5, replace=False) for sg in (-1, 1)}
    for sg in (-1, 1):
        for i in range(n - 1):
            if i in cuts[sg]:
                inner = 0.45
            else:
                inner = 1.0
            y0, y1 = 0.05 + q[i] * L, 0.05 + q[i + 1] * L
            k = np.linspace(0, 1, 6) * inner
            col = np.outer(np.linspace(0.84, 1.06, 6), (lo + hc) / 2 + (hc - lo) * 0.3 * rng.normal(0, 0.5)) * (1.12 if i % 4 == 0 else 0.97)
            lift = 0.05 * np.sin(k * 2.2)
            a = np.stack([sg * k * half[i], y0 + k * 0.045, lift], 1)
            b = np.stack([sg * k * half[i + 1], y1 + k * 0.045, lift], 1)
            hi.put(np.vstack([a, b]), [t for j in range(5) for t in ((j, j + 1, j + 7), (j, j + 7, j + 6))],
                   np.clip(np.vstack([col, col]), 0, 1))
    ys = np.linspace(-0.05, L + 0.02, 12) + 0.05
    hi.ribbon(np.stack([0 * ys, ys, 0 * ys + 0.006], 1), [1.0, 0, 0], np.interp(ys, [0, L], [0.010, 0.002]),
              np.tile(hexrgb("#A7A765"), (12, 1)))
    return hi.arrays()


def crown_top(leaf, count, size, off):
    """A whole crown seen from above, for the far level."""
    V, F, C, k = [], [], [], 0
    rng = np.random.default_rng(5)
    for i in range(count):
        v, f, c = leaf(200 + i % 3)
        a, t = i * 2.39996 + rng.normal(0, .1), math.radians(12 + 46 * (i / count) ** 1.4)
        y, z = v[:, 1] * math.cos(t) - v[:, 2] * math.sin(t), v[:, 1] * math.sin(t) + v[:, 2] * math.cos(t) + i * 0.012
        V.append(np.stack([v[:, 0] * math.cos(a) - y * math.sin(a), v[:, 0] * math.sin(a) + y * math.cos(a) + off, z], 1))
        F.append(f + k), C.append(c * (0.75 + 0.3 * i / count))
        k += len(v)
    v = np.concatenate(V)
    return v, np.concatenate(F), np.clip(np.concatenate(C), 0, 1)


def textures(n=2048):
    q, e = n // 2, n // 4
    rgb, al, nm = np.zeros((n, n, 3)), np.zeros((n, n)), np.full((n, n, 3), (0.5, 0.5, 1.0))
    jobs = [(comb(101), (CW, CL), (e, q), 0, 0), (comb(102), (CW, CL), (e, q), e, 0), (broad(103), (0.36, 0.72), (e, q), q, 0),
            (comb(104, True), (CW, CL), (e, q), q + e, 0), (crown_top(comb, 19, 1.9, 0.93), (1.86, 1.86), (q, q), 0, q),
            (crown_top(broad, 11, 1.4, 0.70), (1.40, 1.40), (e, e), q, q + e)]
    for i, (geo, wh, res, x, y) in enumerate(jobs):
        a, nn = bake_card(*geo, wh, res, f"cycad{i}")
        sl = np.s_[y:y + res[1], x:x + res[0]]
        rgb[sl], al[sl], nm[sl] = a[..., :3], a[..., 3], nn[..., :3]
    u, v = np.meshgrid((np.arange(e) + .5) / e, np.arange(n) / n)      # trunk: spiral of leaf-base stubs
    r = v * 56
    x, y = (u * 9 + 0.5 * (np.floor(r) % 2)) % 1 - 0.5, r % 1 - 0.5
    grain = tile_noise((n, e), (32, 16), 8)
    plate = np.clip((0.92 - np.abs(x) * 1.5 - np.abs(y) * 1.2 + 0.5 * (grain - 0.5)) * 2.2, 0, 1)
    c = hexrgb("#33291F") * (1 - plate[..., None]) + hexrgb("#7D6A50") * plate[..., None]
    rgb[q:, -e:], al[q:, -e:] = (c * (0.75 + 0.5 * grain[..., None]))[q:], 1.0
    nm[q:, -e:] = height_to_normal(ndimage.gaussian_filter(plate * 1.5 + 0.4 * grain, 1.2), 4.0)[q:]
    return finish("cycad", rgb, al, nm, 0.8)


def build(lod, mat):
    """Short trunk, now and then a smaller offset beside it, and a full crown of stiff leaves."""
    b = Builder()
    for ti, (px, py, h, s, count) in enumerate(((0, 0, 1.25, 1.12, 26), (0.62, 0.35, 0.45, 0.78, 16))):
        rng = np.random.default_rng(60 + ti)
        foot, ph = np.array([px, py, 0.0]), rng.random()
        q = np.linspace(0, 1, [6, 3, 2][lod])
        path = foot + np.outer(q * (h + 0.08) - 0.08, [0, 0, 1]) + np.outer(np.sin(q * 2) * 0.06, [1, 0.5, 0])
        tube(b, path, 0.155 * s * (1 - 0.12 * q + 0.10 * np.sin(q * 9)), [10, 6, 3][lod], TRUNK, 0.01 + q * 0.42 * min(h, 1),
             np.stack([np.array([0.06 * x, ph, 0, 0.55 + 0.25 * x]) for x in q]), cap=lod == 0)
        top = path[-1]
        centre = top - [0, 0, 0.3]
        if lod == 2:
            w = 1.72 * s
            c = np.array([0.12, ph, 0.4, 0.95])
            a = 0.7 + ti
            fwd = np.array([math.cos(a), math.sin(a), 0])
            card(b, top - fwd * w / 2 + [0, 0, 0.14], fwd, [0, 0, 1.0], w, w, TOPS, 2, c, c, bend=0.0, fold=-0.22, centre=centre,
                 normal_mix=0.5)
            for j in range(4):
                an = a + j * 1.571
                d = norm([math.cos(an) * 0.62, math.sin(an) * 0.62, 0.78])
                card(b, top, d, [0, 0, 1.0], 0.95 * s, 0.56 * s, COMB[j % 2], 1, c * [1, 1, 1, .6], c, centre=centre, halves=False)
            continue
        n = count if lod == 0 else int(count * 0.62)
        for i in range(n):
            f = i / (n - 1)
            a = i * 2.39996 + rng.normal(0, 0.12)
            out = np.array([math.cos(a), math.sin(a), 0])
            dead = f < 0.10 and h > 1
            el = math.radians(-32 if dead else np.interp(f, [0.1, .5, 1], [6, 34, 78]) + rng.normal(0, 4))
            d = out * math.cos(el) + np.array([0, 0, math.sin(el)])
            L = CL * s * rng.uniform(0.88, 1.08) * np.interp(f, [0, .7, 1], [1, 1, 0.72])
            card(b, top + out * 0.05 * s - [0, 0, 0.08 * (1 - f) * s], d, norm(np.array([0, 0, 1.0]) - out * 0.3), L,
                 L * 0.5 * [1, 1.15][lod], DEAD if dead else COMB[i % 2], [4, 2][lod], [0.06, ph, 0.05, 0.50],
                 [0.20, (ph + .17 * i) % 1, 0.7, 0.75 + 0.25 * f], bend=0.0 if dead else rng.uniform(0.35, 0.85),
                 fold=[0.30, 0][lod], centre=centre, normal_mix=0.35, halves=lod == 0)
    return b.object(f"Cycad_LOD{lod}", [mat])


def build_broad(lod, mat):
    """Two or three stemless rosettes of large entire leaves."""
    b = Builder()
    for ti, (px, py, s, count) in enumerate(((0, 0, 1.25, 12), (0.72, 0.28, 0.95, 9), (-0.22, 0.74, 0.80, 8))):
        rng = np.random.default_rng(80 + ti)
        foot, ph = np.array([px, py, 0.02]), rng.random()
        centre = foot - [0, 0, 0.2]
        if lod == 2:
            w, c = 1.25 * s, np.array([0.14, ph, 0.5, 0.95])
            fwd = np.array([math.cos(ti), math.sin(ti), 0])
            card(b, foot - fwd * w / 2 + [0, 0, 0.30 * s], fwd, [0, 0, 1.0], w, w, TOPS_BROAD, 1, c, c, fold=-0.25, centre=centre)
        n = [count, int(count * 0.7), 3][lod]
        for i in range(n):
            f = i / max(n - 1, 1)
            a = i * 2.39996 + rng.normal(0, 0.15)
            out = np.array([math.cos(a), math.sin(a), 0])
            el = math.radians(np.interp(f, [0, 1], [30, 74]) + rng.normal(0, 5))
            d = out * math.cos(el) + np.array([0, 0, math.sin(el)])
            L = 0.80 * s * rng.uniform(0.85, 1.12)
            card(b, foot + out * 0.03, d, norm(np.array([0, 0, 1.0]) - out * 0.5 + rng.normal(0, .12, 3)), L, L * 0.5, BROAD[0],
                 [5, 2, 1][lod], [0.03, ph, 0.05, 0.50], [0.28, (ph + .2 * i) % 1, 0.9, 1.0],
                 bend=[1, 1, 0.3][lod] * rng.uniform(0.7, 1.35), fold=[0.25, 0, 0][lod], centre=centre, normal_mix=0.3,
                 halves=lod == 0)
    return b.object(f"Broadleaf_LOD{lod}", [mat])


if __name__ == "__main__":
    reset()
    a, n = textures()
    for fn, file in ((build, "tri_cycad"), (build_broad, "tri_broadleaf")):
        reset()
        m = pbr_material("Cycad", a, n, cutout=True, rough=0.5)
        export([fn(i, m) for i in range(3)], file)
