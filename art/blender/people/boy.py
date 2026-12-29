"""The boy. Observations on the upper row of the 1672 × 1882 turnaround."""

import mixed_teeth as TEETH
import numpy as np
from expression import paired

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
AGE = 8
HAIR = "tight_coils"
BEARD = False
CLAY_EYES = True
POSES = {
    "laugh": {
        "jawOpen": 0.275,
        **paired(
            mouthSmile=(0.94, 0.84),
            mouthUpperUp=(0.38, 0.33),
            mouthLowerDown=0.24,
            cheekSquint=(0.5, 0.46),
            cheekRaiser=0.14,
            eyeSquint=0.38,
            eyeBlink=0.19,
            noseSneer=(0.13, 0.09),
            browInnerUp=0.03,
        ),
    }
}
BLINK = -0.19
REST = {"mouthPress": 0.02, "browDown": 0, "eyeWide": 0.275, "browInnerUp": 0.25}
TURNAROUND = "target_04-boy-turnaround.png"
LAUGH = "target_04-boy-laughing.png"
LAUGH_FACE = "516x619+405+0"
LAUGH_LIPS = "220x173+680+379"
BROW_DENSITY = 0.33
# The two laugh crops share a camera in the original laughing target.
CAMERAS = {
    "angle": (29, 0, 7.5, 2.65, 781, 337),
    "detail": (29, 0, 7.5, 2.65, 781, 337),
}
TARGETS = dict.fromkeys(CAMERAS, LAUGH)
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
    d[48:68, 2] -= 1.2
    d[[48, 54, 60, 64], 1] += 1.65
    d[50:53, 2] -= [0.9, 1.5, 0.9]
    d[55:60, 1] -= 0.5
    d[30, 2] = 0
    d[19:25, 2] = [-0.6, -1, -1.5, -1.5, -1, -0.6]
    d[19:25, 1] = [0, 0.5, 1, 1, 0.5, 0]


VIEWS = {
    "angle": (405, 0, 516, 619, -32, 784, 334, 2.61),
    "detail": (680, 379, 220, 173, -32, 784, 334, 2.61),
    "mouth": (121, 405, 220, 173, -5, 225, 384, 2.11),
    "lid": (113, 331, 108, 108, -5, 225, 384, 2.11),
    "cheek": (92, 383, 124, 124, -5, 225, 384, 2.11),
    "lip": (143, 415, 175, 175, -5, 225, 384, 2.11),
    "eyes": (100, 309, 252, 134, -5, 225, 384, 2.11),
    "front": (0, 99, 418, 501, -5, 225, 384, 2.11),
    "three": (418, 99, 418, 501, -40, 722, 381, 2.10),
    "side": (836, 99, 418, 501, -88, 1186, 381, 2.10),
}
VIEWS["landing"] = VIEWS["front"]


