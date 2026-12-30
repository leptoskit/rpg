"""What a ghost crab's shell looks like close to: grain, pearls, creases and colour.

Each function takes places on a part, in centimetres, and gives height in centimetres, linear colour and roughness.
"""

import numpy as np
from curves import cells, grain, line, pearls, unrolled
from kit import fbm, mix, smoothstep, srgb

OLIVE, SAND, ASH = srgb("6d6343"), srgb("86774f"), srgb("5f5a41")
GOLD, CREAM, WHITE = srgb("b39055"), srgb("c0b194"), srgb("dbd3c2")
TAN, BARK, MUD = srgb("a3855a"), srgb("4a3a26"), srgb("43362a")
DARK = srgb("30261a")


def specks(p, seed):
    """Grains of dried mud, a few here and there."""
    d, _, name = cells(p, 0.17, seed)
    return smoothstep(0.24, 0.12, d) * (name > 0.90)


def shell(p, seed=3):
    """The back of the shell: packed grain and pale specks over patches of olive, tan and grey."""
    broad, patch, fine = fbm(p, 0.9, 3, seed), fbm(p, 3.0, 4, seed + 5), fbm(p, 14, 3, seed + 9)
    beads = grain(p, 0.042, seed)
    rgb = mix(OLIVE, SAND, smoothstep(-0.18, 0.25, broad + 0.7 * patch))
    rgb = mix(rgb, ASH, 0.9 * smoothstep(-0.05, 0.28, -broad + 0.8 * patch))
    # Brown gathers between the grains, in clouds.
    cloud = smoothstep(-0.05, 0.30, patch + 0.7 * fine - 0.3 * broad)
    rgb = mix(rgb, BARK, (0.16 + 0.60 * cloud) * (1 - 0.85 * beads))
    speck = pearls(p, 0.095, seed + 13, 0.34) * smoothstep(-0.15, 0.25, fbm(p, 1.6, 3, seed + 14))
    rgb = rgb * (1 + 0.5 * fine + 0.8 * patch)[:, None]
    rgb = mix(rgb, srgb("b9aa85"), 0.75 * speck)
    dirt = specks(p, seed + 21)
    h = 0.0085 * beads + 0.018 * patch + 0.014 * dirt + 0.012 * speck
    rough = 0.29 + 0.16 * fine - 0.08 * beads + 0.10 * patch + 0.3 * dirt
    return h, mix(rgb, MUD, 0.85 * dirt), rough


