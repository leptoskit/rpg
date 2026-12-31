"""Mma Nkoyo. Surface landmarks on the 1983 × 793 turnaround, in pixels."""

import sys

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
TOOTH_WIDTH = 1.0
GAZE = (0, -1.6, -0.12)
SCLERA = 0.85
BLINK = 0.0
# The folds are drawn in contour below.
LID_RELIEF = {"crease_depth": 0, "lid_depth": 0}
IRIS_RADIUS = 0.0057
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


def hair_edge(angle):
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
    return z - hair_edge(angle), angle


def curl_edge(angle):
    """Millimetres from the eyes up to the edge of her loose curls, by that angle."""
    # They reach down the temple, well in front of the rows, to the opening
    # of the ear. They rise over the ear, and lie below the rows at the nape.
    return np.interp(
        abs(angle),
        [0, 15, 35, 47, 59, 68, 73, 77, 82, 88, 95, 104, 112, 119, 130, 154, 180],
        [73, 76, 61, 49, 34, 19, 5, -11, -5, 10, 19, 20, 20, -12, -32, -53, -72],
    )


def loose(x, y, z):
    """How thickly loose curls lie on the skin, and how silver they are.

    The third value is nought at their outer edge and one at the hairline.
    The last is one where the ear begins, behind the sideburn.
    """
    above, angle = scalp_edge(x, y, z)
    band = np.maximum(hair_edge(angle) - curl_edge(angle), 5.0)
    rise = 1 + above / band
    thick = smooth(0.0, 0.7, rise) * smooth(44.0, 22.0, above)
    # Behind the ears they are still dark.
    return thick, smooth(125.0, 105.0, angle), rise, smooth(88.0, 96.0, angle)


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


BAKE_SOURCES = ("nkoyo", "age_lines", "work", "soft", "drawn_skin", "head_light")
L0_HAIR_BUDGET = 26000
SKIN_TINT = (1.60, 1.25, 1.22)
# The clay takes FOLD_STRENGTH. A normal map under skin that scatters light
# needs more to show the same line.
SKIN_FOLDS = 0.8
ENAMEL = (0.40, 0.31, 0.21)
NAIL_EDGE = (0.33, 0.19, 0.107)
HAND_CREASE = 1.7
SCLERA_WHITE = (0.27, 0.165, 0.080)
# The picture of the iris is stored as it is displayed, so these are far
# brighter than the brown they give.
IRIS_COLOUR = (0.21, 0.145, 0.080)
IRIS_VEIL = 0.10
IRIS_LIMBUS = 0.50
EYE_STAIN = 0.60
LASH_TINT = 0.55
SCLERA_SHADOW = 0.60
# Raised moles on her left cheek, the largest under the eye: millimetres from
# the eyes across, back and up, then the radius.
MOLES = (
    (35.1, -3.5, -16.6, 1.6),
    (45.2, -3.6, -23.3, 0.75),
    (51.6, -2.4, -38.9, 0.5),
)


# The colour of her skin on average, over her forehead, cheeks, nose and chin.
SKIN_MEAN = np.array([0.210, 0.080, 0.039])
# Where her hair begins on the drawing, from her right ear over her forehead to
# her left, and from her forehead to the back of her sideburn in the profile.
HAIR_FROM = {
    "front": (
        [172, 186, 190, 192, 195, 200, 208, 218, 232, 250, 270, 300, 330]
        + [360, 390, 410, 428, 445, 455, 463, 470, 474, 478, 484, 496],
        [390, 360, 340, 320, 300, 285, 268, 255, 246, 240, 236, 238, 238]
        + [236, 238, 243, 253, 268, 282, 300, 320, 340, 360, 380, 400],
    ),
    "side": (
        [1440, 1470, 1500, 1520, 1535, 1550, 1560, 1570, 1580, 1596, 1610, 1625]
        + [1650, 1700, 1720, 1730, 1745],
        [230, 236, 250, 270, 290, 310, 340, 370, 395, 408, 388, 368]
        + [356, 362, 400, 450, 540],
    ),
}
# Her eye in the profile, which the front view does not trace.
EYE_SIDE = [
    [1428, 384],
    [1436, 379],
    [1452, 382],
    [1470, 394],
    [1452, 399],
    [1436, 397],
]


