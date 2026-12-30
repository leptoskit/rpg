"""Arit. Fit marks in the two close portraits and the standing profile, in pixels."""

import tomllib
from pathlib import Path

import numpy as np

NAME = "mum"
AGE = 32
TURNAROUND = "../mum-real/target_fit.png"
WORK = "target_mum_painting.png"
LAUGH = WORK
LAUGH_FACE = "447x441+295+2"
LAUGH_LIPS = "210x157+524+231"
MATCH_WIDTH = 384
EXTRA = [4853, 5312, 8435, 8315, 1398, 8122, 7395, 7486, 6759, 7670, 6943, 7511, 6784]


# The close-ups occupy the first two 512 x 768 panels of the registration sheet.
def panel(marks, offset):
    return {k: (x / 2 + offset, y / 2) for k, (x, y) in marks.items()}


FRONT = panel(
    {
        0: (105, 686),
        1: (121, 796),
        2: (137, 916),
        3: (159, 1010),
        4: (192, 1112),
        5: (238, 1202),
        6: (323, 1283),
        7: (434, 1337),
        8: (539, 1359),
        9: (641, 1342),
        10: (752, 1288),
        11: (821, 1195),
        12: (877, 1095),
        13: (908, 980),
        14: (933, 888),
        15: (950, 769),
        16: (948, 680),
        17: (177, 574),
        18: (232, 519),
        19: (291, 513),
        20: (367, 536),
        21: (432, 568),
        22: (635, 563),
        23: (717, 518),
        24: (787, 490),
        25: (828, 495),
        26: (880, 555),
        27: (539, 656),
        28: (541, 723),
        29: (542, 784),
        30: (547, 868),
        31: (462, 923),
        32: (504, 930),
        33: (549, 937),
        34: (591, 928),
        35: (646, 915),
        36: (237, 697),
        37: (292, 672),
        38: (376, 671),
        39: (433, 707),
        40: (382, 716),
        41: (295, 719),
        42: (650, 705),
        43: (698, 666),
        44: (781, 661),
        45: (839, 684),
        46: (781, 708),
        47: (697, 710),
        48: (373, 1070),
        49: (444, 1040),
        50: (505, 1017),
        51: (545, 1023),
        52: (587, 1013),
        53: (654, 1028),
        54: (725, 1057),
        55: (658, 1114),
        56: (605, 1144),
        57: (548, 1155),
        58: (488, 1148),
        59: (427, 1119),
        60: (396, 1075),
        61: (484, 1077),
        62: (546, 1081),
        63: (610, 1075),
        64: (704, 1063),
        66: (546, 1082),
        68: (402, 883),
        69: (690, 879),
        73: (55, 654),
        74: (989, 650),
        75: (103, 943),
        76: (947, 938),
        77: (33, 735),
        78: (1012, 738),
    },
    0,
)
THREE = panel(
    {
        8: (790, 1316),
        17: (419, 582),
        18: (488, 526),
        19: (551, 510),
        20: (635, 535),
        21: (716, 570),
        22: (862, 560),
        23: (922, 516),
        24: (970, 493),
        27: (784, 651),
        28: (796, 718),
        29: (817, 786),
        30: (850, 860),
        31: (743, 910),
        32: (786, 914),
        33: (828, 923),
        34: (857, 914),
        35: (899, 903),
        36: (507, 695),
        37: (571, 669),
        38: (645, 666),
        39: (692, 703),
        40: (646, 711),
        41: (569, 710),
        42: (852, 699),
        43: (901, 665),
        44: (954, 658),
        45: (987, 676),
        46: (956, 698),
        47: (900, 701),
        48: (637, 1056),
        49: (712, 1025),
        50: (770, 998),
        51: (811, 1006),
        52: (851, 995),
        53: (896, 1007),
        54: (924, 1033),
        55: (892, 1086),
        56: (865, 1115),
        57: (814, 1135),
        58: (756, 1121),
        59: (696, 1090),
        60: (656, 1057),
        61: (753, 1054),
        62: (819, 1059),
        63: (870, 1052),
        64: (909, 1041),
        66: (819, 1060),
        68: (676, 870),
        69: (927, 868),
        73: (121, 651),
        75: (189, 948),
        77: (61, 715),
        79: (193, 792),
    },
    512,
)
PROFILE = {
    k: (x + 124, y)
    for k, (x, y) in {
        8: (1084, 205),
        19: (1074, 102),
        21: (1086, 105),
        27: (1091, 121),
        28: (1094, 129),
        29: (1099, 138),
        30: (1105, 148),
        31: (1091, 155),
        33: (1097, 156),
        36: (1066, 123),
        37: (1073, 121),
        38: (1080, 121),
        41: (1073, 125),
        48: (1085, 172),
        50: (1100, 168),
        51: (1101, 169),
        57: (1099, 181),
        60: (1087, 172),
        62: (1099, 173),
        68: (1085, 151),
        70: (1069, 62),
        71: (1086, 85),
        72: (1092, 106),
        73: (1005, 119),
        75: (1015, 160),
        77: (993, 130),
        79: (1016, 138),
    }.items()
}
START = np.array(
    [[2, 1, 1, 3.22, 269, 346], [36, 1, 1, 3.16, 898, 343], [89, 0, 0, 0.87, 1201, 123]]
)
VIEWS = {
    "front": (0, 0, 512, 768, -2, 269, 346, 3.22),
    "three": (512, 0, 512, 768, -36, 898, 343, 3.16),
    "side": (1024, 0, 240, 280, -89, 1201, 123, 0.87),
    "eyes": (92, 217, 360, 200, -2, 269, 346, 3.22),
    "mouth": (142, 411, 260, 220, -2, 269, 346, 3.22),
    "lip": (163, 457, 215, 165, -2, 269, 346, 3.22),
}
VIEWS["landing"] = VIEWS["front"]
PROFILE_FIT = "mum_fit.toml"
FIT = tomllib.loads(Path(__file__).with_name(PROFILE_FIT).read_text())
SCULPT = FIT["sculpt"]
SOCKET_ADVANCE = 3.25
# The drawing has a small smile. The exported basis must also play grief.
REST = {"mouthSmile": 0.0}


