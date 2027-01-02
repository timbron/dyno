"""Umbrella fern (Dictyophyllum / Clathropteris): a forked stalk carries a wheel of toothed blades."""
from treekit import *

SEED, W = 19, 1.10
WHEEL = [(0.0, 0.5, 0.5, 1.0), (0.5, 0.5, 1.0, 1.0), (0.0, 0.0, 0.5, 0.5)]      # two green, one yellowing
STALK = (0.76, 0.99)


def wheel(seed, old=False):
    """The stalk forks into two curved arms; each bears about seven blades joined near the base."""
    hi = Leafy(seed)
    rng = hi.rng
    lo, hc, tip = hexrgb("#3C5C36"), hexrgb("#68874A"), hexrgb("#9AAA5C")
    if old:
        lo, hc, tip = hexrgb("#5F6638"), hexrgb("#86874A"), hexrgb("#8A7145")
    n = 15
    for i in range(n):
        t = i / (n - 1)
        a = math.radians(-163 + 326 * t) + rng.normal(0, 0.03)
        arm = 0.07 * np.array([math.sin(a * 0.6), 0.35 + 0.3 * math.cos(a), 0])
        L = (0.515 - 0.17 * abs(2 * t - 1) ** 2.2) * rng.uniform(0.94, 1.04)
        d, k = flat_dir(a), 45
        side, q = np.array([d[1], -d[0], 0]), np.linspace(0, 1, k)
        bow = np.outer(np.sin(q * 3) * 0.018 * rng.normal(0, 1), side)
        pts = arm + np.outer(q * (L - 0.05), d) + bow + [0, 0, 0.004 * (i % 2)] + np.outer(0.03 * np.sin(q * 2.6), [0, 0, 1])
        teeth = 1 - 0.20 * ((q * 15) % 1.0) * (q > 0.18)
        w = np.interp(q, [0, .15, .45, .75, .93, 1], [0.030, 0.034, 0.052, 0.044, 0.018, 0.002]) * teeth
        vein = 0.90 + 0.16 * (np.arange(k) % 3 == 1)
        tone = rng.uniform(0.25, 0.8)
        col = (lo * (1 - tone) + hc * tone) * np.linspace(0.78, 1.05, k)[:, None] * vein[:, None]
        edge = np.clip((q - 0.7) / 0.3, 0, 1)[:, None] * (0.9 if old else 0.30)
        hi.ribbon(pts, side, w, col * (1 - edge) + tip * edge, ridge=0.006, mid=0.95)
        hi.ribbon(pts[:-3] + [0, 0, 0.008], side, 0.0030 * (1.15 - q[:-3]), np.tile(hexrgb("#A9AE6C"), (k - 3, 1)), 0.001)
    ang = np.linspace(-2.9, 2.9, 40)                       # web that joins the blade bases
    rim = np.stack([np.sin(ang) * 0.155, np.cos(ang) * 0.155 + 0.025, np.full(40, -0.002)], 1)
    v = np.vstack([rim, [[0, 0.03, -0.002]]])
    hi.put(v, [(i, i + 1, 40) for i in range(39)], np.vstack([np.tile((lo + hc) * 0.46, (40, 1)), lo[None] * 0.8]))
    v, f, c = hi.arrays()
    v[:, 1] += W / 2 - 0.01
    return v, f, c


def textures(n=2048):
    q = n // 2
    rgb, al, nm = np.zeros((n, n, 3)), np.zeros((n, n)), np.full((n, n, 3), (0.5, 0.5, 1.0))
    for i, (x, y) in enumerate(((0, 0), (q, 0), (0, q))):
        a, nn = bake_card(*wheel(91 + i, old=i == 2), (W, W), (q, q), f"wheel{i}")
        sl = np.s_[y:y + q, x:x + q]
        rgb[sl], al[sl], nm[sl] = a[..., :3], a[..., 3], nn[..., :3]
    w = n // 4
    fib = tile_noise((n, w), (8, 32), 3, 3)[..., None]
    c = hexrgb("#4C3F2B") * (1 - fib) + hexrgb("#7E7A48") * fib
    rgb[q:, -w:], al[q:, -w:] = c[q:], 1.0
    print("wheel coverage", round(float((al[:q, :q] > .4).mean()), 2))
    return finish("umbrella_fern", rgb, al, nm, 0.8)