def drawn_picture(view, ref, plain, camera, corner, config):
    """Her own colours off one view of the drawing, without its light."""
    import drawn_skin

    h, w = ref.shape[:2]
    x, y = np.meshgrid(np.arange(w) + 0.5 + corner[0], np.arange(h) + 0.5 + corner[1])
    edge = np.interp(x, *HAIR_FROM[view])
    hair = smooth(3, -4, y - edge)
    outlines = config["outlines"]["lids"]["front"]
    if view == "front":
        openings = [outlines["right"][1], outlines["left"][1]]
        lips = next(q for q in config["soft"]["line"] if q["name"] == "lip edge")
        mouth = drawn_skin.polygon(np.array(lips["front"]) - corner, w, h)
    else:
        openings, mouth = [EYE_SIDE], np.zeros((h, w), bool)
    eyes = np.zeros((h, w), bool)
    for line in openings:
        eyes |= drawn_skin.polygon(np.array(line) - corner, w, h)
    from skin_from_target import blur

    mouth = smooth(0.2, 0.8, blur(mouth.astype(float), 2))
    eyes = smooth(0.02, 0.3, blur(eyes.astype(float), 1))
    # The moles are raised, so they are drawn on the skin and not from here.
    moles = np.zeros((h, w))
    if view == "front":
        for u, v, r in ((406.4, 427, 5.0), (427, 442.6, 3.5)):
            moles = np.maximum(moles, smooth(r, 0.6 * r, np.hypot(x - u, y - v)))
    across = (1 - mouth) * (1 - eyes) * smooth(4, 20, y - edge)
    colour = drawn_skin.unlight(
        ref, plain, across, hair, SKIN_MEAN, 0.115 + 0.045 * mouth
    )
    # The corner of a nostril is black in the drawing. The hole is in the clay.
    floor = 0.22 * SKIN_MEAN
    colour = np.maximum(colour, floor * (1 - hair)[:, :, None])
    colour = drawn_skin.fill(colour, (1 - eyes) * (1 - moles), (2, 4, 8))
    return colour.clip(0, 0.8)


def ears(o):
    """Mark the shell of each ear, which her hair stays clear of."""
    me = o.data
    p = np.array([v.co for v in me.vertices])
    source = np.empty(len(p), np.int32)
    me.attributes["source"].data.foreach_get("value", source)
    # Left of her cheek and right of it, what stands far off a smooth head.
    skin = source < 9409
    ring = [set() for _ in p]
    for a, b in (e.vertices for e in me.edges):
        ring[a].add(b)
        ring[b].add(a)
    even = p.copy()
    near = skin & (abs(p[:, 0]) > 0.05)
    ids = np.flatnonzero(near)
    beside = [np.array(sorted(ring[i])) for i in ids]
    for _ in range(60):
        even[ids] = [even[b].mean(0) for b in beside]
    off = np.linalg.norm(p - even, axis=1)
    print("Ear stands off", round(1000 * float(off.max()), 1), flush=True)
    me.attributes.new("shell", "FLOAT", "POINT").data.foreach_set(
        "value", smooth(0.002, 0.005, off).astype("f")
    )


def drawn_where(points, L, mesh):
    """How much of each point takes its colour from the drawing."""

    def mask(name):
        values = np.empty(len(points), "f")
        mesh.attributes[name].data.foreach_get("value", values)
        return values

    x, y, z = 1000 * (points - L[36:48].mean(0)).T
    above = scalp_edge(x, y, z)[0]
    # The skin under her jaw is in its shade, which would leave a dark line
    # round her face. Past the first of each row her scalp is under the hair.
    down = np.array([-vertex.normal.z for vertex in mesh.vertices])
    under = smooth(0.30, 0.70, down) * smooth(-62, -72, z)
    seen = smooth(84, 68, above) * (1 - under)
    return mask("face") * (1 - mask("shell")) * seen


