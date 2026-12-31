"""Etebom Asuquo. Observations on the 1983 × 793 neutral turnaround."""

import sys

import dad
import numpy as np
from sculpt import smooth

NAME = "etebom"
TURNAROUND = "target_etebom_turnaround.png"
WORK = "target_etebom_portrait.png"
AGE = 74
BODY = dad.BODY
HEAD_SCALE = 1.0
BEARD = True
HAIR = "tight_coils"
TOOTH_WIDTH = 1.045
ENAMEL = (0.33, 0.24, 0.15)
NAIL_EDGE = (0.33, 0.19, 0.107)
HAND_CREASE = 2.25
PALM_CURVATURE = 1.6
SCLERA = 0.80
SCLERA_WHITE = (0.156, 0.119, 0.083)
IRIS_VEIL = 0.42
# Age greys the brown. The stored values are display values.
IRIS_COLOUR = (0.275, 0.202, 0.142)
IRIS_LIMBUS = 0.36
# A slight shadow in the skin of the socket. The folds make the rest.
EYE_STAIN = 0.12
LASH_TINT = 0.16
LASH_SCATTER = 0.50
SCLERA_SHADOW = 0.71
# The listener is sitting a little lower, on the other side of the board.
GAZE = (0.0, -1.6, -0.228)
# The loose upper lid rests low. The drawing opens 6.5 mm at the pupil, and
# the fold that hangs over the lid has already taken a millimetre of that.
BLINK = 0.08
# A shallow fold above the lid. A deep one reads as a scowl.
LID_RELIEF = {"crease_height": 6.3, "crease_depth": 1.25, "lid_depth": 0.70}
# His brows rest a little raised at their inner ends: a mild face.
REST = {"browInnerUp": 0.22}

