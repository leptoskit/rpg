"""Pixel observations on the 1672 by 941 Dad turnaround. Hidden points are omitted.

The first 68 indices follow ICT's landmark order. Additional surface anchors
are the two alae, forehead, ear rims, lobes, outer helices and tragi.
"""

import numpy as np

EXTRA = [4853, 5312, 8435, 8315, 1398, 8122, 7395, 7486, 6759, 7670, 6943, 7511, 6784]
# Camera guesses in degrees (yaw, pitch, roll), pixels/mm, principal point.
START = np.array(
    [[3, 1, 0, 2.12, 212, 383], [38, 1, 0, 2.10, 727, 376], [87, 0, 0, 2.07, 1200, 374]]
)
FRONT = {
    0: (66, 379),
    1: (66, 420),
    2: (71, 462),
    14: (346, 462),
    15: (349, 420),
    16: (348, 379),
    17: (102, 351),
    18: (115, 342),
    19: (131, 339),
    20: (158, 342),
    21: (181, 349),
    22: (246, 349),
    23: (269, 342),
    24: (296, 339),
    25: (311, 342),
    26: (322, 350),
    27: (213, 375),
    28: (214, 394),
    29: (215, 409),
    30: (216, 433),
    31: (188, 456),
    32: (202, 456),
    33: (216, 459),
    34: (229, 456),
    35: (243, 456),
    36: (111, 384),
    37: (128, 379),
    38: (153, 378),
    39: (179, 388),
    40: (155, 391),
    41: (131, 391),
    42: (246, 388),
    43: (268, 378),
    44: (292, 379),
    45: (311, 384),
    46: (292, 391),
    47: (269, 391),
    48: (150, 507),
    49: (176, 492),
    50: (199, 486),
    51: (216, 488),
    52: (232, 486),
    53: (254, 493),
    54: (276, 507),
    55: (254, 524),
    56: (236, 531),
    57: (215, 533),
    58: (192, 531),
    59: (174, 524),
    60: (162, 507),
    61: (193, 506),
    62: (215, 507),
    63: (236, 506),
    64: (267, 507),
    66: (215, 508),
    68: (165, 445),
    69: (269, 445),
    73: (35, 362),
    74: (366, 362),
    75: (61, 470),
    76: (349, 466),
    77: (33, 383),
    78: (368, 383),
}
THREE = {
    17: (612, 345),
    18: (631, 337),
    19: (651, 332),
    20: (676, 335),
    21: (701, 342),
    22: (762, 347),
    23: (782, 341),
    24: (798, 337),
    27: (742, 367),
    28: (748, 386),
    29: (755, 400),
    30: (765, 426),
    31: (720, 451),
    32: (739, 451),
    33: (755, 453),
    34: (770, 450),
    35: (778, 447),
    36: (630, 377),
    37: (652, 372),
    38: (675, 371),
    39: (698, 381),
    40: (679, 384),
    41: (653, 384),
    42: (756, 380),
    43: (773, 372),
    44: (787, 373),
    45: (797, 378),
    46: (787, 384),
    47: (774, 384),
    48: (675, 503),
    49: (703, 489),
    50: (733, 482),
    51: (747, 484),
    52: (761, 482),
    53: (773, 487),
    54: (784, 499),
    55: (771, 517),
    56: (760, 522),
    57: (745, 524),
    58: (722, 521),
    59: (698, 514),
    60: (683, 503),
    61: (722, 499),
    62: (745, 501),
    63: (760, 501),
    64: (780, 501),
    66: (745, 502),
    68: (699, 439),
    69: (791, 436),
    73: (483, 354),
    75: (509, 467),
    77: (462, 383),
    79: (514, 405),
}
PROFILE = {
    19: (1193, 332),
    20: (1210, 334),
    21: (1225, 343),
    27: (1227, 371),
    28: (1236, 387),
    29: (1247, 403),
    30: (1268, 433),
    31: (1232, 452),
    33: (1246, 453),
    36: (1176, 375),
    37: (1192, 373),
    38: (1201, 373),
    41: (1190, 382),
    48: (1203, 501),
    49: (1231, 486),
    50: (1257, 481),
    51: (1261, 481),
    57: (1255, 519),
    58: (1246, 518),
    59: (1227, 512),
    60: (1209, 502),
    62: (1251, 498),
    68: (1215, 438),
    70: (1187, 221),
    71: (1219, 274),
    72: (1233, 327),
    73: (991, 347),
    75: (1020, 464),
    77: (967, 383),
    79: (1030, 404),
}