def top(u, v, p):
    h, rgb, rough = shell(p)
    # Nothing on a shell is ruled: every mark strays by a millimetre.
    stray = np.stack([fbm(p, 1.7, 3, 41), fbm(p, 1.7, 3, 42)], 1)
    side = np.stack([np.abs(p[:, 0]), p[:, 1]], 1) + 0.12 * stray

    def swell(x, f, rx, rf):
        return np.exp(-(((side[:, 0] - x) / rx) ** 2) - ((side[:, 1] - f) / rf) ** 2)

    # A cup under the stomach, the waists beside the heart, and the lines from them to the edge.
    folds = (
        (1.0, [(0, -0.42), (0.18, -0.40), (0.36, -0.27), (0.46, -0.05)]),
        (0.8, [(0.46, -0.05), (0.50, 0.25), (0.44, 0.60), (0.52, 1.00)]),
        (0.8, [(0.36, -0.27), (0.42, -0.55), (0.36, -0.85), (0.52, -1.20)]),
        (0.6, [(0.50, 0.12), (0.80, 0.26), (1.20, 0.18), (1.60, 0.34)]),
        (0.4, [(0, 1.7), (0, 0.75)]),
    )
    valley = np.max([k * line(side, at, 0.17) for k, at in folds], 0)
    crease = np.max([k * line(side, at, 0.05) for k, at in folds], 0) * np.clip(0.8 + 1.2 * fbm(p, 5, 2, 43), 0, 1)
    # Lobes stand between them, lumpy where the muscles hold on inside.
    lobes = swell(0.25, 0.25, 0.22, 0.34) + 0.8 * swell(0, -0.72, 0.30, 0.26) + 0.6 * swell(0.95, -0.35, 0.36, 0.50)
    lumps = pearls(p, 0.20, 45, 0.5) * np.clip(swell(0.62, -0.25, 0.20, 0.55) + swell(0.55, 0.75, 0.20, 0.30), 0, 1)
    # The lower lip of the cup is worn to gold.
    lip = line(side, [(0, -0.50), (0.20, -0.48), (0.40, -0.35), (0.53, -0.12)], 0.05)
    lip *= np.clip(0.7 + 1.4 * fbm(p, 5, 2, 44), 0, 1)
    # A fine raised line follows the edge, then turns in over the gills.
    keel = line(side, [(1.95, -0.20), (1.72, -0.70), (1.38, -1.14), (0.95, -1.58)], 0.022)
    edge = np.min([u, 1 - u, 1.2 * v], 0)
    rim = np.exp(-((edge / 0.0075) ** 2))
    knobs = pearls(p, 0.085, 31) * smoothstep(1.15, 1.70, side[:, 0]) * (p[:, 1] > -0.7)
    h += 0.045 * lobes - 0.050 * valley - 0.022 * crease + 0.020 * lip + 0.020 * lumps
    h += 0.016 * keel + 0.022 * rim + 0.014 * knobs
    rgb = mix(rgb, srgb("5b5640"), 0.45 * np.clip(swell(0, -0.75, 0.55, 0.65), 0, 1))
    rgb = mix(rgb, srgb("a4946f"), 0.40 * np.clip(lobes, 0, 1))
    rgb = mix(rgb, BARK, np.clip(0.22 * valley + 0.50 * crease, 0, 1))
    # Tan along the front, above the eyes.
    rgb = mix(rgb, TAN, 0.45 * smoothstep(0.22, 0.02, v + 0.05 * stray[:, 0]))
    rgb = mix(rgb, GOLD, np.clip(0.60 * lip + 0.55 * keel + 0.85 * rim + 0.35 * lumps, 0, 1))
    return h, mix(rgb, CREAM, 0.50 * knobs), rough - 0.08 * rim


def front(u, v, p):
    """The face: two smooth hollows for the eyes, a rim of gold, and creases round the mouth."""
    h, rgb, rough = shell(p, 8)
    rgb = np.clip(1.35 * rgb, 0, 1)
    x, z = np.abs(p[:, 0]), p[:, 2]
    side = np.stack([x, z], 1)
    hollow = (
        smoothstep(0.03, 0.10, v) * smoothstep(0.42, 0.34, v) * smoothstep(0.42, 0.56, x) * smoothstep(1.78, 1.6, x)
    )
    h *= 1 - 0.8 * hollow
    rgb = mix(rgb, srgb("a1966f") * (1 + 0.6 * fbm(p, 4, 4, 4))[:, None], 0.85 * hollow)
    rough -= 0.12 * hollow
    out = smoothstep(0.40, 0.55, x)
    rim = np.maximum(np.exp(-(((v - 0.42) / 0.014) ** 2)) * out, np.exp(-((v / 0.018) ** 2)))
    # A second, fainter line hangs under the eye from the mouth to the corner.
    brow = line(side, [(0.60, 3.20), (0.95, 2.95), (1.35, 3.00), (1.74, 3.41)], 0.020)
    pale = np.clip(0.9 * rim + 0.55 * brow, 0, 1)
    # Creases that frame the mouth, and the seams of the breastplate under it.
    crease = np.max(
        [
            line(side, [(0.60, 3.32), (0.55, 2.98), (0.54, 2.50), (0.40, 2.08), (0.18, 2.00)], 0.020),
            0.7 * line(side, [(0.70, 3.20), (0.66, 2.84), (0.65, 2.38), (0.52, 1.97)], 0.014),
            line(side, [(0.0, 3.33), (0.30, 3.32), (0.42, 3.41)], 0.030),
            0.8 * line(side, [(0.95, 2.27), (0.80, 2.11), (0.72, 1.84)], 0.020),
            0.8 * line(side, [(0.40, 2.08), (0.30, 1.84), (0, 1.81)], 0.018),
        ],
        0,
    )
    # Damp brown lies along every crease.
    wash = line(side, [(0.62, 3.32), (0.57, 2.98), (0.56, 2.50), (0.42, 2.06), (0, 1.95)], 0.10)
    rgb = mix(rgb, BARK, 0.55 * wash * np.clip(0.8 + fbm(p, 6, 3, 9), 0, 1))
    crown = smoothstep(0.50, 0.40, x) * smoothstep(0.12, 0.24, v) * smoothstep(0.46, 0.40, v)
    pit = np.clip(crease + 0.5 * crown, 0, 1)
    h += 0.018 * rim + 0.010 * brow - 0.032 * crease
    rgb = mix(rgb, CREAM, 0.45 * smoothstep(2.15, 1.87, z))
    rgb = mix(mix(rgb, GOLD, pale), DARK, 0.88 * pit)
    return h, rgb, rough - 0.05 * pale


