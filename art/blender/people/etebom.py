"""Etebom Asuquo, measured on the approved 1122 × 1402 seated portrait."""

import sys

import dad
import numpy as np
from sculpt import smooth

EXTRA = dad.EXTRA
NAME = "etebom"
TURNAROUND = "target_etebom_portrait.png"
WORK = TURNAROUND
AGE = 74
BODY = [-1.9, -1.9, 0.2, -0.3]
HEAD_SCALE = 1.07
BEARD = True
HAIR = "tight_coils"
TONGUE = False
TOOTH_WIDTH = 1.0
ENAMEL = (0.33, 0.24, 0.15)
NAIL_EDGE = (0.33, 0.19, 0.107)
HAND_CREASE = 2.25
SCLERA = 0.95
SCLERA_SHADOW = 0.71
GAZE = (-0.64, -1.31, -0.148)
BLINK = -0.095
REST = {"browDown": 0.0}
LID_RELIEF = {"crease_height": 6.0, "lid_depth": 1.36}

# Only the three-quarter camera is observed. Do not invent a reverse view
# or turn a beard silhouette into the shape of the jaw underneath it.
START = np.array(
    [[0, 0, 0, 2.0, 560, 232], [32, 2, -1.5, 1.98, 574, 233], [90, 0, 0, 2.0, 560, 232]]
)
FRONT = {}
PROFILE = {}
THREE = {
    0: (445, 224),
    1: (447, 256),
    2: (451, 286),
    3: (461, 316),
    4: (475, 344),
    5: (493, 364),
    6: (517, 385),
    7: (546, 399),
    8: (573, 406),
    17: (480, 202),
    18: (496, 191),
    19: (518, 187),
    20: (541, 193),
    21: (558, 205),
    22: (606, 206),
    23: (624, 197),
    24: (643, 196),
    25: (657, 201),
    26: (665, 207),
    27: (585, 229),
    28: (590, 251),
    29: (598, 266),
    30: (605, 286),
    31: (560, 304),
    32: (579, 308),
    33: (599, 312),
    34: (613, 310),
    35: (625, 305),
    36: (492, 230),
    37: (514, 225),
    38: (537, 227),
    39: (555, 236),
    40: (536, 238),
    41: (514, 236),
    42: (604, 238),
    43: (622, 232),
    44: (641, 231),
    45: (654, 237),
    46: (641, 241),
    47: (620, 241),
    48: (521, 342),
    49: (544, 342),
    50: (565, 342),
    51: (578, 346),
    52: (589, 344),
    53: (606, 347),
    54: (617, 352),
    55: (604, 361),
    56: (585, 367),
    57: (573, 368),
    58: (552, 364),
    59: (535, 355),
    60: (529, 345),
    61: (554, 350),
    62: (575, 353),
    63: (597, 353),
    64: (613, 353),
    66: (575, 354),
    68: (548, 291),
    69: (632, 299),
    73: (367, 191),
    75: (401, 305),
    77: (352, 230),
    79: (418, 249),
}
VIEWS = {"three": (302, 0, 438, 506, -32, 574, 233, 1.98)}
# Independent spans (mm) set the lens scale and bound the hidden side.
ANATOMY = [
    (45, 36, 0, 94, 1.6),
    (42, 39, 0, 34, 1.6),
    (-2, -1, 0, 48, 1.6),
    (54, 48, 0, 56, 1.6),
    (27, 33, 1, 47, 1.2),
    (33, 8, 1, 59, 1.4),
    (33, 51, 1, 17, 1),
    (51, 57, 1, 15, 1.7),
    (30, 33, 2, 14, 1.5),
    (51, 8, 2, 11, 1.4),
    (57, 8, 2, 8, 1.4),
    (51, 33, 2, 5, 1.3),
    (27, 39, 2, 10, 1.0),
    (27, 42, 2, 10, 1.0),
    (13, 3, 0, 118, 1.5),
]


def relief(p, d):
    # Set the seam a little higher on his right. Keep hidden depth close
    # to the fitted arch, since there is no side view to triangulate.
    d[48:68, 2] *= 0.38
    d[48:68, 1] += np.clip(-p[48:68, 0] / 26, -1, 1) * 1.45
    d[[48, 54, 60, 64], 1] += [3.4, 2.6, 2.4, 1.9]
    d[55:60, 1] -= 1.4
    d[30, 1] -= 4.2
    d[30, 2] -= 1.0
    d[33, 1] -= 2.6
    d[[31, 35, 68, 69], 2] += 2.7
    d[[36, 45], 0] += [-1.7, 1.7]
    d[[37, 38, 43, 44], 2] += 0.55
    d[[40, 41, 46, 47], 2] += 0.56
    d[19:25, 2] += 0.55
    d[19:25, 1] += [-1.6, 0.4, 4.0, 3.4, 0.55, -2.3]
    d[28:31, 0] += [0.6, 1.0, 0.85]


