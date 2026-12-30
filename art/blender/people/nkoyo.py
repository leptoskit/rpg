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
# The folds are drawn in contour below.
LID_RELIEF = {"crease_depth": 0, "lid_depth": 0}
IRIS_RADIUS = 0.00535
CORNEA_RISE = (0.00042, 0.00042, 0.00038, 0.00032)
PROFILE_FIT = "nkoyo_fit.toml"
MIRRORED = True
EXTRA = dad.EXTRA + [10527, 10270, 8207, 8482, 1641, 3850]
START = np.array(
    [
        # The third view is not a true profile. The far lashes show.
        [0, -1, -2, 2.20, 334, 386],
        [-29, -3, -2.5, 2.16, 868, 390],
        [-79, 0, 0, 2.12, 1440, 394],
    ]
)
VIEWS = {
    "front": (0, 0, 660, 760),
    "three": (660, 0, 660, 760),
    "side": (1323, 0, 660, 760),
}
FRONT = {
    0: (184, 388),
    1: (186, 420),
    2: (190.4, 460),
    3: (197, 500),
    4: (212, 533),
    5: (232, 563),
    6: (262, 593),
    7: (294, 608.5),
    8: (330, 612),
    9: (365, 604.6),
    10: (396, 586),
    11: (421, 562),
    12: (447, 529),
    13: (460, 500),
    14: (471.5, 464),
    15: (478.7, 426),
    16: (481, 388),
    17: (214, 345),
    18: (235, 335),
    19: (248, 328),
    20: (274, 341),
    21: (300, 352),
    22: (362, 354),
    23: (380, 343),
    24: (402, 343),
    25: (421, 342),
    26: (447, 355),
    27: (334, 380),
    28: (334, 402),
    29: (334, 426),
    30: (333.5, 452),
    31: (298, 466),
    32: (314, 471),
    33: (334, 477),
    34: (353, 471),
    35: (368, 466),
    36: (229, 381.5),
    37: (244, 373.5),
    38: (270, 372.5),
    39: (296, 393),
    40: (272, 391),
    41: (246, 387),
    42: (370, 398),
    43: (389, 380),
    44: (418, 379),
    45: (438, 389.5),
    46: (417, 397),
    47: (390, 397),
    48: (270, 514),
    49: (293, 508.5),
    50: (315, 503.5),
    51: (331, 506.5),
    52: (347, 503.5),
    53: (367, 510),
    54: (389, 520),
    55: (367, 534),
    56: (348, 540.5),
    57: (330, 541.5),
    58: (312, 539.5),
    59: (291, 531),
    60: (276, 516),
    62: (330, 523.5),
    64: (384, 521),
    66: (330, 524.5),
    68: (283, 457),
    69: (381.8, 457),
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
    15: (1056, 492),
    14: (1042, 518),
    13: (1018, 547),
    12: (995, 568),
    10: (940, 598),
    8: (862, 611),
    17: (788, 334),
    19: (803, 331),
    21: (834, 357),
    22: (906, 359),
    24: (942, 350),
    26: (994, 362),
    27: (867, 384),
    28: (863, 404),
    29: (857, 430),
    30: (848, 455),
    33: (853, 478),
    35: (890, 473),
    36: (790, 378),
    37: (797, 372),
    38: (816, 373),
    39: (839, 395.5),
    40: (822, 391),
    41: (802, 388),
    42: (904, 402),
    43: (916, 385.5),
    44: (942, 387),
    45: (964, 399),
    46: (945, 403.5),
    47: (918, 403),
    48: (819, 517),
    51: (847, 509),
    54: (918, 524.5),
    57: (853, 542),
    60: (822, 519),
    62: (848, 524),
    64: (912, 524.5),
    66: (848, 525),
    68: (814, 456),
    69: (903.6, 460),
    74: (1106, 358),
    76: (1074, 483),
    78: (1135, 399),
    80: (1065, 417),
}
PROFILE = {
    22: (1414, 350),
    24: (1433, 342),
    26: (1466, 350),
    27: (1413.7, 382),
    28: (1406, 407),
    29: (1388, 428),
    30: (1372, 451),
    33: (1396, 474),
    35: (1416, 469),
    43: (1434, 383),
    44: (1449, 386.5),
    45: (1467, 394),
    46: (1450, 398),
    51: (1383.6, 506.5),
    54: (1436, 522.5),
    57: (1387.5, 541),
    62: (1391, 521),
    66: (1391, 522.5),
    69: (1421, 461),
    74: (1666, 358),
    76: (1627, 483),
    78: (1697, 414),
    80: (1615, 418),
}

FOLD_STRENGTH = 0.38
HAIRLINE = (896, 242)
SURFACE_MARKS = [
    ("Chin", None, THREE[8]),
    ("Temple near", 4071, (1055, 315)),
    ("Temple far", 1871, (803, 303)),
    ("Cheek near", 3428, (975, 441)),
    ("Cheek far", 1153, (787, 423)),
]


