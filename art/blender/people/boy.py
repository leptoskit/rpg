"""The boy. Observations on the upper row of the 1672 × 1882 turnaround."""

import boy_laugh
import mixed_teeth as TEETH
import numpy as np

EXTRA = [4853, 5312, 8435, 8315, 1398, 8122, 7395, 7486, 6759, 7670, 6943, 7511, 6784]
START = np.array(
    [[5, 0, 2, 2.11, 225, 384], [40, 0, 1, 2.10, 722, 381], [88, 0, 0, 2.10, 1186, 381]]
)
FRONT = {
    0: (91, 386),
    1: (94, 420),
    2: (102, 461),
    8: (228, 566),
    14: (335, 457),
    15: (343, 422),
    16: (346, 382),
    17: (124, 353),
    18: (140, 347),
    19: (156, 344),
    20: (180, 348),
    21: (201, 354),
    22: (252, 351),
    23: (271, 344),
    24: (299, 339),
    25: (314, 341),
    26: (326, 347),
    27: (228, 377),
    28: (228, 395),
    29: (229, 411),
    30: (230, 434),
    31: (207, 450),
    32: (218, 452),
    33: (231, 456),
    34: (242, 452),
    35: (255, 448),
    36: (138, 388),
    37: (155, 379),
    38: (179, 378),
    39: (197, 390),
    40: (180, 394),
    41: (155, 394),
    42: (258, 388),
    43: (274, 375),
    44: (297, 373),
    45: (316, 381),
    46: (298, 389),
    47: (274, 391),
    48: (186, 498),
    49: (201, 487),
    50: (222, 481),
    51: (231, 483),
    52: (241, 481),
    53: (261, 484),
    54: (276, 493),
    55: (260, 507),
    56: (245, 514),
    57: (231, 516),
    58: (215, 515),
    59: (201, 509),
    60: (192, 498),
    61: (216, 496),
    62: (232, 497),
    63: (249, 495),
    64: (271, 493),
    66: (232, 498),
    68: (195, 444),
    69: (267, 441),
    73: (56, 373),
    74: (377, 364),
    75: (91, 468),
    76: (348, 462),
    77: (46, 394),
    78: (385, 383),
}
THREE = {
    8: (722, 559),
    17: (631, 352),
    18: (648, 346),
    19: (668, 340),
    20: (695, 342),
    21: (723, 350),
    22: (762, 348),
    23: (776, 340),
    24: (789, 337),
    27: (747, 372),
    28: (752, 392),
    29: (756, 408),
    30: (775, 430),
    31: (729, 446),
    32: (740, 446),
    33: (751, 450),
    34: (762, 447),
    35: (771, 442),
    36: (649, 386),
    37: (667, 378),
    38: (693, 375),
    39: (708, 386),
    40: (690, 392),
    41: (668, 390),
    42: (755, 384),
    43: (768, 372),
    44: (781, 370),
    45: (791, 375),
    46: (783, 384),
    47: (769, 385),
    48: (706, 493),
    49: (721, 480),
    50: (744, 474),
    51: (751, 476),
    52: (758, 473),
    53: (768, 477),
    54: (776, 486),
    55: (770, 499),
    56: (761, 507),
    57: (747, 508),
    58: (732, 504),
    59: (717, 499),
    60: (711, 492),
    61: (737, 490),
    62: (751, 490),
    63: (764, 489),
    64: (774, 486),
    66: (751, 491),
    68: (713, 441),
    69: (793, 436),
    73: (486, 371),
    75: (525, 467),
    77: (463, 398),
    79: (514, 415),
}
PROFILE = {
    8: (1175, 558),
    19: (1178, 340),
    20: (1192, 341),
    21: (1203, 346),
    27: (1207, 374),
    28: (1212, 391),
    29: (1222, 408),
    30: (1235, 431),
    31: (1207, 446),
    33: (1218, 449),
    36: (1160, 386),
    37: (1172, 381),
    38: (1187, 375),
    41: (1173, 389),
    48: (1199, 490),
    49: (1212, 479),
    50: (1225, 473),
    51: (1228, 476),
    57: (1221, 506),
    58: (1214, 505),
    59: (1205, 498),
    60: (1202, 490),
    62: (1221, 488),
    68: (1199, 439),
    70: (1175, 229),
    71: (1206, 278),
    72: (1216, 327),
    73: (991, 372),
    75: (1017, 469),
    77: (960, 402),
    79: (1021, 418),
}

NAME = "boy"
# Bind-space half-width and lower/upper limits inside the garment for every clip.
COVERED = {"walk": (0.175, 0.435, 0.770)}
CLIPS = {"walk": ("Stand", "Walk")}
ENAMEL = (0.317, 0.236, 0.158)
LAUGH_WEIGHTS = boy_laugh.WEIGHTS
NECK = (0.981, 0.059, 1.033, 0.042)
JOIN_BAND = (0.992, 1.073)
SOLE = None


def preserve_face(points, landmarks):
    """Keep the loops that fold over the bridge when the cheeks rise."""
    x, y, z = (points - landmarks[36:48].mean(0)).T
    bridge = ((abs(x) - 0.011) / 0.006) ** 2 + ((z + 0.009) / 0.007) ** 2
    nostril = ((abs(x) - 0.012) / 0.007) ** 2 + ((z + 0.033) / 0.005) ** 2
    return (y < -0.001) & (np.minimum(bridge, nostril) < 1)


def shapes(H, names, level, out):
    from boy_game import shapes

    return shapes(H, names, level, out)


