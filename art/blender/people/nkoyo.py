"""Mma Nkoyo. Surface landmarks on the 1983 × 793 turnaround, in pixels."""

import dad
import mum
import numpy as np
from sculpt import smooth

NAME = "nkoyo"
AGE = 60
TURNAROUND = "target_nkoyo_turnaround.png"
WORK = "target_nkoyo_portrait.png"
BODY = mum.BODY
HEAD_SCALE = 1.0
BEARD = False
TONGUE = False
GAZE = (0, -1.6, -0.12)
SCLERA = 0.95
BLINK = 0.0
LID_RELIEF = {"crease_height": 7.0, "lid_depth": 0.8}
IRIS_RADIUS = 0.00535
CORNEA_RISE = (0.00042, 0.00042, 0.00038, 0.00032)
PROFILE_FIT = "nkoyo_fit.toml"
MIRRORED = True
EXTRA = dad.EXTRA + [10527, 10270, 8207, 8482, 1641, 3850]
START = np.array(
    [
        [-1, 0, -1, 2.25, 328, 384],
        [-37, 0, -3, 2.25, 861, 390],
        [-90, 0, 0, 2.25, 1448, 391],
    ]
)
VIEWS = {
    "front": (0, 0, 660, 760),
    "three": (660, 0, 660, 760),
    "side": (1323, 0, 660, 760),
}
FRONT = {
    0: (181, 377),
    1: (184, 419),
    2: (191, 459),
    3: (202, 498),
    4: (218, 530),
    5: (239, 554),
    6: (267, 578),
    7: (294, 593),
    8: (328, 601),
    9: (365, 595),
    10: (391, 578),
    11: (416, 554),
    12: (437, 529),
    13: (453, 499),
    14: (466, 464),
    15: (474, 426),
    16: (476, 384),
    17: (217, 346),
    18: (235, 335),
    19: (252, 334),
    20: (274, 341),
    21: (301, 352),
    22: (359, 352),
    23: (380, 343),
    24: (400, 340),
    25: (421, 342),
    26: (442, 353),
    27: (328, 378),
    28: (328, 401),
    29: (329, 420),
    30: (329, 451),
    31: (295, 466),
    32: (307, 471),
    33: (329, 476),
    34: (350, 473),
    35: (364, 468),
    36: (224, 382),
    37: (245, 374),
    38: (273, 375),
    39: (298, 390),
    40: (275, 390),
    41: (244, 389),
    42: (366, 393),
    43: (386, 381),
    44: (413, 380),
    45: (439, 387),
    46: (415, 396),
    47: (387, 396),
    48: (267, 516),
    49: (287, 509),
    50: (314, 505),
    51: (328, 508),
    52: (345, 506),
    53: (368, 510),
    54: (389, 518),
    55: (367, 532),
    56: (345, 539),
    57: (328, 541),
    58: (309, 538),
    59: (287, 532),
    60: (271, 518),
    62: (328, 523),
    64: (385, 520),
    66: (328, 524),
    68: (280, 457),
    69: (380, 458),
    73: (161, 349),
    74: (493, 351),
    75: (183, 470),
    76: (470, 472),
    77: (152, 384),
    78: (507, 386),
    79: (183, 409),
    80: (476, 409),
}
THREE = {
    16: (1064, 398),
    15: (1055, 438),
    14: (1041, 480),
    13: (1018, 519),
    12: (995, 548),
    10: (933, 591),
    8: (847, 604),
    17: (799, 341),
    19: (810, 337),
    21: (836, 352),
    22: (890, 362),
    24: (941, 347),
    26: (992, 361),
    27: (848, 384),
    28: (842, 404),
    29: (834, 425),
    30: (817, 452),
    33: (837, 478),
    35: (875, 474),
    36: (784, 378),
    37: (796, 374),
    38: (812, 377),
    39: (832, 389),
    40: (819, 390),
    41: (803, 387),
    42: (890, 398),
    43: (908, 386),
    44: (940, 388),
    45: (970, 400),
    46: (940, 404),
    47: (912, 403),
    48: (798, 512),
    51: (829, 507),
    54: (899, 524),
    57: (838, 542),
    60: (803, 515),
    62: (832, 524),
    64: (895, 524),
    66: (832, 525),
    68: (808, 453),
    69: (903, 460),
    74: (1106, 358),
    76: (1074, 483),
    78: (1135, 399),
    80: (1065, 417),
}
PROFILE = {
    22: (1412, 348),
    24: (1433, 347),
    26: (1472, 359),
    27: (1410, 382),
    28: (1405, 409),
    29: (1390, 433),
    30: (1373, 456),
    33: (1398, 476),
    35: (1416, 472),
    43: (1434, 385),
    44: (1450, 390),
    45: (1476, 398),
    46: (1451, 400),
    51: (1388, 507),
    54: (1450, 524),
    57: (1391, 533),
    62: (1395, 521),
    66: (1395, 522),
    69: (1423, 463),
    74: (1666, 358),
    76: (1627, 483),
    78: (1697, 414),
    80: (1615, 418),
}