PROFILE_FIT = "etebom_fit.toml"
CREASES = "etebom_creases.toml"
MIRRORED = True
# He smiles with his cheeks and his eyes, and his lips stay together. So do
# they when he is surprised. His teeth are for speech.
POSES = {
    "smile": {
        "mouthSmile_L": 0.58,
        "mouthSmile_R": 0.52,
        "mouthDimple_L": 0.22,
        "mouthDimple_R": 0.20,
        "mouthPress_L": 0.20,
        "mouthPress_R": 0.20,
        "cheekSquint_L": 0.62,
        "cheekSquint_R": 0.56,
        "cheekRaiser_L": 0.30,
        "cheekRaiser_R": 0.28,
        "eyeSquint_L": 0.34,
        "eyeSquint_R": 0.34,
        "eyeBlink_L": 0.04,
        "eyeBlink_R": 0.05,
    },
    "surprise": {
        "browInnerUp_L": 0.86,
        "browInnerUp_R": 0.86,
        "browOuterUp_L": 0.69,
        "browOuterUp_R": 0.69,
        "eyeWide_L": 0.31,
        "eyeWide_R": 0.31,
        "jawOpen": 0.05,
        "mouthClose": 0.05,
    },
    # His anger is quiet: the brows come down, the eyes narrow and the lips
    # press together. The shared one opens the eyes, and on him that is only
    # alert. More of a sneer than this parts his lips.
    "anger": {
        "browDown_L": 1.0,
        "browDown_R": 0.96,
        "eyeSquint_L": 0.55,
        "eyeSquint_R": 0.55,
        "cheekSquint_L": 0.20,
        "cheekSquint_R": 0.20,
        "noseSneer_L": 0.26,
        "noseSneer_R": 0.22,
        "mouthPress_L": 0.85,
        "mouthPress_R": 0.85,
        "mouthShrugLower": 0.32,
        "mouthFrown_L": 0.42,
        "mouthFrown_R": 0.42,
    },
    # In grief the inner brows go right up, the lids sink and the mouth
    # turns down. His rest has a little of the first, so it needs the rest.
    "grief": {
        "browInnerUp_L": 1.0,
        "browInnerUp_R": 1.0,
        "eyeBlink_L": 0.24,
        "eyeBlink_R": 0.24,
        "cheekRaiser_L": 0.16,
        "cheekRaiser_R": 0.16,
        "mouthFrown_L": 0.78,
        "mouthFrown_R": 0.84,
        "mouthShrugLower": 0.42,
        "mouthPress_L": 0.15,
        "mouthPress_R": 0.15,
    },
}
FOLD_STRENGTH = 1.0
HAIRLINE = (1126, 91)
SURFACE_MARKS = [
    ("Chin (estimate)", None, (1150, 593)),
    ("Temple near", 1871, (945, 238)),
    ("Temple far", 4071, (1217, 244)),
    ("Cheek near", 1153, (1036, 377)),
    ("Cheek far", 3428, (1225, 376)),
]
EXTRA = dad.EXTRA + [10527, 10270, 8207, 8482, 1641, 3850]
START = np.array(
    [
        [5, 0, 0, 2.69, 364, 327],
        [37, 0, 0, 2.69, 1140, 326],
        [90, 0, 0, 2.68, 1834, 320],
    ]
)
VIEWS = {
    "front": (20, 0, 660, 760),
    "three": (655, 0, 660, 760),
    "side": (1321, 0, 660, 760),
}
FRONT = {
    0: (183, 320),
    1: (185, 376),
    2: (195, 421),
    3: (207, 465),
    4: (233, 512),
    12: (464, 514),
    13: (494, 466),
    14: (508, 420),
    15: (518, 377),
    16: (524, 321),
    17: (229, 284),
    18: (253, 272),
    19: (284, 265),
    20: (312, 269),
    21: (336, 281),
    22: (397, 282),
    23: (420, 273),
    24: (451, 270),
    25: (481, 276),
    26: (507, 291),
    27: (369, 320),
    28: (370, 347),
    29: (371, 371),
    30: (372, 407),
    31: (333, 432),
    32: (335, 435),
    33: (371, 449),
    34: (397, 438),
    35: (408, 433),
    36: (237, 328),
    37: (265, 316),
    38: (298, 315),
    39: (333, 332),
    40: (303, 333),
    41: (264, 331),
    42: (407, 334),
    43: (430, 320),
    44: (461, 318),
    45: (491, 334),
    46: (461, 337),
    47: (427, 336),
    48: (297, 506),
    49: (321, 495),
    50: (350, 490),
    51: (369, 494),
    52: (387, 491),
    53: (416, 496),
    54: (438, 505),
    55: (417, 520),
    56: (389, 531),
    57: (368, 533),
    58: (344, 530),
    59: (319, 520),
    60: (303, 506),
    61: (338, 506),
    62: (368, 508),
    63: (404, 506),
    64: (433, 505),
    66: (368, 509),
    68: (304, 418),
    69: (435, 418),
    73: (127, 282),
    74: (563, 284),
    75: (170, 454),
    76: (520, 458),
    77: (97, 348),
    78: (584, 347),
    79: (169, 368),
    80: (527, 366),
}
THREE = {
    0: (940, 316),
    1: (942, 377),
    2: (956, 417),
    3: (974, 466),
    17: (1030, 285),
    18: (1055, 274),
    19: (1080, 265),
    20: (1105, 269),
    21: (1123, 282),
    22: (1189, 281),
    23: (1203, 271),
    24: (1217, 272),
    26: (1239, 282),
    27: (1140, 319),
    28: (1150, 349),
    29: (1165, 373),
    30: (1182, 402),
    31: (1136, 426),
    33: (1174, 442),
    35: (1199, 427),
    36: (1022, 328),
    37: (1056, 315),
    38: (1086, 313),
    39: (1112, 327),
    40: (1085, 332),
    41: (1055, 330),
    42: (1168, 329),
    43: (1188, 318),
    44: (1211, 317),
    45: (1228, 324),
    46: (1210, 334),
    47: (1187, 334),
    48: (1089, 505),
    49: (1116, 492),
    50: (1147, 487),
    51: (1163, 491),
    52: (1176, 486),
    53: (1190, 488),
    54: (1199, 497),
    55: (1185, 512),
    57: (1156, 528),
    59: (1112, 520),
    60: (1093, 504),
    62: (1162, 502),
    64: (1193, 497),
    66: (1162, 504),
    68: (1107, 409),
    69: (1211, 417),
    73: (803, 283),
    75: (861, 458),
    77: (759, 350),
    79: (872, 361),
}
PROFILE = {
    17: (1811, 280),
    19: (1831, 264),
    21: (1855, 268),
    27: (1848, 308),
    28: (1871, 345),
    29: (1893, 370),
    30: (1919, 405),
    31: (1851, 425),
    33: (1885, 440),
    36: (1796, 327),
    37: (1816, 316),
    38: (1834, 312),
    41: (1816, 328),
    48: (1842, 504),
    51: (1901, 481),
    57: (1893, 516),
    62: (1893, 499),
    66: (1893, 502),
    68: (1849, 408),
    73: (1565, 281),
    75: (1611, 455),
    77: (1516, 344),
    79: (1616, 365),
}