BODY = [-1.25, 1.6, -0.3, 0.4]
HEAD_SCALE = 1.105
# Give the braid crossings more rings without changing the vertex order
# of the fitted face and the soles used to register the walking clips.
OCCLUSION_STRENGTH = {"Curls and fibres": 0.46}
L0_BUDGET = 92000
L0_HAIR_BUDGET = 22000
L0_SKIN_BUDGET = 47003
NECK = (1.275, 0.089, 1.348, 0.081)
JOIN_BAND = (1.15, 1.47)
SOLE = {"l": (0.191, -0.058, 0), "r": (-0.189, -0.058, 0)}
CLIPS = {"walk": ("Walk", "Walk take", "Stand")}
AT_EASE = {
    "mouthSmile_L": 0.45,
    "mouthSmile_R": 0.40,
    "eyeBlink_L": 0.045,
    "eyeBlink_R": 0.045,
    "mouthPress_L": 0.38,
    "mouthPress_R": 0.38,
    "browInnerUp_L": 0.34,
    "browInnerUp_R": 0.33,
    "cheekSquint_L": 0.24,
    "cheekSquint_R": 0.22,
    "cheekRaiser_L": 0.19,
    "cheekRaiser_R": 0.16,
}
# Her cheeks push the lower lids up first. Keep that movement with the
# corners of the mouth at every strength, including the half-laugh bake.
LAUGH_WEIGHTS = {
    "jawOpen": 0.21,
    # Keep the lip over the shaded necks of the upper teeth. The lower
    # lip and jaw still open independently as the cheeks rise.
    "mouthSmile_L": 0.62,
    "mouthSmile_R": 0.59,
    "mouthLowerDown_L": 0.16,
    "mouthLowerDown_R": 0.16,
    "mouthStretch_L": 0.18,
    "mouthStretch_R": 0.20,
    "browInnerUp_L": 0.32,
    "browInnerUp_R": 0.32,
    "cheekSquint_L": 0.51,
    "cheekSquint_R": 0.48,
    "cheekRaiser_L": 0.32,
    "cheekRaiser_R": 0.31,
    "eyeSquint_L": 0.21,
    "eyeSquint_R": 0.21,
    "eyeBlink_L": 0.093,
    "eyeBlink_R": 0.10,
}
COVERED = {"walk": (0.214, 0.352, 1.102)}
BAKE_SOURCES = ("mum", "mum_braids", "mum_body", "work")
TOOTH_WIDTH = 0.97
ENAMEL = (0.39, 0.306, 0.219)
SCLERA = 0.98
SCLERA_WHITE = (0.249, 0.194, 0.161)
SCLERA_SHADOW = 0.0
# The reduced lid at L1 clears a slightly shallower dome at half blink.
CORNEA_RISE = (0.00115, 0.00096, 0.00115, 0.00115)
LIMBUS_RECESS = 0.00095
GAZE = (0.0, -45.0, 0.73)
HAIR = None
BEARD = False
BLINK = 0.0
LID_RELIEF = {"crease_height": 9.6, "lid_depth": 0.32}
SPECULAR = 0.236
LIP_TINT = 0.20
LIP_COAT = 0.23
GRAIN_ROUGHNESS = -1.55


