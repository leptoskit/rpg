"""Efiong, neutral 1942 × 809 turnaround, with a separate portrait pose."""

import itertools
import tomllib
from pathlib import Path

import dad
import numpy as np
from sculpt import smooth

NAME = "efiong"
AGE = 17
BODY = [-1.41, -0.88, 0.38, -0.62]
HEAD_SCALE = 1.0
BLINK = 0
BEARD = False
TOOTH_WIDTH = 1.045
ENAMEL = (0.84, 0.585, 0.385)
ENAMEL_VISIBILITY = 1.35
# Let the lip shade the tops of the teeth and the back of the arch.
ENAMEL_FLOOR = 0.45
ENAMEL_SPECULAR = 0.15
NAIL_EDGE = (0.269, 0.159, 0.093)
NECK = (1.388, 0.097, 1.467, 0.080)
JOIN_BAND = (1.26, 1.58)
COVERED = {}
CLIPS = {"walk": ()}
BAKE_SOURCES = ("../efiong", "efiong", "efiong_hands")
# Both eyes meet the lens of the drawing, straight ahead.
GAZE = (0.0, -1.45, 0.022)
SCLERA = 0.85
SCLERA_WHITE = (0.176, 0.114, 0.074)
IRIS_RADIUS = 0.00585
# How much of the sky the brow, nose and lashes keep off the iris.
IRIS_SHADE = 0.88
IRIS_STROMA = (0.36, 0.235, 0.155)
# The fold is traced in contour below.
LID_RELIEF = {"crease_depth": 0, "lid_depth": 0}
SKIN_TINT = (1.10, 0.80, 0.73)
PORE_SPACING = 0.00084
SPECULAR = 0.40
OCCLUSION_STRENGTH = {"Curls and fibres": 0.49, "Teeth": 0.93}
TURNAROUND = "target_efiong_turnaround.png"
PROFILE_FIT = "efiong_fit.toml"
MIRRORED = True
# Crown, occiput, parietal breadth and zygomatic arches.
EXTRA = dad.EXTRA + [10527, 10270, 8207, 8482, 1641, 3850]
VIEWS = {
    "front": (0, 0, 640, 652),
    "three": (645, 0, 640, 652),
    "side": (1298, 0, 640, 652),
}
START = np.array(
    [
        [3, 0, 0, 2.29, 342, 321],
        [40, 0, 0, 2.29, 1073, 320],
        [90, 0, 0, 2.27, 1791, 316],
    ]
)
FRONT = {
    0: (183, 319),
    1: (190, 363),
    2: (193, 414),
    3: (197, 456),
    4: (214, 493),
    5: (247, 524),
    6: (277, 553),
    7: (308, 566),
    8: (340, 572),
    9: (371, 567),
    10: (405, 552),
    11: (433, 524),
    12: (460, 493),
    13: (471, 457),
    14: (479, 412),
    15: (486, 363),
    16: (486, 323),
    17: (210, 279),
    18: (233, 263),
    19: (256, 264),
    20: (283, 271),
    21: (317, 282),
    22: (375, 283),
    23: (401, 273),
    24: (430, 266),
    25: (456, 267),
    26: (472, 282),
    27: (345, 306),
    28: (345, 335),
    29: (346, 364),
    30: (346, 393),
    31: (306, 408),
    32: (326, 410),
    33: (346, 414),
    34: (368, 411),
    35: (385, 408),
    36: (229, 321),
    37: (254, 311),
    38: (283, 311),
    39: (306, 326),
    40: (282, 331),
    41: (254, 330),
    42: (383, 327),
    43: (405, 313),
    44: (432, 314),
    45: (458, 325),
    46: (435, 333),
    47: (405, 333),
    48: (280, 464),
    49: (305, 447),
    50: (328, 437),
    51: (345, 440),
    52: (362, 437),
    53: (386, 446),
    54: (407.5, 465),
    55: (382, 488),
    56: (365, 498),
    57: (345, 502),
    58: (322, 498),
    59: (306, 491),
    60: (293, 465),
    61: (320, 464),
    62: (345, 466),
    63: (370, 465),
    64: (397, 466),
    66: (345, 467),
    68: (292, 395),
    69: (399, 397),
    73: (140, 302),
    74: (515, 305),
    75: (170, 427),
    76: (491, 431),
    77: (113, 340),
    78: (543, 345),
    79: (181, 362),
    80: (486, 363),
}
THREE = {
    2: (882, 427),
    3: (888, 471),
    4: (911, 501),
    5: (950, 523),
    6: (994, 545),
    7: (1035, 561),
    8: (1078, 568),
    17: (954, 271),
    18: (978, 263),
    19: (1001, 257),
    20: (1039, 266),
    21: (1075, 279),
    22: (1119, 282),
    23: (1134, 277),
    24: (1152, 269),
    25: (1165, 268),
    27: (1101, 306),
    28: (1109, 336),
    29: (1125, 363),
    30: (1147, 389),
    31: (1068, 406),
    32: (1088, 410),
    33: (1110, 414),
    35: (1140, 409),
    36: (974, 318),
    37: (995, 311),
    38: (1025, 309),
    39: (1054, 325),
    40: (1032, 330),
    41: (1000, 328),
    42: (1119, 328),
    43: (1135, 316),
    44: (1153, 314),
    45: (1165, 320),
    46: (1155, 332),
    47: (1136, 332),
    48: (1047, 464),
    49: (1080, 443),
    50: (1105, 437),
    51: (1120, 440),
    52: (1132, 434),
    53: (1146, 444),
    54: (1152, 465),
    55: (1144, 484),
    57: (1117, 502),
    59: (1075, 491),
    62: (1121, 465),
    66: (1121, 466),
    68: (1054, 390),
    73: (811, 295),
    75: (850, 425),
    77: (770, 333),
    79: (852, 357),
}
# Only visible points, with a separate continuous silhouette trace in the fit.
PROFILE = {
    3: (1647, 477),
    5: (1705, 528),
    8: (1798, 564),
    19: (1774, 257),
    21: (1820, 270),
    27: (1824, 307),
    30: (1871, 385),
    33: (1851, 410),
    36: (1760, 309),
    37: (1780, 304),
    38: (1796, 303),
    39: (1803, 322),
    40: (1791, 321),
    41: (1776, 316),
    48: (1822, 460),
    51: (1865, 438),
    57: (1862, 488),
    62: (1858, 460),
    68: (1819, 389),
    73: (1575, 289),
    75: (1606, 421),
    77: (1545, 329),
    79: (1619, 356),
}
HALF_SMILE = {
    "mouthSmile_R": 0.62,
    "mouthSmile_L": 0.55,
    "cheekSquint_R": 0.35,
    "cheekSquint_L": 0.30,
    "mouthUpperUp_R": 0.15,
    "mouthUpperUp_L": 0.15,
    "mouthLowerDown_R": 0.10,
    "mouthLowerDown_L": 0.10,
    "jawOpen": 0.07,
    "mouthDimple_R": 0.60,
    "browOuterUp_R": 0.235,
    "browInnerUp_R": 0.12,
}
WIDE_SMILE = {
    "mouthSmile_R": 0.86,
    "mouthSmile_L": 0.80,
    "cheekSquint_R": 0.52,
    "cheekSquint_L": 0.49,
    "mouthUpperUp_R": 0.20,
    "mouthUpperUp_L": 0.20,
    "mouthLowerDown_R": 0.16,
    "mouthLowerDown_L": 0.16,
    "jawOpen": 0.11,
    "mouthDimple_R": 0.77,
}
LAUGH_WEIGHTS = WIDE_SMILE