TEETH_BUDGET = (2670, 1200)
BAKE_SOURCES = ("../boy", "boy", "boy_body", "boy_game")
SCLERA = 0.85
LASH_SCATTER = 0.03
GAZE = (0.0, -1.60, 0.0)
IRIS_RADIUS = 0.00615
SCLERA_WHITE = (0.202, 0.155, 0.115)
NAIL_EDGE = (0.196, 0.094, 0.068)
AGE = 8
HAIR = "tight_coils"
BEARD = False
CLAY_EYES = True
BLINK = -0.19
REST = {"mouthPress": 0.02, "browDown": 0, "eyeWide": 0.275, "browInnerUp": 0.25}
TURNAROUND = "target_04-boy-turnaround.png"
LAUGH = "target_04-boy-laughing.png"
LAUGH_FACE = "516x619+405+0"
LAUGH_LIPS = "220x173+680+379"
BROW_DENSITY = 0.58
IRIS_FIBRE = (0.020, 0.009, 0.0045)
FIXATION_OFFSET = (0.074, 0, 0.025)
# Match at the same resolution as the four dense checks. At native size
# the detector also mistakes the near ear for a second face.
MATCH_WIDTH = 478
# Top-left offset and dimensions in each MATCH_WIDTH turnaround panel.
CLOSEUPS = {"front": (103, 129, 296, 417), "three": (142, 149, 296, 391)}
# The two laugh crops share a camera in the original laughing target.
CAMERAS = {
    "front": (4.68, 1.02, 2.10, 2.099, 227.9, 384.5),
    "three": (38.83, -1.07, 2.01, 2.053, 727.25, 381.05),
    "side": (87.69, 0.495, 3.626, 2.039, 1185.3, 379.2),
    "angle": (35.035, -1.45, 6.85, 2.664, 786.58, 341.55),
    "straight": (6.928, -0.84, 1.03, 4.743, 598.83, 560.15),
}
CAMERAS["shade"] = CAMERAS["detail"] = CAMERAS["angle"]
TARGETS = {
    "angle": LAUGH,
    "shade": LAUGH,
    "detail": LAUGH,
    "straight": "target_04-boy-laughing-front.png",
}
# Weak constraints for the adult identity solve. The child field sets final sizes.
ANATOMY = [
    (45, 36, 0, 88, 1),
    (42, 39, 0, 31, 1),
    (-2, -1, 0, 38, 1.8),
    (54, 48, 0, 47, 1),
    (27, 33, 1, 40, 0.8),
    (33, 8, 1, 57, 0.8),
    (33, 51, 1, 13, 1),
    (51, 57, 1, 18, 1.3),
    (30, 33, 2, 12, 1),
    (51, 8, 2, 13, 0.8),
    (57, 8, 2, 10, 0.8),
    (51, 33, 2, 4, 1),
    (27, 39, 2, 7, 0.7),
    (27, 42, 2, 7, 0.7),
    (13, 3, 0, 116, 0.6),
]


def relief(p, d):
    d[48:68, 2] += np.clip(1.25 * (1 - (p[48:68, 0] / 23) ** 2), 0, 2.5)
    d[49:54, 1] += [0.8, 1.4, 0.5, 1.4, 0.8]
    d[[50, 52], 2] += 0.7
    d[[49, 53, 55, 59], 2] += 1.75
    d[48:68, 2] -= 2.8
    d[55:60, 2] -= 0.72
    d[[48, 54, 60, 64], 1] += 1.65
    d[50:53, 2] -= [0.9, 1.5, 0.9]
    d[55:60, 1] -= 0.5
    d[30, 2] = 0
    d[19:25, 2] = [-0.6, -1, -1.5, -1.5, -1, -0.6]
    d[19:25, 1] = [0, 0.5, 1, 1, 0.5, 0]


VIEWS = {
    "straight": (97, 29, 930, 1042, -5.5, 588, 551, 4.78),
    "angle": (405, 0, 516, 619, -32, 784, 334, 2.61),
    "shade": (405, 0, 516, 619, -32, 784, 334, 2.61),
    "detail": (680, 379, 220, 173, -32, 784, 334, 2.61),
    "mouth": (121, 405, 220, 173, -5, 225, 384, 2.11),
    "lid": (113, 331, 108, 108, -5, 225, 384, 2.11),
    "cheek": (92, 383, 124, 124, -5, 225, 384, 2.11),
    "lip": (143, 415, 175, 175, -5, 225, 384, 2.11),
    "brow": (113, 258, 126, 103, -5, 225, 384, 2.11),
    "eye": (114, 352, 115, 68, -5, 225, 384, 2.11),
    "smile": (97, 419, 197, 115, -5, 225, 384, 2.11),
    "eyes": (100, 309, 252, 134, -5, 225, 384, 2.11),
    "front": (0, 99, 418, 501, -5, 225, 384, 2.11),
    "three": (418, 99, 418, 501, -40, 722, 381, 2.10),
    "side": (836, 99, 418, 501, -88, 1186, 381, 2.10),
}
VIEWS["landing"] = VIEWS["front"]
DETAIL_VIEWS = ("brow", "eye", "smile", "cheek")


def detail_crop(view):
    """Translate a front camera window to the approved 1040 × 1512 portrait."""
    x, y, w, h = VIEWS[view][:4]
    left, top, width, height = VIEWS["front"][:4]
    a, b, c, d = CLOSEUPS["front"]
    sx = MATCH_WIDTH / width
    sy = round(height * sx) / height
    return (
        round(((x - left) * sx - a) * 1040 / c),
        round(((y - top) * sy - b) * 1512 / d),
        round(w * sx * 1040 / c),
        round(h * sy * 1512 / d),
    )


def turnaround_light(sc, key, target, back, right):
    """Two soft sources in camera space, calibrated on paired skin patches."""
    import studio
    from mathutils import Vector

    key.data.energy = 30.5
    key.data.color = (0.91, 0.95, 1)
    return studio.area(
        sc,
        target + 1.20 * back + 0.86 * right + Vector((0, 0, 0.83)),
        34,
        2.4,
        target,
        (0.88, 0.94, 1),
    )


