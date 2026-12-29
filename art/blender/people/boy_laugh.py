"""Fit the invented boy's laugh to two views of the same expression."""

import itertools

import face
import numpy as np

# Coordinates in the two 478 px crops, angle then front. Use the corners
# of the opening, and distinguish both sides of each vermilion border.
OBS = {
    8: ((364, 546), (251, 497)),
    30: ((397, 369), (263, 330)),
    31: ((334, 383), (226, 340)),
    33: ((373, 396), (260, 351)),
    35: ((411, 367), (292, 337)),
    36: ((249, 325), (152, 276)),
    39: ((322, 322), (222, 274)),
    42: ((381, 311), (292, 274)),
    45: ((439, 297), (358, 267)),
    48: ((290, 445), (189, 386)),
    49: ((322, 430), (205, 380)),
    50: ((346, 422), (234, 374)),
    51: ((366, 420), (256, 376)),
    52: ((390, 414), (279, 373)),
    53: ((403, 415), (309, 375)),
    54: ((410, 420), (323, 379)),
    55: ((403, 461), (302, 419)),
    56: ((391, 480), (279, 439)),
    57: ((362, 490), (255, 444)),
    58: ((340, 485), (230, 441)),
    59: ((317, 474), (207, 423)),
    60: ((293, 445), (193, 388)),
    61: ((333, 438), (222, 385)),
    62: ((366, 434), (255, 386)),
    63: ((395, 427), (288, 382)),
    64: ((408, 421), (319, 381)),
    65: ((394, 457), (285, 414)),
    66: ((366, 472), (254, 427)),
    67: ((336, 465), (221, 418)),
}
ANGLE = (29, 0, 7.5, 2.65, 781, 337)
FRONT = (5.5, 0, 1.4, 4.78, 588, 551)

# Weight priors for ICT's paired and central channels. The baseline uses
# the scan displacements directly, without the adult smile corrective.
WEIGHTS = {
    "jawOpen": 0.29,
    "mouthSmile_L": 0.92,
    "mouthSmile_R": 0.84,
    "mouthUpperUp_L": 0.21,
    "mouthUpperUp_R": 0.19,
    "mouthLowerDown_L": 0.24,
    "mouthLowerDown_R": 0.24,
    "mouthStretch_L": 0.12,
    "mouthStretch_R": 0.12,
    "cheekRaiser_L": 0.27,
    "cheekRaiser_R": 0.25,
    "cheekSquint_L": 0.50,
    "cheekSquint_R": 0.46,
    "noseSneer_L": 0.1,
    "noseSneer_R": 0.08,
    "eyeSquint_L": 0.38,
    "eyeSquint_R": 0.38,
    "eyeBlink_L": 0.125,
    "eyeBlink_R": 0.125,
    "mouthRollUpper": 0.02,
}


def rays(points, view):
    camera = (ANGLE, FRONT)[view]
    origin, width = (([405, 0], 516), ([97, 29], 930))[view]
    xy = (points * (width / 478) + origin - camera[4:]) / [camera[3], -camera[3]]
    rot = face.rotation(*camera[:3])
    return rot[:2] + xy[:, :, None] * rot[2] / face.DISTANCE, xy


def fit(neutral):
    ids = np.array(face.L)[list(OBS)]
    fields = np.stack([face.delta(k) for k in WEIGHTS], axis=-1)
    prior = np.array(list(WEIGHTS.values()))
    design = []
    target = []
    # A projected point constrains the final vertex to a ray. Solve in
    # millimetres so that the larger front picture has less influence.
    for view, strength in enumerate((0.8, 1.0)):
        points = np.array(list(OBS.values()))[:, view, :].astype(float)
        ray, xy = rays(points, view)
        weight = np.repeat([strength * (1.45 if k >= 48 else 1.0) for k in OBS], 2)
        design.append((ray @ fields[ids]).reshape(-1, len(prior)) * weight[:, None])
        target.append((xy - (ray @ neutral[ids, :, None])[:, :, 0]).ravel() * weight)
    # Tikhonov regularisation penalises deviation from the scan blend
    # across every point on the surface, including those hidden in both
    # views. The prior also resolves near-identical channel pairs.
    movement = fields[:11248].reshape(-1, len(prior))
    penalty = (
        np.diag(np.full(len(prior), 5.0) ** 2) + 12 * movement.T @ movement / 11248
    )
    a, b = np.vstack(design), np.concatenate(target)
    lhs = a.T @ a + penalty
    rhs = a.T @ b + penalty @ prior
    # Bounded coordinate descent. Each diagonal includes the prior.
    limits = {"jawOpen": 0.34, "mouthRollUpper": 0.06}
    high = np.array([limits.get(key, 1.0) for key in WEIGHTS])
    w = prior.copy()
    for _ in range(80):
        for k in range(len(w)):
            w[k] = np.clip(w[k] + (rhs[k] - lhs[k] @ w) / lhs[k, k], 0, high[k])
    print("ICT laugh", dict(zip(WEIGHTS, w.round(3).tolist())))
    return fields @ w