def side(u, v, p):
    """The wall over the gills: smoother and paler lower down."""
    h, rgb, rough = shell(p, 14)
    low = smoothstep(0.25, 0.75, v)
    rim = np.exp(-((v / 0.03) ** 2))
    rgb = mix(mix(rgb, SAND, 0.5 * low), CREAM, 0.45 * smoothstep(0.65, 1, v))
    return h * (1 - 0.5 * low) + 0.018 * rim, mix(rgb, GOLD, 0.8 * rim), rough - 0.05 * low


def belly(u, v, p):
    h, rgb, rough = shell(p, 40)
    side = np.stack([np.abs(p[:, 0]), p[:, 1]], 1)
    seams = np.max([line(side, [(0.30, f), (1.2, f + 0.12)], 0.02) for f in (0.55, 0.15, -0.25, -0.65)], 0)
    flap = line(side, [(0.0, 0.45), (0.16, 0.38), (0.26, 0), (0.32, -0.6), (0.36, -1.3)], 0.022)
    cut = np.maximum(seams, flap)
    return 0.3 * h - 0.022 * cut, mix(mix(rgb, CREAM, 0 * cut + 0.75), BARK, 0.75 * cut), rough - 0.06


def jaw(u, v, p):
    """A plate over the mouth: grey and grained, with folds along its inner edge and a slanting seam low down."""
    patch, fine = fbm(p, 3, 4, 51), fbm(p, 16, 3, 52)
    beads = grain(p, 0.045, 53)
    seam = np.exp(-(((v - 0.66 + 0.22 * u + 0.03 * patch) / 0.016) ** 2))
    folds = np.exp(-(((u - 0.20 - 0.10 * np.sin(np.pi * v)) / 0.022) ** 2))
    folds += 0.8 * np.exp(-(((u - 0.38 - 0.12 * np.sin(np.pi * v)) / 0.020) ** 2)) * smoothstep(0.75, 0.55, v)
    inner = smoothstep(0.16, 0.03, u + 0.06 * fine)
    outer = smoothstep(0.88, 1.0, u) + smoothstep(0.94, 1, v) + smoothstep(0.05, 0, v)
    rgb = mix(srgb("6f664e"), srgb("968b72"), smoothstep(-0.2, 0.25, patch + 0.5 * fine))
    rgb = rgb * (1 + 0.3 * fine + 0.2 * (beads - 0.6))[:, None]
    rgb = mix(rgb, BARK, np.clip(0.45 * smoothstep(0.6, 0.1, u) + 0.5 * seam + 0.75 * folds, 0, 1))
    rgb = mix(rgb, DARK, np.clip(0.95 * inner + 0.75 * outer, 0, 1))
    return -0.014 * seam - 0.020 * folds + 0.005 * beads - 0.02 * inner, rgb, 0.42 + 0.15 * fine