def correct_shapes(H, delta):
    """Bring the half smile on to the portrait. Tighten the blink on this eye."""
    import bases
    import face
    import smiles

    for side in "LR":
        # The inner lid closes 1.3 mm later than the outer canthus. Keep
        # the lashes just ahead of the cornea through the closing arc.
        blink = delta["eyeBlink_" + side][:11248]
        radius = abs(H[:11248, 0])
        blink[:, 2] *= 1.17 + 0.26 * np.exp(-(((radius - 0.025) / 0.009) ** 2))
        blink[:, 1] -= 0.00074 * smooth(0.0009, 0.004, -blink[:, 2])
    config = tomllib.loads(Path(__file__).with_name(PROFILE_FIT).read_text())[
        "portrait"
    ]
    # Blender's metres to the fit's millimetres, y up, and back.
    turn = lambda v: np.stack((v[..., 0], v[..., 2], -v[..., 1]), -1) * 1000
    back = lambda v: np.stack((v[..., 0], -v[..., 2], v[..., 1]), -1) / 1000
    rest = turn(H - H[face.L[36:48]].mean(0))
    muscles = {k: w for k, w in HALF_SMILE.items() if k in delta and "Dimple" not in k}
    posed = rest + sum(w * turn(delta[k]) for k, w in muscles.items())
    dropped = rest + turn(delta["jawOpen"])
    finish, camera = smiles.follow(rest, posed, dropped, config, bases.topology(), face)
    for side, sign in (("R", -1), ("L", 1)):
        share = smooth(-9, 9, sign * rest[:14062, 0])[:, None]
        delta["mouthSmile_" + side][:14062] += back(
            finish * share / HALF_SMILE["mouthSmile_" + side]
        )
    if "mouthDimple_R" in delta:
        # One deep dimple, on the skin that the portrait shows it on.
        skin = posed[:11248] + finish[:11248]
        image = face.project(skin, camera) - config["dimple"]
        near = np.linalg.norm(image, axis=1) + 100 * (
            skin[:, 2] < skin[:, 2].max() - 80
        )
        x, y, z = (rest[:11248] - rest[near.argmin()]).T
        dent = np.exp(-((y / 6.5) ** 2) - ((x + 0.2 * y) / 3.6) ** 2)
        dent *= smooth(16, 8, abs(z))
        delta["mouthDimple_R"][:11248] *= 0.3
        delta["mouthDimple_R"][:11248] += dent[:, None] * [0.0022, 0.0056, 0]