def surface(posed):
    """Fair the scanned laugh in both cameras, using one field for the lips and face."""
    from sculpt import smooth

    ids = [face.L[k] for k in OBS] + [face.AL, face.AR]
    marks = list(OBS.values()) + [((323, 379), (216, 334)), ((412, 367), (304, 330))]
    # Track the soft shadow at the cheek turn and the jaw outline. These
    # anchors correspond to the silhouette in the front camera.
    for key, angle, front in [
        (4, (203, 485), (137, 419)),
        (6, (273, 530), (183, 469)),
        (10, (411, 508), (313, 470)),
        (12, (428, 467), (353, 418)),
    ]:
        ids.append(face.L[key])
        marks.append((angle, front))
    centres = posed[ids]
    precision = np.array(
        [1.95 if k >= 48 else 0.9 for k in OBS] + [1.25, 1.25, 0.23, 0.23, 0.23, 0.23]
    )
    left = []
    right = []
    for view, strength in enumerate((0.68, 1.0)):
        r, xy = rays(np.array(marks)[:, view], view)
        w = strength * precision[:, None, None]
        left.append(r * w)
        right.append((xy[:, :, None] - r @ centres[:, :, None]) * w)
    # Limit unobservable depth motion where the two invented references
    # disagree. Smooth at a scale larger than the width of the lip.
    a = np.concatenate(left, axis=1)
    b = np.concatenate(right, axis=1)
    t = a.transpose(0, 2, 1)
    d = np.linalg.solve(t @ a + np.diag([0.54, 0.42, 1.4]), t @ b)[:, :, 0]
    # A soft cage protects the eyes and the back of the skull. No isolated
    # vertex is moved independently, including the interior of the mouth.
    fixed = np.array(
        [
            [0, 12, 10],
            [0, -7, 18],
            [0, -94, -24],
            [0, -66, -40],
            [-44, -25, -25],
            [44, -25, -25],
            [-28, -15, 8],
            [28, -15, 8],
            [-37, -42, -11],
            [37, -42, -11],
            [0, -34, 19],
        ]
    )
    centres = np.vstack((centres, fixed))
    d = np.vstack((d, np.zeros_like(fixed)))

    def kernel(p):
        r2 = (p * p).sum(1)[:, None] + (centres * centres).sum(1) - 2 * p @ centres.T
        return np.sqrt(r2 + 9.0**2)

    k = kernel(centres)
    s = np.r_[precision, np.ones(len(fixed))]
    weights = np.linalg.solve(k - np.diag(0.94 / s), d)
    p = posed[:14062]
    _, y, z = p.T
    gate = smooth(-55, -8, z) * smooth(0, -16, y) * smooth(-96, -73, y)
    return (kernel(p) @ weights) * gate[:, None]


# Incisal edge heights in front and three-quarter views. Front has the
# clearer bite plane. Keep the gum line just behind the inner lip.
CUTTING_EDGE = np.array(
    [
        [390, 432],
        [391, 433],
        [392, 433],
        [395, 436],
        [397, 439],
        [401, 448],
        [402, 450],
        [398, 446],
        [396, 445],
        [393, 442],
        [392, 440],
        [391, 439],
    ]
)


def bite(head, bounds):
    """Solve only elevation. Each crown keeps its shape, rotation and contacts."""
    mid = head[face.L[36:48]].mean(0)
    for rank, (start, stop) in enumerate(itertools.pairwise(bounds)):
        crown = head[17039 + start : 17039 + stop]
        height = []
        for view, (cam, top, width) in enumerate(((FRONT, 29, 930), (ANGLE, 0, 516))):
            edge = face.project((crown - mid) * 1000, cam)[:, 1].max()
            goal = CUTTING_EDGE[rank, view] * width / 478 + top
            height.append((edge - goal) / cam[3])
        crown[:, 1] += 0.001 * np.clip(
            0.84 * height[0] + 0.16 * height[1] - 0.20, -0.35, 2.55
        )


