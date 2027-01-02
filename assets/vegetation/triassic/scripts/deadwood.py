"""Standing dead trunk, fallen log and stump. Two textures: weathered and charred."""
from treekit import *


def textures(n=1024):
    grain = tile_noise((n, n), (4, 96), 1, 4)
    wide, fine = tile_noise((n, n), (3, 14), 2, 4), tile_noise((n, n), (32, 128), 3, 3)
    crack = np.clip((0.40 - wide) * 7, 0, 1) * np.clip((0.62 - grain) * 4, 0, 1)
    c = hexrgb("#6C6053") * (1 - grain[..., None]) + hexrgb("#B3A792") * grain[..., None]
    c = c * (0.8 + 0.35 * fine[..., None]) * (1 - 0.72 * crack[..., None])
    patch = np.clip(tile_noise((n, n), (4, 4), 4, 3) * 4 - 2.5, 0, 1)[..., None]        # bark that still clings
    c = c * (1 - patch) + hexrgb("#4B3E33") * (0.7 + 0.6 * fine[..., None]) * patch
    save(c, "deadwood_albedo.png")
    save(height_to_normal(ndimage.gaussian_filter(grain * 0.7 - crack * 1.6 + patch[..., 0], 1.0, mode="wrap"), 5.0), "deadwood_normal.png")
    rng = np.random.default_rng(8)                                                      # char splits into blocks
    pts, yy, xx = rng.random((420, 2)) * n, *np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    best, sec = np.full((n, n), 1e9), np.full((n, n), 1e9)
    for py, px in pts:
        dd = np.hypot(((yy - py + n / 2) % n - n / 2) * 0.62, (xx - px + n / 2) % n - n / 2)
        sec = np.where(dd < best, best, np.minimum(sec, dd))
        best = np.minimum(best, dd)
    block = np.clip((sec - best) / 11, 0, 1)
    ash = np.clip(tile_noise((n, n), (5, 5), 9) * 3 - 1.75, 0, 0.45)[..., None]
    c = hexrgb("#0E0D0C") * (1 - block[..., None]) + hexrgb("#35322F") * (0.7 + 0.6 * fine[..., None]) * block[..., None]
    save(c * (1 - ash) + hexrgb("#8A857D") * ash * (0.6 + 0.6 * block[..., None]), "charred_wood_albedo.png")
    save(height_to_normal(ndimage.gaussian_filter(block + 0.3 * fine, 1.0, mode="wrap"), 5.0), "charred_wood_normal.png")


def broken_end(b, sides, axis, depth, rng):
    """Splinter the last ring of the tube just added and close it with a sunken centre."""
    v, ring = b.v[-1], sides + 1
    teeth = rng.uniform(-0.3, 1.0, sides) * depth
    teeth = np.append(teeth, teeth[0])
    v[-ring:] += np.outer(teeth, axis)
    mid = v[-ring:-1].mean(0) - np.asarray(axis, float) * depth * 0.5
    rim = v[-ring:].copy()
    col = np.tile([*b.c[-1][-1][:3], 0.55], (ring + 1, 1))
    uv = np.vstack([np.stack([np.linspace(0, 1, ring), np.full(ring, 0.2)], 1), [[0.5, 0.0]]])
    b.add(np.vstack([rim, mid]), np.tile(axis, (ring + 1, 1)), uv, col, [(i, i + 1, ring) for i in range(sides)])


def col(h, H):
    return np.array([0.12 * max(h, 0) ** 2 / H ** 2, 0.3, 0, np.interp(h, [0, 0.8], [0.6, 1])])


