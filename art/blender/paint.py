"""Skin, hair, eyes and lips, painted from where a point sits on the base body.

Every painter takes canonical points: positions on the untouched MakeHuman
base, in centimetres, with |x| usable for either side. A sculpt moves the
surface and carries the canonical point with it, so one set of masks paints
every character made from the same base.

A painter returns linear colour, roughness and height in metres.
"""

import numpy as np
from kit import cracks, fbm, mix, noise, smoothstep, srgb


def blob(c, center, radii):
    """1 at `center`, falling smoothly to 0 at `radii`. x is mirrored."""
    d = np.stack([np.abs(c[:, 0]), c[:, 1], c[:, 2]], 1) - center
    return np.exp(-2.2 * ((d / radii) ** 2).sum(1))


def polyline(x, points):
    points = np.asarray(points, dtype=float)
    return np.interp(x, points[:, 0], points[:, 1])


def hairline(c):
    """Signed distance in cm past the hairline: positive is hair.

    The line is drawn against the angle round the head, so that forehead,
    temple corner, sideburn and nape are one deliberate shape.
    """
    x, y, z = np.abs(c[:, 0]), c[:, 1], c[:, 2]
    angle = np.degrees(np.arctan2(x, z - 5.0))  # 0 front, 90 side, 180 back
    line = polyline(
        angle,
        [(0, 80.3), (10, 80.35), (20, 80.2), (28, 79.7), (35, 78.8), (41, 77.8), (48, 77.0), (56, 76.4), (63, 75.4),
         (68, 74.0), (73, 72.4), (78, 71.4), (82, 72.0), (87, 73.6), (94, 74.6), (102, 73.6), (112, 71.4), (124, 68.6),
         (136, 66.6), (150, 65.4), (180, 64.9)],
    )
    return (y - line) * np.where(angle > 62, 0.8, 1.0)


def brow(c, lift=0.0):
    """How much eyebrow there is at a point, 0 to 1, and the way its hair runs."""
    x, y, z = np.abs(c[:, 0]), c[:, 1], c[:, 2]
    middle = polyline(x, [(1.0, 74.95), (2.0, 75.05), (3.2, 75.2), (4.3, 75.15), (5.1, 74.85), (5.9, 74.3)]) + lift
    half = polyline(x, [(0.9, 0.0), (1.4, 0.30), (2.2, 0.43), (3.4, 0.40), (4.5, 0.30), (5.1, 0.20), (5.6, 0.0)])
    inside = 1 - np.abs(y - middle) / np.maximum(half, 1e-3)
    return smoothstep(-0.25, 0.55, inside) * (half > 0.01) * (z > 8)


UPPER_LID = [(1.80, 72.70), (1.95, 72.85), (2.10, 72.95), (2.35, 73.10), (2.72, 73.23), (3.11, 73.32), (3.49, 73.30),
             (3.84, 73.24), (4.10, 73.17), (4.28, 73.07), (4.45, 72.95), (4.70, 72.75)]


def lash_line(c):
    """The dark root of the upper lashes: thin at the nose, thicker outside."""
    x, y, z = np.abs(c[:, 0]), c[:, 1], c[:, 2]
    above = y - polyline(x, UPPER_LID)
    width = polyline(x, [(1.9, 0.0), (2.4, 0.04), (3.4, 0.07), (4.1, 0.07), (4.45, 0.0)])
    near = (x > 1.9) & (x < 4.45) & (z > 12)
    return near * smoothstep(-0.10, -0.03, above) * (1 - smoothstep(width * 0.5, width * 1.3 + 0.02, above))


def lips(c, masks):
    """Vermilion of the upper and lower lip, 0 to 1."""
    # The base mesh is too coarse below the mouth to carry the edge, so it is drawn.
    x, y, z = np.abs(c[:, 0]), c[:, 1], c[:, 2]
    edge = 66.1 - 1.22 * np.sqrt(np.clip(1 - (x / 2.55) ** 2, 0, 1))
    lower = smoothstep(-0.10, 0.24, y - edge) * (1 - smoothstep(66.0, 66.2, y)) * (1 - smoothstep(2.3, 2.6, x)) * (z > 13.2)
    return smoothstep(0.10, 0.55, masks["upper_lip"]), lower