def complexion(g, v, L, colour, height, roughness):
    import age_lines

    # Her cheeks are the warmest of her face, and a little lighter.
    colour = g.mix(g.mul(g.at("cheek"), 0.30), colour, (0.30, 0.105, 0.052))
    colour, height, roughness = age_lines.skin(
        g,
        v,
        L,
        colour,
        height,
        roughness,
        strength=SKIN_FOLDS,
        creases=age_lines.traced(CREASES),
    )
    # Her upper lip is a darker brown than her skin and the lower one is
    # rosier. They part along a line that rises to the corners.
    x, _, z = (g.n("SeparateXYZ", i, Vector=v) for i in range(3))
    middle, corner = (float(L[pair, 2].mean()) for pair in ([62, 66], [48, 54]))
    half = float(abs(L[[48, 54], 0] - L[62, 0]).mean())
    across = g.add(x, -float(L[62, 0]))
    seam = g.add(middle, g.mul(g.mul(across, across), (corner - middle) / half**2))
    above = g.ma("SUBTRACT", z, seam)
    lip = g.at("lip")
    upper = g.mul(lip, g.step(-0.0005, 0.0015, above))
    colour = g.mix(g.mul(upper, 0.55), colour, (0.050, 0.021, 0.015))
    lower = g.mul(lip, g.step(0.0005, -0.0015, above))
    colour = g.mix(g.mul(lower, 0.42), colour, (0.19, 0.058, 0.044))
    # Her lips are dry. Glossy, they took the sky's colour in the shade.
    roughness = g.add(roughness, g.mul(lip, 0.10))
    # Her loose hair is thin, and the skin under it is in its shade: that
    # skin, still her own brown, is most of what shows from across a room.
    # The silver curls are cards that lie over it. Behind her ears the hair
    # is thick, and what shows under it is its dark roots.
    lock = g.step(0.30, 0.70, g.noise(v, 0.0022, 3.0))
    for name, root in (
        ("haze", (0.062, 0.027, 0.016)),
        ("nape", (0.030, 0.022, 0.018)),
    ):
        veil = g.mul(g.at(name), g.add(0.55, g.mul(lock, 0.40)))
        colour = g.mix(veil, colour, root)
        roughness = g.add(roughness, g.mul(veil, 0.25))
    # The finest of the silver curls are painted on that skin: the level
    # lines of a noise are thin, kinked loops. A card's strand is lost below
    # a pixel across, and paint only goes soft.
    # A line covers four times its half width in the noise, whatever the
    # size of the noise: two lines of 0.016 are an eighth of the skin. Each is
    # a lock of hairs more than half a millimetre wide, and grey: thin white
    # lines were lost at a pixel to the millimetre.
    curls = None
    for size, shift in ((0.0075, (0.0, 0.0, 0.0)), (0.0105, (0.31, 0.17, 0.53))):
        at = g.n("VectorMath", 0, {"operation": "ADD"}, _0=v, _1=shift)
        swell = g.noise(at, size, 1.0)
        line = g.step(0.016, 0.007, g.ma("ABSOLUTE", g.add(swell, -0.5)))
        curls = line if curls is None else g.ma("MAXIMUM", curls, line)
    colour = g.mix(g.mul(curls, g.mul(g.at("haze"), 0.34)), colour, (0.27, 0.215, 0.17))
    # Where the drawing shows her, her colour is the drawing's own.
    import bpy
    import drawn_skin

    pictures = [
        (f"drawn_{view}", bpy.data.images[f"drawn_{view}"]) for view in drawn_skin.VIEWS
    ]
    colour, _ = drawn_skin.apply(g, pictures, colour)
    eye = L[36:48].mean(0)
    for *centre, radius in MOLES:
        at = tuple(float(c) for c in eye + np.array(centre) / 1000)
        away = g.n("VectorMath", 1, {"operation": "DISTANCE"}, _0=v, _1=at)
        mole = g.step(0.001 * radius, 0.0006 * radius, away)
        colour = g.mix(g.mul(mole, 0.94), colour, (0.019, 0.009, 0.007))
        # A low dome with a slight sheen.
        dome = g.step(0.0011 * radius, 0.0, away)
        height = g.add(height, g.mul(dome, 0.4 * radius))
        roughness = g.add(roughness, g.mul(mole, -0.10))
    return colour, height, roughness


