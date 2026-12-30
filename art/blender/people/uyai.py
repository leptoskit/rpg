"""Uyai at four. Pixel marks in the three neutral 1024 × 1536 drawings."""

from itertools import pairwise

import boy
import mixed_teeth
import numpy as np
from sculpt import smooth

NAME = "uyai"
AGE = 4
EXTRA = boy.EXTRA
ANATOMY = boy.ANATOMY
START = np.array(
    [[0, 0, 0, 5.33, 515, 626], [33, 0, 0, 5.13, 700, 618], [90, 0, 0, 5.03, 833, 586]]
)
# Use the same index order as the family, with no inferred hidden points.
FRONT = {
    0: (175, 622),
    1: (181, 701),
    2: (200, 778),
    3: (224, 846),
    4: (257, 909),
    5: (306, 966),
    6: (378, 1011),
    7: (449, 1043),
    8: (519, 1056),
    9: (587, 1044),
    10: (658, 1013),
    11: (721, 969),
    12: (770, 910),
    13: (806, 847),
    14: (827, 774),
    15: (842, 697),
    16: (852, 620),
    17: (259, 551),
    18: (298, 526),
    19: (348, 519),
    20: (395, 528),
    21: (445, 545),
    22: (590, 546),
    23: (637, 525),
    24: (691, 517),
    25: (731, 525),
    26: (774, 548),
    27: (519, 607),
    28: (520, 657),
    29: (522, 701),
    30: (524, 754),
    31: (461, 781),
    32: (490, 786),
    33: (522, 794),
    34: (553, 786),
    35: (585, 783),
    36: (302, 628),
    37: (342, 610),
    38: (397, 606),
    39: (446, 635),
    40: (397, 646),
    41: (344, 644),
    42: (598, 635),
    43: (644, 604),
    44: (695, 608),
    45: (738, 624),
    46: (695, 642),
    47: (645, 644),
    48: (421, 892),
    49: (459, 873),
    50: (500, 854),
    51: (522, 859),
    52: (546, 853),
    53: (584, 865),
    54: (621, 886),
    55: (583, 913),
    56: (555, 932),
    57: (521, 939),
    58: (485, 932),
    59: (458, 918),
    60: (434, 891),
    61: (484, 890),
    62: (523, 892),
    63: (562, 889),
    64: (612, 886),
    66: (523, 893),
    68: (432, 767),
    69: (615, 765),
    73: (144, 601),
    74: (888, 597),
    75: (189, 804),
    76: (842, 804),
    77: (133, 646),
    78: (903, 650),
}
THREE = {
    8: (703, 1028),
    17: (452, 546),
    18: (506, 518),
    19: (552, 511),
    20: (615, 519),
    21: (674, 539),
    22: (768, 538),
    23: (805, 516),
    24: (848, 512),
    25: (875, 520),
    26: (888, 539),
    27: (715, 605),
    28: (728, 661),
    29: (742, 698),
    30: (757, 735),
    31: (681, 765),
    32: (710, 769),
    33: (747, 778),
    34: (773, 768),
    35: (796, 763),
    36: (499, 623),
    37: (551, 600),
    38: (606, 593),
    39: (644, 629),
    40: (604, 639),
    41: (548, 636),
    42: (771, 626),
    43: (800, 599),
    44: (841, 591),
    45: (875, 610),
    46: (844, 631),
    47: (804, 634),
    48: (638, 879),
    49: (680, 857),
    50: (712, 838),
    51: (737, 844),
    52: (757, 831),
    53: (788, 846),
    54: (807, 865),
    55: (789, 895),
    56: (762, 912),
    57: (727, 918),
    58: (692, 911),
    59: (668, 896),
    60: (647, 876),
    62: (733, 869),
    64: (802, 865),
    66: (732, 870),
    68: (651, 754),
    69: (807, 753),
    73: (210, 583),
    75: (302, 805),
    77: (183, 642),
    79: (292, 705),
}
PROFILE = {
    8: (814, 994),
    19: (827, 483),
    21: (876, 508),
    27: (884, 570),
    28: (887, 611),
    29: (903, 655),
    30: (948, 703),
    31: (889, 740),
    33: (917, 745),
    36: (781, 593),
    37: (812, 580),
    38: (839, 565),
    41: (817, 609),
    48: (864, 848),
    50: (941, 801),
    51: (941, 810),
    57: (920, 879),
    60: (876, 843),
    62: (929, 833),
    68: (872, 729),
    70: (819, 235),
    71: (895, 347),
    72: (908, 462),
    73: (379, 568),
    75: (472, 795),
    77: (335, 632),
    79: (467, 691),
}
WARP_SMOOTHING = 5.0
BLINK = 0
REST = {
    "eyeBlink": 0.06,
    "eyeWide": 0.22,
    "eyeSquint": 0.02,
    "mouthPress": 0.15,
    "browDown": 0.0,
    "browInnerUp": 0.16,
}
BEARD = False
SCLERA = 0.94
SCLERA_WHITE = (0.188, 0.146, 0.110)
SCLERA_SHADOW = 0.0
IRIS_RADIUS = 0.00616
CORNEA_RISE = (0.00056, 0.00057, 0.00053, 0.00065)
LIMBUS_RECESS = 0.00026
GAZE = (-0.368, -1.12, 0.149)
ENAMEL = boy.ENAMEL
L0_BUDGET = 60_000
CLIPS = {"walk": ("Stand",)}
COVERED = {}
NECK = (0.746, 0.040, 0.782, 0.034)
JOIN_BAND = (0.745, 0.803)
TEETH_BUDGET = (1860, 810)
BAKE_SOURCES = (
    "uyai",
    "uyai_body",
    "boy_body",
    "boy",
    "tufts",
    "uyai_head",
    "uyai_hair",
)
LIP_TINT = 0.34
LIP_COAT = 0.23
PORE_SPACING = 0.0007
SPECULAR = 0.23
SKIN_TINT = (1.27, 1.02, 0.97)