def portrait(head, faces, clay, fit_only):
    """Use only ICT's face and neck. No torso is built for the portrait."""
    import face
    import model
    import sculpt

    if not fit_only:
        detail = sculpt.lids_lips(head, head[face.L[36:48]].mean(0), face.L)
        head += (detail - head) * np.interp(
            head[:, 1], [-0.033, -0.017, 0], [1, 0.04, 0.48]
        )[:, None]
        soften(head, faces)
        lip_roll(head, face.L)
        TEETH.shape(head)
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
            [0, 46, 11, 0, 1, 5],
            [39, 43, -3, 0, 1, 5],
            [68, 0, -45, -5, 1, 0],
            [83, -13, -88, -4, 9, 1],
            [70, -40, -82, -1, 4, 2],
            # soften the brow, open the sockets and lower the bridge
            [0, 19, 17, 0, 0, -3.2],
            [24, 17, 11, 0, 0, -2.3],
            [46, 17, -1, 0, 0, 0],
            [0, 0, 17, 0, 0, -3.7],
            [0, -16, 30, 0, 0, -7.2],
            [0, -26, 33, 0, 1, -7.5],
            [17, -28, 18, -0.8, 1, 0],
            [0, -34, 20, 0, 0, -1.0],
            [0, -42, 22, 0, 0, -2.8],
            [14, 0, 0, 0.5, 0, 1.6],
            [28, 0, 3, 0.5, 0, 2.6],
            [41, 0, -6, 0.4, 0, 2.8],
            [28, 0, -12, 0.5, 0, 3.3],
            # full cheeks, shorter jaw, small chin and throat
            [35, -27, 5, 1, 0, 5.3],
            [51, -29, -9, 3, 0, 6.5],
            [59, -42, -40, 4, 1, 3],
            [40, -48, -3, 4, 1, 6.1],
            [21, -52, 10, -0.2, 0, 3],
            [0, -52, 18, 0, 0, 0],
            [0, -55, 0, 0, 0, 0],
            [0, -68, 11, 0, 1, -1.0],
            [0, -84, 10, 0, 8, -2.4],
            [24, -82, -4, 1, 6, -1.9],
            [47, -64, -31, 1, 3, 1.5],
            [0, -106, -52, 0, 0, -7],
            [52, -101, -99, -12, 0, 0],
            [0, -84, -144, 0, 0, 15],
            [0, -115, -147, 0, 0, 13],
            [49, -135, -95, -11, 0, 1],
        ],
        dtype=float,
    )
    cage = np.vstack((cage, cage[cage[:, 0] != 0] * [-1, 1, 1, -1, 1, 1]))
    anchors = cage[:, :3]

    def basis(p):
        r2 = (p * p).sum(1)[:, None] + (anchors * anchors).sum(1) - 2 * p @ anchors.T
        return np.c_[np.sqrt(r2 + 16**2), np.ones(len(p)), p]

    a = basis(anchors)
    a[:, : len(a)] -= 0.35 * np.eye(len(a))
    coef = np.linalg.solve(
        np.vstack([a, np.c_[a[:, -4:].T, np.zeros((4, 4))]]),
        np.vstack([cage[:, 3:], np.zeros((4, 3))]),
    )
    p = head * 1000
    q = p + basis(p) @ coef
    # Keep each globe spherical at 93% of the fitted diameter. Menisci and
    # lids follow the field, while the globe moves as a whole in the socket.
    for start in (21451, 23021):
        eye = slice(start, start + 770)
        centre = p[eye].mean(0)
        q[eye] = (
            centre
            + (basis(centre[None]) @ coef)
            + 0.93 * (p[eye] - centre)
            - [0, 0, 1.38]
        )
    return q / 1000


def lip_roll(head, landmarks):
    """Restore the vermilion roll around the fitted closed seam."""
    from sculpt import smooth

    centre = head[landmarks[62:67:4]].mean(0)
    x, y, z = ((head[:11248] - centre) * 1000).T
    u = abs(x) / 22
    surface = smooth(1.06, 0.38, u) * smooth(-13, -4, z + 10 * u * u)
    arch = 1.55 * np.exp(-(((u - 0.29) / 0.19) ** 2))
    upper = 4.7 + arch - 3.8 * u * u
    lower = -5.4 + 3.5 * u * u
    # Pull back the philtrum above the bow. Keep both inner loops sealed.
    roll = (
        1.45 * np.exp(-(((y - upper) / 3.6) ** 2))
        + 1.4 * np.exp(-(((y - lower) / 3.8) ** 2))
        - 1.7 * np.exp(-(((y - upper - 5.7) / 3.8) ** 2))
        - 0.8 * np.exp(-(((y - lower + 6.2) / 3.6) ** 2))
        - 0.9 * np.exp(-((y / 1.5) ** 2))
    )
    head[:11248, 2] += surface * roll / 1000
    head[:11248, 1] += surface * y * 0.24 * smooth(15, 7, abs(y)) / 1000


def soften(head, faces):
    """Relax scan furrows in the brow and under the eyes, keeping lid margins."""
    from sculpt import smooth

    p = head[:11248]
    x, y, z = (p * 1000).T
    pad = smooth(-4, -9, y) * smooth(-23, -15, y) * smooth(9, 21, abs(x))
    brow = smooth(11, 19, y) * smooth(62, 46, y)
    weight = (brow + pad) * smooth(-27, 1, z) * smooth(57, 39, abs(x))
    a, b = np.array([(i, j) for f in faces[:11144] for i, j in zip(f, f[1:] + f[:1])]).T
    counts = np.maximum(1, np.bincount(a, minlength=len(p)))
    for _ in range(7):
        avg = np.bincount(a, p[b, 2], minlength=len(p)) / counts
        p[:, 2] += 0.48 * weight * (avg - p[:, 2])