def growth(surface, L, source):
    """Dark roots where the rows cover her scalp, then the bed of her loose hair.

    The bed comes twice: under the silver curls, and under the dark ones
    behind her ears. It starts thin at the edge of the curls, is whole by the
    hairline, and runs on under the first of each row.
    """
    p = surface[0]
    x, y, z = (p - L[36:48].mean(0)).T * 1000
    above = scalp_edge(x, y, z)[0]
    inside = (
        above + 1.4 * np.sin(0.41 * x + 0.23 * z) + 1.1 * np.sin(0.52 * y - 0.37 * z)
    )
    # The scalp is in the shade of the rows from where they begin, and
    # covered by them further in.
    crown = 0.25 * smooth(2.0, 14.0, inside) + 0.75 * smooth(38.0, 58.0, inside)
    _, pale, rise, behind = loose(x, y, z)
    bed = smooth(0.0, 0.5, rise) * smooth(46.0, 26.0, above)
    crown[source >= 11248] = bed[source >= 11248] = 0
    return (
        (crown, np.zeros(len(p)), np.full(len(p), 0.004)),
        bed * pale,
        bed * (1 - pale),
        behind,
    )


def prepare(sc, o, H, L, joints, out, size, cameras, R):
    import tomllib
    from pathlib import Path

    import age_lines
    import bake
    import bpy
    import coils
    import drawn_skin
    import hands
    import nkoyo_braids
    import skin
    import strands
    import work

    profile = sys.modules[__name__]
    work.sculpt(o, joints, L)
    age_lines.hands(o.data, joints)
    nails = hands.build(sc, o, joints)
    skin.masks(o.data, L, L[8, 2] - 0.06, profile)
    o.modifiers.clear()
    bpy.context.view_layer.update()
    ears(o)
    field, *veils, behind = growth(strands.surface(o), L, bake.source_indices(o.data))
    o.data.attributes["scalp_tint"].data.foreach_set("value", field[0].astype("f"))
    ear = np.zeros(len(field[0]), "f")
    o.data.attributes["ear"].data.foreach_get("value", ear)
    for name, veil in zip(("haze", "nape"), veils):
        o.data.attributes.new(name, "FLOAT", "POINT").data.foreach_set(
            "value", (veil * (1 - ear * behind)).astype("f")
        )
    fit = tomllib.loads(Path(__file__).with_name(PROFILE_FIT).read_text())
    nkoyo_braids.swell(o, L)
    drawn_skin.paint(o, L, R, cameras, profile, fit, H, out / "drawn")
    o.data.materials[0] = skin.skin(L, profile)
    work.colour(o.data.materials[0])
    bake.unwrap(o, len(H))
    # The hair on her scalp is pulled flat. Her brows come from the drawing.
    coils.undercoat(
        o,
        L,
        growth=field,
        brow_shadow=0,
        root_colours=((0.014, 0.010, 0.008), (0.060, 0.050, 0.044)),
    )
    return bake.maps(o, out, size, profile), field, nails


def groom(o, L, out, growth, cameras, R):
    import nkoyo_braids

    return nkoyo_braids.build(o, L, out, growth, cameras, R)