def relief(p, d):
    """Keep a small, closed half-smile through the outer and inner loops."""
    d[48:68, 2] *= 0.4
    d[[48, 54, 60, 64], 1] += [1.35, 2.0, 1.35, 2.0]
    d[19:25, 2] = -0.8


def proportions(head):
    """Start with the family child cage, then round cheeks and shorten the jaw."""
    q = boy.proportions(head)
    x, y, z = (q * 1000).T
    cheek = np.exp(-(((abs(x) - 42) / 24) ** 2) - ((y + 33) / 24) ** 2) * smooth(
        -56, -3, z
    )
    jaw = smooth(-12, -94, y) * smooth(-120, -54, z)
    q[:, 0] += (np.sign(x) * cheek * 2.7 - x * 0.034 * jaw) / 1000
    q[:, 1] += (4.0 * jaw + 1.4 * cheek) / 1000
    q[:, 2] += (1.8 * cheek - 1.5 * jaw) / 1000
    return q


def soften(head):
    """Keep the socket rigid, round the jaw and roll the corners into a smile."""
    x, y, z = (head * 1000).T
    u = abs(x)
    front = smooth(-61, -13, z)
    eyes = smooth(-22, -8, y) * smooth(49, 27, y)
    eyes *= smooth(61, 47, u) * smooth(-39, -20, z)
    head[:, 1] += 0.0034 * eyes
    head[:, 0] -= np.sign(x) * 0.0013 * eyes * smooth(3, 14, u)
    ear = smooth(57, 74, u) * smooth(-27, -60, z) * smooth(32, 14, y)
    head[:, 0] -= np.sign(x) * ear * 0.0012
    head[:, 1] -= 0.002 * ear
    head[:, 2] += 0.009 * ear
    jaw = np.exp(-(((y + 70) / 17) ** 2) - ((u - 28) / 19) ** 2) * smooth(-85, -45, z)
    head[:, 0] += np.sign(x) * 0.0023 * jaw
    head[:, 2] += 0.0041 * jaw
    mouth = np.exp(-(((y + 51) / 16) ** 4)) * smooth(37, 18, u) * front
    corners = smooth(4, 22, u)
    head[:, 1] += mouth * (0.0026 + corners * (0.00225 + 0.00075 * np.tanh(x / 12)))
    head[:, 0] += 0.052 * x * mouth / 1000
    head[:, 2] += mouth * (0.00155 - 0.0027 * corners)
    pad = np.exp(-(((u - 28) / 15) ** 2) - ((y + 44) / 15) ** 2)
    head[:, 2] += front * 0.0047 * pad
    # Give the tip a softer lower dome and a shorter columella.
    tip = np.exp(-((x / 12) ** 2) - ((y + 24) / 9) ** 2) * smooth(1, 15, z)
    head[:, 1] -= 0.00062 * tip
    head[:, 2] += (
        0.003 * np.exp(-((x / 10.5) ** 2) - ((y + 27) / 6.3) ** 2) * smooth(8, 18, z)
    )
    head[:, 2] += 0.0022 * tip
    wing = np.exp(-(((u - 15) / 9) ** 2) - ((y + 28) / 6.5) ** 2) * smooth(-10, 4, z)
    head[:, 0] += np.sign(x) * 0.0016 * wing
    head[:, 2] += 0.002 * wing
    dome = np.exp(-(((u - 13) / 6.8) ** 2) - ((y + 26) / 6) ** 2) * smooth(-1, 8, z)
    head[:, 2] += 0.0025 * dome
    head[:, 1] += 0.00024 * dome
    opening = np.exp(-(((u - 12) / 6) ** 2) - ((y + 31) / 4.1) ** 2) * smooth(0, 8, z)
    head[:, 0] -= 0.49 * (u - 10.8) * np.sign(x) * opening / 1000
    head[:, 1] += 0.00091 * (y + 31.1) * opening
    # Widen the low bridge into the two alae.
    head[:, 2] += (
        0.0025 * np.exp(-(((u - 11) / 6) ** 2) - ((y + 19) / 8) ** 2) * smooth(0, 5, z)
    )
    # Round the transition from lip to chin, with less projection at the edges.
    chin = np.exp(-(((y + 71) / 13) ** 2)) * smooth(36, 13, u) * front
    head[:, 2] += 0.0026 * chin
    head[:, 1] += 0.00225 * np.exp(-(((y + 61) / 9) ** 2)) * smooth(21, 11, u) * front
    head[:, 1] += 0.0004 * mouth
    head[:, 1] += 0.00164 * corners * mouth
    lower = np.exp(-(((y + 59) / 6.5) ** 2)) * smooth(26, 15, u) * front
    head[:, 0] -= 0.11 * x * lower / 1000
    bow = np.exp(-(((u - 5) / 3.4) ** 2) - ((y + 43) / 3.2) ** 2) * front
    head[:, 1] += 0.00046 * bow
    head[:, 2] += 0.00066 * bow
    # At four the fullest cheek sits beside the mouth. The chin joins the
    # lower cheek in one curve, without a point or a hollow over the jaw.
    roundness = np.exp(-(((u - 43) / 17) ** 2) - ((y + 51) / 21) ** 2) * smooth(
        -58, -21, z
    )
    head[:, 2] += 0.0047 * roundness
    head[:, 0] += np.sign(x) * 0.0017 * roundness
    head[:, 1] += 0.0026 * smooth(-55, -82, y) * smooth(42, 19, u) * smooth(-50, -21, z)
    # The neck of the child carries the jaw without the deep side hollow.
    head[:, 0] += x * 0.055 * smooth(-61, -95, y) * smooth(51, 30, u) / 1000
    # A small roll just below the lower lid and its shadow on the cheek.
    span = np.exp(-(((u - 29) / 15) ** 4)) * front
    head[:, 2] += span * (
        0.00099 * np.exp(-(((y + 5.3) / 2.9) ** 2))
        - 0.00049 * np.exp(-(((y + 9) / 2.3) ** 2))
    )