def portrait(scan, fitted, faces, clay):
    """Use only ICT's face and neck. No torso is built for the portrait."""
    import face
    import model

    head = scan.copy()
    if fitted is not None:
        head = preserve_features(scan, fitted, face.L)
        fair(head, faces)
        TEETH.shape(head)
        boy_laugh.bite(head, TEETH.BOUNDS[0])
        head += resting() / 1000
    head += [0, 1.16, 0.085]
    v = model.swap(head)
    skin = [q for q in faces[:11144] if v[q, 2].min() > 1.022]
    mouth = faces[11144:14034]
    obj = model.mesh("Head and neck", v[:14062], skin + mouth, clay, 2)
    me = obj.data
    me.attributes.new("source", "INT", "POINT").data.foreach_set(
        "value", np.arange(14062, dtype=np.int32)
    )
    me.attributes.new("part", "INT", "FACE").data.foreach_set(
        "value", [0] * len(skin) + [1] * len(mouth)
    )
    me.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set(
        "vector", v[:14062].astype("f").ravel()
    )
    return obj, v


def proportions(head):
    """A single regularised multiquadric field, in eye-centred ICT millimetres.

    Each row is a position and its displacement. Mirror the control cage,
    not the mesh, to retain the asymmetry of the fitted face. The rounded
    kernel spreads the change across neighbouring features, including the
    mouth cavity, before the much smaller residual landmark solve.
    """
    cage = np.array(
        [
            # crown, occiput, forehead, temporal fossa
            [0, 109, -80, 0, 3, -3],
            [0, 34, -154, 0, 1, -4],
            [0, -33, -141, 0, 2, -3],
            [58, 72, -75, -1, 2, 0],
            [75, 28, -85, -3, 1, 0],
            [64, 44, -33, -1, 1, 3],
            [0, 70, 1, 0, 2, 7],
            [0, 46, 11, 0, 1, 9],
            [39, 43, -3, 0, 1, 5],
            [68, 0, -45, -5, 1, 0],
            [83, -13, -88, 0, 10, 1],
            [70, -40, -82, -1, 7, 2],
            # soften the brow, open the sockets and lower the bridge
            [0, 19, 17, 0, 0, -0.4],
            [24, 17, 11, 0, 0, -2.3],
            [46, 17, -1, 0, 0, 0],
            [0, 0, 17, 0, 0, -3.7],
            [0, -16, 30, 0, 1.3, -8.6],
            [0, -26, 33, 0, 2.4, -9.1],
            [17, -28, 18, -2.7, 1.4, -0.85],
            [0, -34, 20, 0, 0.4, -1.4],
            [0, -42, 22, 0, 1.5, -4.6],
            [14, 0, 0, 0.5, 0, 1.6],
            [28, 0, 3, 0.5, 0, 2.6],
            [41, 0, -6, 2.3, 0, 2.8],
            [28, 0, -12, 0.5, 0, 3.3],
            # full cheeks, shorter jaw, small chin and throat
            [35, -27, 5, 2, 1.3, 7.5],
            [51, -29, -9, 3.6, 0.8, 7.6],
            [59, -42, -40, 0, 3, 2.4],
            [40, -48, -3, 3.6, 1.8, 4.5],
            [21, -52, 10, -0.2, 0, 3],
            [0, -52, 18, 0, 1.6, -3.8],
            [0, -55, 0, 0, 0, -2.2],
            [0, -68, 11, 0, 1, -2.9],
            [0, -84, 10, 0, 10, -2.1],
            [24, -82, -4, -2.5, 8, -1.3],
            [47, -64, -31, -2.7, 5, 1.4],
            [0, -106, -52, 0, 4, 1.4],
            # The underside of the chin and the turn into the throat
            # are visible in profile. The paired points taper the jaw.
            [0, -96, -14, 0, 11.3, 1.2],
            [0, -97, -37, 0, 16.0, 5.1],
            [0, -84, -48, 0, 9, 0],
            [22, -98, -27, -3, 10, -1],
            [45, -83, -50, -6, 10, 0],
            [52, -101, -99, -16, 0, 0],
            [0, -84, -144, 0, 0, 19],
            [0, -115, -147, 0, 0, 17],
            [49, -135, -95, -17, 0, 1],
            [42, -113, -48, -11, 5, -1],
        ],
        dtype=float,
    )
    cage = np.vstack((cage, cage[cage[:, 0] != 0] * [-1, 1, 1, -1, 1, 1]))
    anchors = cage[:, :3]

    def basis(p):
        r2 = (p * p).sum(1)[:, None] + (anchors * anchors).sum(1) - 2 * p @ anchors.T
        return np.c_[np.sqrt(r2 + 22**2), np.ones(len(p)), p]

    a = basis(anchors)
    a[:, : len(a)] -= 1.30 * np.eye(len(a))
    coef = np.linalg.solve(
        np.vstack([a, np.c_[a[:, -4:].T, np.zeros((4, 4))]]),
        np.vstack([cage[:, 3:], np.zeros((4, 3))]),
    )
    p = head * 1000
    q = p + basis(p) @ coef
    # Keep each globe spherical at 95% of the fitted diameter. Menisci and
    # lids follow the field, while the globe moves as a whole in the socket.
    for start in (21451, 23021):
        eye = slice(start, start + 770)
        centre = p[eye].mean(0)
        q[eye] = (
            centre
            + (basis(centre[None]) @ coef)
            + 0.95 * (p[eye] - centre)
            - [0, 0, 1.38]
        )
    return q / 1000