def shapes(H, names, level, out):
    """Keep the lip seal and lower lid lift when L1 drops their controls."""
    import expression
    import face
    from sculpt import smooth

    with np.load(out / "views.npz") as data:
        rotation = data["R"]
    rest = {**FIT["fit"]["rest"], **REST}
    rest["eyeBlink"] += BLINK

    def displacement(key):
        return expression.displacement(key, H, rotation, rest)

    delta = {key: displacement(key) for key in names}
    # A smile lifts the cheek outside the fold from the nose to each corner.
    # Recess its inner edge in the moving surface, leaving the skin map clean.
    x, y, z = (H[:11248] - H[face.L[33]]).T
    fold = smooth(0.014, -0.002, z) * smooth(-0.036, -0.020, z)
    fold *= smooth(0.045, 0.017, y)
    for suffix, sign in (("_L", 1), ("_R", -1)):
        # The fitted aperture is 10.9 mm and the captured blink travels
        # only 7.2 mm at the pupil. Give a full blink the missing travel.
        blink = delta["eyeBlink" + suffix][:11248]
        blink *= 1.50
        # Roll the closing lid over the corneal apex. The shorter
        # inside margin needs a little extra travel by the tear duct.
        across = sign * H[:11248, 0]
        roll = smooth(0.0009, 0.0045, -blink[:, 2])
        blink[:, 1] -= 0.00076 * roll * np.exp(-(((across - 0.0323) / 0.0069) ** 2))
        blink[:, 2] *= 1 + 0.12 * np.exp(-(((across - 0.0222) / 0.0046) ** 2))
        if level == 1:
            # Reduction straightens the thin inside corner. Keep its
            # final fraction of vertical travel in the reduced blink.
            blink[:, 2] *= 1 + 0.12 * np.exp(-(((across - 0.0229) / 0.007) ** 2))
        across = sign * x - 0.021 - 0.010 * smooth(0.006, -0.022, z)
        delta["mouthSmile" + suffix][:11248, 1] += fold * (
            0.0018 * np.exp(-((across / 0.004) ** 2))
            - 0.0013 * np.exp(-(((across - 0.008) / 0.008) ** 2))
        )
    if level == 1:
        # The full rig presses the lips as the corners rise. Fold that
        # movement into the smile instead of showing a line of teeth.
        for side in ("_L", "_R"):
            for kept, lost in (
                ("mouthSmile", "mouthPress"),
                ("cheekSquint", "cheekRaiser"),
            ):
                ratio = AT_EASE[lost + side] / AT_EASE[kept + side]
                delta[kept + side] += ratio * displacement(lost + side)
    return delta


def sclera_stain(x, centre, corners):
    """Fade symmetrically at the two corners without a rotating lid shadow."""
    from sculpt import smooth

    edge = smooth(0.009, 0.014, abs(x - centre))
    return 1 - edge[:, None] * np.array([0.33, 0.41, 0.48])