def contour(mm):
    """Bilateral soft tissue changes after the statistical fit."""
    import age_lines

    x, y, z = mm[:11248].T
    u = abs(x)

    def form(at, level, width, height):
        return np.exp(-(((u - at) / width) ** 2) - ((y - level) / height) ** 2)

    # The helix rises to the brow. The lobe hangs at the nasal floor.
    # Feather the root into the mastoid, leaving the parietal breadth alone.
    pinna = (
        smooth(48, 69, u)
        * smooth(-31, -74, z)
        * smooth(-158, -115, z)
        * smooth(-85, -48, y)
        * smooth(49, 10, y)
    )
    # Only the free rim stands out laterally.
    x += np.sign(x) * 6.4 * smooth(76, 93, u) * pinna
    z += pinna * (2.9 + 0.195 * (z + 88))
    y += pinna * (7.8 + 0.185 * y)
    # Follow the antihelix up from the lobe, with two shallow crura above
    # the concha. Only displace the exposed face of the pinna.
    ridge = -97 + 0.035 * (y + 14) ** 2
    helix = np.exp(-(((z - ridge) / 4.9) ** 2)) * smooth(-37, -26, y) * smooth(8, 0, y)
    fork = (
        np.exp(-(((y - 0.45 * (z + 88)) / 3.5) ** 2))
        * smooth(-97, -90, z)
        * smooth(-76, -85, z)
    )
    bowl = np.exp(-(((z + 85) / 7.8) ** 2) - ((y + 17) / 10.5) ** 2)
    x += np.sign(x) * pinna * (3.0 * helix + 1.95 * fork - 2.2 * bowl)

    temple = form(66, 20, 15, 24) * smooth(-86, -43, z)
    hollow = form(52, -45, 16, 17) * smooth(-60, -29, z)
    cheek = form(45, -21, 17, 11) * smooth(-47, -18, z)
    x += np.sign(x) * (-4.3 * temple - 5.7 * hollow + 2.4 * cheek)
    z += 4.6 * cheek - 5.4 * hollow + 1.7 * form(36, -31, 10, 16) * smooth(-18, 4, z)
    # Keep the jaw angles fixed. Widen the mental pad as it rolls under
    # the lower lip, with a softer transition to the mandibular body.
    chin = smooth(-37, 1, z) * smooth(-80, -99, y) * smooth(-130, -108, y)
    x += np.tanh(x / 13) * chin * 5.1 * smooth(54, 25, u)
    z += chin * (1.5 * form(18, -95, 16, 14) + 1.6 * form(0, -95, 14, 13))
    y -= chin * (1.4 * form(20, -104, 11, 10) - 0.2 * form(0, -105, 10, 10))
    trough = -12.8 + 0.019 * (u - 30) ** 2
    socket = smooth(-21, 1, z) * smooth(11, 21, u) * smooth(54, 43, u)

    def roll(line, width):
        return np.exp(-(((y - line) / width) ** 2))

    # Let the outer fold hang over the lid, but lightly: a heavy roll there
    # shades the whole socket and makes a mild man stern. Give the loose
    # lower skin a continuous convex surface down to the tear trough.
    overhang = smooth(24, 44, u)
    arch = 10.1 - 0.013 * (u - 32) ** 2 - 2.7 * overhang
    z += socket * (
        2.55 * roll(trough + 4.4, 4.6)
        - 0.95 * roll(trough - 0.6, 2.8)
        + (2.5 + 2.0 * overhang) * roll(arch, 4.1)
    )
    y -= socket * (
        (0.70 + 1.70 * overhang) * roll(arch, 4.8)
        + 1.45 * form(46, -1, 8, 6)
        + 0.85 * roll(-9, 4.1)
    )
    # Round the alae and tip. Keep the philtrum and lip seam at rest.
    wing = form(19, -36.5, 7.8, 8.7) * smooth(7, 18, z)
    tip = smooth(18, 30, z)
    x += np.sign(x) * 1.9 * wing
    z += 2.3 * wing + tip * (
        1.55 * form(3, -34, 8, 7)
        - 1.25 * form(12.8, -30, 3.8, 6.6)
        - 0.7 * form(0, -24, 9, 10)
    )
    y -= (0.62 * form(0, -43, 5, 4) + 1.75 * form(7, -40, 5, 5)) * tip
    y -= 1.55 * form(19, -39, 6, 5) * smooth(12, 22, z)
    # The philtrum flows out to a paired bow above a fuller, single lower pad.
    # Move the seam as one surface so the lips can still meet when speaking.
    bow = np.exp(-(((u - 7) / 5.6) ** 2))
    edge = -61.6 + 1.8 * bow - 0.006 * u**2
    lips = smooth(7, 18, z) * smooth(29, 14, u)
    z += lips * (
        2.85 * roll(-52, 9)
        + (2.35 + 0.78 * bow) * roll(edge - 1.3, 4.55)
        - 0.28 * roll(edge + 2.4, 2.2)
        + 3.2 * roll(-76.6 + 0.006 * u**2, 5.0)
        + 0.65 * roll(-80, 3.5)
    )
    y += lips * (
        (1.1 * bow - 0.47) * roll(-61, 4)
        - 1.05 * roll(-76, 4.7)
        - 1.04 * form(0, -68, 6.1, 3.5)
    )
    fold = 32 - 0.009 * (y + 69) ** 2
    z += (
        smooth(-22, -1, z)
        * smooth(-29, -42, y)
        * smooth(-82, -64, y)
        * (
            3.2 * np.exp(-(((u - fold - 4.8) / 7.2) ** 2))
            - 1.95 * np.exp(-(((u - fold) / 3.8) ** 2))
        )
    )
    # Lax planes below the outer eye and below the corner of the mouth.
    front = smooth(-28, -4, z)
    z += front * (
        1.15 * form(46, -8, 9, 4.8)
        - 0.92 * form(50, -13, 9, 3.7)
        + 1.45 * form(36, -70, 10, 11)
        - 1.12 * form(28, -74, 4.3, 9)
    )
    y -= front * (1.6 * form(42, -34, 12, 17) + 1.5 * form(33, -77, 13, 10))
    # The deep creases bend the skin itself. A soft roll stands above each one.
    for crease in age_lines.traced(CREASES):
        if crease["clay"]:
            gap, along, _ = age_lines.along_path(x, y, crease["points"])
            press = front * crease["depth"] * np.sin(np.pi * along.clip(0, 1)) ** 0.6
            z += press * (
                0.38 * np.exp(-(((gap - 3.4) / 1.9) ** 2))
                - 0.50 * np.exp(-((gap / 1.25) ** 2))
            )
    meet_lips(mm)