def cheeks(p, delta):
    """Redistribute volume from the lower lid to the sides of the smile."""
    from sculpt import smooth

    x, y, z = (p + delta).T.copy()
    u = abs(x)

    def pad(a, b, w, h):
        return np.exp(-(((u - a) / w) ** 2) - ((y - b) / h) ** 2)

    side = smooth(12, 24, u) * smooth(-42, -15, z)
    lift = pad(36, -28, 20, 20)
    high = pad(33, -10, 20, 12)
    lower = smooth(-56, -29, y)
    delta[:, 2] += side * (3.6 * lift - 4.65 * high) * lower
    delta[:, 1] -= side * 0.64 * high
    delta[:, 0] += np.sign(x) * side * (2.6 * pad(44, -31, 15, 14) - 0.95 * high)
    # Smooth the change of direction on the nose wing and cheeks on
    # the actual surface, with fixed boundaries at the lips and eyelids.
    import bases

    faces = bases.topology()[:11144]
    a, b = np.array([(i, j) for f in faces for i, j in zip(f, f[1:] + f[:1])]).T
    degree = np.maximum(1, np.bincount(a, minlength=len(p)))
    zone = smooth(-35, -7, z) * smooth(-1, -11, y)
    nose = smooth(22, 14, u) * smooth(-37, -29, y)
    cheek = smooth(10, 23, u) * smooth(-56, -36, y) * smooth(60, 43, u)
    weight = zone * np.maximum(nose, cheek)
    v = p + delta
    for _ in range(16):
        avg = np.stack(
            [np.bincount(a, c[b], minlength=len(p)) / degree for c in v.T], 1
        )
        v += 0.42 * weight[:, None] * (avg - v)
    delta[:] = v - p
    # A narrow nasolabial line runs to the commissure. Restore the
    # cushion under the eye and arc the lower lid over the globe.
    t = np.clip((-y - 23) / 24, 0, 1)
    crease = 15 + 14 * t + 2.8 * np.sin(t * np.pi)
    delta[:, 2] -= smooth(-32, -4, z) * pad(crease, -35, 2.05, 11) * 0.93
    delta[:, 1] += smooth(-15, 0, z) * pad(29, -2, 10, 4) * 0.77


def outline(p):
    """Fit one broad cheek-to-jaw roll to the two visible silhouettes."""
    from sculpt import smooth

    x, y, z = p.T
    side = smooth(29, 56, abs(x)) * smooth(-72, -26, z)
    upper = side * np.exp(-(((y + 21) / 26) ** 2))
    lower = side * np.exp(-(((y + 64) / 22) ** 2))
    # Neither field reaches the mouth corners. Both affect the two cheeks.
    direction = np.stack((np.sign(x), np.zeros(len(x)), np.full(len(x), 0.34)), 1)
    basis = direction[:, :, None] * np.stack((upper, lower), 1)[:, None, :]
    equations = []
    goals = []
    for cam, offset, width, marks in (
        (
            FRONT,
            97,
            930,
            [
                (3412, 387),
                (4334, 385),
                (4332, 380),
                (3870, 377),
                (2605, 375),
                (3982, 373),
                (2478, 369),
                (3671, 365),
                (2502, 353),
            ],
        ),
        (
            ANGLE,
            405,
            516,
            [
                (3425, 445),
                (3429, 447),
                (3145, 449),
                (4403, 451),
                (2602, 451),
                (2601, 449),
                (3873, 447),
                (3673, 443),
                (2990, 439),
                (2462, 430),
            ],
        ),
    ):
        ids, goal = np.array(marks).T
        target = (goal * width / 478 + offset - cam[4]) / cam[3]
        rot = face.rotation(*cam[:3])
        ray = rot[0] + target[:, None] * rot[2] / face.DISTANCE
        equations.extend(np.einsum("ij,ijk->ik", ray, basis[ids]))
        goals.extend(target - (p[ids] * ray).sum(1))
    coeff = np.linalg.lstsq(equations, goals, rcond=None)[0]
    print("Cheek and jaw roll mm", coeff.round(2))
    return basis @ np.clip(coeff, [-8.5, 0.6], [-3, 3.6])