def scalp_edge(x, y, z):
    """Millimetres above the hairline, by the angle round the crown."""
    angle = np.degrees(np.arctan2(abs(x), 72 - y))
    height = np.interp(
        angle, [0, 23, 43, 60, 76, 95, 120, 180], [67, 62, 51, 27, 4, -8, -49, -68]
    )
    return z - height, angle


# The fold from the wing of the nose round the corner of the mouth, in
# millimetres from the eyes: height, then distance from the middle.
SMILE_FOLD = np.array(
    [[-72, 30], [-66, 34], [-60, 37], [-54, 37.3], [-49, 36], [-44, 33], [-35, 27.5]]
)


def contour(mm):
    """Age the younger face. The outlines pull it back on to the drawing."""
    x, y, z = mm[:11248].T
    u = abs(x)
    front = smooth(-36, -5, z)

    def ridge(line, width):
        return np.exp(-(((y - line) / width) ** 2))

    ear = (
        smooth(46, 67, u)
        * smooth(-38, -73, z)
        * smooth(-149, -114, z)
        * smooth(43, 11, y)
        * smooth(-84, -58, y)
    )
    y += ear * (12.1 + 0.017 * y)

    # Skin that slid down with the cheek stops at the fold and rolls over it.
    beside = u - np.interp(y, *SMILE_FOLD.T)
    along = front * smooth(-26, -37, y) * smooth(-76, -54, y)
    low = smooth(-50, -68, y)
    z += along * (
        2.6 * np.exp(-(((beside - 9) / 9) ** 2))
        - 1.7 * np.exp(-((beside / (3.4 + 2.6 * low)) ** 2)) * (1 - 0.55 * low)
    )

    socket = smooth(-22, -2, z) * smooth(9, 18, u) * smooth(60, 50, u)
    outer = smooth(34, 50, u)
    # The upper lid hangs in one soft fold. It covers the outer corner.
    crease = 10.2 - 0.011 * (u - 29) ** 2
    hood = ridge(crease + 4.4, 4.8)
    z += socket * ((2.0 + 1.8 * outer) * hood - 0.2 * ridge(crease - 0.8, 2.6))
    y -= socket * (1.0 + 2.2 * outer) * hood
    # The brow runs down into the nose without a deep pit beside the bridge.
    z += 1.8 * np.exp(-(((u - 17) / 6) ** 2) - ((y - 8) / 8) ** 2) * front
    # The inner corner runs on towards the nose, past the pink of the eye.
    corner = np.exp(-(((u - 19) / 4.5) ** 2) - ((y + 3.5) / 4) ** 2)
    x -= np.sign(x) * smooth(-22, -8, z) * 2.2 * corner
    # A shallow bag, and the trough that runs out from the inner corner.
    trough = -15 + 0.010 * (u - 27) ** 2
    z += socket * (1.3 * ridge(-8.4, 3.8) - 0.7 * ridge(trough, 4.2))
    # Fallen cheeks are fullest beside the mouth, below the cheekbone.
    fallen = np.exp(-(((u - 45) / 15) ** 2) - ((y + 47) / 17) ** 2)
    z += smooth(-58, -22, z) * 2.4 * fallen
    # The nose is short from tip to cheek: its wings sit well forward.
    z += 3.6 * front * np.exp(-(((u - 21) / 6.5) ** 2) - ((y + 34) / 8.5) ** 2)
    # A clear groove runs round each wing and into the smile fold.
    turn = np.hypot(u - 14.5, (y + 34.5) * 0.92)
    z -= 1.9 * front * np.exp(-(((turn - 10.6) / 1.9) ** 2)) * smooth(17, 22, u)
    # The lip above the mouth is long and rounded.
    z += front * 0.6 * ridge(-48, 4.5) * smooth(27, 14, u)
    # The mouth rests in a faint smile, a clear bow over two full lips.
    y += front * 1.7 * smooth(9, 27, u) * smooth(40, 30, u) * ridge(-60, 8)
    bow = -54.8 - 0.0098 * u**2 + 1.0 * np.exp(-(((u - 7) / 3.6) ** 2))
    z += (
        front
        * smooth(28, 18, u)
        * (
            1.7 * ridge(bow - 3.4, 2.4)
            - 0.8 * ridge(bow + 1.2, 1.6)
            + 1.0 * ridge(-65.6 + 0.009 * u**2, 2.6)
        )
    )

    # The skin under the lower lip is full, and leads into the pad of the chin.
    z += front * 0.6 * ridge(-79 + 0.004 * u**2, 3.4) * smooth(30, 9, u)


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
            0.001
            * w
            * smooth(0.046, -0.005, y)
            * (7.9 * band - 2.8 * throat + 0.75 * ring)
        )