def meet_lips(mm):
    """Raise the lower lip to the upper one, or the teeth glint through the seam."""
    import face

    x, y, z = mm[:11248].T
    inner = mm[face.L[60:68]]
    upper, lower = inner[:5], inner[[0, 7, 6, 5, 4]]
    gap = np.interp(x, upper[:, 0], upper[:, 1] - lower[:, 1])
    below = y - np.interp(x, upper[:, 0], (upper[:, 1] + lower[:, 1]) / 2)
    near = (below < 0) * smooth(-8, -1, below) * smooth(3, 12, z)
    y += (gap + 0.3) * near * smooth(23.5, 19, abs(x))


def relax_collar(bm, eye_z):
    """Taper below the jaw and follow the paired muscles to the collarbones."""
    for v in bm.verts:
        x, y, z = v.co
        level = (z - eye_z) * 1000
        if not -193 < level < -46 or abs(x) > 0.106:
            continue
        # The long muscle behind the jaw stands out between two hollows. All
        # three run down from the ear towards the pit of the throat.
        drop = -level - 61
        muscle = (
            smooth(-46, -72, level)
            * smooth(-188, -150, level)
            * smooth(0.030, 0.044, abs(x))
        )
        for start, slope, deep, wide in (
            (-0.017, -0.13, 3.4, 5.4),
            (-0.011, -0.16, 1.8, 2.6),
        ):
            valley = 1000 * (y - start) - slope * drop
            v.co.x -= (
                np.sign(x) * 0.001 * muscle * deep * np.exp(-((valley / wide) ** 2))
            )
        ridge = 1000 * (y + 0.030) + 0.13 * drop
        v.co.x += np.sign(x) * 0.0030 * muscle * np.exp(-((ridge / 6.0) ** 2))
        if level > -61:
            continue
        w = (
            smooth(-193, -136, level)
            * smooth(-61, -109, level)
            * smooth(0.106, 0.064, abs(x))
        )
        v.co.x *= 1 - 0.233 * w
        line = abs(x) * 1000 - (24 + 0.39 * (level + 137))
        tendon = abs(x) * 1000 - (12 + 0.17 * (level + 137))
        # Loose skin hangs between the cords in soft rings.
        relief = (
            8.6 * np.exp(-((line / 7.0) ** 2))
            + 6.6 * np.exp(-((tendon / 5.2) ** 2))
            - 4.2 * np.exp(-((x / 0.009) ** 2))
            + 1.9 * np.sin(0.36 * level + (x / 0.035) ** 2)
        )
        v.co.y += w * (
            0.009 * smooth(0.020, -0.037, y)
            - 0.004 * smooth(0.040, 0.081, y)
            - 0.001 * smooth(0.036, -0.018, y) * relief
        )