# --- The limbs -----------------------------------------------------------


def leg(length, round_, seed, *, tip=0.0):
    """A walking leg: brown nets over a dusty olive, two ribs down each face, and pale saws on its narrow edges."""

    def paint(u, v, p):
        q = p + [seed * 3.1, 0, 0]
        broad, patch, fine = fbm(q, 1.1, 3, seed), fbm(q, 4.0, 4, seed + 1), fbm(q, 16, 3, seed + 2)
        # The grain of the shell, drawn out across the leg.
        skin, count = unrolled(u, p[:, 0] * 1.7 + 0.08 * patch, round_, 0.075)
        scale = grain(skin, 0.075, seed, count)
        face = np.abs(np.cos(2 * np.pi * u))  # 1 on the narrow edges
        body = smoothstep(0.05, 0.13, v) * smoothstep(0.93, 0.86, v)
        rib = np.exp(-(((face - 0.50 + 0.05 * patch) / 0.07) ** 2)) * body
        blade = smoothstep(0.78, 0.96, face)
        row, count = unrolled(u, p[:, 0], round_, 0.085)
        saw = pearls(row, 0.085, seed + 6, 0.5, count) * blade * body
        # Dark in the middle of each face, broken into bands.
        net = smoothstep(-0.22, 0.20, patch + 0.6 * fine + 0.5 * broad) * smoothstep(0.95, 0.60, face) * (1 - 0.6 * tip)
        rgb = mix(srgb("84714c"), srgb("5a4d34"), smoothstep(-0.2, 0.2, broad + 0.4 * patch))
        rgb = mix(rgb, BARK, (0.12 + 0.78 * net) * (1 - 0.65 * scale))
        rgb = rgb * (1 + 0.35 * fine + 0.35 * patch)[:, None]
        rgb = mix(rgb, srgb("9a8259"), np.clip(0.45 * rib + 0.40 * blade, 0, 1))
        rgb = mix(rgb, CREAM, 0.60 * saw)
        # A soft, dark skin in the joint, and a smooth pale lip where the next part turns.
        inside = smoothstep(0.085, 0.045, v)
        lip = smoothstep(0.935, 0.96, v + 0.03 * patch) * (tip == 0)
        rgb = mix(mix(rgb, srgb("54351b"), 0.85 * inside), srgb("93703f"), 0.55 * lip)
        h = 0.013 * scale + 0.030 * saw + 0.018 * rib + 0.020 * patch + 0.006 * fine - 0.02 * inside + 0.006 * lip
        if tip:
            # The last part is fluted, and ends in a bare, dark point.
            h += 0.012 * np.cos(4 * np.pi * u) ** 8 * smoothstep(0.1, 0.25, v)
            rgb = mix(rgb, srgb("8f6c3f"), 0.55 * smoothstep(0.35, 0.8, v))
            rgb = mix(rgb, srgb("3f2917"), smoothstep(0.86, 0.98, v))
        return h, rgb, 0.46 + 0.20 * fine + 0.14 * patch - 0.06 * lip - 0.08 * scale

    return paint