def face_normals(doc, data):
    """Move the light across the dimple and eyelids with the expression.

    Measure normal *changes* on the exported triangles. This keeps the
    authored split normals at rest, including the UV and neck seams.
    """
    from cloth_normals import field

    face = next(mesh for mesh in doc["meshes"] if mesh["name"] == "Face")
    keys = face.get("extras", {}).get("targetNames", [])
    if not keys:
        return
    active = (
        "mouthSmile",
        "mouthDimple_R",
        "cheekSquint",
        "eyeBlink",
        "browOuterUp",
        "mouthUpperUp",
    )

    def normals(points, tri):
        a, b, c = points[tri].transpose(1, 0, 2)
        areas = np.cross(b - a, c - a)
        sums = np.zeros_like(points)
        for row in tri.T:
            np.add.at(sums, row, areas)
        return sums / np.maximum(np.linalg.norm(sums, axis=1, keepdims=True), 1e-19)

    for part in face["primitives"]:
        if not doc["materials"][part["material"]]["name"].startswith("Skin"):
            continue
        tri = field(doc, data, part["indices"]).reshape(-1, 3)
        xyz = field(doc, data, part["attributes"]["POSITION"])

        neutral = normals(xyz, tri)
        for name, target in zip(keys, part["targets"], strict=True):
            if not name.startswith(active):
                continue
            delta = normals(xyz + field(doc, data, target["POSITION"]), tri) - neutral
            if not np.isfinite(delta).all():
                raise ValueError(f"Non-finite expression normals for {name}")
            target["NORMAL"] = len(doc["accessors"])
            doc["accessors"].append(
                {
                    "componentType": 5126,
                    "count": len(xyz),
                    "type": "VEC3",
                    "bufferView": len(doc["bufferViews"]),
                }
            )
            doc["bufferViews"].append(
                {
                    "buffer": 0,
                    "byteOffset": len(data),
                    "byteLength": delta.nbytes,
                    "target": 34962,
                }
            )
            data.extend(delta.tobytes())
    doc["buffers"][0]["byteLength"] = len(data)


def vertex_normals(points, faces):
    """Area-weighted normals on the quads of the source mesh."""
    a, b, c, d = points[faces].transpose(1, 0, 2)
    flat = np.cross(c - a, d - b)
    total = np.zeros_like(points)
    for corner in faces.T:
        np.add.at(total, corner, flat)
    return total / np.maximum(np.linalg.norm(total, axis=1, keepdims=True), 1e-9)


def relax(points, faces, amount, rounds):
    """Even out small dents without shrinking the form under them."""
    edges = np.vstack([faces[:, [i, (i + 1) % 4]] for i in range(4)])
    edges = np.vstack((edges, edges[:, ::-1]))
    valence = np.maximum(np.bincount(edges[:, 0], minlength=len(points)), 1)
    for k in range(rounds):
        total = np.zeros_like(points)
        np.add.at(total, edges[:, 0], points[edges[:, 1]])
        step = total / valence[:, None] - points
        # Every second round pushes back out, as in Taubin's filter.
        points += (0.5 if k % 2 == 0 else -0.52) * amount[:, None] * step