BAKE_SOURCES = ("etebom", "age_lines", "work", "tufts")
SKIN_TINT = (1.22, 1.00, 0.87)
IRIS_RADIUS = 0.0052
CORNEA_RISE = (0.00042, 0.00042, 0.00038, 0.00032)


def complexion(g, v, L, colour, height, roughness):
    import age_lines

    return age_lines.skin(
        g,
        v,
        L,
        colour,
        height,
        roughness,
        strength=FOLD_STRENGTH,
        creases=age_lines.traced(CREASES),
    )


def blink_travel(across):
    # The ICT blink leaves 1.2 mm open on these lids. The inside corner
    # needs more travel than the outer fold. Part of it is spent at rest.
    whole = 1.04 + 0.28 * smooth(0.041, 0.025, across)
    return (whole - BLINK) / (1 - BLINK)


# The edge of the hair, traced in all three views and laid out flat around the
# crown. Degrees from the crown: to one side, then towards the face. The front
# is an uneven M: a thin forelock between two deep temples.
CROWN_POLE = np.array([0.0, 80.0, 25.0])
SCALP_EDGE = np.array(
    [
        [-3, 71.5],
        [7, 71],
        [15, 66],
        [21.5, 60],
        [25, 52],
        [24, 43],
        [23.5, 35],
        [28, 30],
        [38, 30.5],
        [49, 33],
        [57, 37],
        [64, 46],
        [70, 51],
        [78, 54],
        [88, 49],
        [97, 44.5],
        [105, 44],
        [113, 42],
        [123, 41],
        [124, 30],
        [113, 21],
        [101, 14],
        [94, -6],
        [91, -33],
        [90.5, -61],
        [90, -77],
        [86, -89],
        [77, -100],
        [60, -108],
        [42, -112],
        [-3, -115],
    ]
)
# How far in from that edge the coat is full, at the same corners, in mm.
SCALP_THIN = np.array(
    [16, 17, 19, 20, 20, 18, 14, 13, 14, 16, 18, 20, 22, 22, 20, 17]
    + [14, 11, 9, 7, 6, 5, 5, 6, 7, 8, 9, 10, 10, 10, 10]
)