FOLD_STRENGTH = 0.78
HAIRLINE = (896, 242)
SURFACE_MARKS = [
    ("Chin", None, THREE[8]),
    ("Temple near", 4071, (1055, 315)),
    ("Temple far", 1871, (803, 303)),
    ("Cheek near", 3428, (975, 441)),
    ("Cheek far", 1153, (787, 423)),
]


def scalp_boundary(x, y):
    angle = np.degrees(np.arctan2(abs(x), 72 - y))
    return np.interp(
        angle, [0, 23, 43, 60, 76, 95, 120, 180], [67, 62, 51, 27, 4, -8, -49, -68]
    ), angle


def contour(mm):
    """Support full cheek pads, heavy upper lids and a soft closed mouth."""
    x, y, z = mm[:11248].T
    u = abs(x)

    def pad(cx, cy, rx, ry):
        return np.exp(-(((u - cx) / rx) ** 2) - ((y - cy) / ry) ** 2)

    # The high helix emerges below the braid. Carry the rim up to the
    # eyebrow, while the lobe ends level with the base of her nose.
    ear = (smooth(46, 67, u) * smooth(-38, -73, z) * smooth(-149, -114, z)
           * smooth(43, 11, y) * smooth(-74, -43, y))
    y += ear * (9.1 + 0.145 * y)
    z += ear * (6 + 0.13 * (z + 85))
    x += np.sign(x) * ear * (1.6 * pad(75, -12, 9, 7) - 1.7 * pad(71, -25, 8, 6))
    front = smooth(-36, -5, z)
    cheek = pad(43, -29, 22, 19) * smooth(-50, -14, z)
    jowl = pad(46, -60, 23, 26) * smooth(-58, -24, z)
    x += np.sign(x) * (2.9 * cheek + 5.35 * jowl)
    z += 6.1 * cheek + 3.8 * jowl
    y -= 2.7 * jowl
    # Turn from the side of the ala down towards the mouth corner.
    line = 19.5 + 12 * np.sin(np.clip((-y - 32) / 39, 0, 1) * 1.58)
    bend = smooth(-26, -41, y) * smooth(-86, -66, y) * front
    z += bend * (3.2 * pad(line + 7, -53, 7.5, 25) - 3.2 * pad(line, -55, 3.6, 26))
    wing = pad(19, -33, 7, 9) * smooth(4, 14, z)
    x += np.sign(x) * 2.4 * wing
    z += 2.3 * wing + front * pad(0, -32, 12, 7) * 1.9
    y -= 1.55 * front * pad(1, -31, 18, 10)
    # Loose skin folds over the outer half of the lash line. The lower
    # bag turns under towards the nose, ending well above the cheek.
    outside = smooth(25, 44, u)
    orbit = smooth(-20, 1, z) * smooth(10, 19, u) * smooth(57, 44, u)
    upper = 10.8 - 0.013 * (u - 31) ** 2 - 2.8 * outside
    lower = -15.2 + 0.019 * (u - 30) ** 2
    hood = pad(35, upper, 23, 4.9)
    z += orbit * (
        (3.4 + 3.4 * outside) * hood
        + 3.0 * pad(31, lower + 5, 21, 6.2)
        - 1.4 * pad(31, lower - 1, 22, 2.9)
    )
    y -= orbit * ((0.9 + 2.7 * outside) * hood + 1.7 * pad(46, -1, 9, 6))
    # A broad mental pad and a shallow groove below the lip.
    z += front * (3.9 * pad(2, -61, 20, 12) - 1.5 * pad(8, -85, 19, 12) - 0.86 * pad(2, -74, 19, 3.6))
    x += np.tanh(x / 10) * front * 2.4 * pad(20, -85, 16, 14)


def relax_collar(bm, eye_z):
    """Paired cords converge as the neck widens into the clavicles."""
    for vertex in bm.verts:
        x, y, z = vertex.co
        level = (z - eye_z) * 1000
        if not -193 < level < -57 or abs(x) > 0.090:
            continue
        w = (
            smooth(-193, -137, level)
            * smooth(-57, -103, level)
            * smooth(0.09, 0.056, abs(x))
        )
        strand = abs(x) * 1000 - (25 + 0.42 * (level + 130))
        band = np.exp(-((strand / 7.1) ** 2))
        throat = np.exp(-((x / 0.012) ** 2))
        ring = np.cos(0.368 * level + (x / 0.031) ** 2)
        vertex.co.y -= (
            0.001 * w * smooth(0.046, -0.005, y) * (7.9 * band - 2.8 * throat + 0.75 * ring)
        )