def contour(mm):
    """Fine sculpting on the refitted head, placed by its own landmarks.

    The outlines fix the width of the face, the jaw, the chin and the profile.
    This only adds forms that no outline shows. Everything fades before the
    silhouette of any of the three views.
    """
    import bases
    import face

    p = mm[:11248]
    mark = lambda *k: p[np.array(face.L)[list(k)]]
    x, y, z = p.T
    u = np.abs(x)
    faces = np.array(bases.topology()[:11144])
    way = vertex_normals(p, faces)

    def spot(a, b, w, h, depth=(-60, -35)):
        return np.exp(-(((u - a) / w) ** 2) - ((y - b) / h) ** 2) * smooth(*depth, z)

    # The scans carry small dents beside the mouth. Relax the open cheek only.
    corner = np.abs(mark(54)[0])
    calm = spot(corner[0] + 13, mark(54)[0, 1] - 1, 13, 22)
    calm *= smooth(3, 9, np.hypot(u - corner[0] + 1, (y - mark(54)[0, 1]) * 1.4))
    relax(p, faces, np.clip(1.6 * calm, 0, 0.9), 60)
    # A high cheekbone, then the soft hollow under it.
    out = 1.6 * spot(52, -17, 16, 9) - 3.4 * spot(49, -49, 16, 16)
    # The brow bone follows the hairs. The orbit below it is full, not round.
    brow = mark(22, 23, 24, 25, 26)
    ridge = np.interp(u, brow[:, 0], brow[:, 1]) - 1.5
    span = smooth(7, 17, u) * smooth(58, 44, u) * smooth(-40, -22, z)
    out += 1.5 * span * np.exp(-(((y - ridge) / 5.0) ** 2))
    # The fold of the upper lid as drawn, from the nose outwards. A narrow
    # groove, the lid rounding out below it and the soft skin hanging above.
    eye = mark(*range(36, 48)).mean(0)
    fold = eye[1] + np.interp(
        u,
        [18.6, 20.7, 25.0, 29.3, 35.0, 40.1, 44.5, 47.9, 51.4],
        [3.0, 6.0, 9.0, 10.7, 11.4, 10.5, 9.0, 6.9, 3.8],
    )
    lid = smooth(17, 23, u) * smooth(52, 43, u) * smooth(-26, -14, z)
    out += lid * (
        1.1 * np.exp(-(((y - fold - 2.6) / 1.9) ** 2))
        - 1.4 * np.exp(-(((y - fold) / 1.0) ** 2))
        + 0.7 * np.exp(-(((y - fold + 3.0) / 1.9) ** 2))
    )
    # A straight, clear bridge: hollow its flanks and leave the profile alone.
    # Then a groove between the ball of the nose and each broad wing.
    top, tip = mark(27)[0, 1], mark(30)[0, 1]
    along = smooth(top + 5, top - 6, y) * smooth(tip + 3, tip + 12, y)
    out -= 0.85 * along * np.exp(-(((u - 11) / 4.5) ** 2)) * smooth(-14, -4, z)
    out -= 0.4 * spot(12.5, tip + 1, 3.4, 5.5, (-2, 8))
    # Upper lip: a raised border with a clear bow, and the two columns above.
    edge = mark(51, 52, 53, 54)
    top = np.interp(u, edge[:, 0], edge[:, 1])
    lip = smooth(corner[0] - 1, corner[0] - 9, u) * smooth(-14, -4, z - edge[0, 2])
    out += lip * (
        0.75 * np.exp(-(((y - top) / 1.5) ** 2))
        - 0.45 * np.exp(-(((y - top - 2.6) / 1.7) ** 2))
    )
    base = mark(33)[0, 1]
    column = lip * smooth(top - 0.5, top + 2.5, y) * smooth(base + 1, base - 3, y)
    out += column * (
        0.75 * np.exp(-(((u - 5.4) / 1.9) ** 2)) - 0.65 * np.exp(-((u / 2.6) ** 2))
    )
    low = mark(57, 56, 55, 54)
    bottom = np.interp(u, low[:, 0], low[:, 1])
    out += 0.55 * lip * np.exp(-(((y - bottom - 1.2) / 1.6) ** 2))
    p += way * out[:, None]
    # From the front the tip hangs below the wings and the front rim of each
    # nostril covers all but a slim shadow. The scan had a flat, open base.
    front = smooth(tip + 1, tip - 5, y) * smooth(base - 5, base - 1, y)
    ball = np.exp(-((u / 7.5) ** 4)) * smooth(24, 30, z)
    rim = smooth(6, 12, u) * smooth(25, 21, u) * smooth(18, 23, z)
    y -= front * (1.5 * ball + (0.9 + 1.3 * smooth(12, 18, u)) * rim)
    z += 0.5 * front * ball
    # The edge of the jaw, from beside the chin to the corner below the ear.
    # Below it the skin turns in at once instead of sliding into the neck.
    line = mark(9, 10, 11, 12, 13, 14) * 1.0
    a, b = line[:-1], line[1:]
    q = np.column_stack((u, y, z))
    along = np.einsum("nsk,sk->ns", q[:, None] - a, b - a) / ((b - a) ** 2).sum(1)
    step = np.clip(along, 0, 1)
    gap = q[:, None] - a - step[:, :, None] * (b - a)
    best = np.linalg.norm(gap, axis=2).argmin(1)
    rows = np.arange(len(q))
    gap, where = gap[rows, best], (best + step[rows, best]) / len(a)
    below = -(gap @ [0.5, 0.82, 0.28])
    reach = smooth(0.0, 0.18, where) * smooth(0.86, 0.5, where)
    reach *= np.linalg.norm(gap, axis=1) < 45
    under = smooth(0.0, 10, below) * smooth(38, 14, below)
    edge = np.exp(-(((below + 0.5) / 3.2) ** 2))
    p += vertex_normals(p, faces) * (reach * (0.8 * edge - 3.4 * under))[:, None]
    # Both arches ride higher than the scan's: the portrait shows 5 mm of the
    # upper incisors and only the tips of the lower ones, behind the lip.
    mm[14062:21451, 1] += 2.86
    for start, end in ((14630, 17039), (19245, 21451)):
        mm[start:end, 1] -= 1.9
    from mixed_teeth import BOUNDS

    front = BOUNDS[0][2:-2]
    for i, (a, b) in enumerate(itertools.pairwise(front)):
        rank = min(i, len(front) - 2 - i)
        tooth = mm[17039 + a : 17039 + b]
        width = (0.048, 0.153, 0.18, 0.13)[rank]
        crown = smooth(15, 9, tooth[:, 1] - tooth[:, 1].min())
        tooth[:, 0] += width * (tooth[:, 0] - tooth[:, 0].mean()) * crown
        tooth[:, 2] += (0.0, 0.32, 0.48, 0.78)[rank] * crown


