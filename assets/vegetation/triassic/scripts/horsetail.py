"""Equisetites arenaceus (giant horsetail) clump. Real stem geometry at every detail level."""
from common import *

SEED = 7
NODES = 8          # nodes per texture tile
LIVE, DEAD, CONE = (0.0, 0.5), (0.5, 0.75), (0.75, 1.0)


def textures(n=2048):
    v = (n - 0.5 - np.arange(n)) / n
    u = (np.arange(n) + 0.5) / n
    U, V = np.meshgrid(u, v)
    f = (V * NODES) % 1.0
    node = np.floor(V * NODES).astype(int)
    rng = np.random.default_rng(SEED)
    fine = tile_noise((n, n), (16, 64), 1)
    streak = tile_noise((n, n), (4, 256), 2, 3)
    blot = tile_noise((n, n), (8, 8), 3)
    rgb = np.zeros((n, n, 3))
    h = np.zeros((n, n))

    def mix(a, b, t):
        return a * (1 - t[..., None]) + b * t[..., None]

    def stem(mask_lo, mask_hi, dead):
        uu = (U - mask_lo) / (mask_hi - mask_lo)
        ribs = 0.5 + 0.5 * np.cos(2 * np.pi * 60 * uu)
        sh = 0.40 + rng.uniform(-0.03, 0.03, NODES)[node % NODES]
        teeth = sh - 0.045 * (1 - ribs) + 0.02 * (fine - 0.5)      # crenulate rim, spines shed
        in_sh = np.clip((teeth - f) / 0.012, 0, 1)
        rim = np.exp(-((f - teeth + 0.035) / 0.035) ** 2) * in_sh
        groove = np.exp(-(np.minimum(f, 1 - f) / 0.022) ** 2)
        below = np.exp(-((f - teeth - 0.03) / 0.05) ** 2) * (1 - in_sh)   # shadow under the flared rim
        if dead:
            c_st, c_sh, c_rim = hexrgb("#97845C"), hexrgb("#80734F"), hexrgb("#4A3E2D")
        else:
            c_st, c_sh, c_rim = hexrgb("#626E45"), hexrgb("#8C8560"), hexrgb("#40362A")
        c = np.tile(c_st, (n, n, 1)) * (0.80 + 0.40 * streak[..., None])
        c = mix(c, hexrgb("#8E9A55") if not dead else hexrgb("#7A7060"), np.clip(blot * 1.6 - 0.75, 0, 0.55))
        s = np.tile(c_sh, (n, n, 1)) * (0.72 + 0.36 * ribs[..., None]) * (0.85 + 0.3 * fine[..., None])
        s = mix(s, c_st * 0.9, np.clip(1 - f / 0.22, 0, 1) * 0.55)
        c = mix(c, s, in_sh)
        c = mix(c, c_rim, np.clip(rim * 0.95, 0, 1))
        c = mix(c, c_rim * 0.8, groove * 0.75)
        c = c * (1 - 0.45 * below[..., None])
        hh = 0.25 * ribs * (1 - in_sh) * 0.35 + in_sh * (1.0 + 1.3 * f / 0.4 + 0.45 * ribs) - 0.9 * groove
        hh = hh + 0.25 * fine
        return c, hh

    for (lo, hi), dead in ((LIVE, False), (DEAD, True)):
        c, hh = stem(lo, hi, dead)
        m = (U >= lo) & (U < hi)
        rgb[m], h[m] = c[m], hh[m]

    # Cone plates: hexagons, tileable vertically
    cu = (U - CONE[0]) / (CONE[1] - CONE[0]) * 10
    cv = V * 40
    row = np.floor(cv).astype(int)
    x = (cu + 0.5 * (row % 2)) % 1 - 0.5
    y = cv % 1 - 0.5
    d = np.maximum(np.abs(x) * 0.95 + np.abs(y) * 0.45, np.abs(y) * 1.02)
    plate = np.clip((0.44 - d) / 0.08, 0, 1)
    c = mix(np.tile(hexrgb("#4B3A24"), (n, n, 1)), hexrgb("#7E6842"), plate)
    c = mix(c, hexrgb("#5A4429"), np.clip((0.2 - d) / 0.1, 0, 1) * 0.6)
    m = U >= CONE[0]
    rgb[m], h[m] = c[m], (plate * 2.2)[m]
    a = save(mute(rgb, 0.68) * 0.88, "horsetail_albedo.png")
    nn = height_to_normal(ndimage.gaussian_filter(h, 1.0, mode="wrap"), 3.2)
    return a, save(nn, "horsetail_normal.png")


def scatter(rng):
    pts = []
    while len(pts) < 46:
        r, a = 1.35 * rng.random() ** 0.62, rng.random() * 6.283
        p = np.array([r * math.cos(a), r * math.sin(a) * 0.85])
        if all(np.linalg.norm(p - q) > 0.15 for q in pts):
            pts.append(p)
    return pts