def crown_map(x, y, z):
    """Where a point of the scalp lies on the flat map of the crown."""
    d = np.stack((abs(x), y, z), axis=-1) - CROWN_POLE
    d = d / np.linalg.norm(d, axis=-1, keepdims=True)
    lean = np.radians(20)
    ahead = d[..., 2] * np.sin(lean) - d[..., 1] * np.cos(lean)
    up = d[..., 2] * np.cos(lean) + d[..., 1] * np.sin(lean)
    angle = np.degrees(np.arccos(np.clip(up, -1, 1)))
    span = np.maximum(np.hypot(d[..., 0], ahead), 1e-9)
    return np.stack((angle * d[..., 0] / span, angle * ahead / span), axis=-1)


def scalp_edge(x, y, z):
    """Millimetres inside the hair's edge, and how wide the thin band is there."""
    q = crown_map(x, y, z)
    a, b = SCALP_EDGE[:-1], SCALP_EDGE[1:]
    side = b - a
    t = np.einsum("...ij,ij->...i", q[..., None, :] - a, side) / (side**2).sum(1)
    t = t.clip(0, 1)
    gap = np.linalg.norm(q[..., None, :] - a - t[..., None] * side, axis=-1)
    i = gap.argmin(axis=-1)
    near = np.take_along_axis(t, i[..., None], axis=-1)[..., 0]
    wide = SCALP_THIN[i] * (1 - near) + SCALP_THIN[i + 1] * near
    # Count the edges a ray to the side crosses. The map mirrors about zero.
    v = q[..., 1, None]
    over = (a[:, 1] > v) != (b[:, 1] > v)
    rise = np.where(side[:, 1] == 0, 1e-9, side[:, 1])
    at = a[:, 0] + (v - a[:, 1]) / rise * side[:, 0]
    inside = (over & (q[..., 0, None] < at)).sum(axis=-1) % 2 == 1
    # One degree of the map is about a millimetre and a half of skin.
    return 1.5 * np.where(inside, gap.min(axis=-1), -gap.min(axis=-1)), wide


def scalp_loft(x, y, z):
    """Height of the coat above the skull in millimetres, read from the outlines.

    It is low over the crown, fuller at the sides, fullest at the back
    corners, and rounds in to almost nothing at the nape.
    """
    across, back = abs(x), y - CROWN_POLE[1]
    around = np.degrees(np.arctan2(across, back))
    level = np.degrees(np.arctan2(z - CROWN_POLE[2], np.hypot(across, back)))
    ring = np.interp(
        around, [0, 25, 52, 75, 100, 130, 180], [13, 20, 31, 22, 16.5, 13, 11]
    )
    loft = ring + (10.5 - ring) * smooth(42, 82, level)
    # The back of the crown lies flat, above the fullest part.
    loft *= 1 - 0.46 * smooth(32, 8, around) * smooth(12, 34, level)
    return 1.6 + (loft - 1.6) * smooth(-56, -10, z)


