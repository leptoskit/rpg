"""What a ghost crab's shell looks like close to: grain, pearls, creases and colour.

Each function takes places on a part, in centimetres, and gives height in centimetres, linear colour and roughness.
"""

import anatomy as an
import numpy as np
from curves import cells, grain, line, pearls, spline, unrolled
from kit import fbm, mix, smoothstep, srgb

OLIVE, SAND, ASH = srgb("6d6343"), srgb("86774f"), srgb("5f5a41")
GOLD, CREAM, WHITE = srgb("b39055"), srgb("c0b194"), srgb("dbd3c2")
TAN, BARK, MUD = srgb("a3855a"), srgb("4a3a26"), srgb("43362a")
DARK = srgb("30261a")
GRIT = srgb("7d6a50")


def damp(p, low, seed):
    """Wet sand on the parts nearest the mud: how much of a grain stands at each place, and how wet the shell is.

    `low` runs from 0, where it is dry, to 1, where it has been in the mud. Grains are a third of a millimetre.
    """
    patchy = np.clip(low + 0.45 * fbm(p, 2.5, 3, seed + 1) * (low > 0), 0, 1)
    d, _, name = cells(p, 0.05, seed)
    stuck = smoothstep(0.34, 0.20, d) * (name < 0.75 * smoothstep(0.25, 0.9, patchy))
    return stuck, smoothstep(0.15, 0.6, patchy), name


def wet(h, rgb, rough, p, low, seed):
    """Lay the sand and the sheen over a painted part. The colour under it is left as dark as it was."""
    stuck, sheen, name = damp(p, np.broadcast_to(low, (len(p),)), seed)
    grit = GRIT * (0.62 + 0.75 * name)[:, None]
    rough = (rough - 0.17 * sheen) * (1 - stuck) + 0.72 * stuck
    return h + 0.011 * stuck, mix(rgb * (1 - 0.10 * sheen)[:, None], grit, 0.92 * stuck), rough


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
    """The back: regions with grooves between them, greyer and darker behind, and a fine gold H in the middle."""
    h, rgb, rough = shell(p)
    at = an.back(p)
    lobes, valleys = an.relief(at)
    broken = np.clip(0.8 + 1.2 * fbm(p, 5, 2, 43), 0, 1)
    # The shape has the valleys. A crease runs along the bottom of each.
    crease = np.max([k * line(at, points, 0.04) for k, points in an.GROOVES], 0) * broken
    # Lumps stand where the muscles hold on inside.
    held = np.exp(-((at[:, 0] / 0.30) ** 2) - ((at[:, 1] - 0.42) / 0.30) ** 2)
    held += np.exp(-(((at[:, 0] - 0.30) / 0.22) ** 2) - ((at[:, 1] + 0.45) / 0.30) ** 2)
    lumps = pearls(p, 0.20, 45, 0.5) * np.clip(held, 0, 1)
    # The lips of the cup and of the two lines that cross its ends are worn to gold: a fine H.
    cup, upper, lower = (an.GROOVES[k][1] for k in (0, 1, 2))
    gold = line(at, [(x, f - 0.065) for x, f in cup], 0.040)
    for points in (upper, lower):
        gold = np.maximum(gold, 0.85 * line(at, [(x + 0.065, f) for x, f in points], 0.036))
    gold = gold * np.clip(0.85 + 1.2 * fbm(p, 5, 2, 44), 0, 1)
    # A fine raised line follows each side, then turns in over the gills.
    keel = line(at, [(1.95, -0.20), (1.72, -0.70), (1.38, -1.14), (0.95, -1.58)], 0.022)
    keel = np.maximum(keel, 0.7 * line(at, [(1.66, 1.20), (1.56, 0.45), (1.50, -0.40), (1.30, -1.00)], 0.020))
    edge = np.min([u, 1 - u, 1.2 * v], 0)
    rim = np.exp(-((edge / 0.0075) ** 2))
    # Beads stand in a row along the front edge.
    row = np.stack([p[:, 0], np.full(len(p), 0.04)], 1)
    beads = pearls(row, 0.085, 33, 0.46) * smoothstep(0.004, 0.014, v) * smoothstep(0.046, 0.030, v)
    knobs = pearls(p, 0.085, 31) * smoothstep(1.15, 1.70, at[:, 0]) * (p[:, 1] > -0.7)
    h += 0.018 * gold + 0.018 * lumps - 0.028 * crease
    h += 0.016 * keel + 0.022 * rim + 0.014 * knobs + 0.024 * beads
    # Olive all over, and greyer and darker towards the back.
    rgb = rgb * [0.80, 0.82, 0.72]
    behind = smoothstep(0.55, -1.15, p[:, 1] + 0.25 * fbm(p, 1.3, 3, 46))
    rgb = mix(rgb, srgb("45453a") * (1 + 0.5 * fbm(p, 6, 3, 47))[:, None], 0.70 * behind)
    rgb = mix(rgb, srgb("968c66"), 0.26 * np.clip(lobes, 0, 1) * (1 - 0.6 * behind))
    rgb = mix(rgb, BARK, np.clip(0.18 * valleys + 0.30 * crease, 0, 1))
    # Tan along the front, above the eyes.
    rgb = mix(rgb, TAN, 0.45 * smoothstep(0.22, 0.02, v + 0.05 * fbm(p, 1.7, 3, 41)))
    rgb = mix(rgb, GOLD, np.clip(0.55 * keel + 0.85 * rim + 0.35 * lumps + 0.5 * beads, 0, 1))
    rgb = mix(rgb, srgb("c2a56c"), np.clip(gold, 0, 1))
    return h, mix(rgb, CREAM, 0.50 * knobs), rough - 0.08 * rim