PORE_SPACING = 0.00072
LIP_TINT = 0.16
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
    skin = g.stretch(colour, 1.17, 1.05, 1.09)
    skin = g.n("HueSaturation", Color=skin, Saturation=0.91, Value=0.94)
    skin = g.mix(g.mul(0.28, g.at("dark")), skin, (0.047, 0.017, 0.012))
    lips = g.mix(g.at("lipin"), (0.08, 0.036, 0.024), (0.124, 0.049, 0.04))
    skin = g.mix(g.mul(g.at("lip"), 0.22), skin, lips)
    skin = g.mix(g.mul(g.at("lip"), 0.52), skin, g.stretch(skin, 0.64, 0.67, 0.68))
    colour = g.mix(g.mul(0.70, mark), skin, (0.26, 0.061, 0.037))
    flecks = g.mul(g.step(0.70, 0.83, g.noise(v, 0.0026)), g.at("cheek"))
    colour = g.mix(g.mul(0.47, flecks), colour, (0.32, 0.17, 0.085))
    height = g.add(g.mul(height, 0.88), g.mul(mark, 0.25), g.mul(flecks, 0.15))
    roughness = g.add(roughness, 0.026, g.mul(mark, 0.047), g.mul(g.at("lip"), 0.107))
    return colour, height, roughness


def crown(sc, o, landmarks):
    """Small irregular groups of tight coils, interrupted by fine regrowth."""
    from materials import hairmat
    from sculpt import smooth
    from strands import curves, ringlets, scatter, surface

    rng = np.random.default_rng(62)
    scalp = surface(o)
    p = scalp[0]
    eye = landmarks[36:48].mean(0)
    x, y, z = (p - eye).T
    # The front edge rises in the centre, with an irregular temple on each side.
    edge = 0.082 - 0.022 * (x / 0.058) ** 2 + 0.002 * np.sin(460 * x + 320 * y)
    mask = scalp[3]["scalp"] * smooth(
        edge - 0.012, edge + 0.009, z + smooth(0.014, 0.06, y) * 0.13
    )
    mask *= smooth(-0.002, 0.016, z + 0.061 * smooth(0.093, 0.129, y))
    patch = 0.79 + 0.16 * np.sin(x * 328 + y * 259) + 0.13 * np.cos(z * 438 - y * 267)
    for fringe, count, group, radius, width in (
        (False, 3850, 13, 0.00215, 0.000049),
        (True, 1170, 3, 0.00175, 0.000029),
    ):
        density = (mask * (1 - mask) if fringe else mask**2) * patch
        roots, normal = scatter(rng, scalp, density, count)
        growth = normal + [0.12, 0.42, -0.13]
        length = 0.008 + 0.007 * smooth(0, 0.07, roots[:, 2] - eye[2])
        if fringe:
            length *= rng.uniform(0.32, 0.91, count)
        h = ringlets(rng, roots, normal, growth, length, radius, 0.0045, group, 38)
        curves(
            sc,
            "Regrowth" if fringe else "Short coils",
            h,
            width,
            hairmat(0.70 if fringe else 0.94, 0.30),
            0.38 if fringe else 0.66,
        )