def palm(u, v, p):
    """The big claw: white pearls on cream, smooth towards the tips, with a saw along its lower edge."""
    a = p[:, 0]
    broad, patch, fine = fbm(p, 0.8, 3, 61), fbm(p, 3.5, 4, 62), fbm(p, 15, 3, 63)
    hand = smoothstep(2.9, 1.9, a) * smoothstep(0.10, 0.35, a)
    at, count = unrolled(u, a, 4.4, 0.105)
    flat = smoothstep(2.35, 1.85, a) * smoothstep(0.15, 0.35, a)
    big = (flat * pearls(at, 0.105, 64, 0.40, count) + (1 - flat) * pearls(p, 0.12, 67, 0.36)) * np.clip(
        0.75 + 1.2 * patch, 0.25, 1
    )
    small = grain(p, 0.05, 65)
    turn = np.cos(2 * np.pi * u)
    lower = smoothstep(-0.90, -0.985, turn) + 0.7 * smoothstep(0.90, 0.985, turn) * smoothstep(1.9, 1.7, a)
    saw = pearls(np.stack([a, 0 * a + 0.075], 1), 0.15, 66, 0.55) * lower * smoothstep(3.2, 2.5, a)
    rgb = mix(srgb("a3967a"), srgb("c0b69e"), smoothstep(-0.22, 0.22, broad + 0.6 * patch))
    rgb = mix(rgb, srgb("8f6d40"), 0.75 * smoothstep(0.85, 0.05, a + 0.4 * patch))
    rgb = rgb * (1 + 0.16 * fine + 0.16 * patch)[:, None]
    # Dirt lies in the lee of the pearls, most of it towards the back.
    dirt = hand * np.clip(1 - 1.8 * big, 0, 1) * smoothstep(-0.20, 0.25, patch + 0.5 * fine)
    rgb = mix(rgb, srgb("796548"), dirt * (0.32 + 0.30 * smoothstep(1.8, 0.4, a)))
    rgb = mix(rgb, WHITE, np.clip(0.72 * hand * big + 0.8 * saw, 0, 1))
    tip = smoothstep(2.0, 3.0, a)
    rgb = mix(rgb, srgb("ccc2b0"), 0.6 * tip)
    rgb = mix(rgb, srgb("b08a62"), 0.55 * smoothstep(3.0, 3.6, a))
    h = hand * 0.021 * big + 0.004 * small + 0.05 * saw + 0.014 * patch
    h += 0.012 * tip * np.cos(6 * np.pi * u) ** 6
    return h, rgb, 0.32 + 0.14 * fine + 0.08 * patch - 0.08 * tip


def finger(u, v, p):
    fine, patch = fbm(p, 15, 3, 73), fbm(p, 3.5, 3, 72)
    at, count = unrolled(u, p[:, 0], 2.2, 0.11)
    big = pearls(at, 0.11, 74, 0.44, count) * smoothstep(0.60, 0.15, v) * smoothstep(0.05, 0.14, v)
    rgb = mix(srgb("b0a48c"), srgb("ccc2ae"), smoothstep(-0.2, 0.2, patch + 0.4 * fine))
    rgb = mix(rgb * (1 + 0.14 * fine)[:, None], WHITE, 0.6 * big)
    rgb = mix(rgb, srgb("b98c60"), 0.6 * smoothstep(0.75, 0.99, v))
    crack = np.exp(-(((v - 0.07) / 0.02) ** 2))
    h = 0.024 * big + 0.012 * np.cos(6 * np.pi * u) ** 6 * smoothstep(0.2, 0.5, v) - 0.015 * crack
    return h, mix(rgb, TAN, 0.7 * crack), 0.31 + 0.08 * fine


def tooth(u, v, p):
    rgb = mix(srgb("b9a27a"), srgb("e0d8c8"), smoothstep(0, 0.6, v))
    return 0 * v, rgb, 0.3 + 0 * v