def contour(mm):
    """Shape the soft tissue in eye-relative ICT coordinates, millimetres."""
    x, y, z = mm[:11248].T
    u = abs(x)

    def spot(a, b, w, h):
        return np.exp(-(((u - a) / w) ** 2) - ((y - b) / h) ** 2)

    temple = spot(66, 17, 14, 22) * smooth(-69, -35, z)
    hollow = spot(49, -40, 16, 17) * smooth(-36, -8, z)
    cheek = spot(46, -19, 18, 11) * smooth(-32, -9, z)
    x += np.sign(x) * (-4.1 * temple - 1.5 * hollow + 2.1 * cheek)
    z += 4.4 * cheek - 1.5 * hollow
    z += 4.25 * spot(35, -31, 16, 15) * smooth(-25, 3, z)
    z += 2.55 * spot(18, -32, 10, 6) * smooth(5, 14, z)
    y -= 1.65 * spot(7, -30, 12, 9) * smooth(15, 24, z)
    z += 1.65 * spot(8, -61, 19, 9) * smooth(3, 12, z)
    # His smile starts at one corner, lifting the cheek above it.
    y += (2.2 - 0.019 * x) * spot(33, -44, 16, 18) * smooth(-17, 4, z)
    # The lower bag sits above an oblique tear trough and a high cheek.
    skin = smooth(-20, 0, z)
    z += skin * (
        2.6 * spot(32, -9, 16, 4)
        - 1.4 * spot(31, -13.8, 15, 2.2)
        + 1.1 * spot(32, 10, 19, 5.5)
        + 0.6 * spot(14, 13, 8, 9)
    )
    # Fold runs down past the corner of the mouth, with a roll outside.
    fold = 22 + 0.48 * (-y - 36) - 0.006 * (y + 49) ** 2
    z += (
        skin
        * smooth(-30, -43, y)
        * smooth(-75, -57, y)
        * (
            1.35 * np.exp(-(((u - fold - 5) / 4.6) ** 2))
            - 1.35 * np.exp(-(((u - fold) / 2.6) ** 2))
        )
    )
    ear = smooth(61, 77, u) * smooth(-46, -72, z) * smooth(58, 39, abs(y))
    y += (10.4 + 0.052 * y) * ear
    x -= (1.6 + 1.5 * smooth(-18, -43, y)) * np.sign(x) * ear
    z += 4.5 * ear * smooth(0, -42, y)


def relax_collar(bm, eye_z):
    """Thin the neck below the ear, stopping short of the clavicles."""
    for v in bm.verts:
        x, y, z = v.co
        h = 1000 * (z - eye_z)
        if not (-193 < h < -65 and abs(x) < 0.10):
            continue
        w = smooth(-193, -147, h) * smooth(-65, -109, h) * smooth(0.1, 0.061, abs(x))
        v.co.x *= 1 - 0.24 * w
        v.co.y += w * (0.009 * smooth(0.02, -0.029, y) - 0.005 * smooth(0.04, 0.08, y))
        tendon = abs(x) * 1000 - (34 + (h + 145) * 0.46)
        cord = np.exp(-((tendon / 8.5) ** 2))
        throat = np.exp(-((x / 0.009) ** 2) - ((h + 132) / 19) ** 2)
        v.co.y -= w * smooth(-0.009, -0.049, y) * (0.006 * cord + 0.003 * throat)


BAKE_SOURCES = ("etebom", "age_lines", "work")
SKIN_TINT = (1.22, 1.00, 0.87)
OCCLUSION_STRENGTH = {"Curls and fibres": 0.36}
IRIS_RADIUS = 0.0052
CORNEA_RISE = (0.00042, 0.00042, 0.00038, 0.00032)


def complexion(g, v, L, colour, height, roughness):
    import age_lines

    return age_lines.skin(g, v, L, colour, height, roughness, strength=1.0)


def growth(surface, L):
    """A receding arc, open through the crown, with whiskers tight to the cheek."""
    import coils

    p, _, _, attr = surface
    x, y, z = (p - L[36:48].mean(0)).T * 1000
    theta = np.degrees(np.arctan2(abs(x), 76 - y))
    height = np.interp(
        theta,
        [0, 19, 34, 45, 53, 60, 68, 78, 95, 112, 140, 180],
        [82, 84, 85, 70, 60, 36, 12, -7, -11, -21, -43, -49],
    )
    height += (
        2.3 * np.sin(x * 0.17)
        + 1.7 * np.sin(y * 0.41 + x * 0.12)
        + 1.2 * np.cos(x * 0.61)
    )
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