NAME = "dad"
# The lap opens when seated. Deep standing folds and the inner hair
# shells should only partially block indirect light on the exposed surface.
OCCLUSION_STRENGTH = {"Handwoven cotton": 0.24, "Curls and fibres": 0.46}
STEP_SCALE = 0.77
TOE_LIFT = 0.17
# Bind-space half-width and lower/upper limits inside the garment for every clip.
COVERED = {"walk": (0.30, 0.585, 0.972), "sit": (0.30, 0.34, 0.972)}
CLIPS = {"walk": ("Walk", "Walk take"), "sit": ("Carve",)}
ENAMEL = (0.41, 0.314, 0.212)
NECK = (1.386, 0.096, 1.46, 0.081)
JOIN_BAND = (1.26, 1.58)
SOLE = {"l": (0.209, -0.062, 0), "r": (-0.207, -0.062, 0)}
BAKE_SOURCES = ("../dad", "dad", "work")
SCLERA = 0.91
GAZE = (0.0, -1.28, -0.043)
AGE = 35
HAIR = "tight_coils"
BEARD = True
BROW_WIDTH = 0.685
LID_RELIEF = {"crease_height": 6.85, "lid_depth": 0.57}
# Broad comparison regions in original crop pixels, including the clear skin
# on both cheeks, mouth and entire chin. Independent of the rendered groom.
BEARD_REGIONS = {
    "front": [
        (54, 288),
        (115, 309),
        (163, 356),
        (257, 356),
        (301, 309),
        (363, 288),
        (345, 440),
        (308, 507),
        (244, 546),
        (164, 546),
        (100, 510),
        (65, 444),
    ],
    "three": [
        (103, 269),
        (152, 267),
        (254, 340),
        (308, 350),
        (400, 329),
        (405, 447),
        (352, 519),
        (278, 544),
        (171, 513),
        (114, 458),
        (96, 388),
    ],
    "side": [
        (204, 230),
        (253, 239),
        (318, 349),
        (444, 367),
        (454, 492),
        (413, 532),
        (315, 519),
        (234, 483),
        (191, 394),
        (182, 346),
    ],
}
BODY = [-1.9, -1.9, 0.2, -0.3]
# The standing reference measures 2.5 head widths across the upper arms.
# Scale about the pupils, preserving the reach and shape of the hands.
HEAD_SCALE = 1.14
BLINK = 0.047
TURNAROUND = "target_05-dad-turnaround.png"
LAUGH = "target_04-boy-laughing.png"
LAUGH_FACE = "410x673+499+7"
LAUGH_LIPS = "240x224+660+349"
TOOTH_WIDTH = 1.032
WORK = "target_05-parents.png"
X, Y, ZZ = 0, 1, 2
# (vertex a, vertex b, axis, target millimetres, weight). Averages for Nigerian men 25 to 50.
ANATOMY = [
    (45, 36, X, 35.58 + 2 * 28.69, 1),
    (42, 39, X, 35.58, 1),
    (-2, -1, X, 50.0, 1.8),
    (54, 48, X, 54.37, 1),
    (27, 33, Y, 50.14, 0.8),
    (33, 8, Y, 69.63, 0.8),
    (33, 51, Y, 14.5, 1),
    (51, 57, Y, 23.0, 1.3),
    (30, 33, ZZ, 15.0, 1),
    (51, 8, ZZ, 12.5, 0.8),
    (57, 8, ZZ, 9.5, 0.8),
    (51, 33, ZZ, 5.5, 1),
    (27, 39, ZZ, 9.5, 0.7),
    (27, 42, ZZ, 9.5, 0.7),
    (13, 3, X, 131.0, 0.6),
]