def skin(c, masks, tone):
    """Living skin over a base tone. Returns colour, roughness and height."""
    x, y, z = np.abs(c[:, 0]), c[:, 1], c[:, 2]
    tone = np.asarray(tone)
    face = smoothstep(58, 62, y)

    # Hue wanders by area: warmer where blood is near, cooler round mouth and jaw.
    warm = np.clip(
        0.85 * blob(c, (4.3, 70.2, 12.5), (2.6, 2.2, 5))
        + 0.40 * blob(c, (0.0, 69.0, 16.5), (1.9, 1.5, 3))
        + 0.90 * blob(c, (8.2, 71.0, 4.6), (1.4, 3.4, 3.5)),
        0, 1,
    )
    color = np.broadcast_to(tone, c.shape).copy()
    color = mix(color, tone * (1.30, 0.98, 0.86), warm * 0.55)
    # Eyelids and the hollow under the eye are deeper, the forehead a touch lighter.
    lids = blob(c, (3.2, 73.1, 14.2), (2.2, 1.25, 3))
    color = mix(color, tone * (0.70, 0.66, 0.68), lids * 0.55)
    color = mix(color, tone * (1.16, 1.15, 1.10), blob(c, (0, 77.2, 15), (4.4, 2.2, 6)) * 0.5)
    color = mix(color, tone * (0.86, 0.84, 0.86), blob(c, (0, 64.0, 15), (3.4, 2.4, 5)) * 0.4)
    # Low, soft mottling. No speckle: it would sparkle at play distance.
    mottle = fbm(c, 0.55, 3, seed=11)
    color = color * (1 + 0.07 * mottle)[:, None]

    rough = np.full(len(c), 0.56)
    oil = np.clip(
        blob(c, (0, 77.0, 15), (3.6, 2.4, 6))
        + blob(c, (0, 70.3, 16.4), (0.9, 3.4, 4))
        + 0.9 * blob(c, (4.9, 71.0, 12.8), (1.8, 1.3, 4))
        + 0.6 * blob(c, (0, 62.9, 15), (1.5, 1.0, 3)),
        0, 1,
    )
    rough = rough - 0.14 * oil + 0.03 * fbm(c, 1.7, 3, seed=5)
    pores = noise(c, 9.0, 3) * 0.000016 * (0.4 + oil)
    height = pores * face

    upper, lower = lips(c, masks)
    lip = np.maximum(upper, lower)
    color = mix(color, srgb("57342A"), upper * 0.72)
    color = mix(color, srgb("7A4C40"), lower * 0.66)
    rough = rough * (1 - lip) + 0.42 * lip
    creases = noise(np.stack([c[:, 0] * 7.0, c[:, 1] * 0.9, c[:, 2] * 0.9], 1), 1.0, 9)
    height = height + creases * 0.00006 * smoothstep(0.5, 1.0, lip)
    # Where the lips meet, and the wet corner of the eye.
    seam = (1 - smoothstep(0.04, 0.16, np.abs(y - 66.05))) * (1 - smoothstep(1.7, 2.4, x)) * (z > 14.2)
    color = mix(color, srgb("351B15"), seam * 0.6)
    # Dry where they touch, or the sky draws a bright line along the lower lip.
    touch = (1 - smoothstep(0.10, 0.50, np.abs(y - 66.0))) * (1 - smoothstep(2.4, 3.2, x)) * (z > 13.5)
    rough = rough + (0.78 - rough) * touch
    color = mix(color, np.array([0.006, 0.004, 0.004]), lash_line(c) * 0.8)
    return color, rough, height