# A larger diagonal on both radial bases increases the bending-energy
# penalty. Keep folds in the scan rather than fitting individual creases.
WARP_SMOOTHING = 5.0


def preserve_features(scan, fitted, landmarks):
    """Carry the complete lip loops and lid margins through the residual fit."""
    from sculpt import lids_lips, smooth

    src = scan * 1000
    p = fitted * 1000
    x, y, z = src.T
    # The outer corners, three bow marks and two lower-edge marks set a
    # single translation. Keep most of the scanned curvature between them.
    lip = [landmarks[i] for i in (48, 50, 51, 52, 54, 56, 58)]
    centre = src[lip].mean(0)
    shift = (p[lip] - src[lip]).mean(0)
    radius = np.linalg.norm((src - centre) / [29, 17, 24], axis=1)
    factor = 0.9 * smooth(1.48, 0.65, radius)
    p += factor[:, None] * (src + shift - p)
    # At rest the inner margins meet. A restrained change at the bow
    # and lower edge recovers the soft transition at the vermilion.
    mid = src[landmarks[62:67:4], 1].mean()
    edge = smooth(24, 12, abs(x)) * smooth(5, 14, z)
    p[:, 1] -= (
        edge * 0.73 * np.tanh((y - mid) * 1.5) * np.exp(-(((y - mid) / 3.8) ** 2))
    )
    bow = mid + 7.1 + 1.1 * np.exp(-(((abs(x) - 5.8) / 3.5) ** 2)) - 0.012 * x * x
    p[:, 2] += edge * (
        0.85 * np.exp(-(((y - bow) / 3.5) ** 2))
        - 0.52 * np.exp(-(((y - bow - 3.9) / 2.4) ** 2))
        + 0.64 * np.exp(-(((y - mid + 6.1) / 4.6) ** 2))
    )
    for i in (36, 42):
        lid = landmarks[i : i + 6]
        centre = src[lid].mean(0)
        shift = (p[lid] - src[lid]).mean(0)
        radius = np.linalg.norm((src - centre) / [21, 12, 18], axis=1)
        gate = smooth(1.35, 0.55, radius)
        gate[11248:] = 0
        p += (0.72 * gate)[:, None] * (src + shift - p)
    # Retain a shallow fold behind the rolled upper margin.
    detail = lids_lips(p / 1000, p[landmarks[36:48]].mean(0) / 1000, landmarks)
    p += (detail * 1000 - p) * (0.94 * smooth(-10, 2, y))[:, None]
    return p / 1000


def fair(head, faces):
    """Reduce the adult scan's expression lines without shrinking its outline.

    Diffuse curvature on the surface, with zero weight at the nose, ears,
    lid rims and mouth. The second Laplacian suppresses high-frequency
    bending while preserving long, shallow curves.
    """
    from sculpt import smooth

    p = head[:11248]
    x, y, z = p.T * 1000
    u = abs(x)
    brow = smooth(9, 19, y) * smooth(62, 41, y)
    cheek = smooth(-2, -13, y) * smooth(-87, -67, y)
    nose = smooth(13, 25, u) + smooth(-34, -44, y)
    mouth = smooth(14, 28, u) + smooth(-36, -27, y) + smooth(-61, -72, y)
    weight = np.maximum(brow, cheek * np.minimum(1, nose) * np.minimum(1, mouth))
    weight *= smooth(-52, -12, z) * smooth(62, 46, u)
    a, b = np.array([(i, j) for f in faces[:11144] for i, j in zip(f, f[1:] + f[:1])]).T
    counts = np.maximum(1, np.bincount(a, minlength=len(p)))

    def lap(v):
        return np.column_stack(
            [np.bincount(a, c[b], minlength=len(p)) / counts - c for c in v.T]
        )

    for _ in range(36):
        p -= 0.22 * weight[:, None] * lap(lap(p))


PORE_SPACING = 0.00072
SPECULAR = 0.254
FOREHEAD_SPECULAR = 0.112
NOSE_SPECULAR = 0.145
GRAIN_ROUGHNESS = -2.0
SCATTER_DEPTH = 0.00074
LIP_TINT = 0.16
LIP_COAT = 0.47
LANDING_FILL = 27