def wrist(u, v, p):
    fine, patch = fbm(p, 14, 3, 83), fbm(p, 2.5, 4, 82)
    at, count = unrolled(u, p[:, 0], 3.2, 0.095)
    # Towards its rounded ends the skin cannot be laid flat, so the pearls there are cut from the solid.
    whole = smoothstep(0.20, 0.30, v) * smoothstep(0.80, 0.70, v)
    big = whole * pearls(at, 0.095, 84, 0.36, count) + (1 - whole) * pearls(p, 0.11, 86, 0.42)
    small = grain(p, 0.05, 85)
    rgb = mix(srgb("7d6039"), srgb("a98c62"), smoothstep(-0.2, 0.2, patch + 0.4 * fine))
    lip = smoothstep(0.86, 0.94, v + 0.02 * patch)
    inside = smoothstep(0.12, 0.05, v)
    rgb = mix(rgb * (1 + 0.25 * fine + 0.2 * patch + 0.12 * (small - 0.6))[:, None], CREAM, 0.5 * big)
    rgb = mix(mix(rgb, srgb("7a5229"), 0.8 * inside), GOLD, 0.6 * lip)
    return (0.020 * big + 0.005 * small) * (1 - inside) + 0.015 * lip, rgb, 0.34 + 0.10 * fine


def arm(u, v, p):
    """The upper arm. Two of its edges are saws."""
    h, rgb, rough = wrist(u, v, p + 5)
    ridge = smoothstep(0.2, 0.0, np.abs(fbm(p * [1, 0.3, 0.3], 9, 2, 91)))
    saw = pearls(p, 0.12, 92, 0.5) * smoothstep(0.80, 0.95, np.abs(np.cos(2 * np.pi * u)))
    return h * 0.6 + 0.009 * ridge + 0.040 * saw, mix(mix(rgb, SAND, 0 * saw + 0.45), WHITE, 0.7 * saw), rough


def coxa(u, v, p):
    patch, fine = fbm(p, 4, 3, 95), fbm(p, 15, 3, 96)
    rings = 0.5 + 0.5 * np.cos(2 * np.pi * v * 3)
    rgb = mix(srgb("7c6a48"), srgb("9a8762"), smoothstep(-0.3, 0.3, patch))
    return 0.018 * rings + 0.004 * fine, mix(rgb, BARK, 0.55 * smoothstep(0.35, 0.0, rings)), 0.42 + 0.08 * fine


def eye(u, v, p):
    """A long dark eye on a pale stalk. The stalk shows as a stripe up its inner side."""
    fine, patch = fbm(p, 12, 3, 98), fbm(p, 4, 3, 97)
    inner = np.cos(2 * np.pi * (u - 0.5))
    # The stalk runs up under the lens as a clouded stripe, so there is no hard line between them.
    dark = smoothstep(0.46, 0.86, v - 0.09 * inner + 0.03 * patch)
    stalk = mix(srgb("a69879"), srgb("746a50"), smoothstep(-0.2, 0.3, patch + 0.5 * fine))
    stalk = mix(stalk, srgb("cfc6b2"), 0.7 * smoothstep(0.25, 0.48, v))
    glass = mix(srgb("5d4a38"), srgb("150e0a"), smoothstep(0.30, 0.90, dark))
    glass = mix(glass, srgb("35211a"), 0.6 * smoothstep(0.84, 1.0, v))
    lens = smoothstep(0.46, 0.52, v)
    base = np.exp(-((v / 0.10) ** 2))
    rgb = mix(mix(stalk, glass, dark), BARK, 0.6 * base)
    return 0.006 * lens + 0.005 * fine * (1 - lens), rgb, 0.40 - 0.33 * lens


def bristles(wide, high, seed=5):
    """A comb of pale hairs that stand on the lower edge of the picture: colour and alpha."""
    rng = np.random.default_rng(seed)
    y, x = np.indices((high, wide), float)
    alpha = np.zeros((high, wide))
    for _ in range(46):
        root, tall, lean = rng.uniform(0, wide), rng.uniform(0.35, 0.98) * high, rng.normal(0.12, 0.22)
        t = np.clip(y / tall, 0, 1)
        centre = root + lean * y + 0.10 * lean * y * t
        width = 1.15 * (1 - 0.65 * t)
        alpha = np.maximum(alpha, np.clip(width - np.abs(x - centre) + 0.5, 0, 1) * (y < tall))
    shade = 0.75 + 0.25 * y / high
    return srgb("8a6f45") * shade[..., None], alpha