def growth(surface, L, source):
    """A receding M, thin along its whole edge, with whiskers tight to the cheek."""
    import coils

    p, _, _, attr = surface
    x, y, z = (p - L[36:48].mean(0)).T * 1000
    inside, thin = scalp_edge(x, y, z)
    # The edge wanders by a few millimetres, as it does where hairs give up.
    inside += 1.6 * np.sin(0.41 * x + 0.23 * z) + 1.3 * np.sin(0.52 * y - 0.37 * z)
    jaw = attr["beard"]
    # Sparse short sideburns down to the angle, full on the chin. Avoid
    # floating fibres beneath the lips and behind the ear.
    u = abs(x)
    side = smooth(46, 61, u) * smooth(73, 64, u) * smooth(14, 43, y) * smooth(61, 51, y)
    side *= smooth(23, 3, z) * smooth(-71, -41, z)
    jaw = np.maximum(jaw * (1 - 0.12 * smooth(26, 47, u)), side * 0.79)
    # Leave a thumb's width of open cheek below each eye. From the side
    # the beard joins the temple, curving under the cheekbone to the chin.
    ridge = np.interp(u, [21, 32, 41, 52, 63], [-71, -62, -52, -34, -22])
    cheek = smooth(ridge + 10, ridge - 7, z) * smooth(19, 34, u)
    cheek *= smooth(68, 45, y) * smooth(-102, -81, z)
    jaw = np.maximum(jaw, 0.75 * cheek)
    # Skin shows through above the turn of the jaw and beside the ear.
    jaw *= 1 - 0.31 * smooth(26, 48, u) * smooth(-74, -32, z)
    lip = L[48:55] - L[36:48].mean(0)
    above = z - np.interp(x, lip[:, 0] * 1000, lip[:, 2] * 1000)
    moustache = smooth(30, 21, u) * smooth(0, 2, above) * smooth(14, 8, above)
    jaw = np.maximum(jaw, moustache * smooth(-7, -16, y))
    jaw *= 1 - 0.38 * smooth(33, 24, u) * smooth(-1, 3, above)
    # The moustache runs round the corner of the mouth into the beard.
    link = (
        np.exp(-(((u - 30) / 4.6) ** 2)) * smooth(7, 1, above) * smooth(-27, -18, above)
    )
    jaw = np.maximum(jaw, 0.82 * link * smooth(4, -6, y))
    # Broaden the white tuft below the chin without filling its dimple.
    tip = smooth(-61, -84, z) * smooth(50, 29, u) * smooth(41, 9, y)
    jaw = np.maximum(jaw, tip)
    jaw *= smooth(73, 57, y) * smooth(-114, -94, z)
    # In the closed pose the inner cheek lies within the same spatial
    # mask as the jaw. Only the outer ICT surface can bear whiskers.
    jaw[source >= 11248] = 0
    crown, beard, length = coils.groom(
        surface, L, True, edge=lambda *_: inside * 0.001 + 0.004, beard_density=jaw
    )
    crown *= 0.10 + 0.90 * smooth(0.12, 1.0, inside / thin)
    # The forelock is thin all through: the scalp shows between its curls.
    ahead = crown_map(x, y, z)[:, 1]
    crown *= 1 - 0.42 * smooth(24, 44, ahead) * smooth(32, 24, u) * smooth(40, 70, z)
    # Behind the ear the hair comes right up to it.
    behind = smooth(101, 107, y) * smooth(-1, 5, inside)
    crown = np.maximum(crown, behind * (0.10 + 0.90 * smooth(0.12, 1.0, inside / thin)))
    # The flared ear rises above the usual temple mask. Keep the helix clear.
    crown *= 1 - smooth(72, 76, u) * smooth(23, 17, z)
    ripple = np.sin(0.33 * x + 0.45 * y + 0.27 * z)
    scalp = 0.001 * scalp_loft(x, y, z) * (1 + 0.07 * ripple)
    # Short enough for the upper cheek to show through. The chin tuft
    # turns down in the same direction as the longer hair on the jaw.
    longest = smooth(47, 7, u) * smooth(-67, -86, z) * smooth(39, 9, y)
    whisker = (
        np.minimum(length, 0.0035) + tip * (0.011 + 0.001 * ripple) + longest * 0.011
    )
    length = np.where(crown > beard, scalp, whisker)
    return crown, beard, length


def prepare(sc, o, H, L, joints, out, size, _cameras, _R):
    import age_lines
    import bake
    import bpy
    import coils
    import hands
    import skin
    import strands
    import tufts
    import work

    work.sculpt(o, joints, L, hand_relief=1.35)
    age_lines.hands(o.data, joints)
    nails = hands.build(sc, o, joints)
    skin.masks(o.data, L, L[8, 2] - 0.06, sys.modules[__name__])
    o.modifiers.clear()
    bpy.context.view_layer.update()
    field = growth(strands.surface(o), L, bake.source_indices(o.data))
    o.data.attributes["scalp_tint"].data.foreach_set(
        "value", smooth(0.30, 1.0, field[0]).astype("f")
    )
    o.data.attributes["beard"].data.foreach_set("value", field[1].astype("f"))
    o.data.materials[0] = skin.skin(L, sys.modules[__name__])
    work.colour(o.data.materials[0])
    bake.unwrap(o, len(H))
    coils.undercoat(
        o,
        L,
        True,
        # Bare skin shows between the first curls. The roots start behind them.
        growth=(smooth(0.30, 1.0, field[0]), *field[1:]),
        inner_brow=0.46,
        tufts=tufts,
        root_colours=((0.121, 0.087, 0.059), (0.38, 0.29, 0.211)),
    )
    return bake.maps(o, out, size, sys.modules[__name__]), field, nails