def complexion(g, v, landmarks, colour, height, roughness):
    """Warm brown skin around #6B4430. Mark the anatomical right in rest space."""
    eye = landmarks[36:42].mean(0)
    x, y, z = (g.n("SeparateXYZ", k, Vector=v) for k in range(3))
    # A short, uneven healed line follows the slope of the cheek. Project
    # only onto the front surface, so it never prints on the back of the head.
    along = g.ma("SUBTRACT", x, eye[0] - 0.014)
    fleck = g.ma("SUBTRACT", g.noise(v, 0.0014), 0.5)
    line = g.add(eye[2] - 0.037, g.mul(along, 0.49), g.mul(fleck, 0.0021))
    distance = g.ma("ABSOLUTE", g.ma("SUBTRACT", z, line))
    segments = []
    for offset, size in [(-0.0055, 0.0029), (-0.0005, 0.0025), (0.004, 0.0021)]:
        segments.append(
            g.step(size, 0.55 * size, g.ma("ABSOLUTE", g.ma("SUBTRACT", along, offset)))
        )
    mark = g.mul(
        g.step(0.00135, 0.00012, distance),
        g.mul(g.add(*segments), g.step(-0.028, -0.052, y)),
    )
    # The front owns the one scratch. The analytic line is only for the
    # unprojected material, where this vector attribute is absent.
    projected = g.n("SeparateXYZ", 2, Vector=g.at("portrait_front", 1))
    mark = g.mul(mark, g.step(0.18, 0.01, projected))
    # Start from the same complexion as Dad. Keep bounce light in the
    # lighting setup so the same albedo works on the water at sunset.
    skin = g.stretch(colour, 1.01, 0.93, 0.98)
    t_zone = g.add(g.at("fore"), g.at("nose"))
    hair_edge = g.add(z, g.mul(8.5, g.mul(x, x)))
    fringe = g.step(eye[2] + 0.042, eye[2] + 0.059, hair_edge)
    brow = g.mul(g.at("fore"), g.ma("SUBTRACT", 1, fringe))
    skin = g.mix(brow, skin, g.stretch(skin, 0.88, 0.94, 1.14))
    skin = g.mix(g.mul(0.28, g.at("dark")), skin, (0.047, 0.017, 0.012))
    seam = (landmarks[62, 2] + landmarks[66, 2]) * 0.5
    lower = g.step(seam + 0.0006, seam - 0.0018, z)
    # The lower lip catches a rose reflection. The upper lip is darker
    # than the philtrum. The same broad mask feathers both into the face.
    lips = g.mix(lower, (0.069, 0.027, 0.0165), (0.068, 0.026, 0.0265))
    centre = g.ma("ABSOLUTE", g.add(x, -landmarks[62, 0]))
    tint = g.mul(g.at("lip"), g.step(0.020, 0.015, centre))
    skin = g.mix(g.mul(tint, 0.78), skin, lips)
    # Fade the extra colour and shape of the rolled resting lip as it
    # stretches open. The unrolled laugh has its own measured colour.
    laugh = g.n("Attribute", 2, {"attribute_type": "OBJECT", "attribute_name": "laugh"})
    rest = g.ma("SUBTRACT", 1, laugh)
    span = g.step(0.020, 0.006, centre)
    vermilion = g.mul(rest, g.mul(span, g.at("lip")))
    roll = g.step(seam - 0.008, seam - 0.003, z)
    rose = g.mix(g.mul(roll, lower), (0.143, 0.052, 0.032), (0.185, 0.045, 0.043))
    skin = g.mix(g.mul(0.89, vermilion), skin, rose)
    corner = g.mul(g.step(0.016, 0.018, centre), g.step(0.021, 0.018, centre))
    level = (landmarks[48, 2] + landmarks[54, 2]) * 0.5
    corner = g.mul(corner, g.step(0.00094, 0, g.ma("ABSOLUTE", g.add(z, -level))))
    skin = g.mix(
        g.mul(g.mul(rest, corner), g.step(-0.070, -0.09, y)),
        skin,
        (0.047, 0.014, 0.009),
    )
    above = g.mul(
        g.step(seam + 0.005, seam + 0.009, z), g.step(seam + 0.019, seam + 0.011, z)
    )
    philtrum = g.mul(
        g.mul(above, g.step(0.025, 0.012, centre)),
        g.mul(rest, g.step(-0.055, -0.084, y)),
    )
    skin = g.mix(g.mul(0.37, philtrum), skin, (0.105, 0.041, 0.025))
    colour = g.mix(g.mul(0.70, mark), skin, (0.26, 0.061, 0.037))
    # The large portrait supplies pore normals. Use soft submillimetre
    # grain beyond its coverage and leave the coarser body relief intact.
    grain = g.add(g.noise(v, 0.00059, 2.4), -0.50)
    uncovered = g.ma("MAXIMUM", g.step(0.88, 0.05, projected), g.at("dark"))
    # The source is cut back below the hair even where the mesh faces
    # the lens. Bring up the same fine grain through this transition.
    uncovered = g.ma("MAXIMUM", uncovered, fringe)
    height = g.add(
        g.mul(height, g.add(1, g.mul(g.at("face"), -0.89))),
        g.mul(mark, 0.15),
        g.mul(g.mul(grain, uncovered), 0.35),
    )
    roughness = g.add(
        roughness,
        0.012,
        g.mul(mark, 0.047),
        g.mul(g.at("lip"), 0.15),
        g.mul(t_zone, -0.084),
        g.mul(g.mul(fringe, g.at("fore")), 0.14),
        g.mul(g.at("cheek"), -0.017),
        g.mul(g.mul(vermilion, g.mul(lower, roll)), -0.092),
        g.mul(philtrum, 0.21),
    )
    return colour, height, roughness


def front_weight(g, weight):
    """Only the resting lip takes colour and fine relief from the front view."""
    laugh = g.n("Attribute", 2, {"attribute_type": "OBJECT", "attribute_name": "laugh"})
    return g.ma("MAXIMUM", weight, g.mul(g.at("lip"), g.ma("SUBTRACT", 1, laugh)))


def coverage(weights):
    """Own a mark from the front until that view grazes the surface."""
    from sculpt import smooth

    front, three, _ = weights.T
    frontal = smooth(0.17, 0.64, front**0.2)
    flank = smooth(0.15, 0.63, three**0.2) * (1 - frontal)
    return np.column_stack((frontal, flank, np.zeros_like(front)))