# Raised marks at his right temple: across and up from the tail of the brow,
# then the radius, in metres. The build looks up how deep the skin lies there.
BUMPS = ((0.002, 0.012, 0.0020), (-0.002, 0.008, 0.00165), (-0.005, -0.002, 0.0018))
bump_depths = [0.0] * len(BUMPS)


def lash_lines(head, faces):
    """Vertices along the margin of each upper lid, corner to corner."""
    from refine import loop

    config = tomllib.loads(Path(__file__).with_name(PROFILE_FIT).read_text())
    for (first, second), _ in config["outlines"]["lids"]["front"].values():
        ring = loop(faces, first, second)
        x, z = head[ring, 0], head[ring, 2]
        ends = np.argsort(x)[[0, -1]]
        yield ring[z > np.interp(x, x[ends], z[ends])]


def brow_guides(L):
    guides = L.copy()
    taper = np.array([1.8, -0.3, -1.7, -2.5, -2.9]) / 1000
    guides[17:22, 2] += taper
    guides[22:27, 2] += taper[::-1]
    return guides


def bump_places(points, L):
    """Depth of the skin under each mark. A mark in x and z alone would smear."""
    out = []
    for dx, dz, _ in BUMPS:
        near = abs(points[:, [0, 2]] - L[17, [0, 2]] - [dx, dz]).max(1) < 0.004
        spot = points[near]
        close = spot[spot[:, 1] < spot[:, 1].min() + 0.02]
        order = np.linalg.norm(close[:, [0, 2]] - L[17, [0, 2]] - [dx, dz], axis=1)
        out.append(close[order.argmin(), 1])
    bump_depths[:] = out