def plan():
    rng = np.random.default_rng(SEED)
    stems = []
    for i, p in enumerate(scatter(rng)):
        r = np.linalg.norm(p)
        kind = "live"
        height = rng.uniform(2.7, 4.0) * (1 - 0.16 * r)
        rad = rng.uniform(0.030, 0.056)
        if i % 13 == 4:
            kind, height = "dead", rng.uniform(0.7, 1.9)
        elif i % 6 == 5:
            kind, height, rad = "young", rng.uniform(0.45, 1.3), rad * 0.95
        out = np.append(p / max(r, 0.05), 0)
        lean = out * rng.uniform(0.0, 0.07) + np.append(rng.normal(0, 0.035, 2), 0)
        curve = np.append(rng.normal(0, 0.035, 2), 0)
        stems.append(dict(p=np.append(p, 0), h=height, r=rad, kind=kind, lean=lean, curve=curve,
                          phase=rng.random(), v0=rng.integers(0, NODES) / NODES,
                          spin=rng.random() * 6.28, cones=kind == "live" and rng.random() < 0.45))
    return stems


def nodes_at(h, total):
    """Node count from the ground: spacing 17 cm low down, steadily shortening to 4.5 cm at the tip."""
    lo, hi = 0.17, 0.045
    k = (hi - lo) / max(total, 1.0)
    return np.log(np.abs((lo + k * h) / lo)) / k


def build(lod, mat):
    b = Builder()
    sides, segs = [(7, 5), (5, 3), (3, 1)][lod]
    for s in plan():
        if lod == 2 and s["kind"] == "young" and s["h"] < 0.8:
            continue
        H, R = s["h"], s["r"] * (1.12 if lod == 2 else 1.0)
        dome = [(0.0, 1.0), (0.7, 0.72), (1.05, 0.0)] if lod == 0 else [(0, 1.0), (0.95, 0.0)]
        dead = s["kind"] == "dead"
        body = H if dead else H - R * 1.1
        hs = np.linspace(0, body, segs + 1)
        hs[0] = -0.12
        rad = np.full(segs + 1, R)
        rad[0] *= 1.06
        if not dead:
            hs = np.append(hs, [body + R * a for a, _ in dome[1:]])
            rad = np.append(rad, [R * q for _, q in dome[1:]])
        t = np.clip(hs, 0, None) / H
        pts = s["p"] + np.outer(hs, [0, 0, 1]) + np.outer(t * H * 0.8, s["lean"]) + np.outer(t ** 2 * H, s["curve"])
        v = s["v0"] + nodes_at(hs, H) / NODES
        edge = np.clip(np.linalg.norm(s["p"]) / 1.35, 0, 1)
        ao = np.clip(0.42 + 0.58 * np.clip(hs, 0, None) / 2.2 + 0.18 * edge, 0, 1)
        if lod == 2:
            ao = np.clip(ao * 1.25, 0, 1)
        sway = t ** 1.6 * min(H / 4, 1)
        col = np.stack([sway, np.full_like(t, s["phase"]), sway * 0.5, ao], 1)
        tube(b, pts, rad, sides, DEAD if dead else LIVE, v, col)
        if dead and lod < 2:       # snapped, hollow top: dark inner wall
            top = pts[-1]
            inner = [top + [0, 0, 0.0], top - [0, 0, 0.12]]
            c2 = np.array([[sway[-1], s["phase"], sway[-1] * 0.5, 0.55], [sway[-1], s["phase"], sway[-1] * 0.5, 0.08]])
            n0 = b.count
            tube(b, inner, [R, R * 0.9], sides, DEAD, [v[-1], v[-1] + 0.02], c2)
            b.n[-1] = -b.n[-1]
            c = b.f[-1] - n0
            b.f[-1] = c[:, ::1] + n0
            tube(b, [inner[1], inner[1] + [0, 0, 0.001]], [R * 0.9, 0], sides, DEAD, [0, 0.01],
                 np.array([sway[-1], s["phase"], sway[-1] * 0.5, 0.05]))
        if s["cones"] and lod < 2:
            rng = np.random.default_rng(int(s["phase"] * 1e6))
            for k in range(2 if lod == 0 else 1):
                a0 = rng.random() * 6.28
                hb = H - R * 1.1 - 0.08 - 0.15 * k
                i = np.interp(hb, hs, np.arange(len(hs)))
                pb = np.array([np.interp(i, np.arange(len(hs)), pts[:, q]) for q in range(3)])
                w = np.interp(hb, hs, sway)
                cc = np.array([w, s["phase"], w * 0.5, 1.0])
                for j in range(3):          # cones usually in threes, on short straight branches
                    a = a0 + (j - 1) * 0.42
                    d = norm([math.cos(a), math.sin(a), 0.75])
                    st = pb + d * R * 0.7
                    e = st + d * 0.07
                    tube(b, [st, e], [0.006, 0.006], 3, LIVE, [0.055, 0.1], cc)
                    q = np.array([0, 0.25, 0.7, 1.0]) if lod == 0 else np.array([0, 0.45, 1.0])
                    rr = np.array([0.4, 1.0, 0.8, 0]) if lod == 0 else np.array([0.5, 1, 0])
                    tube(b, e + np.outer(q * 0.066, d), rr * 0.021, 5 if lod == 0 else 4, CONE,
                         q * 0.3, cc)
    return b.object(f"Horsetail_LOD{lod}", [mat])


if __name__ == "__main__":
    reset()
    a, n = textures()
    m = pbr_material("Horsetail", a, n, rough=0.7)
    m.use_backface_culling = False
    export([build(i, m) for i in range(3)], "tri_horsetail")