def closeup(folder, view, warp, matte):
    """Project the two approved portraits. The profile has no matching close-up."""
    from sculpt import smooth
    from skin_from_target import blur, pixels, sample, unlight

    if view not in CLOSEUPS:
        return np.full((2, 2, 4), (1, 1, 1, 0.5), dtype="f")
    image = pixels(folder / f"target_boy_face_{view}.png")[:, :, :3]
    x, y, w, h = CLOSEUPS[view]
    height, width = warp.shape[:2]
    # Keep the original field of view, UVs and visibility. Sample the
    # measured warp at the larger texture's texel centres.
    scale = 4
    rows, cols = np.indices((height * scale, width * scale), dtype=np.float32)
    guide = (np.stack((cols, rows), axis=2) + 0.5) / scale - 0.5
    xy = sample(warp, guide)
    uv = (
        (xy + 0.5) * [MATCH_WIDTH / width, round(MATCH_WIDTH * height / width) / height]
        - [x, y]
    ) / [w, h]
    fade = smooth(0.025, 0.105, np.minimum(uv, 1 - uv).min(axis=2))
    u, v = uv.transpose(2, 0, 1)

    def outside(cx, cy, rx, ry):
        return smooth(0.84, 1.15, ((u - cx) / rx) ** 2 + ((v - cy) / ry) ** 2)

    # In addition to the 3D mask in bind(), cut holes in the source itself.
    # A lash can overhang its lid and a coil can hang below its root.
    if view == "front":
        fade *= smooth(0.11, 0.17, v - 0.58 * (u - 0.50) ** 2)
        fade *= outside(0.30, 0.40, 0.214, 0.113) * outside(0.765, 0.39, 0.214, 0.113)
        # The nostrils occupy two small areas either side of the tip.
        fade *= outside(0.463, 0.645, 0.055, 0.015)
        fade *= outside(0.660, 0.635, 0.055, 0.015)
    else:
        # Far cheek, forehead and every small mark belong to the front.
        # Keep only low frequencies at the near temple, cheek and jaw.
        fade *= smooth(0.62, 0.36, u) * smooth(0.215, 0.32, v - 0.42 * (u - 0.42) ** 2)
        fade *= outside(0.54, 0.40, 0.30, 0.145) * outside(0.42, 0.675, 0.13, 0.083)
        fade *= outside(0.79, 0.78, 0.22, 0.10)
    detail = sample(image, uv * image.shape[1::-1] - 0.5)
    result = unlight(detail, sample(matte, guide))
    tint = result[:, :, :3]
    if view == "front":
        # The log residual removes broad lighting and local skin tone.
        # Reject bright flecks, pigmented marks and the healing cut as
        # surface relief. Their colour can stay in the front projection.
        intensity = detail @ [0.2126, 0.7152, 0.0722]
        signal = np.log(np.maximum(0.01, intensity))
        grain = signal - blur(signal, 1)
        local = signal - blur(signal, 6)
        scratch = smooth(0.002, 0.009, abs(v - 0.678 + 0.505 * (u - 0.205)))
        scratch = np.maximum(scratch, smooth(0.048, 0.078, abs(u - 0.205)))
        clean = smooth(0.27, 0.12, abs(local)) * scratch
        lip = 1 - outside(0.54, 0.78, 0.191, 0.061)
        # Dark points in the front target are pigment. A small aperture
        # rejects the light immediately around each one.
        marks = np.zeros_like(u)
        for mx, my in ((125, 408), (534, 416), (489, 230)):
            marks = np.maximum(marks, 1 - outside(mx / 1040, my / 1512, 0.006, 0.0045))
        # High frequencies vary the gloss as well as the normal. Rounding
        # their extremes keeps the tips of pores from forming sharp ridges.
        lower = lip * smooth(0.76, 0.79, v)
        relief = grain * (clean * 1.22 + lower * 1.65) * (1 - marks)
        result[:, :, 3] = 0.5 + (0.103 + 0.074 * lower) * np.tanh(relief * 9.6)
        # Normalize by local brightness so the wet highlight moves
        # independently of the painted colour.
        chroma = detail / np.maximum(intensity, 0.022)[:, :, None]
        rose = np.clip(chroma / [2.04, 0.74, 0.56], 0.55, 1.34)
        tint[:] += (1 + (rose - 1) * 0.17 - tint) * lip[:, :, None]
        # The measured line is redder and deeper than the surrounding skin.
        flecks = smooth(-0.08, 0.08, grain)
        tint[:] += (tint - 1) * ((1 - scratch) * (2.65 - 1.35 * flecks))[:, :, None]
        tint[:] *= 1 - (marks * smooth(-0.12, -0.7, local) * 0.87)[:, :, None]
        np.maximum(tint, 0.12, out=tint)
    else:
        tint[:] = blur(np.clip(tint, 0.92, 1.08), 10)
        result[:, :, 3] = 0.5
    # A bright point is a change in the normal, never a spot of pale paint.
    luma = tint @ [0.2126, 0.7152, 0.0722]
    tint /= np.maximum(1, luma)[:, :, None]
    neutral = np.array([1, 1, 1, 0.5], dtype="f")
    return neutral + (result - neutral) * fade[:, :, None].astype("f")


def hairline(p, landmarks, scalp):
    """The portrait fibres and game shells grow from the same soft perimeter."""
    from sculpt import smooth

    eye = landmarks[36:48].mean(0)
    x, y, z = (p - eye).T
    # The front edge rises in the centre, with an irregular temple on each side.
    edge = (
        0.078
        - 0.019 * (x / 0.058) ** 2
        + 0.0024 * np.sin(460 * x + 320 * y)
        + 0.0015 * np.sin(750 * x - 419 * y)
    )
    mask = scalp * smooth(edge - 0.019, edge + 0.011, z + smooth(0.014, 0.06, y) * 0.13)
    return mask * smooth(-0.008, 0.018, z + 0.061 * smooth(0.093, 0.129, y))


PORTRAIT_COILS = (
    ("Short coils", 3840, 11, 0.00228, 0.00365, 0.000048),
    ("Open coils", 2450, 3, 0.00355, 0.0059, 0.000055),
)