def front(u, v, p):
    """The face: a smooth dish for each eye with a pale rim all round it, grained cheeks, and the frame of the mouth."""
    h, rgb, rough = shell(p, 8)
    rgb = np.clip(1.35 * rgb, 0, 1)
    x, z = np.abs(p[:, 0]), p[:, 2]
    side = np.stack([x, z], 1)
    lip_at = an.LIP_AT
    outside = smoothstep(0.34, 0.46, x)
    dish = (
        smoothstep(0.015, 0.06, v) * smoothstep(lip_at - 0.012, lip_at - 0.05, v) * outside * smoothstep(1.79, 1.72, x)
    )
    h *= 1 - 0.9 * dish
    # The dish is smooth, but it is skin and not glass: it does not mirror the sky.
    glaze = srgb("6a5f41") * (1 + 0.5 * fbm(p, 4, 4, 4))[:, None]
    rgb = mix(rgb, glaze, 0.85 * dish)
    rough += 0.12 * dish
    # The rim: the brow above, and a lip below that is cut into fine teeth.
    brow = np.exp(-((v / 0.016) ** 2))
    lip = np.exp(-(((v - lip_at) / 0.013) ** 2)) * outside
    teeth = pearls(np.stack([x, np.full(len(p), 0.03)], 1), 0.06, 12, 0.5) * lip
    pale = np.clip(0.9 * np.maximum(brow, lip), 0, 1)
    # Under the nose a dark bar runs from one eye to the other.
    bar = smoothstep(0.46, 0.36, x) * smoothstep(lip_at - 0.13, lip_at - 0.08, v) * smoothstep(lip_at + 0.05, lip_at, v)
    # The cheeks are set with grains, largest near the mouth.
    cheek = smoothstep(lip_at + 0.03, lip_at + 0.08, v) * smoothstep(0.98, 0.90, v)
    grains = pearls(p, 0.075, 17, 0.42) * cheek * smoothstep(1.7, 0.7, x)
    # The plates of the mouth lie in a frame, with a groove all round them.
    top, bottom = an.MOUTH_ROWS
    down = (v - top) / (bottom - top)
    wide = 0.02 + spline(*an.MOUTH, np.clip(down, 0, 1))
    inside = (down > -0.04) & (down < 1.05)
    frame = np.exp(-(((x - wide - 0.035) / 0.032) ** 2)) * inside
    covered = smoothstep(wide + 0.01, wide - 0.04, x) * inside
    # The seams of the breastplate run from the mouth out to the sockets of the claws.
    seams = np.max(
        [
            line(side, [(0.62, 2.60), (0.86, 2.36), (1.02, 2.14), (1.02, 1.86)], 0.022),
            0.8 * line(side, [(0.50, 2.34), (0.72, 2.12), (0.80, 1.84)], 0.018),
            0.7 * line(side, [(0.30, 2.02), (0.46, 1.88), (0.50, 1.74)], 0.016),
        ],
        0,
    )
    # Damp brown lies in every crease.
    wash = np.clip(np.exp(-(((x - wide - 0.03) / 0.11) ** 2)) * inside + 0.7 * seams, 0, 1)
    rgb = mix(rgb, BARK, 0.5 * wash * np.clip(0.8 + fbm(p, 6, 3, 9), 0, 1))
    pit = np.clip(frame + seams + 0.9 * bar + covered, 0, 1)
    h += 0.018 * pale + 0.016 * teeth + 0.016 * grains - 0.030 * np.clip(frame + seams, 0, 1) - 0.012 * bar
    rgb = mix(rgb, CREAM, 0.40 * smoothstep(2.15, 1.87, z))
    rgb = mix(rgb, srgb("b0a37f"), 0.55 * grains)
    rgb = mix(mix(rgb, GOLD, pale), DARK, 0.88 * pit)
    return wet(h, rgb, rough - 0.05 * pale, p, smoothstep(0.80, 1.0, v), 71)


def side(u, v, p):
    """The wall over the gills: smoother and paler lower down, where the wet sand sticks."""
    h, rgb, rough = shell(p, 14)
    low = smoothstep(0.25, 0.75, v)
    rim = np.exp(-((v / 0.03) ** 2))
    rgb = mix(mix(rgb, SAND, 0.5 * low), CREAM, 0.45 * smoothstep(0.65, 1, v))
    return wet(h * (1 - 0.5 * low) + 0.018 * rim, mix(rgb, GOLD, 0.8 * rim), rough - 0.05 * low, p, 0.9 * low, 72)