def relief(p, d):
    # Keep the profile solution and limit the residual warp to the lip loops.
    d[:48] = 0
    d[48:68, 0] *= 0.4
    d[48:68, 2] *= 0.08
    d[48:68, 0] += SCULPT["mouth_width"] * p[48:68, 0] / 27
    d[49:54, 1] *= 0.35
    d[55:60, 1] *= 0.35
    d[55:60, 1] -= SCULPT["lower_lip"]
    d[68:] = 0


def hair_colour(g, v, colour, L):
    """Paint the pulled hair and brows directly into the baked skin colour."""
    grain = g.noise(v, 0.00125)
    rim = g.add(g.at("roots"), g.mul(g.add(grain, -0.5), 0.018))
    drift = g.mul(0.26, g.add(g.noise(v, 0.013), -0.5))
    line = g.ma("ABSOLUTE", g.ma("SINE", g.add(drift, g.mul(np.pi, g.at("row")))))
    # Short hairs break the partings as they cross from one side to
    # the next. The exposed scalp keeps the surrounding skin pigment.
    width = g.add(0.067, g.mul(0.40, g.noise(v, 0.010)))
    part = g.mul(g.step(width, 0.013, line), g.step(0.82, 0.32, g.at("along")))
    part = g.mul(part, g.step(0.20, 0.62, g.noise(v, 0.006)))
    mask = g.step(-0.007, 0.013, rim)
    phase = g.add(g.mul(g.at("along"), 650), g.mul(line, -27), g.mul(grain, 4))
    stripe = g.ma("SINE", g.add(phase, g.mul(1.2, g.ma("SINE", g.mul(phase, 0.45)))))
    strand = g.mix(
        g.add(0.18, g.mul(stripe, 0.31), g.mul(grain, 0.30)),
        (0.002, 0.0015, 0.0013),
        (0.031, 0.027, 0.026),
    )
    scalp = g.stretch(colour, 0.42, 0.49, 0.53)
    colour = g.mix(mask, colour, g.mix(part, strand, scalp))
    x = g.ma("ABSOLUTE", g.n("SeparateXYZ", 0, Vector=v))
    y = g.n("SeparateXYZ", 1, Vector=v)
    z = g.add(g.n("SeparateXYZ", 2, Vector=v), -float(L[36:48, 2].mean()))
    brow = g.add(
        0.018,
        g.mul(0.00155, g.step(0.033, 0.018, x)),
        g.mul(0.0086, g.step(0.011, 0.038, x)),
        g.mul(-0.0082, g.step(0.037, 0.055, x)),
    )
    distance = g.ma("ABSOLUTE", g.add(z, g.mul(-1, brow)))
    taper = g.step(0.056, 0.031, x)
    band = g.step(
        0.0042, 0.0011, g.add(distance, g.mul(-0.0017, taper), g.mul(0.0016, grain))
    )
    amount = g.mul(
        g.mul(g.step(0.007, 0.021, x), g.step(0.056, 0.048, x)),
        g.step(-0.076, -0.106, y),
    )
    density = g.add(0.11, g.mul(0.09, g.step(0.009, 0.025, x)))
    density = g.mul(density, g.add(0.72, g.mul(0.51, grain)))
    return g.mix(g.mul(g.mul(amount, band), density), colour, (0.009, 0.004, 0.003))