def crown(sc, o, landmarks):
    """Small irregular groups of tight coils, interrupted by fine regrowth."""
    from materials import hairmat
    from sculpt import smooth
    from strands import curves, ringlets, scatter, surface

    rng = np.random.default_rng(62)
    scalp = surface(o)
    eye = landmarks[36:48].mean(0)
    x, y, z = (scalp[0] - eye).T
    mask = scalp[3]["scalp"]
    patch = 0.87 + 0.11 * np.sin(x * 328 + y * 259) + 0.10 * np.cos(z * 438 - y * 267)
    for layer, count, group, radius, pitch, width in (
        *PORTRAIT_COILS,
        ("Regrowth", 1610, 2, 0.0031, 0.0064, 0.000038),
    ):
        fringe = layer == "Regrowth"
        density = (mask * (1 - mask) if fringe else mask**1.45) * patch
        roots, normal = scatter(rng, scalp, density, count)
        growth = normal + [0.08, 0.12, -0.15] + rng.normal(0, 0.44, normal.shape)
        length = 0.008 + 0.007 * smooth(0, 0.07, roots[:, 2] - eye[2])
        if fringe:
            growth[:, 2] -= 0.65
            length *= rng.uniform(0.35, 0.91, count)
        elif layer == "Open coils":
            length *= rng.uniform(1.04, 1.33, count)
        h = ringlets(rng, roots, normal, growth, length, radius, pitch, group, 44)
        curves(
            sc,
            layer,
            h,
            width,
            hairmat(0.73 if fringe else 0.93, 0.24),
            0.38 if fringe else 0.66,
        )


def resting():
    """The rest pose, indexed on ICT so the laugh can release it exactly."""
    import face
    from sculpt import smooth

    p = face.V - face.V[face.L[36:48]].mean(0)
    x, y, z = p[:11248].T
    u = abs(x)
    changes = np.zeros_like(p)
    # The visible seam ends at the inner corners. The outer lip loop is
    # wider and catches the curve where the lip rolls into the cheek.
    line = y + 68.2 + 0.002 * x * x
    lips = smooth(33, 13, u) * smooth(3, 15, z)
    changes[:11248, 2] = lips * (
        2.08 * np.exp(-(((line - 4.6) / 4.2) ** 2))
        + 1.65 * np.exp(-(((line + 5.6) / 5.0) ** 2))
        + 1.68 * np.exp(-(((line + 14) / 9.4) ** 2))
        + 1.10 * np.exp(-(((line + 16.8) / 5.5) ** 2))
    )
    # Narrow the upper aperture by about 1 mm. The paired blink also
    # follows the curve of the eyeball.
    changes += 0.14 * (face.delta("eyeBlink_L") + face.delta("eyeBlink_R"))
    # The 350 px seam in the front portrait spans about 41 mm. Spread
    # both loops together, tapering continuously across the cheeks.
    margin = smooth(43, 22, u) * smooth(-2, 9, z) * np.exp(-((line / 14) ** 4))
    changes[:11248, 0] += margin * (0.005 * x + 0.64)
    changes[:11248, 1] += 1.18 * margin * smooth(10, 23, u) * smooth(32, 24, u)
    # Fit both lip loops together. Dip at the centre, turn the line up at
    # each side of the bow and tuck the corners back.
    bow = np.exp(-(((u - 7.3) / 4.9) ** 2))
    middle = np.exp(-((x / 4.6) ** 2))
    seam = line - 0.38 * smooth(0, 8, u)
    contact = np.exp(-((seam / 2.0) ** 2))
    changes[:11248, 1] += margin * (
        -0.30
        + 0.26 * bow
        - 0.11 * middle
        + 0.08 * np.tanh(x / 8)
        + 0.84 * np.tanh(line / 4.7)
        - (0.36 + 0.28 * smooth(0, 8, u)) * np.tanh(seam / 0.38) * contact
    )
    # Carry the lower roll down into the chin. Give the bow two peaks
    # with a shallow saddle under the philtrum.
    changes[:11248, 1] -= lips * (
        1.03 * smooth(-0.8, -7.3, line) * smooth(-22, -10, line)
        + (0.30 + 0.47 * middle - 0.36 * bow) * np.exp(-(((line - 8.4) / 4.1) ** 2))
    )
    changes[:11248, 2] += margin * (0.67 - 1.16 * smooth(14, 25, u))
    changes[:11248, 2] += (
        lips * (0.70 * bow - 0.15 * middle) * np.exp(-(((line - 7.6) / 4.5) ** 2))
    )
    side = smooth(24, 55, u) * smooth(-108, -50, z)
    jaw = np.exp(-(((y + 80) / 27) ** 2))
    cheek = np.exp(-(((y + 19) / 24) ** 2))
    changes[:11248, 0] += np.sign(x) * side * (1.75 * jaw - 2.45 * cheek)
    changes[:11248, 2] += side * (1.15 * jaw - 1.50 * cheek)
    # Roll the cheek into the mouth corners over a 37 mm span.
    cushion = np.exp(-(((u - 31) / 12) ** 2) - ((y + 67) / 18.5) ** 2)
    changes[:11248, 2] += 2.50 * cushion * smooth(-19, 5, z)
    changes[:11248] += contours(False)
    blink = face.delta("eyeBlink_L") + face.delta("eyeBlink_R")
    changes[:11248] += blink[:11248] * (0.074 * smooth(-35, -12, y))[:, None]
    # Compress the band between the lashes and the fold. Keep every
    # layer of the upper lid in order as the outer corner rises.
    lid = smooth(14, 25, u) * smooth(50, 40, u) * smooth(-14, -5, z)
    lid *= smooth(-12, -5, y) * smooth(20, 12, y)
    above = y - (4.9 - 0.017 * (u - 31) ** 2)
    outer = smooth(31, 43, u)
    changes[:11248, 1] += lid * (0.37 + 0.89 * outer - 2.12 * smooth(0.3, 5.8, above))
    changes[:11248, 2] -= 0.52 * lid * np.exp(-(((above - 2.3) / 2.6) ** 2))
    return changes