def complexion(g, v, L, colour, height, roughness):
    from skin_detail import grain

    # Warmer inner lip. Ease the shift across the lower roll, keeping the
    # corners much darker where they turn under the cheeks.
    x, z = (g.n("SeparateXYZ", i, Vector=v) for i in (0, 2))
    lower = g.mul(g.at("lip"), g.step(L[62, 2] + 0.003, L[62, 2] - 0.007, z))
    lower = g.mul(lower, g.step(0.027, 0.010, g.ma("ABSOLUTE", x)))
    colour = g.mix(g.mul(lower, 0.88), colour, (0.276, 0.091, 0.066))
    upper = g.mul(g.at("lip"), g.step(L[62, 2] - 0.002, L[62, 2] + 0.004, z))
    colour = g.mix(g.mul(upper, 0.49), colour, (0.049, 0.014, 0.008))
    # A pale ridge runs along the border of the upper lip.
    lip = g.at("lip")
    ridge = g.mul(g.mul(lip, g.ma("SUBTRACT", 1.0, lip)), 4.0)
    ridge = g.mul(ridge, g.step(L[62, 2] + 0.003, L[62, 2] + 0.007, z))
    colour = g.mix(g.mul(ridge, 0.34), colour, (0.235, 0.105, 0.062))
    roughness = g.add(roughness, g.mul(lower, -0.056))
    brow = g.mul(g.at("brow"), g.add(0.62, g.mul(g.noise(v, 0.0013), 0.46)))
    colour = g.mix(brow, colour, (0.011, 0.006, 0.004))
    # Three raised marks sit at the right temple, out of the growing hair.
    y = g.n("SeparateXYZ", 1, Vector=v)
    for (dx, dz, radius), depth in zip(BUMPS, bump_depths, strict=True):
        away = [
            g.ma("SUBTRACT", axis, float(at))
            for axis, at in ((x, L[17, 0] + dx), (y, depth), (z, L[17, 2] + dz))
        ]
        mark = g.step(radius**2, 0, g.add(*(g.mul(d, d) for d in away)))
        height = g.add(height, g.mul(mark, 1.18))
        colour = g.mix(g.mul(mark, 0.72), colour, (0.078, 0.025, 0.015))
        roughness = g.add(roughness, g.mul(mark, -0.14))
    # Hand texels are coarser than the face. Keep the tendons and callused
    # pads, but filter the tiny grooves which would look like transverse fur.
    hand = g.step(0.34, 0.45, g.ma("ABSOLUTE", x))
    wear = g.noise(v, 0.023, 2)
    base = g.mix(wear, (0.111, 0.043, 0.020), (0.161, 0.079, 0.042))
    base = g.mix(g.mul(0.42, g.at("knuckle")), base, (0.071, 0.025, 0.012))
    base = g.mix(g.at("palm"), base, (0.386, 0.185, 0.102))
    colour = g.mix(g.mul(hand, 0.77), colour, base)
    height = g.mul(height, g.add(1, g.mul(hand, -0.86)))
    # Follow the arch of the knuckles. The index base sits 19 mm further
    # from the wrist than the little finger across their 62 mm span.
    plane = g.at("hand", 1)
    a, b = (g.n("SeparateXYZ", i, Vector=plane) for i in (0, 1))
    across = g.add(b, g.mul(a, -19 / 62))
    palm = g.mul(g.at("palm"), g.step(0.083, 0.069, a))
    wander = g.mul(g.add(g.noise(v, 0.011), -0.5), 0.004)
    lines = g.ma("ABSOLUTE", g.ma("SINE", g.mul(g.add(a, wander), 1470.0)))
    creases = g.mul(g.at("knuckle"), g.step(0.48, 0.06, lines))
    height = g.add(height, g.mul(creases, -0.071))
    colour = g.mix(g.mul(creases, 0.15), colour, (0.047, 0.016, 0.008))
    heel = g.add(a, -0.031)
    # The transverse creases taper before the web. The third curves
    # longitudinally around the pad under the thumb.
    for d, axis, start, end in (
        (
            g.add(a, -0.065, g.mul(across, -0.30), g.mul(g.mul(across, across), -4)),
            across,
            -0.050,
            0.022,
        ),
        (
            g.add(a, -0.050, g.mul(across, -0.43), g.mul(g.mul(across, across), -3)),
            across,
            -0.035,
            0.033,
        ),
        (g.add(across, -0.005, g.mul(g.mul(heel, heel), -18)), a, 0.002, 0.077),
    ):
        fade = g.mul(g.step(start, start + 0.016, axis), g.step(end, end - 0.022, axis))
        fold = g.mul(
            g.mul(palm, fade),
            g.step(0.00175, 0.00012, g.ma("ABSOLUTE", g.add(d, wander))),
        )
        colour = g.mix(g.mul(fold, 0.24), colour, (0.105, 0.042, 0.021))
        height = g.add(height, g.mul(fold, -0.17))
    roughness = g.add(roughness, g.mul(hand, g.ma("SUBTRACT", 0.56, roughness)))
    return grain(
        g, v, colour, height, roughness, strength=g.add(0.63, g.mul(hand, -0.54))
    )