def smile_lines(g, v, colour, height, x, down, front):
    """Fine compression at the outer canthus and broken arcs below the lid."""
    offset = g.add(x, -0.030)
    jitter = g.mul(0.00096, g.add(g.noise(v, 0.0039), -0.5))
    lid = g.add(down, -0.0106, g.mul(14, g.mul(offset, offset)), jitter)
    arc = g.mul(
        g.step(0.018, 0.009, g.ma("ABSOLUTE", offset)),
        g.step(0.0016, 0.00015, g.ma("ABSOLUTE", lid)),
    )
    start = g.add(x, -0.044)
    tail = g.mul(g.step(0.041, 0.047, x), g.step(0.061, 0.048, x))
    creases = []
    for level, slope in ((0.0018, -0.26), (0.0042, 0.04), (0.0064, 0.33)):
        line = g.add(down, -level, g.mul(start, -slope), jitter)
        creases.append(g.step(0.00128, 0.00010, g.ma("ABSOLUTE", line)))
    strength = g.mul(
        g.step(0.21, 0.58, g.noise(v, 0.005)), g.add(arc, g.mul(tail, g.add(*creases)))
    )
    strength = g.mul(strength, front)
    height = g.add(height, g.mul(-0.185, strength))
    colour = g.mix(g.mul(0.45, strength), colour, g.stretch(colour, 0.43, 0.33, 0.30))
    # Broad half-tone on the inside of the cheek pad, fading out
    # before the smile. Its centre follows the sculpted fold.
    groove = g.add(x, -0.0216, g.mul(-0.0129, g.step(0.030, 0.053, down)), jitter)
    hollow = g.step(0.0064, 0.0004, g.ma("ABSOLUTE", groove))
    fade = g.mul(g.step(0.030, 0.041, down), g.step(0.067, 0.051, down))
    shade = g.mul(front, g.mul(fade, hollow))
    colour = g.mix(shade, colour, g.stretch(colour, 0.81, 0.78, 0.77))
    # Sparse pigment on the forehead and cheek pads, independent of
    # the projection and deformed by the same face shapes as the skin.
    cheek = g.mul(g.step(0.014, 0.029, x), g.step(0.061, 0.047, x))
    cheek = g.mul(cheek, g.mul(g.step(0.010, 0.021, down), g.step(0.066, 0.046, down)))
    forehead = g.mul(g.step(-0.029, -0.041, down), g.step(-0.074, -0.052, down))
    mask = g.mul(front, g.add(cheek, forehead))
    flecks = g.mul(mask, g.step(0.114, 0.055, g.vor(v, 0.0117)))
    colour = g.mix(g.mul(0.82, flecks), colour, (0.019, 0.006, 0.003))
    return colour, g.add(height, g.mul(flecks, 0.09))