# The three-quarter view exposes more of the near cheek than the sparse
# anchors suggest. Keep the head fixed while changing the camera.
CAMERAS = {
    "front": [2.914, 2.241, 0.735, 2.281, 211.4, 382.0],
    "three": [34.8, 0.66, 0.426, 2.224, 723.4, 378.6],
    "side": [86.294, 3.423, 0.65, 2.232, 1193.1, 378.8],
}


def relief(p, d):
    d[48:68, 2] += np.clip(4.45 * (1 - (abs(p[48:68, 0]) / 30) ** 2), 0, 4.45)
    # Keep both rims together. Move the whole mouth down before
    # adding height and anterior volume to the vermilion.
    d[48:68, 1] -= 1.85
    d[49:54, 1] += 2.8
    d[49:54, 2] += 0.5
    d[55:60, 2] += 0.8
    d[55:60, 1] -= 1.25
    d[6:11, 1] -= [0.5, 1.0, 1.55, 1.0, 0.5]
    d[28:36, 1] -= [0.5, 1.5, 2.85, 2.0, 2.2, 2.3, 2.2, 2.0]
    d[68:70, 1] -= 2.1
    wings = [31, 35, 68, 69]
    d[wings, 0] += np.sign(p[wings, 0]) * 1.8
    d[30, 2] = min(d[30, 2], -2)
    d[68:70, 2] += 2.6
    # Relax the medial brow and uncover the lid while the globes stay put.
    d[19:25, 1] += [2.9, 3.1, 2.7, 2.7, 3.1, 2.9]
    d[[37, 38, 43, 44], 1] += [0.55, 0.55, 0.99, 0.99]
    d[[37, 38, 43, 44], 2] += 0.64
    d[[40, 41, 46, 47], 2] += 0.34
    # Project the cheek and jaw controls laterally, fading into the chin.
    d[:17, 0] += np.sign(p[:17, 0]) * np.interp(
        np.arange(17),
        [0, 2, 4, 6, 8, 10, 12, 14, 16],
        [0.6, 3.1, 3.8, 2.3, 0, 2.3, 3.8, 3.1, 0.6],
    )
    d[21:23, 2] += 1.0
    d[21:23, 1] += 0.72
    # The detector cannot see depth on the cheek planes. Anchor their
    # displacement to the neutral cage instead of following the far oval.
    d[:17, 2] = 0


def contour(mm):
    """Adjust the external ears and globes beyond the facial warp, in eye space."""
    from sculpt import smooth

    x, y, z = mm[:11248].T
    ear = smooth(62, 76, abs(x)) * smooth(-50, -74, z) * smooth(59, 38, abs(y))
    x -= 2.3 * ear * np.sign(x)
    y += 2.6 * ear
    # The right-hand edge of the neck already tracks the front crop.
    nape = smooth(-70, -96, y) * smooth(-142, -110, y) * smooth(-23, -63, z)
    x -= 1.8 * nape * smooth(-18, -43, x)
    # Preserve the cheek planes and the dental bite. Soften the profile
    # from the philtrum to the lip seam, then roll the lower lip back into
    # the chin. Restrict the adjustment to the outer facial skin.
    centre = smooth(31, 5, abs(x)) * smooth(8, 21, z)
    depth = np.interp(
        y,
        [-95, -78, -68, -64, -60, -55, -52, -48, -45, -40, -34, -30],
        [0, 1.05, 2.9, 2.6, 1.0, 2.25, 2.65, 1.45, 1.68, 2.3, 0.9, 0],
    )
    z -= centre * depth
    y += 1.25 * centre * np.exp(-(((y + 65) / 5) ** 2))
    under = smooth(-82, -99, y) * smooth(-124, -106, y)
    y += 5.4 * under * smooth(12, -28, z) * smooth(-80, -42, z)
    # Thin the upper lid between the crease and the margin without
    # moving the rim, the globe or the outline of the face.
    from face import L

    for first in (36, 42):
        rim = mm[L[first : first + 4]]
        distance = y - np.interp(x, rim[:, 0], rim[:, 1])
        area = smooth(rim[0, 0] - 2, rim[1, 0], x) * smooth(rim[3, 0] + 2, rim[2, 0], x)
        area *= smooth(0, 3, distance) * smooth(12, 5, distance)
        area *= smooth(12, 4, abs(z - np.interp(x, rim[:, 0], rim[:, 2])))
        y -= 1.54 * area
        z -= 0.93 * area
    # Bring each pupil down into the aperture. Translate the globe as
    # one piece to preserve its radius and the depth of its iris.
    for start, side in [(21451, 1), (23021, -1)]:
        mm[start : start + 770] += [side * 0.82, -0.88, 0]