def belly(u, v, p):
    h, rgb, rough = shell(p, 40)
    side = np.stack([np.abs(p[:, 0]), p[:, 1]], 1)
    seams = np.max([line(side, [(0.30, f), (1.2, f + 0.12)], 0.02) for f in (0.55, 0.15, -0.25, -0.65)], 0)
    flap = line(side, [(0.0, 0.45), (0.16, 0.38), (0.26, 0), (0.32, -0.6), (0.36, -1.3)], 0.022)
    cut = np.maximum(seams, flap)
    rgb = mix(mix(rgb, CREAM, 0 * cut + 0.75), BARK, 0.75 * cut)
    return wet(0.3 * h - 0.022 * cut, rgb, rough - 0.06, p, 1.0, 73)


def jaw(u, v, p):
    """The plates over the mouth: pale and grained, a fringed fold down each, and a seam where one laps the other."""
    patch, fine = fbm(p, 3, 4, 51), fbm(p, 16, 3, 52)
    beads = grain(p, 0.045, 53)
    lap = np.exp(-(((v - an.LAP - 0.012) / 0.012) ** 2))
    bend = 0.10 * np.sin(np.pi * v)
    folds = np.exp(-(((u - 0.22 - bend) / 0.030) ** 2)) + 0.7 * np.exp(-(((u - 0.40 - bend) / 0.026) ** 2))
    folds *= smoothstep(0.04, 0.12, v) * smoothstep(0.92, 0.70, v)
    inner = smoothstep(0.10, 0.02, u + 0.03 * fine)
    outer = smoothstep(0.90, 1.0, u) + smoothstep(0.95, 1, v) + smoothstep(0.03, 0, v)
    rgb = mix(srgb("877a5c"), srgb("ab9f80"), smoothstep(-0.2, 0.25, patch + 0.5 * fine))
    rgb = rgb * (1 + 0.25 * fine + 0.2 * (beads - 0.6))[:, None]
    rgb = mix(rgb, srgb("7a6c50"), 0.5 * smoothstep(0.75, 1.0, v))
    rgb = mix(rgb, BARK, np.clip(0.55 * lap + 0.80 * folds, 0, 1))
    rgb = mix(rgb, DARK, np.clip(0.95 * inner + 0.6 * outer, 0, 1))
    return -0.012 * lap - 0.022 * folds + 0.005 * beads, rgb, 0.40 + 0.15 * fine


# --- The limbs -----------------------------------------------------------


def leg(length, round_, seed, *, tip=0.0, low=(0.0, 0.0), grey=1.0):
    """A walking leg: brown nets over a dusty olive, two ribs down each face, and pale saws on its narrow edges.

    `low` is how much of the mud it has been in, at its near end and at its far end. `grey` is how dark the part is
    between its joints: the leg is banded, pale at each joint with a brown ring round it.
    """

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
        between = smoothstep(0.10, 0.32, v) * smoothstep(0.90, 0.68, v)
        rgb = mix(rgb, srgb("b59d70"), (0.46 - 0.16 * grey) * (1 - between))
        rgb = mix(rgb, srgb("66624f"), 0.34 * grey * between * (1 - 0.7 * blade))
        ring = np.exp(-(((v - 0.115) / 0.022) ** 2)) + (tip == 0) * np.exp(-(((v - 0.895) / 0.022) ** 2))
        rgb = mix(rgb, srgb("8a5c2e"), 0.50 * ring)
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
        rough = 0.46 + 0.20 * fine + 0.14 * patch - 0.06 * lip - 0.08 * scale
        return wet(h, rgb, rough, q, low[0] + (low[1] - low[0]) * v, 74 + seed)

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
    # It rests its lower edge and its tip on the mud.
    low = 0.85 * smoothstep(-0.55, -0.95, turn) + 0.5 * smoothstep(2.9, 3.6, a)
    return wet(h, rgb, 0.32 + 0.14 * fine + 0.08 * patch - 0.08 * tip, p, low, 79)


def finger(u, v, p):
    fine, patch = fbm(p, 15, 3, 73), fbm(p, 3.5, 3, 72)
    at, count = unrolled(u, p[:, 0], 2.2, 0.11)
    big = pearls(at, 0.11, 74, 0.44, count) * smoothstep(0.60, 0.15, v) * smoothstep(0.05, 0.14, v)
    rgb = mix(srgb("b0a48c"), srgb("ccc2ae"), smoothstep(-0.2, 0.2, patch + 0.4 * fine))
    rgb = mix(rgb * (1 + 0.14 * fine)[:, None], WHITE, 0.6 * big)
    rgb = mix(rgb, srgb("b98c60"), 0.6 * smoothstep(0.75, 0.99, v))
    crack = np.exp(-(((v - 0.07) / 0.02) ** 2))
    h = 0.024 * big + 0.012 * np.cos(6 * np.pi * u) ** 6 * smoothstep(0.2, 0.5, v) - 0.015 * crack
    return wet(h, mix(rgb, TAN, 0.7 * crack), 0.31 + 0.08 * fine, p, 0.55 * smoothstep(0.55, 0.95, v), 80)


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