def complexion(g, v, L, colour, height, roughness):
    from skin_detail import grain, pores

    colour, height, roughness = pores(g, v, colour, height, roughness)
    colour = g.stretch(colour, 1.49, 1.41, 1.53)
    z = g.n("SeparateXYZ", 2, Vector=v)
    shoulder = g.mul(g.step(0.80, 1.12, z), g.step(1.51, 1.44, z))
    shoulder = g.mul(
        shoulder, g.step(0.49, 0.36, g.ma("ABSOLUTE", g.n("SeparateXYZ", 0, Vector=v)))
    )
    colour = g.mix(g.mul(0.72, shoulder), colour, (0.206, 0.080, 0.040))
    roughness = g.add(roughness, g.mul(0.091, shoulder))
    # Local reflectance measured in the soft-light portrait of the baked skin.
    x = g.ma("ABSOLUTE", g.n("SeparateXYZ", 0, Vector=v))
    y = g.n("SeparateXYZ", 1, Vector=v)
    down = g.add(float(L[36:48, 2].mean()), g.mul(-1, z))
    front = g.step(-0.055, -0.108, y)
    cheek = g.mul(g.step(0.012, 0.031, x), g.step(0.072, 0.048, x))
    cheek = g.mul(cheek, g.mul(g.step(0.005, 0.021, down), g.step(0.063, 0.036, down)))
    orbit = g.mul(g.step(0.052, 0.027, x), g.step(0.002, -0.009, down))
    orbit = g.mul(orbit, g.step(0.018, 0.032, x))
    orbit = g.mul(orbit, g.step(-0.025, -0.016, down))
    chin = g.mul(g.step(0.079, 0.090, down), g.step(0.125, 0.100, down))
    chin = g.mul(chin, g.step(0.050, 0.018, x))
    side = g.mul(g.step(0.031, 0.054, x), g.step(0.077, 0.064, x))
    side = g.mul(side, g.mul(g.step(-0.003, 0.028, down), g.step(0.090, 0.054, down)))
    side = g.mul(side, g.step(0.012, -0.042, y))
    colour = g.mix(side, colour, g.stretch(colour, 1.10, 1.22, 1.17))
    colour = g.mix(g.at("fore"), colour, g.stretch(colour, 1.14, 1.08, 1.06))
    colour = g.mix(
        g.mul(front, g.add(orbit, cheek)), colour, g.stretch(colour, 1.54, 1.65, 1.69)
    )
    # The narrow fold near the inner canthus catches less sky than
    # the brow above. Keep that band close to the cheek in hue.
    fold = g.mul(g.step(-0.004, -0.008, down), g.step(-0.015, -0.010, down))
    fold = g.mul(fold, g.mul(g.step(0.012, 0.019, x), g.step(0.044, 0.034, x)))
    colour = g.mix(g.mul(front, fold), colour, g.stretch(colour, 1.09, 1.24, 1.26))
    colour = g.mix(g.mul(front, chin), colour, g.stretch(colour, 1.27, 1.10, 0.96))
    under = g.mul(g.step(0.074, 0.080, down), g.step(0.091, 0.082, down))
    under = g.mul(g.mul(front, under), g.step(0.025, 0.009, x))
    colour = g.mix(under, colour, g.stretch(colour, 1.22, 1.26, 1.30))
    seam = L[62, 2]
    # Keep the reflected light between the base of the nose and the bow.
    philtrum = g.mul(
        g.step(seam + 0.006, seam + 0.011, z), g.step(seam + 0.024, seam + 0.016, z)
    )
    philtrum = g.mul(philtrum, g.mul(front, g.step(0.019, 0.007, x)))
    colour = g.mix(philtrum, colour, g.stretch(colour, 0.94, 0.94, 1.12))
    lower = g.step(seam + 0.00025, seam - 0.0018, z)
    # A darker upper roll and a restrained warm lower lip. Leave the edge soft.
    pigment = g.mix(lower, (0.119, 0.064, 0.058), (0.114, 0.023, 0.0195))
    colour = g.mix(g.mul(0.73, g.at("lip")), colour, pigment)
    warmth = g.mul(g.at("lip"), g.add(0.044, g.mul(0.212, lower)))
    colour = g.mix(warmth, colour, g.stretch(colour, 2, 2, 2))
    height = g.mul(height, g.add(1, g.mul(g.at("face"), -0.73)))
    fine = g.noise(g.stretch(v, 2.7, 0.37, 0.38), 0.003)
    colour = g.mix(g.mul(g.at("lip"), g.mul(fine, 0.16)), colour, (0.066, 0.020, 0.012))
    wet = g.mul(lower, g.at("lipin"))
    roughness = g.add(roughness, g.mul(g.at("lip"), 0.045), 0.022, g.mul(-0.14, wet))
    # The projection already contains fine variation. Let the grazing
    # reflection carry the remaining detail, fading out at the lip margin.
    strength = g.mul(g.at("face"), g.ma("SUBTRACT", 1, g.at("lip")))
    freckles, height, roughness = grain(
        g, v, colour, height, roughness, strength=g.mul(strength, 0.69)
    )
    # Keep the specular breakup in raking sunlight without the larger
    # pigment flecks on the cheek and the side of the chin.
    tint = g.mul(g.step(0.003, 0.022, down), g.step(0.010, 0.033, x))
    colour = g.mix(g.mul(tint, 0.76), freckles, colour)
    # A rounded lower border and short vertical creases, without a painted line.
    lip = g.at("lip")
    band = g.mul(lower, g.step(0.23, 0.75, lip))
    crease = g.mul(band, g.step(0.55, 0.71, fine))
    height = g.add(height, g.mul(0.14, band), g.mul(-0.16, crease))
    roughness = g.add(roughness, g.mul(-0.046, band), g.mul(0.16, crease))
    # The broad reflection beneath the lower lip stays continuous even
    # when the mip level resolves individual pore normals.
    matte = g.mul(front, g.mul(g.step(0.071, 0.080, down), g.step(0.119, 0.098, down)))
    matte = g.mul(matte, g.mul(g.step(0.037, 0.015, x), g.ma("SUBTRACT", 1, lip)))
    roughness = g.add(roughness, g.mul(matte, g.add(0.46, g.mul(-0.65, roughness))))
    height = g.mul(height, g.add(1, g.mul(-0.58, matte)))
    # Reduce contrast only on the forehead, where a low-roughness
    # patch was scattering pale highlights across the skin.
    brow = g.mul(
        front, g.mul(g.step(-0.026, -0.036, down), g.step(-0.078, -0.062, down))
    )
    roughness = g.add(
        roughness, g.mul(g.mul(brow, 1 / 3), g.add(0.59, g.mul(-1, roughness)))
    )
    colour, height = smile_lines(g, v, colour, height, x, down, front)
    return hair_colour(g, v, colour, L), height, roughness