def corrective(name, head, delta):
    """Carry the lip corners out into the cheek pads as the jaw drops."""
    if name != "laugh":
        return
    import face
    from sculpt import smooth

    seam = head[face.L[62:67:4]].mean(0)
    x, depth, z = ((head - seam) * 1000).T
    u = abs(x)
    mouth = smooth(41, 10, depth) * smooth(52, 21, u)
    width = np.tanh(x / 15) * mouth * np.exp(-((z / 16) ** 2))
    corner = smooth(5, 20, u) * mouth * np.exp(-((z / 13) ** 2))
    roll = smooth(23, 8, u) * smooth(14, 4, depth) * np.exp(-(((z - 5) / 4.5) ** 2))
    pad = np.exp(-(((u - 35) / 15) ** 2) - ((z - 26) / 17) ** 2) * smooth(54, 14, depth)
    fold = (
        np.exp(-(((u - 27 + 0.42 * (z - 7)) / 3.9) ** 2))
        * smooth(1, 11, z)
        * smooth(31, 18, z)
        * smooth(31, 10, depth)
    )
    # Soft tissue only. Teeth and the untouched tongue base follow the jaw.
    dx = width * 5.35 - pad * np.sign(x) * 1.7
    lower = np.exp(-(((u - 24) / 9) ** 2) - ((z + 3) / 9) ** 2) * smooth(32, 8, depth)
    dy = corner * 2.15 + roll * 4.1 - pad * 0.52 + fold * 0.28 - lower * 1.0
    dz = corner * 0.8 - roll * 1.65 + pad * 3.25
    # At the matched three-quarter camera the upper border was 18 pixels
    # high and the far cheek 17 pixels outside its silhouette. Spread the
    # correction across each pad, retaining the upward cheek motion.
    upper = (
        smooth(-1, 4, z) * smooth(18, 10, z) * smooth(20, 6, depth) * smooth(27, 14, u)
    )
    dz -= 4.3 * upper + 1.75 * corner
    dy += 0.9 * upper + 1.1 * mouth * np.exp(-((z / 18) ** 2))
    # Stretch the upper lip over the incisors. Ease the roll into the
    # philtrum, keeping the skin below the nose under tension.
    bow = smooth(21, 10, u) * smooth(10, 4, depth)
    dz -= bow * 2.45 * np.exp(-(((z - 9) / 4.6) ** 2))
    dy += bow * (
        1.28 * np.exp(-(((z - 5) / 4.1) ** 2)) - 0.94 * np.exp(-(((z - 12) / 3.6) ** 2))
    )
    jaw = smooth(-4, -21, z) * smooth(-53, -31, z) * smooth(36, 7, depth)
    dx -= 1.6 * jaw * np.sign(x)
    dy += 0.9 * jaw
    side = (
        smooth(26, 48, u)
        * smooth(79, 39, depth)
        * smooth(-7, 22, z)
        * smooth(58, 39, z)
    )
    dx -= np.sign(x) * side * 6.25
    dy += side * 3.15
    nose = (
        smooth(15, 7, depth) * smooth(27, 15, u) * smooth(16, 24, z) * smooth(49, 32, z)
    )
    dx -= x * 0.085 * nose
    dz -= 1.8 * nose
    # The inner wall turns back just behind the last visible canine.
    # Roll both corners forward so low side light does not reach the
    # incisors across an open gap. His right corner drops a little.
    turn = (
        smooth(9, 19, u)
        * smooth(37, 24, u)
        * smooth(33, 18, depth)
        * np.exp(-(((z + 1) / 8.8) ** 2))
    )
    dy -= turn * 5.6
    dx -= 2.7 * turn
    dz -= 1.0 * turn
    delta[:14062] += np.column_stack((dx, dy, dz))[:14062] / 1000
    # The tongue rises behind the lower incisors. Reduce the descent of
    # the lower arch just enough to glimpse it behind the lip.
    tongue = slice(16000, 17039)
    tip = smooth(54, 25, depth[tongue]) * smooth(20, 10, u[tongue])
    delta[tongue, 1] -= tip * 0.009
    delta[tongue, 2] += tip * 0.0066
    delta[tongue, 0] += x[tongue] * tip * 0.00018
    delta[19247:21451, 2] += 0.0016
    # Ease the lining in behind each corner, keeping the lip loops free.
    lining = slice(11248, 13294)
    a, b, c = ((head + delta - seam)[lining] * 1000).T
    inset = (
        smooth(15, 27, abs(a))
        * smooth(39, 18, b)
        * smooth(4, -4, c)
        * smooth(-23, -13, c)
    )
    delta[lining, 0] -= np.sign(a) * inset * 0.005
    delta[lining, 1] -= inset * 0.003
    end = (head + delta) * 1000
    print("laugh width mm", round(float(np.ptp(end[face.L[60:68], 0])), 2))