def relax_collar(bm, eye):
    """Ease the compressed quads just above Dad’s front neck bridge."""
    import bmesh

    collar = [
        v
        for v in bm.verts
        if eye - 0.195 < v.co.z < eye - 0.141
        and abs(v.co.x) < 0.057
        and v.co.y < -0.042
    ]
    for _ in range(6):
        bmesh.ops.smooth_vert(
            bm,
            verts=collar,
            factor=0.45,
            use_axis_x=True,
            use_axis_y=True,
            use_axis_z=True,
        )


def brow_guides(L):
    """Keep the measured roots. Lower the peak and lift the outer tip."""
    guide = L.copy()
    for ids in ([17, 18, 19, 20, 21], [26, 25, 24, 23, 22]):
        guide[ids, 2] += np.array([3.9, -0.9, -3.8, -1.7, 0.1]) / 1000
        guide[ids[:2], 0] *= [0.935, 0.974]
    return guide


def shape_beard(x, y, z, measured):
    """Dress the measured growth on Dad's jaw in eye-relative metres."""
    from sculpt import smooth

    # The sideburn crosses the narrow strip where the ear hides the
    # cheek in two views. Carry the growth through, clear of the tragus.
    bridge = np.exp(-(((y - 0.051) / 0.007) ** 2)) * smooth(0.052, 0.061, abs(x))
    bridge *= smooth(0.006, -0.007, z) * smooth(-0.064, -0.041, z)
    measured = np.maximum(measured, 0.445 * bridge)
    measured *= smooth(0.066, 0.057, y) * smooth(0.072, 0.066, abs(x))
    measured *= 1 - smooth(0.018, 0.041, x) * smooth(0.033, 0.016, y) * smooth(
        -0.043, -0.008, z
    )
    measured *= 1 - 0.43 * smooth(-0.012, 0.003, z)
    # The crown of the chin shades its underside in every reference.
    # Round the return under the hinge, keeping a full tip in profile.
    tip = smooth(0.051, 0.029, abs(x)) * smooth(0.038, 0.015, y)
    measured *= 1 - 0.63 * smooth(-0.065, -0.087, z) * (1 - tip)
    measured += (1 - measured) * tip * smooth(-0.080, -0.094, z)
    measured *= smooth(-0.111, -0.098, z - np.maximum(y, 0) * 0.43)
    # Compensate for the outward reach of coils above the upper lip
    # and the more oblique rays along the far side of the jaw.
    measured *= 1 - 0.55 * smooth(0.020, 0.033, x) * smooth(-0.017, 0.018, y)
    measured *= 1 - 0.35 * smooth(-0.066, -0.036, z) * smooth(
        0.009, -0.009, y
    ) * smooth(0.001, 0.022, x)
    below = smooth(0.026, 0.014, abs(x)) * smooth(0.009, 0.003, abs(z + 0.077))
    corners = (
        smooth(-0.080, -0.063, z)
        * smooth(-0.041, -0.054, z)
        * smooth(0.044, 0.031, abs(x))
    )
    measured *= 1 - 0.57 * below - 0.21 * corners
    # Follow the turn of the upper lip out to both commissures.
    end = smooth(0.014, 0.021, abs(x)) * smooth(0.032, 0.025, abs(x))
    arch = -0.043 - 0.014 * smooth(0.01, 0.03, abs(x))
    wings = end * smooth(0.008, 0.003, abs(z - arch)) * smooth(0.003, -0.008, y)
    # Join the upper lip to the sideburns along the fitted jaw. The
    # guide is in millimetres relative to the midpoint of Dad’s eyes.
    from skin import seg

    points = np.column_stack((abs(x), y, z))
    jaw = seg(
        points,
        np.array(
            [
                [63, 43, -4],
                [62, 41, -26],
                [60, 35, -43],
                [53, 26, -60],
                [43, 13, -74],
                [32, 0, -81],
                [18, -13, -88],
            ]
        )
        * 0.001,
    )
    join = seg(
        points,
        np.array(
            [
                [19, -22, -44],
                [28, -11, -53],
                [32, -6, -63],
                [32, 1, -77],
            ]
        )
        * 0.001,
    )
    cheek = smooth(0.004, -0.056, z)
    fall = smooth(0.018 + 0.009 * cheek, 0.009 + 0.003 * cheek, jaw)
    fall *= smooth(0.060, 0.052, y) * smooth(0.072, 0.065, abs(x))
    fall *= smooth(0.005, -0.012, z) * smooth(-0.101, -0.082, z)
    # Keep the short side growth out of the hollow below the lip.
    fall *= smooth(0.025, 0.037, abs(x))
    # Keep a thin continuous layer of stubble beneath the curl cards.
    # Feather the upper cheek over 15 mm from ear to mouth.
    upper = np.interp(
        y, [-0.010, 0.012, 0.035, 0.048], [-0.055, -0.043, -0.022, -0.002]
    )
    plane = smooth(0.0075, -0.0075, z - upper) * smooth(0.058, 0.048, y)
    plane *= smooth(0.027, 0.039, abs(x)) * smooth(0.072, 0.066, abs(x))
    plane *= smooth(-0.101, -0.080, z - np.maximum(y, 0) * 0.48)
    fall = np.maximum(fall, plane)
    fall *= 0.353 + 0.048 * smooth(-0.025, -0.076, z)
    tuft = smooth(0.013, 0.004, abs(x)) * smooth(0.007, 0.002, abs(z + 0.073))
    tuft *= smooth(-0.013, -0.021, y)
    ends = smooth(0.009, 0.002, join) * smooth(0.022, 0.030, abs(x))
    arch = smooth(-0.033, -0.040, z) * smooth(-0.049, -0.043, z)
    philtrum = arch * smooth(0.018, 0.009, abs(x)) * smooth(-0.021, -0.027, y)
    return np.maximum.reduce(
        [measured, wings * 0.49, fall, ends * 0.475, philtrum * 0.36, tuft * 0.40]
    )