def contours(laughing):
    """Smooth corrections fitted together across four views, in template millimetres.

    Use the same material coordinates for both poses. The fixed interior
    lets the laugh release the rest field without refitting the bite.
    """
    import face
    from sculpt import smooth

    x, y, z = (face.V[:11248] - face.V[face.L[36:48]].mean(0)).T
    u = abs(x)
    front = smooth(-75, -34, z)
    mask = smooth(-55, -12, z)
    side = smooth(26, 53, u) * front
    neck = smooth(-84, -122, y) * smooth(-10, -48, z)

    def patch(a, b, w, h):
        return np.exp(-(((u - a) / w) ** 2) - ((y - b) / h) ** 2)

    d = np.zeros((len(x), 3))
    for a, b, w, h, wide, deep, smile in (
        (53, 14, 28, 35, -0.6, 0.75, 0.6),
        (59, -26, 26, 27, -1.0, -2.55, 2.3),
        (56, -58, 25, 27, -6.25, -0.4, 2.75),
        (44, -86, 22, 23, -2.85, 0.2, 0.5),
        (20, -104, 26, 20, 0.72, 0.4, -0.3),
    ):
        k = patch(a, b, w, h) * side
        d[:, 0] += k * np.sign(x) * (wide + smile * laughing)
        d[:, 2] += k * deep
    chin = patch(0, -110, 38, 21) * front * smooth(-83, -100, y)
    d[:, 1] -= (1.4 - 1.95 * laughing) * chin
    nose = mask * patch(0, -25, 17, 19) * smooth(-55, -45, y)
    d[:, 1] -= nose * (1.8 + 1.3 * laughing)
    d[:, 2] += nose * (2.05 - 1.75 * laughing)
    if laughing:
        pad = mask * patch(41, -25, 20, 21)
        d[:, 2] -= pad * 1.65
        d[:, 1] += pad * 0.6
    else:
        # Fit the silhouette on the turn away from the camera. Preserve
        # the original child surface from the cheekbone down to the jaw.
        rim = smooth(-7, -47, z)
        d[:, 0] *= rim
        d[:, 2] *= 1 - smooth(19, 31, u) * (1 - rim)
    d[:, 0] += neck * (x * 0.135 - 0.1)
    d[:, 2] += neck * (-2.45 + 7.85 * (z + 78) / 45)
    d[:, 0] -= smooth(-92, -115, y) * smooth(-50, -90, z) * 1.5
    if laughing:
        d[:, 2] -= neck * smooth(-92, -55, z) * 15.0
        d[:, 0] += smooth(-93, -117, y) * smooth(-55, -88, z) * 1.9
    else:
        d[:, 2] += neck * smooth(-82, -47, z) * 3.7
        d[:, 0] += smooth(12, 42, x) * neck * 2.2
    d *= smooth(
        0,
        1,
        np.maximum(
            smooth(26, 36, u), np.maximum(smooth(-55, -45, y), smooth(-84, -96, y))
        ),
    )[:, None]
    return d


def laugh(head):
    import face
    import model

    release = resting()
    free = head[:, [0, 2, 1]] * [1000, 1000, -1000] - release
    neutral = free - free[face.L[36:48]].mean(0)
    delta = boy_laugh.fit(neutral)
    # Follow the lower arch and curl the tongue tip behind the incisors.
    from sculpt import smooth

    tongue = slice(16000, 17039)
    x, _, z = neutral[tongue].T
    tip = smooth(-37, -8, z) * smooth(21, 13, abs(x))
    delta[tongue, 2] += tip * 7
    delta[tongue, 1] += tip * (5.2 - 0.65 * np.exp(-((x / 2.5) ** 2)))
    # A sliver of the lower incisors clears the lower lip.
    delta[19247:21451, 1:] += [2.15, 1.3]
    x, y, z = neutral[:14062].T
    u = abs(x)
    # The side of the nose rises with the cheek.
    # Recruit the scanned cheek and nose together. Taper before the mobile
    # lip and upper lid so the smile keeps its aperture and corneal glint.
    lift = smooth(-58, -38, y) * smooth(6, -5, y) * smooth(-26, -4, z)
    for muscle, amount in (
        ("cheekRaiser", 0.32),
        ("noseSneer", 0.25),
        ("mouthDimple", 0.20),
    ):
        movement = sum(face.delta(muscle + "_" + side) for side in "LR")
        delta[:14062] += movement[:14062] * (amount * lift)[:, None]
    # The cheek rises as a broad pad, leaving a transition to the upper
    # lip at the inner margin. Cutting a groove here leaves a raised ring.
    apple = np.exp(-(((u - 32) / 14) ** 2) - ((y + 22) / 14) ** 2) * smooth(-29, -2, z)
    delta[:14062, 1] += 1.65 * apple
    delta[:14062, 2] += 3.4 * apple
    delta[:14062] += boy_laugh.surface(neutral + delta)
    # Relax the upper lid against the raised cheek. Retain the lower fold.
    for side in "LR":
        delta -= 0.15 * face.delta("eyeBlink_" + side)
        delta -= 0.12 * face.delta("cheekSquint_" + side)
    posed = neutral + delta
    delta[:11248] += boy_laugh.outline(posed[:11248])
    locked = delta[:11248].copy()
    delta[:11248] += contours(True)
    boy_laugh.cheeks(neutral[:11248], delta[:11248])
    # Use the pre-expression coordinates to hold the full vermilion
    # border and commissures still, including their inner margins.
    free = np.maximum(
        smooth(22, 33, u), np.maximum(smooth(-42, -32, y), smooth(-64, -73, y))
    )
    delta[:11248] = locked + (delta[:11248] - locked) * free[:11248, None]
    return model.swap(delta - release) / 1000
