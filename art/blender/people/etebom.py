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
TONGUE = False
TOOTH_WIDTH = 1.0
ENAMEL = (0.33, 0.24, 0.15)
NAIL_EDGE = (0.33, 0.19, 0.107)
HAND_CREASE = 2.25
SCLERA = 0.95
SCLERA_SHADOW = 0.71
GAZE = (0.0, -1.6, 0.0)
BLINK = 0.0
LID_RELIEF = {"crease_height": 6.8, "lid_depth": 1.1}

PROFILE_FIT = "etebom_fit.toml"
MIRRORED = True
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

    temple = form(66, 20, 15, 24) * smooth(-86, -43, z)
    hollow = form(51, -44, 17, 18) * smooth(-61, -27, z)
    cheek = form(43, -20, 17, 12) * smooth(-47, -18, z)
    x += np.sign(x) * (-4.3 * temple - 4.8 * hollow + 1.2 * cheek)
    z += 3.3 * cheek - 3.9 * hollow
    mask = smooth(-16, 1, z)
    trough = -15 + 0.023 * (u - 31) ** 2
    socket = mask * smooth(14, 21, u) * smooth(52, 42, u)

    def roll(line, width):
        return np.exp(-(((y - line) / width) ** 2))

    z += socket * (
        2.1 * roll(trough + 3.8, 4.4)
        - 1.2 * roll(trough, 2.55)
        + 2.9 * roll(10 - 0.017 * (u - 32) ** 2, 4.4)
    )
    # Round the alae and tip. Keep the philtrum and lip seam at rest.
    wing = form(19, -37, 8.5, 8.5) * smooth(5, 19, z)
    x += np.sign(x) * 2.1 * wing
    z += 1.1 * wing + smooth(19, 30, z) * (
        1.35 * form(8, -32, 7, 8) - 0.5 * form(0, -27, 9, 13)
    )
    y += 1.2 * wing - 0.85 * form(8, -42, 6, 6) * smooth(11, 21, z)
    z += mask * (
        1.25 * form(10, -61, 13, 3.9)
        - 1.1 * form(8, -57, 16, 3.2)
        + 1.2 * form(0, -73, 18, 3.4)
    )
    fold = 33 - 0.011 * (y + 67) ** 2
    z += (
        smooth(-22, -1, z)
        * smooth(-31, -48, y)
        * smooth(-79, -61, y)
        * (
            2.7 * np.exp(-(((u - fold - 4.7) / 6.7) ** 2))
            - 1.45 * np.exp(-(((u - fold) / 3.6) ** 2))
        )
    )


def relax_collar(bm, eye_z):
    """Taper below the jaw and follow the paired muscles to the collarbones."""
    for v in bm.verts:
        x, y, z = v.co
        level = (z - eye_z) * 1000
        if not -193 < level < -61 or abs(x) > 0.106:
            continue
        w = (
            smooth(-193, -136, level)
            * smooth(-61, -109, level)
            * smooth(0.106, 0.064, abs(x))
        )
        v.co.x *= 1 - 0.233 * w
        line = abs(x) * 1000 - (25 + 0.39 * (level + 137))
        relief = 7.5 * np.exp(-((line / 7) ** 2)) - 3.2 * np.exp(-((x / 0.011) ** 2))
        v.co.y += w * (
            0.009 * smooth(0.020, -0.037, y)
            - 0.004 * smooth(0.040, 0.081, y)
            - 0.001 * smooth(0.036, -0.018, y) * relief
        )


BAKE_SOURCES = ("etebom", "age_lines", "work")
SKIN_TINT = (1.22, 1.00, 0.87)
OCCLUSION_STRENGTH = {"Curls and fibres": 0.36}
IRIS_RADIUS = 0.0052
CORNEA_RISE = (0.00042, 0.00042, 0.00038, 0.00032)


def complexion(g, v, L, colour, height, roughness):
    import age_lines

    return age_lines.skin(g, v, L, colour, height, roughness, strength=1.0)


def hairline(x, y):
    """Scalp boundary in millimetres from the eye centre."""
    theta = np.degrees(np.arctan2(abs(x), 76 - y))
    height = np.interp(
        theta,
        [0, 19, 34, 45, 53, 60, 68, 78, 95, 112, 140, 180],
        [92, 92, 91, 72, 60, 36, 12, -7, -11, -21, -43, -49],
    )
    height += (
        2.3 * np.sin(x * 0.17)
        + 1.7 * np.sin(y * 0.41 + x * 0.12)
        + 1.2 * np.cos(x * 0.61)
    )
    return height, theta


def growth(surface, L):
    """A receding arc, open through the crown, with whiskers tight to the cheek."""
    import coils

    p, _, _, attr = surface
    x, y, z = (p - L[36:48].mean(0)).T * 1000
    height, theta = hairline(x, y)
    chevron = smooth(88, 0, theta) * smooth(30, 77, z)
    jaw = attr["beard"]
    # Sparse short sideburns down to the angle, full on the chin. Avoid
    # floating fibres beneath the lips and behind the ear.
    u = abs(x)
    side = smooth(46, 61, u) * smooth(73, 64, u) * smooth(14, 43, y) * smooth(61, 51, y)
    side *= smooth(10, -8, z) * smooth(-71, -41, z)
    jaw = np.maximum(jaw * (1 - 0.31 * smooth(26, 47, u)), side * 0.63)
    # Broaden the white tuft below the chin without filling its dimple.
    tip = smooth(-61, -84, z) * smooth(50, 29, u) * smooth(41, 9, y)
    jaw = np.maximum(jaw, tip)
    jaw *= smooth(73, 57, y) * smooth(-114, -94, z)
    crown, beard, length = coils.groom(
        surface, L, True, edge=lambda *_: (z - height) * 0.001, beard_density=jaw
    )
    crown *= 1 - 0.28 * chevron
    length = np.where(
        crown > beard,
        length * 0.81,
        length * (1 - 0.32 * smooth(28, 55, u)) + 0.018 * tip,
    )
    return crown, beard, length


def prepare(sc, o, H, L, joints, out, size):
    import bake
    import bpy
    import coils
    import hands
    import skin
    import strands
    import work

    work.sculpt(o, joints, L, hand_relief=1.35)
    nails = hands.build(sc, o, joints)
    skin.masks(o.data, L, L[8, 2] - 0.06, sys.modules[__name__])
    o.modifiers.clear()
    bpy.context.view_layer.update()
    field = growth(strands.surface(o), L)
    o.data.attributes["scalp_tint"].data.foreach_set("value", field[0].astype("f"))
    o.data.attributes["beard"].data.foreach_set("value", field[1].astype("f"))
    o.data.materials[0] = skin.skin(L, sys.modules[__name__])
    work.colour(o.data.materials[0])
    bake.unwrap(o, len(H))
    coils.undercoat(
        o,
        L,
        True,
        growth=field,
        root_colours=((0.052, 0.036, 0.028), (0.235, 0.198, 0.162)),
    )
    return bake.maps(o, out, size, sys.modules[__name__]), field, nails