# One diffuse colour across the face, neck and shoulders. The oil
# distribution and surface relief catch the broad sky on the forehead.
SKIN_TINT = (1.25, 0.94, 0.86)


def complexion(g, v, L, colour, height, roughness):
    from skin_detail import grain, pores

    colour, height, roughness = pores(g, v, colour, height, roughness)
    face = g.mul(g.at("face"), g.ma("SUBTRACT", 1, g.at("lip")))
    # The portrait projection already carries the smallest facial creases.
    # Give the neck and shoulders more of the shared rest-space grain.
    strength = g.mul(g.ma("SUBTRACT", 1, g.at("lip")), g.add(0.75, g.mul(face, -0.51)))
    colour, height, roughness = grain(
        g, v, colour, height, roughness, strength=strength
    )
    islands = g.mul(face, g.step(0.44, 0.72, g.noise(v, 0.010, 3.4)))
    colour = g.mix(g.mul(islands, 0.43), colour, g.stretch(colour, 0.57, 0.45, 0.43))
    dots = g.mul(
        face,
        g.mul(
            g.step(0.125, 0.028, g.vor(v, 0.009)), g.step(0.45, 0.63, g.noise(v, 0.015))
        ),
    )
    colour = g.mix(g.mul(dots, 0.82), colour, (0.028, 0.011, 0.008))
    # A few raised islands show up in grazing highlights on the forehead.
    bumps = g.mul(
        g.at("fore"),
        g.mul(
            g.step(0.21, 0.025, g.vor(v, 0.0058)),
            g.step(0.38, 0.55, g.noise(v, 0.0035)),
        ),
    )
    height = g.add(height, g.mul(dots, 0.21), g.mul(bumps, 0.23))
    roughness = g.add(roughness, g.mul(bumps, -0.12))
    roughness = g.add(
        roughness, g.mul(g.mul(face, g.ma("SUBTRACT", g.noise(v, 0.0035), 0.50)), 0.36)
    )
    # Throat and collarbones have a drier finish than the central face.
    z = g.n("SeparateXYZ", 2, Vector=v)
    # Limit the brighter chest mask to the torso. A height-only band
    # crossed the extended upper arms and made a stripe when lowered.
    across = g.ma("ABSOLUTE", g.n("SeparateXYZ", 0, Vector=v))
    collar = g.mul(g.step(1.26, 1.34, z), g.step(1.531, 1.507, z))
    collar = g.mul(collar, g.step(0.225, 0.154, across))
    arm = g.mul(g.step(0.152, 0.223, across), g.step(0.618, 0.517, across))
    arm = g.mul(arm, g.step(0.82, 0.995, z))
    # Dry exposed arms scatter broad highlights. Keep the variation
    # from the baked veins, scars and the heavily used finger joints.
    roughness = g.add(roughness, g.mul(arm, g.add(0.518, g.mul(roughness, -0.64))))
    roughness = g.add(roughness, g.mul(collar, 0.205), g.mul(g.at("fore"), 0.065))
    roughness = g.mul(roughness, g.add(1, g.mul(g.at("fore"), -0.15)))
    lower = g.mul(
        g.at("lip"), g.step(float(L[62, 2]) + 0.002, float(L[62, 2]) - 0.004, z)
    )
    for zone, gain in [
        (g.at("lip"), (1.24, 1.17, 1.31)),
        (lower, (1.51, 1.46, 1.645)),
    ]:
        colour = g.mix(zone, colour, g.stretch(colour, *gain))
    return colour, height, roughness