def contour(mm):
    from sculpt import smooth

    x, y, z = mm[:11248].T
    u = abs(x)
    front = smooth(-42, -6, z)
    z += 1.55 * front * smooth(-2, 23, y) * smooth(95, 54, y)
    # Keep eyelids and optical centres together as the sockets move forward.
    socket = smooth(3, 18, u) * smooth(59, 43, u) * smooth(24, 8, abs(y))
    z += SOCKET_ADVANCE * socket * smooth(-34, -12, z)
    size = SCULPT["eye_scale"]
    for start in (21451, 23021):
        globe = mm[start : start + 770]
        centre = np.linalg.lstsq(
            np.c_[2 * globe, np.ones(len(globe))], (globe * globe).sum(1), rcond=None
        )[0][:3]
        globe += (size - 1) * (globe - centre)
        globe[:, 2] += SOCKET_ADVANCE - 0.68
        globe[:, 0] += 0.16 * np.sign(centre[0])
    cheek = np.exp(-(((u - 40) / 19) ** 2) - ((y + 24) / 15) ** 2)
    z += 4.1 * cheek * front
    x += (
        np.sign(x)
        * (2.6 * cheek + 2.1 * np.exp(-(((u - 18) / 7) ** 2) - ((y + 34) / 8) ** 2))
        * front
    )
    brow = np.exp(-(((u - 22) / 17) ** 2) - ((y - 16) / 8.5) ** 2)
    z -= 1.2 * brow * front
    # Hold the corners under the cheek pads. Form the roll on both lips
    # with a shallow dip between the peaks of the upper lip.
    crease = 20 + 11 * smooth(-33, -56, y)
    mask = smooth(-28, -39, y) * smooth(-71, -55, y) * front
    z -= 2.25 * np.exp(-(((u - crease) / 3.6) ** 2)) * mask
    z += 1.4 * np.exp(-(((u - crease - 6) / 7) ** 2)) * mask
    bow = np.exp(-(((u - 6.4) / 4.2) ** 2) - ((y + 48) / 5.2) ** 2)
    y += 1.1 * bow * front
    rim = -51 + 1.6 * np.exp(-(((u - 6.5) / 4.0) ** 2)) - 0.008 * u**2
    z += (
        (
            1.6 * np.exp(-(((y - rim + 1.8) / 2.1) ** 2))
            - 1.2 * np.exp(-(((y - rim - 1.7) / 2.1) ** 2))
        )
        * smooth(25, 15, u)
        * front
    )
    z += front * (
        0.96 * bow
        + 1.9 * np.exp(-((u / 19) ** 4) - ((y + 54) / 5.3) ** 2)
        + 1.3 * np.exp(-((u / 16) ** 4) - ((y + 66) / 4.8) ** 2)
    )
    z += 1.6 * np.exp(-((u / 23) ** 2) - ((y + 95) / 10) ** 2) * front
    y -= 1.35 * smooth(-71, -96, y) * smooth(-119, -100, y)

    # Evaluate the small corrections on a single surface so that changing
    # one brush never moves the centre of a neighbouring one.
    delta = np.zeros((len(u), 3))
    for cx, cy, rx, ry, dx, dy, dz in SCULPT["strokes"]:
        weight = np.exp(-(((u - cx) / rx) ** 2 + ((y - cy) / ry) ** 2))
        delta += weight[:, None] * [dx, dy, dz]
    outer = smooth(60, 76, u) * smooth(-25, -44, z) * smooth(-108, -76, z)
    turn = SCULPT["ear_turn"] * outer
    x += np.sign(x) * (front * delta[:, 0] - turn)
    y += front * delta[:, 1] + SCULPT["ear_lift"] * outer
    z += front * delta[:, 2] - 0.65 * turn
    # Grow both lid loops with the cornea. Preserve a continuous lower margin.
    grow = (size - 1) * socket * smooth(-24, -8, z)
    x += grow * (x - 31 * np.sign(x))
    y += grow * y
    z += 0.46 * socket * smooth(-24, -8, z)
    # The outer lip loops converge at each commissure. Hold the seam still.
    corner = smooth(9, 27, u) * smooth(35, 27, u) * smooth(18, 6, abs(y + 61))
    y -= SCULPT["corner_taper"] * (y + 61) * corner * front


