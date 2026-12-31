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
CREASES = "nkoyo_creases.toml"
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


def hairline(angle):
    """Millimetres from the eyes up to the hairline, by the angle round the crown."""
    # Level across the forehead, down the temple to the tip of the sideburn
    # at 98 degrees, over the ear, and down behind it to the nape.
    return np.interp(
        abs(angle),
        [0, 30, 55, 77, 85, 92, 98, 104, 112, 119, 136, 180],
        [77, 76, 70, 58, 46, 26, 4, 20, 20, -4, -28, -60],
    )


def scalp_edge(x, y, z):
    """Millimetres above the hairline, and the angle round the crown."""
    angle = np.degrees(np.arctan2(abs(x), 72 - y))
    return z - hairline(angle), angle


# The fold from the wing of the nose round the corner of the mouth, in
# millimetres from the eyes: height, then distance from the middle.
SMILE_FOLD = np.array(
    [
        [-74, 34],
        [-68, 38],
        [-62, 40.2],
        [-55, 40],
        [-46, 36.4],
        [-36.5, 30],
        [-26, 23.5],
    ]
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
    # It stands more upright than the younger one, and its lobe hangs round
    # and free of the jaw.
    lean = np.radians(4.0) * ear
    up, back = lean * (z + 88), lean * (y + 8)
    y -= up
    z += back
    lobe = ear * smooth(-38, -47, y) * smooth(-68, -76, z)
    y -= 5.0 * lobe
    x += np.sign(x) * 1.2 * lobe

    # Her cheeks are full and round in front. The fullness runs right up to
    # the smile fold and ends there, over a crease. This is most of her warmth.
    beside = u - np.interp(y, *SMILE_FOLD.T)
    along = front * smooth(-22, -30, y) * smooth(-76, -58, y)
    full = smooth(-1.5, 4.5, beside) * np.exp(-(((beside.clip(4.5) - 4.5) / 17) ** 2))
    z += along * (3.5 * full - 0.7 * np.exp(-((beside / 3.5) ** 2)))
    z += front * 2.5 * np.exp(-(((u - 40) / 14) ** 2) - ((y + 31) / 13) ** 2)

    socket = smooth(-22, -2, z) * smooth(9, 18, u) * smooth(60, 50, u)
    # The brow runs down into the nose without a deep pit beside the bridge.
    z += 1.8 * np.exp(-(((u - 17) / 6) ** 2) - ((y - 8) / 8) ** 2) * front
    # The inner corner runs on towards the nose, past the pink of the eye.
    corner = np.exp(-(((u - 19) / 4.5) ** 2) - ((y + 3.5) / 4) ** 2)
    x -= np.sign(x) * smooth(-22, -8, z) * 2.2 * corner
    # A shallow bag. The smiling cheek fills the hollow under it.
    z += socket * 0.6 * ridge(-8.4, 3.8)
    z += front * 1.6 * np.exp(-(((u - 31) / 12) ** 2) - ((y + 15.5) / 5) ** 2)
    # Fallen cheeks are fullest beside the mouth, below the cheekbone.
    fallen = np.exp(-(((u - 45) / 15) ** 2) - ((y + 47) / 17) ** 2)
    z += smooth(-58, -22, z) * 2.4 * fallen
    # The nose is short from tip to cheek: its wings sit well forward.
    z += 3.6 * front * np.exp(-(((u - 21) / 6.5) ** 2) - ((y + 34) / 8.5) ** 2)
    # The tip is broad and round and the wings are thick. Both hang a little,
    # so the nostrils hardly show from in front.
    z += front * 2.0 * np.exp(-(((u - 8.5) / 6.5) ** 2) - ((y + 33) / 6.5) ** 2)
    z += front * 1.4 * np.exp(-(((u - 19.5) / 5.5) ** 2) - ((y + 35.5) / 6) ** 2)
    rim = smooth(3, 7, u) * smooth(24, 18, u)
    y -= front * 3.4 * ridge(-36.5, 3.2) * rim * smooth(13, 18, z)
    y += front * 1.0 * ridge(-41.5, 2.0) * rim * smooth(19, 15, z)
    z += front * 1.2 * np.exp(-(((u - 17) / 4.5) ** 2) - ((y + 38) / 4) ** 2)
    # The bridge is broad and low between the eyes and the tip.
    z += (
        front
        * 2.0
        * np.exp(-(((u - 11) / 5) ** 2))
        * smooth(0, -8, y)
        * smooth(-30, -22, y)
    )
    # A clear groove runs round each wing and into the smile fold.
    turn = np.hypot(u - 14.5, (y + 34.5) * 0.92)
    z -= 1.9 * front * np.exp(-(((turn - 10.6) / 1.9) ** 2)) * smooth(17, 22, u)
    # The lip above the mouth is long and rounded.
    z += front * 0.6 * ridge(-48, 4.5) * smooth(27, 14, u)
    # The mouth rests in a faint smile, a clear bow over two full lips.
    y += front * 1.7 * smooth(9, 27, u) * smooth(40, 30, u) * ridge(-60, 8)
    # The skin under the lower lip is full, and leads into the pad of the chin.
    z += front * 1.8 * ridge(-79 + 0.004 * u**2, 3.4) * smooth(30, 9, u)
    level_brow(mm)


# How far each row of skin over a lid stands out, and how far it slides in
# over the row inside it, in millimetres. Rows count out from the lashes. The
# fourth lies on the traced fold, and the skin beyond it hangs over.
HOOD = (
    (0.0, 0.0),
    (0.0, 0.0),
    (-0.3, 0.0),
    (-0.8, 0.0),
    (0.9, 1.0),
    (1.6, 0.9),
    (1.8, 0.6),
    (1.6, 0.3),
    (1.3, 0.0),
    (1.0, 0.0),
    (0.7, 0.0),
    (0.4, 0.0),
    (0.2, 0.0),
)
# Her face is not one half mirrored. Her left eye is a little more closed, her
# right brow arches higher and her smile is higher on the right. Each is a
# share of a face shape, added once the mirrored face is fitted.
UNEVEN = {
    "eyeBlink_L": 0.08,
    "eyeBlink_R": -0.05,
    "browOuterUp_R": 0.20,
    "browDown_L": 0.12,
    "mouthSmile_L": 0.09,
}
# One edge of each lid's loop of vertices, as in the fit file.
LIDS = ((1963, 609), (4163, 2850))


def edges(mm):
    """The crisp forms that hang from the traced lines, once those are placed."""
    import bases
    import face
    import refine
    import soft

    faces = bases.topology()[:11144]
    skin = mm[:9409]
    # Soft skin from under the brow rests on each lid and covers its outer third.
    for lid in LIDS:
        loop = refine.loop(faces, *lid)
        eye = mm[loop].mean(0)
        ball = eye - [0, 0, 12]
        rows = soft.rings(faces, mm[:11248], loop, len(HOOD))
        for row, (out, slide) in zip(rows, HOOD):
            x, y, _ = mm[row].T
            across = (x - eye[0]) * np.sign(eye[0])
            outer = smooth(4, 13, across)
            # Only the skin over the eye folds, from a little way out of the
            # inner corner to past the outer one. It is fullest over the
            # outer half, or the two sides slope to the nose like a frown.
            over = smooth(1 - 4 * outer, 3.5 - 4 * outer, y - eye[1])
            start = -9 if out > 0 else -13
            hold = over * smooth(start, start + 9, across) * smooth(21, 15, across)
            away = mm[row] - ball
            away /= np.linalg.norm(away, axis=1, keepdims=True)
            inward = eye[:2] - mm[row, :2]
            inward /= np.linalg.norm(inward, axis=1, keepdims=True)
            mm[row] += (hold * out * (1 + 0.3 * outer))[:, None] * away
            mm[row, :2] += (hold * slide * (1 + 0.4 * outer))[:, None] * inward

    # The lips have an edge all round: a rim over the upper one, a full lower
    # one that rolls outward, and corners that sit in small dimples.
    marks = mm[np.array(face.L)[48:68]]
    x, y, z = skin.T
    u = abs(x)

    def line(order):
        return np.interp(x, marks[order, 0], marks[order, 1])

    top, low = line([0, 1, 2, 3, 4, 5, 6]), line([0, 11, 10, 9, 8, 7, 6])
    meet = (line([0, 12, 13, 14, 15, 16, 6]) + line([0, 19, 18, 17, 16, 6])) / 2
    front = smooth(-36, -5, z)
    lips = front * smooth(marks[6, 0] - 1, marks[6, 0] - 8, u)
    above, below = y - top, low - y
    upper = ((top - y) / (top - meet).clip(0.5)).clip(0, 1)
    lower = ((meet - y) / (meet - low).clip(0.5)).clip(0, 1)
    # The upper lip has a rim along its top edge and slopes back from it to
    # the parting. The lower one is set back under the parting, swells to a
    # full roll along its rim, and turns under over a soft shadow.
    roll = np.interp(lower, [0, 0.2, 0.45, 0.7, 1], [-0.6, -1.1, -0.4, 0.5, 0.7])
    z += lips * (
        0.7 * np.exp(-((above / 0.9) ** 2))
        + np.where(
            y < meet,
            roll * smooth(1.6, -0.4, below),
            -0.6 * smooth(0.3, 1.0, upper),
        )
        + 0.3 * np.exp(-((below / 0.9) ** 2))
        - 0.5 * np.exp(-(((below - 2.2) / 1.6) ** 2))
    )
    # The skin over the upper lip is long and rounded, and the skin under the
    # lower one is full: in profile it stands nearly as far forward as the lip.
    z += (
        front
        * smooth(30, 10, u)
        * (
            1.7 * np.exp(-(((above - 6) / 4.5) ** 2))
            + 1.8 * np.exp(-(((below - 5.6) / 4.5) ** 2))
        )
    )
    for corner in (marks[0], marks[6]):
        beside = np.hypot(x - corner[0] - 3.5 * np.sign(corner[0]), y - corner[1] - 0.5)
        z -= front * 1.0 * np.exp(-((beside / 3.0) ** 2))
    for name, amount in UNEVEN.items():
        mm[:11248] += amount * face.delta(name)[:11248]


def level_brow(mm):
    """Smooth the skin between the brows. Two bumps there read as a frown."""
    import bases

    x, y, z = mm[:11248].T
    hold = smooth(24, 14, abs(x)) * smooth(3, 9, y) * smooth(31, 24, y)
    hold *= smooth(-5, 0, z)
    inside = np.flatnonzero(hold > 0.01)
    member = np.zeros(11248, bool)
    member[inside] = True
    beside = {int(i): set() for i in inside}
    for quad in bases.topology()[:11144]:
        for a, b in zip(quad, [*quad[1:], quad[0]]):
            if member[a]:
                beside[a].add(b)
            if member[b]:
                beside[b].add(a)
    near = [np.array(sorted(beside[int(i)])) for i in inside]
    for _ in range(16):
        mean = np.array([z[n].mean() for n in near])
        z[inside] += 0.6 * hold[inside] * (mean - z[inside])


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