def crop(c, color, rough, height, tone=(0.0085, 0.0065, 0.0058)):
    """Close-cropped coils over the scalp, with a clean edge.

    Also returns how much light gets in: coils swallow it.
    """
    edge = hairline(c)
    ragged = edge + 0.16 * noise(c, 5.0, 21)
    hair = smoothstep(-0.22, 0.42, ragged)
    dense = smoothstep(0.0, 1.8, edge)
    on = hair > 0.001
    clump, fine = np.zeros(len(c)), np.zeros(len(c))
    # Coils gather in small tight clumps, packed like seeds.
    clump[on] = smoothstep(0.02, 0.55, cracks(c[on] + 0.12 * noise(c[on], 4.0, 33)[:, None], 2.5, 31))
    fine[on] = noise(c[on], 7.0, 32)
    cover = hair * (0.86 + 0.14 * dense) * np.clip(0.93 + 0.10 * clump, 0, 1)
    hair_color = np.asarray(tone) * (0.70 + 1.10 * clump + 0.30 * fine)[:, None]
    color = mix(color, hair_color, cover)
    rough = rough * (1 - hair) + (0.88 - 0.10 * clump) * hair
    return color, rough, height + hair * (clump * 0.0011 + fine * 0.0002), 1 - hair * (0.62 - 0.30 * clump)


def eyebrows(c, color, rough, height, tone=(0.014, 0.010, 0.009)):
    amount = brow(c)
    x, y = np.abs(c[:, 0]), c[:, 1]
    # Short hairs, upright by the nose and lying outwards towards the temple.
    lie = np.clip((x - 1.2) / 3.4, 0, 1)
    across = x * (1 - 0.75 * lie) - y * (0.25 + 1.05 * lie)
    along = x * (0.2 + 0.8 * lie) + y * (1 - 0.6 * lie)
    strands = noise(np.stack([across * 8.5, along * 1.3, c[:, 2] * 0.2], 1), 1.0, 41)
    cover = smoothstep(0.25, 1.15, amount * 1.12 + 0.62 * strands * (1 - 0.35 * amount)) * smoothstep(0.02, 0.35, amount)
    # A soft shadow of skin beneath, so no single hair has to carry the shape.
    color = mix(color, color * 0.55, smoothstep(0.05, 0.8, amount) * 0.55)
    color = mix(color, np.asarray(tone), cover * 0.86)
    return color, rough * (1 - 0.6 * cover) + 0.7 * 0.6 * cover, height + cover * 0.00022


# The three lines of a palm, as (towards the thumb, from wrist to knuckles).
PALM_LINES = (
    [(0.62, 0.74), (0.30, 0.66), (0.10, 0.48), (0.02, 0.26), (0.06, 0.06)],  # round the ball of the thumb
    [(0.60, 0.76), (0.28, 0.70), (-0.10, 0.60), (-0.45, 0.44)],
    [(-0.92, 0.70), (-0.55, 0.76), (-0.15, 0.84), (0.16, 1.02)],
)
FINGER_LINES = (0.42, 0.97, 1.05, 2.0, -1.6, -2.6)  # in joints along a finger; the thumb's are below zero