def turnaround_light(sc, key, target, back, right):
    """Overcast portrait lighting, fixed relative to the camera for every view."""
    import studio
    from mathutils import Vector

    key.data.energy = 31
    key.data.color = (0.90, 0.95, 1)
    fill = studio.area(
        sc,
        target + 1.04 * back + 1.12 * right + Vector((0, 0, 0.52)),
        29,
        2.35,
        target,
        (0.80, 0.90, 1),
    )
    key.data.shape = fill.data.shape = "DISK"
    return fill


# x, y, width, height on reference, yaw, eye centre x,y, pixels per mm
VIEWS = {
    "mouth": (86, 430, 253, 236, -3, 212, 383, 2.12),
    "lid": (87, 315, 108, 108, -3, 212, 383, 2.12),
    "cheek": (93, 386, 124, 124, -3, 212, 383, 2.12),
    "lip": (123, 464, 175, 175, -3, 212, 383, 2.12),
    "landing": (0, 92, 414, 680, -3.5, 212, 383, 2.12),
    "eyes": (76, 311, 272, 134, -3.5, 212, 383, 2.12),
    "front": (0, 92, 414, 680, -3.5, 212, 383, 2.12),
    "three": (414, 92, 406, 680, -38, 723, 376, 2.06),
    "side": (820, 92, 460, 680, -87, 1201, 374, 2.08),
}
VIEWS.update(
    {
        "hand": (460, 617, 246, 175, 0, 0, 0, 1),
        "palm": (460, 617, 246, 175, 0, 0, 0, 1),
    }
)