def neck(mesh, eye):
    """Fair the throat below the chin after the neck meets the body."""
    from sculpt import smooth

    p = np.array([v.co for v in mesh.vertices])
    x, y, z = p.T
    down = eye[2] - z
    band = smooth(0.082, 0.116, down) * smooth(0.209, 0.154, down)
    throat = band * smooth(0.045, -0.02, y) * smooth(-0.095, -0.064, y)
    y -= throat * (0.008 + 0.004 * smooth(0.129, 0.161, down))
    y -= (
        SCULPT["throat_fill"]
        * 0.001
        * np.exp(-(((down - 0.177) / 0.023) ** 2))
        * smooth(0.035, -0.015, y)
        * smooth(0.065, 0.026, abs(x))
    )
    x *= 1 - 0.070 * band * smooth(0.109, 0.059, abs(x))
    points = p.astype("f").ravel()
    mesh.vertices.foreach_set("co", points)
    mesh.attributes["rest"].data.foreach_set("vector", points)
    mesh.update()


def turnaround_light(sc, key, target, back, right):
    import studio
    from mathutils import Vector

    sc.view_settings.exposure = 1.10
    key.data.energy = 33
    return studio.area(
        sc,
        target + 1.2 * back + 0.94 * right + Vector((0, 0, 0.72)),
        12,
        2.3,
        target,
        (0.87, 0.93, 1),
    )


def coverage(weights):
    """Keep the under-eye and cheek marks in one registration at each point."""
    from sculpt import smooth

    front, three, _ = weights.T
    main = smooth(0.13, 0.61, front**0.2)
    side = (1 - main) * smooth(0.15, 0.70, three**0.2)
    return np.column_stack((main, side, np.zeros_like(side)))


def closeup(folder, view, warp, matte):
    """Preserve the small marks and lower lid folds from the front, not the key light."""
    from sculpt import smooth
    from skin_from_target import blur, pixels, sample, unlight

    neutral = np.array([1, 1, 1, 0.5], dtype="f")
    if view == "side":
        return np.broadcast_to(neutral, (2, 2, 4))
    ref = pixels(folder.parent / "targets" / f"target_mum_face_{view}.png")[:, :, :3]
    xy = 2 * warp + 0.5
    x, y = xy.transpose(2, 0, 1)
    detail = sample(ref, xy)
    result = unlight(detail, matte)
    fade = smooth(220, 315, y - 0.0009 * (x - 532) ** 2)
    if view == "front":
        for cx, cy, rx, ry in [
            (315, 612, 167, 112),
            (748, 598, 165, 119),
            (545, 1072, 169, 80),
            (545, 916, 130, 31),
        ]:
            fade *= smooth(0.88, 1.2, ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
        marks = np.zeros_like(x)
        for u, v in [
            (499, 321),
            (458, 426),
            (602, 262),
            (210, 852),
            (251, 858),
            (324, 876),
            (805, 880),
            (860, 829),
            (284, 1128),
            (508, 1279),
        ]:
            marks = np.maximum(marks, smooth(4.5, 1.5, np.hypot(x - u, y - v)))
        result[:, :, :3] = np.clip(1 + 1.16 * (result[:, :, :3] - 1), 0.39, 1.53)
        result[:, :, :3] *= 1 - 0.33 * marks[:, :, None]
        result[:, :, 3] = 0.5 + (result[:, :, 3] - 0.5) * (1 - marks)
    else:
        fade *= smooth(680, 365, x) * smooth(738, 832, y)
        result[:, :, :3] = blur(np.clip(result[:, :, :3], 0.85, 1.12), 6)
        result[:, :, 3] = 0.5
    return neutral + (result - neutral) * fade[:, :, None]