def build(lod, mat):
    b, rng = Builder(), np.random.default_rng(SEED)
    for i in range([15, 13, 10][lod]):
        a, r = i * 2.39996, 0.29 * math.sqrt(i)
        foot = np.array([math.cos(a) * r, math.sin(a) * r, 0])
        h, ph = rng.uniform(0.40, 1.40) * (1 - 0.16 * r), rng.random()
        out = np.array([math.cos(a + rng.normal(0, .6)), math.sin(a + rng.normal(0, .6)), 0])
        lean, size, spin = rng.uniform(0.10, 0.34), rng.uniform(0.85, 1.25) * [1, 1, 1.15][lod], rng.random() * 6.28
        rect = WHEEL[2] if i == 11 else WHEEL[i % 2]
        top = foot + out * h * lean + [0, 0, h]
        n = norm(np.array([0, 0, 1.0]) + out * rng.uniform(0.15, 0.55))
        dark = np.clip(0.55 + 0.33 * h, 0, 1)
        sway = 0.10 + 0.12 * h
        if lod < 2:
            q = np.linspace(0, 1, [5, 3][lod])
            path = foot + np.outer(q ** 1.5 * h * lean, out) + np.outer(q * h, [0, 0, 1]) - [0, 0, 0.02]
            tube(b, path, 0.017 * size * (1 - 0.35 * q), [5, 3][lod], STALK, 0.02 + q * 0.4,
                 np.stack([np.array([sway * x ** 1.5, ph, 0.1, 0.4 + 0.5 * x]) for x in q]))
        u = norm(np.cross(n, [math.cos(spin), math.sin(spin), 0]))
        v = np.cross(n, u)
        sec, rings = [(14, [0.5, 1.0]), (8, [1.0]), (4, [1.0])][lod]
        R, drop = W / 2 * size, rng.uniform(0.16, 0.34)
        V, N, UV, C, T = [top], [n], [(0.5, 0.5)], [[sway, ph, 0.2, dark * 0.75]], []
        for ri, rr in enumerate(rings):
            for s in range(sec):
                t = 2 * math.pi * (s + (0.5 if lod == 2 else 0)) / sec
                e = np.array([math.cos(t), math.sin(t)])
                m = rr / max(abs(e)) if lod == 2 else rr / math.cos(math.pi / sec) * (1.0 if lod == 0 else 1.0)
                x, y = np.clip(e * m, -1, 1)
                rad = math.hypot(x, y)
                sag = drop * (0.3 * rad + 0.7 * rad ** 2) * (1 + 0.25 * math.sin(3 * t + ph * 6))
                V.append(top + (u * x + v * y) * R - n * sag * R)
                N.append(norm(n + (u * x + v * y) * 0.7))
                UV.append((0.5 + x / 2, 0.5 + y / 2))
                C.append([sway + 0.05 * rad, (ph + 0.1 * s) % 1, 0.4 + 0.6 * rad, dark])
            for s in range(sec):
                s2 = (s + 1) % sec
                if ri == 0:
                    T.append((0, 1 + s, 1 + s2))
                else:
                    o, p = 1 + (ri - 1) * sec, 1 + ri * sec
                    T += [(o + s, p + s, p + s2), (o + s, p + s2, o + s2)]
        UV = np.array(UV) * [rect[2] - rect[0], rect[3] - rect[1]] + [rect[0], rect[1]]
        b.add(V, N, UV, C, T)
    return b.object(f"UmbrellaFern_LOD{lod}", [mat])


if __name__ == "__main__":
    reset()
    a, n = textures()
    reset()
    m = pbr_material("UmbrellaFern", a, n, cutout=True, rough=0.6)
    export([build(i, m) for i in range(3)], "tri_umbrella_fern")