def snag(lod):
    H, b, rng = 13.0, Builder(), np.random.default_rng(4)
    zs = [[-.3, .15, .6, 1.6, 3.5, 5.5, 7.5, 9.5, 11.5, H], [-.3, .5, 3.5, 7.5, H], [-.3, 5.0, H]][lod]
    point = lambda z: np.array([0.25 * math.sin(z * 0.28), 0.18 * math.sin(z * 0.41 + 1) - 0.15, z])
    rad = lambda z: 0.40 * (1 - 0.62 * max(z, 0) / H) + 0.20 * math.exp(-max(z, 0) / 0.5)
    sides = [12, 7, 4][lod]
    tube(b, [point(z) for z in zs], [rad(z) for z in zs], sides, (0, 2), np.array(zs) / 1.3, np.array([col(z, H) for z in zs]))
    broken_end(b, sides, np.array([0, 0, 1.0]), 0.75, np.random.default_rng(5))
    for i in range(19):
        z, a = 2.8 + 9.6 * (i / 18) ** 0.9, i * 2.39996 + rng.normal(0, .3)
        L = rng.uniform(0.35, 2.1) * (1 - 0.35 * z / H)
        d, kink = np.array([math.cos(a), math.sin(a), rng.uniform(0.0, 0.5)]), rng.normal(0, .25, 3)
        if lod == 2 and L < 1.1:
            continue
        q = np.linspace(0, 1, [4, 3, 2][lod])
        p = point(z) + np.outer(q * L, d) + np.outer(q ** 2 * L * 0.5, kink) + np.outer(-0.12 * np.sin(q * 3) * L, [0, 0, 1])
        r = (0.030 + 0.030 * L) * (1 - 0.75 * q)
        tube(b, p, r, [6, 4, 3][lod], (0, 0.5), q * L / 1.3, np.array([col(z, H) + [0.02 * x * L, 0, 0, 0] for x in q]), cap=lod == 0)
        if lod == 0 and L > 1.2:
            s = norm(np.cross(d, [0, 0, 1.0])) * (1 if i % 2 else -1)
            m = p[2]
            tube(b, [m, m + (d * .6 + s * .7) * L * .22, m + (d + s) * L * .42], [r[2] * .7, r[2] * .45, .004], 4, (0, .3), [0, .2, .4], col(z, H))
    return b


def log(lod):
    L, b, rng = 8.5, Builder(), np.random.default_rng(14)
    xs = np.linspace(-L / 2, L / 2, [9, 5, 3][lod])
    rad = lambda x: 0.37 - 0.17 * (x + L / 2) / L
    path = np.array([[x, 0.12 * math.sin(x * 0.7), rad(x) * 0.80 + 0.05 * math.sin(x * .9 + 1)] for x in xs])
    sides, c = [12, 7, 4][lod], np.array([0, 0.5, 0, 0.9])
    for flip in (1, -1):                                  # two halves from the middle, so both ends splinter
        half = len(xs) // 2
        pp = path[half:] if flip == 1 else path[:half + 1][::-1]
        tube(b, pp, [rad(p[0]) for p in pp], sides, (0, 2), np.abs(pp[:, 0]) / 1.3, c)
        broken_end(b, sides, np.array([flip * 1.0, 0, 0]), 0.45, rng)
    for i in range([9, 6, 0][lod]):
        x, a = -3.2 + 6.8 * i / 8, rng.uniform(0.15, 2.9)
        d, l = norm([0.45, math.cos(a), abs(math.sin(a)) + 0.1]), rng.uniform(0.25, 1.15)
        p = np.array([x, 0.12 * math.sin(x * .7), rad(x) * .8]) + d * rad(x) * .7
        tube(b, [p, p + d * l * .55, p + (d + [0.25, 0, 0.1]) * l], [.07, .05, .018], [6, 4, 3][lod], (0, .4), [0, .3, .6], c, cap=True)
    return b


def stump(lod):
    H, b = 0.95, Builder()
    zs = [[-.25, 0.0, .12, .3, .55, H], [-.25, .1, .4, H], [-.25, H]][lod]
    rad = [0.36 + 0.34 * math.exp(-max(z, 0) / 0.2) for z in zs]
    sides = [20, 10, 7][lod]
    lobes = lambda i, a: 1 + (0.32 * np.cos(5 * a + .5) + .15 * np.cos(3 * a)) * math.exp(-max(zs[i], 0) / .28) * (lod < 2)
    tube(b, [[0, 0, z] for z in zs], rad, sides, (0, 2), np.array(zs) / 1.3, np.array([col(z, H) * [0, 1, 1, 1] for z in zs]), lobes=lobes)
    broken_end(b, sides, np.array([0, 0, 1.0]), 0.42, np.random.default_rng(6))
    return b


if __name__ == "__main__":
    reset()
    textures()
    for fn, file, name, box in ((snag, "tri_snag", "Snag", ([0, 0, 0], [0, 0, 4.5], .52, .36)),
                                (log, "tri_log", "Log", ([-4.3, 0, .28], [4.3, 0, .2], .36, .22)),
                                (stump, "tri_stump", "Stump", ([0, 0, 0], [0, 0, .9], .5, .38))):
        reset()
        m = pbr_material("Deadwood", *existing("deadwood"), rough=0.95)
        hull = Builder()
        tube(hull, [box[0], box[1]], [box[2], box[3]], 8, (0, 1), [0, 1], np.zeros(4))
        export([fn(i).object(f"{name}_LOD{i}", [m]) for i in range(3)] + [hull.object("Trunk-convcolonly", [])], file)