def alae(head, faces):
    """Fair across the alar crease without flattening the nostril apertures."""
    p = head[:11248]
    x, y, z = (p * 1000).T
    w = np.exp(-(((abs(x) - 17.2) / 6.3) ** 2) - ((y + 26) / 8.6) ** 2) * smooth(
        -12, 2, z
    )
    a, b = np.array(
        [(i, j) for f in faces[:11144] for i, j in zip(f, f[1:] + f[:1], strict=True)]
    ).T
    n = np.maximum(1, np.bincount(a, minlength=len(p)))
    for _ in range(19):
        avg = np.stack([np.bincount(a, c[b], minlength=len(p)) / n for c in p.T], 1)
        p += 0.42 * w[:, None] * (avg - p)
    p[:, 2] += 0.0016 * w


def portrait(scan, fitted, faces, clay):
    import face
    import model

    head = boy.preserve_features(scan, fitted, face.L)
    boy.fair(head, faces)
    head -= head[face.L[36:48]].mean(0)
    soften(head)
    alae(head, faces)
    # Bring the two inner margins into contact. Follow the asymmetry of
    # the smile, fading to zero over the outer rolls of both lips.
    a = head[face.L[60:68]]
    inner = 0.5 * (a[:5] + a[[0, 7, 6, 5, 4]])
    x, y, z = head[:11248].T
    seam = np.interp(x, inner[:, 0], inner[:, 1])
    depth = np.interp(x, inner[:, 0], inner[:, 2])
    band = smooth(0.003, 0.00045, abs(y - seam)) * smooth(0.003, 0.0008, abs(z - depth))
    y -= 0.98 * (y - seam) * band * smooth(0.021, 0.014, abs(x))
    # Only milk teeth. Keep the cutting edges behind the closed upper lip.
    head[14062:21451, 2] -= 0.004
    for row in mixed_teeth.BOUNDS:
        for first, last in pairwise(row[1:-1]):
            crown = head[17039 + first : 17039 + last]
            crown -= (crown - crown.mean(0)) * [0.075, 0.21, 0.09]
    # Rest in the child's frame. The eyes stay spherical as the face shortens.
    head += [0, 0.883, 0.072]
    v = model.swap(head)
    skin = [q for q in faces[:11144] if v[q, 2].min() > 0.75]
    lining = faces[11144:14034]
    obj = model.mesh("Face", v[:14062], skin + lining, clay, 0)
    obj.data.attributes.new("part", "INT", "FACE").data.foreach_set(
        "value", [0] * len(skin) + [1] * len(lining)
    )
    return obj, v


class TEETH:
    tissue = mixed_teeth.tissue

    @staticmethod
    def mesh(head, faces, clay):
        import model

        ids = [i + 17039 for row in mixed_teeth.BOUNDS for i in range(row[1], row[-2])]
        index = {i: j for j, i in enumerate(ids)}
        quads = [[index[i] for i in f] for f in faces[17006:21496] if f[0] in index]
        teeth = model.mesh(
            "Milk teeth", head[ids], quads, clay or mixed_teeth.enamel(), 0
        )
        teeth.data.attributes.new("source", "INT", "POINT").data.foreach_set(
            "value", ids
        )
        return teeth


def preserve_face(points, landmarks):
    x, y, z = (points - landmarks[36:48].mean(0)).T
    lids = (abs(abs(x) - 0.027) < 0.018) & (abs(z) < 0.008)
    return boy.preserve_face(points, landmarks) | (lids & (y < 0.007))