def stroke(at, line):
    """Distance from 2D points to a line through `line`."""
    line = np.asarray(line, dtype=float)
    for _ in range(3):  # cut the corners until it is a curve
        middle = np.stack([line[:-1] * 0.75 + line[1:] * 0.25, line[:-1] * 0.25 + line[1:] * 0.75], 1).reshape(-1, 2)
        line = np.concatenate([line[:1], middle, line[-1:]])
    best = np.full(len(at), np.inf)
    for a, b in zip(line, line[1:]):
        t = np.clip((at - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
        best = np.minimum(best, np.linalg.norm(at - a - t[:, None] * (b - a), axis=1))
    return best


def body(c, n, masks, tone, color, rough, height):
    """What changes below the neck: palms, soles, joints and nails.

    `masks` holds `palm`, `knuckle` and `nail`, each 0 to 1 per point, and
    where the point lies on the hand: `palm_x`, `palm_y` and `finger`.
    """
    tone = np.asarray(tone)
    pale = masks["palm"]
    # Palms and soles hold little pigment: lighter, warmer, pinker on the pads.
    pads = np.clip(0.5 + 0.5 * fbm(c, 0.45, 2, seed=72), 0, 1)
    inner = mix(np.broadcast_to(srgb("B98262"), c.shape), srgb("BE7C68"), pads)
    color = mix(color, inner, pale * 0.94)
    rough = rough * (1 - pale) + 0.60 * pale
    at = np.stack([masks["palm_x"], masks["palm_y"]], 1)
    lines = np.max([1 - smoothstep(0.0, 0.030, stroke(at, line)) for line in PALM_LINES], 0)
    bends = np.max([1 - smoothstep(0.010, 0.050, np.abs(masks["finger"] - k)) for k in FINGER_LINES], 0)
    crease = np.maximum(lines, 0.7 * bends) * smoothstep(0.35, 0.85, pale)
    color = mix(color, srgb("7A4838"), crease * 0.50)
    height = height - crease * 0.00035
    joint = masks["knuckle"]
    color = mix(color, tone * (0.72, 0.70, 0.74), joint * 0.60)
    rough = rough + 0.10 * joint
    creased = noise(c * (1.5, 6.0, 1.5), 1.0, 71)
    height = height + joint * creased * 0.00018
    nail = masks["nail"]
    color = mix(color, srgb("B98570"), nail * 0.85)
    rough = rough * (1 - nail) + 0.36 * nail
    # Shoulders, chest and shins catch the light a little more than the flanks.
    oil = blob(c, (15.5, 54.5, 2.0), (5, 4, 6)) + 0.7 * blob(c, (0.0, 50.0, 9.0), (2.5, 7, 5)) + 0.7 * blob(c, (18.5, -52, 6.0), (3, 15, 4))
    return color, rough - 0.10 * np.clip(oil, 0, 1), height


def dust(c, color, rough, amount, tone="C49A78"):
    """A dry film of pale earth, thin and patchy."""
    patchy = 0.78 + 0.45 * fbm(c, 0.30, 2, seed=74) + 0.22 * fbm(c, 1.0, 2, seed=75)
    film = np.clip(amount * patchy, 0, 1)
    return mix(color, srgb(tone), film), rough + (0.90 - rough) * np.clip(film * 1.8, 0, 1)


def eye(at, iris=0.60):
    """An eye from its own disc: x and y as shares of the radius, and the angle out."""
    x, y = at[:, 0], at[:, 1]
    r = np.hypot(x, y)
    angle = np.arctan2(y, x)
    color = np.broadcast_to(srgb("CDC3B6"), (len(at), 3)).copy()
    # Warmer and darker into the corners and up under the lid.
    corner = np.clip(smoothstep(0.62, 1.0, np.abs(x)) * 0.65 + smoothstep(0.30, 0.72, y) * 0.70, 0, 1)
    color = mix(color, srgb("85695A"), corner)
    spokes = noise(np.stack([np.cos(angle) * 9, np.sin(angle) * 9, r * 2.5], 1), 1.0, 61)
    # Light entering from above pools in the lower half of a brown iris.
    fire = np.clip(0.42 - 0.85 * y / iris + 0.28 * spokes, 0, 1) * smoothstep(0.42 * iris, 0.72 * iris, r)
    ring = mix(np.broadcast_to(srgb("1D0E08"), color.shape), srgb("4A2814"), fire)
    ring = mix(ring, srgb("0F0806"), smoothstep(0.80 * iris, 0.98 * iris, r) * 0.85)
    color = mix(color, ring, 1 - smoothstep(iris - 0.025, iris + 0.030, r))
    color = mix(color, np.array([0.0022, 0.0018, 0.0018]), 1 - smoothstep(0.43 * iris, 0.50 * iris, r))
    rough = 0.10 - 0.05 * (1 - smoothstep(iris * 0.95, iris * 1.15, r))
    return color, rough, np.zeros(len(at))


def tooth(at):
    """Teeth from their level (0 root, 1 edge) and the gap mask."""
    level, notch = at[:, 0], at[:, 1]
    color = mix(np.broadcast_to(srgb("D9CDB6"), (len(at), 3)), srgb("E4DCCB"), smoothstep(0.3, 0.9, level))
    gum = 1 - smoothstep(0.02, 0.16, level)
    color = mix(color, srgb("7A423D"), gum)
    color = mix(color, srgb("3A1D18"), smoothstep(0.45, 1.0, notch) * 0.5)
    return color, np.where(gum > 0.5, 0.35, 0.22), np.zeros(len(at))


def mouth(c, tongue):
    """Inside the mouth: dark towards the throat, the tongue a little lighter."""
    deep = 1 - smoothstep(9.5, 14.6, c[:, 2])
    color = mix(np.broadcast_to(srgb("6E3833"), c.shape), srgb("2A1210"), deep)
    color = mix(color, srgb("7E423D"), tongue * (1 - 0.75 * deep))
    return color, np.full(len(c), 0.50), noise(c, 9.0, 81) * 0.0001 * tongue


CREAM, INDIGO, WASHED = "E0D3B8", "26304F", "4A6288"
STRIP = 0.104  # width of one woven strip, in metres


def cloth(at, inside, girth):
    """Strip-woven cotton. `at` is metres along the cloth from the knot, and down it.

    Once round the waist is `girth` metres, and brings you back to the knot.
    """
    u, v = at[:, 0], at[:, 1]
    sway = 0.0012 * noise(np.stack([u * 9, v * 9, np.zeros(len(u))], 1), 1.0, 90)
    place = (v + 0.006 + sway) / STRIP
    strip = np.floor(place)
    t = place - strip
    # No two strips match: each weaver's band sits and measures a little differently.
    luck = lambda k: np.modf(np.abs(np.sin((strip + 3) * (12.9898 + 7.7 * k)) * 43758.5453))[0]
    line = lambda center, width: 1 - smoothstep(width - 0.018, width + 0.018, np.abs(t - center) * 2)
    slub = noise(np.stack([u * 26, v * 1500, strip], 1), 1.0, 91) * 0.55 + noise(np.stack([u * 900, v * 60, strip], 1), 1.0, 92) * 0.45
    uneven = noise(np.stack([u * 5, v * 80, strip * 3], 1), 1.0, 93)

    middle = 0.33 + 0.05 * luck(1)
    wide = 0.26 + 0.09 * luck(2)
    washed = line(middle, wide)
    dark = np.maximum(line(middle - wide / 2 - 0.055, 0.034), line(middle + wide / 2 + 0.055, 0.034))
    dark = np.maximum(dark, line(0.80 + 0.03 * luck(3), 0.095))
    color = np.broadcast_to(srgb(CREAM), (len(at), 3)).copy()
    color = mix(color, srgb(WASHED) * 0.96, washed)
    color = mix(color, srgb(INDIGO), dark)
    color = color * (1 + 0.10 * slub + 0.07 * uneven)[:, None]
    dyed = np.maximum(washed, dark)
    # Faded dye shows cream at the high threads.
    color = mix(color, srgb(CREAM), dyed * np.clip(slub - 0.30, 0, 1) * 0.35)

    join = np.minimum(t, 1 - t) * STRIP
    seam = 1 - smoothstep(0.0004, 0.0016, join)
    stitch = 0.5 + 0.5 * np.sin(u * 2 * np.pi / 0.006)
    color = mix(color, color * 0.72, seam * (0.45 + 0.4 * stitch))
    height = 0.00022 * slub - 0.0006 * seam + 0.0003 * (1 - smoothstep(0.001, 0.004, np.abs(join - 0.003)))
    # Creases pulled from the knot, dying out round the hips and towards the hem.
    side = (u + girth / 2) % girth - girth / 2
    far = np.hypot(side, v + 0.015)
    fan = np.arctan2(side, v + 0.015)
    pull = np.sin(fan * 15 + 1.5 * noise(np.stack([fan * 2, far * 6, np.zeros(len(u))], 1), 1.0, 94))
    height = height + 0.0011 * pull * smoothstep(0.02, 0.06, far) * np.exp(-far / 0.13) * (1 - inside)
    color = mix(color, color * (0.80, 0.80, 0.84), inside)
    rough = 0.90 - 0.10 * dyed + 0.03 * slub
    return color, rough, height


def cord(at):
    """Two-ply plant fibre. `at` is metres along the cord and turns round it."""
    twist = np.sin((at[:, 1] * 2 + at[:, 0] / 0.0075) * 2 * np.pi)
    fibre = noise(np.stack([at[:, 0] * 300 + at[:, 1] * 9, at[:, 1] * 40, np.zeros(len(at))], 1), 1.0, 95)
    color = mix(np.broadcast_to(srgb("5E4A35"), (len(at), 3)), srgb("33261B"), np.clip(0.5 - 0.5 * twist, 0, 1) * 0.7)
    return color * (1 + 0.18 * fibre)[:, None], np.full(len(at), 0.92), 0.0006 * twist + 0.0001 * fibre
