"""The shape of a ghost crab, four centimetres across the shell.

`X` runs to the crab's left, `f` forward from the middle of its shell, and `z` up from the ground. Widths and
joints were measured from the drawing, seen from above and from the front. Lengths are in centimetres.
"""

import numpy as np
from curves import line, spline, spline_each
from kit import fbm, smoothstep

HALF = 1.80  # Half the front edge, from the middle to the point outside the eye.

# --- The shell -----------------------------------------------------------

# The face. Its columns run from the middle out. Between the eyes the shell comes down as a narrow nose. Outside that,
# each eye lies in a dish with a rim all round it: the brow above, a raised lip below, and a corner where they meet.
COLUMN = [0, 0.18, 0.32, 0.44, 0.58, 0.75, 1.00, 1.25, 1.48, 1.64, 1.74, HALF]
# A line across the face is how far forward it stands at each column, and then how high.
BROW = (
    # The brow steps back where the eye's stalk stands up in front of it.
    [1.72, 1.71, 1.63, 1.50, 1.44, 1.54, 1.61, 1.61, 1.56, 1.47, 1.38, 1.32],
    [3.70, 3.72, 3.82, 3.92, 3.98, 4.00, 3.98, 3.98, 4.00, 4.06, 4.12, 4.17],
)
LIP = (
    [1.47, 1.47, 1.46, 1.46, 1.47, 1.50, 1.52, 1.50, 1.45, 1.38, 1.31, 1.27],
    [3.54, 3.50, 3.45, 3.42, 3.10, 3.00, 3.08, 3.24, 3.47, 3.70, 3.92, 4.04],
)
# How deep the dish is. It is deepest under the stalk, and closes at the outer corner.
DISH = [0, 0, 0.05, 0.20, 0.40, 0.42, 0.40, 0.36, 0.28, 0.18, 0.08, 0]
CHEEK = (
    [1.50, 1.50, 1.49, 1.47, 1.46, 1.46, 1.44, 1.38, 1.28, 1.17, 1.08, 1.02],
    [2.62, 2.62, 2.62, 2.63, 2.62, 2.60, 2.62, 2.68, 2.78, 2.86, 2.92, 2.95],
)
JOWL = (
    [1.36, 1.36, 1.35, 1.33, 1.31, 1.27, 1.19, 1.08, 0.96, 0.86, 0.79, 0.76],
    [2.04, 2.04, 2.04, 2.04, 2.05, 2.06, 2.10, 2.16, 2.23, 2.29, 2.33, 2.35],
)
CHIN = (
    [0.95, 0.95, 0.95, 0.95, 0.94, 0.92, 0.86, 0.77, 0.67, 0.60, 0.56, 0.55],
    [1.70, 1.70, 1.70, 1.70, 1.71, 1.72, 1.75, 1.80, 1.86, 1.90, 1.92, 1.93],
)
# Where each line lies down the face, from the brow (0) to the breastplate (1). The lip is at LIP_AT.
ROW = [0, 0.05, 0.19, 0.37, 0.48, 0.52, 0.72, 0.88, 1]
LIP_AT = ROW[4]
NARROW = [1, 1, 1, 1, 1, 1, 0.98, 0.87, 0.76]


def _face():
    """Every line of the face: the dish is hung between the brow and the lip, and the lip stands proud of the cheek."""
    brow, lip, deep = np.array(BROW), np.array(LIP), np.array(DISH)
    lines = [brow]
    for down, sunk in ((0.10, 0.55), (0.42, 1.0), (0.80, 0.80)):
        line = brow + (lip - brow) * down
        line[0] -= sunk * deep
        lines.append(line)
    lines += [lip, lip - [[0.06], [0.08]], np.array(CHEEK), np.array(JOWL), np.array(CHIN)]
    lines = np.array(lines)
    return lines[:, 0], lines[:, 1]


FORWARD, HEIGHT = _face()

# The side edge from the point outside the eye to the back corner, and the line the wall under it tucks in to.
SIDE = [
    (1.80, 1.32, 4.17),
    (1.88, 0.92, 4.10),
    (1.92, 0.40, 3.95),
    (1.89, -0.10, 3.75),
    (1.76, -0.62, 3.50),
    (1.48, -1.12, 3.24),
    (1.10, -1.46, 3.04),
]
TUCK = [
    (1.368, 0.55, 1.93),
    (1.43, 0.28, 1.88),
    (1.46, 0.00, 1.86),
    (1.44, -0.30, 1.85),
    (1.37, -0.65, 1.86),
    (1.22, -1.00, 1.89),
    (0.96, -1.30, 1.95),
]
BACK = [(1.10, -1.46, 3.04), (0.84, -1.57, 3.00), (0.50, -1.63, 2.98), (0, -1.64, 2.98)]
RUMP = [(0.96, -1.30, 1.95), (0.70, -1.38, 1.93), (0.38, -1.42, 1.92), (0, -1.43, 1.92)]


def front(u, v):
    """`u` runs from its right to its left, and `v` down."""
    x = (2 * u - 1) * HALF
    out = np.empty((len(u), 3))
    for k, table in ((1, FORWARD), (2, HEIGHT)):
        out[:, k] = spline_each(ROW, spline(COLUMN, np.transpose(table), np.abs(x)), v)
    out[:, 0] = x * spline(ROW, NARROW, v)
    return out


def _side(points, t, sign):
    p = spline(np.linspace(0, 1, len(points)), points, t)
    return p * [sign, 1, 1]


def _across(points, x):
    """A curve from side to side, given from its left end to the middle."""
    at = [p[0] for p in points][::-1]
    p = spline(at, points[::-1], np.abs(x))
    p[:, 0] = x
    return p


def _fill(u, v, near, far, right, left):
    """A sheet over four edges."""
    u, v = u[:, None], v[:, None]
    zero, one = np.zeros(1), np.ones(1)
    corners = (1 - u) * (1 - v) * near(zero) + u * (1 - v) * near(one) + (1 - u) * v * far(zero) + u * v * far(one)
    return (1 - v) * near(u[:, 0]) + v * far(u[:, 0]) + (1 - u) * right(v[:, 0]) + u * left(v[:, 0]) - corners


# The grooves between the regions of the back, as (out from the middle, forward): a cup behind the stomach, the lines
# that run forward and back from its two ends, which make an H with it, and the edge of the stomach, forward to the
# eyes.
GROOVES = (
    (1.0, [(0, -0.10), (0.22, -0.06), (0.40, 0.06), (0.50, 0.22)]),
    (0.6, [(0.50, 0.22), (0.56, 0.42), (0.66, 0.60)]),
    (0.7, [(0.50, 0.22), (0.56, 0.0), (0.52, -0.30), (0.44, -0.52)]),
    (0.45, [(0.50, 0.22), (0.40, 0.62), (0.22, 0.95), (0.14, 1.30)]),
)
# The regions that stand up between them: where, how wide and how long, and how high beside the others.
LOBES = (
    ((0, 0.42), (0.36, 0.34), 0.75),  # over the stomach
    ((0, 1.00), (0.14, 0.42), 0.5),  # the ridge that runs forward from it, between the eyes
    ((0, -0.50), (0.36, 0.36), 0.65),  # over the heart
    ((1.15, -0.30), (0.52, 0.80), 0.85),  # over the gills
    ((1.10, 0.95), (0.48, 0.38), 0.6),  # over the liver
)
# How high the tallest region stands, and how deep the deepest groove is cut.
LOBE, VALLEY = 0.07, 0.07


def back(p):
    """Where a point of the back lies among its marks. Nothing on a shell is ruled: each mark strays by a millimetre."""
    flat = p * [1, 1, 0]
    stray = np.stack([fbm(flat, 1.7, 3, 41), fbm(flat, 1.7, 3, 42)], 1)
    return np.stack([np.abs(p[:, 0]), p[:, 1]], 1) + 0.10 * stray


def relief(at):
    """The regions and the grooves at places from `back`, each from 0 to about 1."""
    lobes = sum(
        high * np.exp(-(((at[:, 0] - x) / wide) ** 2) - ((at[:, 1] - f) / long) ** 2)
        for (x, f), (wide, long), high in LOBES
    )
    return lobes, np.max([k * line(at, points, 0.11) for k, points in GROOVES], 0)


def top(u, v):
    """The shell from above. `v` runs from the brow to the back."""

    def brow(s):
        # The beak between the eyes bends down. The shell behind it does not.
        p = front(s, np.zeros_like(s))
        p[:, 2] = SIDE[0][2]
        return p

    p = _fill(
        u,
        v,
        brow,
        lambda s: _across(BACK, (2 * s - 1) * BACK[0][0]),
        lambda s: _side(SIDE, s, -1),
        lambda s: _side(SIDE, s, 1),
    )
    a, b = np.abs(2 * u - 1), np.abs(2 * v - 1)
    p[:, 2] += (front(u, np.zeros_like(u))[:, 2] - SIDE[0][2]) * (1 - v) ** 5
    p[:, 2] += 0.62 * (1 - a**2.2) * (1 - b**2.2)
    lobes, valleys = relief(back(p))
    p[:, 2] += (LOBE * lobes - VALLEY * valleys) * (1 - a**6) * (1 - b**6)
    return p


def side(u, v):
    """The wall from its left front corner, round the back, to its right front corner."""
    rim, foot = np.empty((len(u), 3)), np.empty((len(u), 3))
    part = np.clip(np.floor(u * 3), 0, 2)
    t = u * 3 - part
    for k, upper, lower in (
        (0, lambda t: _side(SIDE, t, 1), lambda t: _side(TUCK, t, 1)),
        (1, lambda t: _across(BACK, (1 - 2 * t) * BACK[0][0]), lambda t: _across(RUMP, (1 - 2 * t) * RUMP[0][0])),
        (2, lambda t: _side(SIDE, 1 - t, -1), lambda t: _side(TUCK, 1 - t, -1)),
    ):
        at = part == k
        if at.any():
            rim[at], foot[at] = upper(t[at]), lower(t[at])
    # The shell runs on over the edge, further towards the back. At the front the edge is a keel.
    p = _tuck(rim, foot, v, 0.05 + 0.15 * np.clip(6 * np.minimum(u, 1 - u), 0, 1))
    # Meet the front face exactly at both corners.
    for end in (0, 1):
        near = np.clip(1 - np.abs(u - end) / 0.05, 0, 1)[:, None] ** 2
        sign = [1 - 2 * end, 1, 1]
        corner = _tuck(np.array(SIDE[:1]) * sign, np.array(TUCK[:1]) * sign, v)
        p += near * (front(np.full_like(v, 1 - end), v) - corner)
    return p


def _tuck(rim, foot, v, swell=0.05):
    """The wall bellies out over the gills, then turns in under the body."""
    inward = (v**2.4)[:, None]
    p = rim + (foot - rim) * np.hstack([inward, inward, v[:, None]])
    out = rim[:, :2] / np.linalg.norm(rim[:, :2], axis=1, keepdims=True)
    p[:, :2] += out * (swell * np.sin(np.pi * np.minimum(v * 1.25, 1)) ** 0.8)[:, None]
    return p


def belly(u, v):
    p = _fill(
        u,
        v,
        lambda s: front(s, np.ones_like(s)),
        lambda s: _across(RUMP, (2 * s - 1) * RUMP[0][0]),
        lambda s: _side(TUCK, s, -1),
        lambda s: _side(TUCK, s, 1),
    )
    p[:, 2] -= 0.10 * np.sin(np.pi * u) * np.sin(np.pi * v)
    return p


# The plates over the mouth: where the upper one ends, lapped over the lower, and how wide they are down their length.
LAP = 0.30
MOUTH = ([0, 0.18, 0.55, 0.85, 1], [0.50, 0.62, 0.54, 0.32, 0.10])
# The part of the face they cover, by the rows of `front`.
MOUTH_ROWS = (0.505, 0.95)


def _round(t, wide):
    """A quarter round over the first `wide` of an edge, then level."""
    return np.sqrt(np.clip(1 - np.clip(1 - t / wide, 0, 1) ** 2, 0, 1))


def jaw(u, v):
    """The plates that close its mouth, on its left: a short one over a long one, down to the socket of the claw.

    Each is a real plate with a thick, rounded edge, and the long one tucks under the short one. The other side is
    this one's mirror, and the two meet down the middle.
    """
    x = 0.02 + spline(*MOUTH, v) * u
    top, bottom = MOUTH_ROWS
    p = front(0.5 + x / (2 * HALF), top + (bottom - top) * v)
    lower = smoothstep(LAP, LAP + 0.03, v)
    belly = 0.085 + 0.045 * np.sin(np.pi * np.clip((v - LAP) / (1 - LAP), 0, 1))
    swell = 0.15 + 0.05 * np.sin(np.pi * np.clip(v / LAP, 0, 1)) * np.sin(np.pi * u)
    proud = (swell * (1 - lower) + belly * lower) * _round(v, 0.07) * _round(1 - v, 0.12)
    p[:, 1] += proud * _round(u, 0.18) * _round(1 - u, 0.14) - 0.03
    return p


# --- The limbs -----------------------------------------------------------


def limb(length, broad, thin, *, middle=None, bow=0.0, caps=(0.10, 0.08), square=2.0):
    """A closed tube along its own x axis, broad along y and thin along z, which bows towards y.

    `broad` is half its width at even steps along it, or pairs of (place, half width). `middle` moves its centre.
    """

    def table(values):
        values = np.asarray(values, float)
        return (np.linspace(0, 1, len(values)), values) if values.ndim == 1 else (values[:, 0], values[:, 1])

    def shape(u, v):
        angle = 2 * np.pi * u
        c, s = np.cos(angle), np.sin(angle)
        # A square section keeps the flat faces of a leg flat.
        c, s = (np.sign(a) * np.abs(a) ** (2 / square) for a in (c, s))
        a, b = caps
        end = np.sqrt(
            np.clip(1 - np.clip(1 - v / a, 0, 1) ** 2, 0, 1) * np.clip(1 - np.clip(1 - (1 - v) / b, 0, 1) ** 2, 0, 1)
        )
        centre = bow * 4 * v * (1 - v) + (0 if middle is None else spline(*table(middle), v))
        return np.stack([length * v, centre + spline(*table(broad), v) * end * c, spline(*table(thin), v) * end * s], 1)

    return shape


# The second walking leg. The others are this one, scaled: see LEGS.
END = {"caps": (0.05, 0.04)}
# Each part starts as a narrow neck inside the last one, and ends in a lip that the next one turns under.
MERUS = limb(
    2.75,
    [(0, 0.22), (0.06, 0.30), (0.20, 0.385), (0.50, 0.415), (0.80, 0.36), (0.90, 0.315), (0.955, 0.325), (1, 0.27)],
    [(0, 0.18), (0.06, 0.22), (0.20, 0.255), (0.50, 0.265), (0.80, 0.235), (0.90, 0.205), (0.955, 0.215), (1, 0.18)],
    bow=0.05,
    square=2.4,
    **END,
)
CARPUS = limb(
    1.0,
    [(0, 0.17), (0.12, 0.23), (0.45, 0.275), (0.78, 0.265), (0.92, 0.285), (1, 0.25)],
    [(0, 0.14), (0.12, 0.18), (0.45, 0.205), (0.78, 0.195), (0.92, 0.21), (1, 0.185)],
    bow=0.06,
    caps=(0.12, 0.08),
    square=2.4,
)
PROPODUS = limb(
    1.9,
    [(0, 0.17), (0.07, 0.235), (0.30, 0.255), (0.60, 0.245), (0.87, 0.200), (0.95, 0.205), (1, 0.17)],
    [(0, 0.13), (0.07, 0.175), (0.30, 0.205), (0.60, 0.185), (0.87, 0.155), (0.95, 0.16), (1, 0.13)],
    bow=0.04,
    square=2.6,
    **END,
)
DACTYL = limb(
    1.6,
    [0.125, 0.150, 0.135, 0.105, 0.070, 0.012],
    [0.095, 0.110, 0.095, 0.075, 0.050, 0.010],
    bow=0.12,
    caps=(0.06, 0.02),
)
COXA = limb(0.75, [0.26, 0.29, 0.28, 0.24], [0.22, 0.25, 0.24, 0.20], caps=(0.25, 0.2))

# The big claw. Its upper edge drops where the finger that moves begins.
PALM_LENGTH = 3.7
_AT = np.array([0, 0.12, 0.45, 1.0, 1.5, 1.85, 2.03, 2.30, 2.85, 3.35, 3.7]) / PALM_LENGTH
_LOW = np.array([-0.46, -0.60, -0.76, -0.88, -0.92, -0.90, -0.87, -0.81, -0.64, -0.38, -0.16])
_HIGH = np.array([0.48, 0.68, 0.82, 0.88, 0.87, 0.82, 0.24, -0.04, -0.14, -0.13, -0.12])
_DEEP = np.array([0.30, 0.37, 0.44, 0.46, 0.43, 0.38, 0.33, 0.28, 0.22, 0.14, 0.03])
PALM = limb(
    PALM_LENGTH,
    np.stack([_AT, (_HIGH - _LOW) / 2], 1),
    np.stack([_AT, _DEEP], 1),
    middle=np.stack([_AT, (_HIGH + _LOW) / 2], 1),
    caps=(0.04, 0.015),
    square=1.9,
)
FINGER_LENGTH = 2.15
FINGER = limb(
    FINGER_LENGTH,
    [0.40, 0.40, 0.36, 0.30, 0.22, 0.12, 0.02],
    [0.32, 0.32, 0.29, 0.24, 0.17, 0.10, 0.02],
    bow=0.30,
    caps=(0.08, 0.02),
)
WRIST = limb(
    1.15,
    [(0, 0.34), (0.15, 0.50), (0.45, 0.61), (0.80, 0.60), (0.93, 0.62), (1, 0.52)],
    [(0, 0.32), (0.15, 0.44), (0.45, 0.53), (0.80, 0.51), (0.93, 0.53), (1, 0.44)],
    caps=(0.18, 0.22),
    square=2.2,
)
ARM = limb(1.75, [0.30, 0.38, 0.44, 0.47, 0.44], [0.24, 0.30, 0.33, 0.33, 0.31], caps=(0.12, 0.08), square=2.6)

# One tooth, as tall as it is wide.
TOOTH = limb(1.0, [0.75, 0.62, 0.40, 0.06], [0.75, 0.62, 0.40, 0.06], bow=0.12, caps=(0.001, 0.05))

EYE_LENGTH = 1.76
EYE = limb(
    EYE_LENGTH,
    [(0, 0.12), (0.12, 0.09), (0.30, 0.085), (0.42, 0.115), (0.55, 0.185), (0.70, 0.225), (0.86, 0.21), (1, 0.15)],
    [(0, 0.12), (0.12, 0.09), (0.30, 0.085), (0.42, 0.110), (0.55, 0.175), (0.70, 0.215), (0.86, 0.20), (1, 0.14)],
    bow=0.10,
    caps=(0.05, 0.14),
)

# --- How it stands -------------------------------------------------------

# The drawing's walking legs are stouter than the leg that was measured, by this much.
STOUT = 1.16
# Upper arm, wrist, foot blade and claw of each leg, front to back, and how stout it is against the second one.
LEGS = {
    "p2": ((2.35, 0.95, 1.95, 1.60), 0.86 * STOUT),
    "p3": ((2.75, 1.00, 2.30, 1.80), 1.00 * STOUT),
    "p4": ((2.70, 1.00, 2.30, 1.80), 1.00 * STOUT),
    "p5": ((2.05, 0.80, 1.90, 1.65), 0.76 * STOUT),
}
# The shell was measured first, and then found to ride this much higher above the ground.
RIDE = 0.9
# Hip, knee, ankle, claw and tip, as (out, forward, up). The tip stands on the ground.
STAND = {
    "p2": [(1.46, 0.28, 2.12), (3.10, 1.75, 3.00), (3.72, 2.48, 2.45), (4.05, 3.40, 0.80), (3.75, 4.15, -RIDE)],
    "p3": [(1.56, -0.25, 2.12), (3.72, 0.85, 3.55), (4.68, 1.00, 3.05), (5.48, 0.90, 0.95), (5.25, 0.45, -RIDE)],
    "p4": [(1.50, -0.80, 2.12), (3.87, -0.30, 3.55), (4.52, -0.85, 3.00), (5.20, -1.68, 0.95), (4.88, -2.52, -RIDE)],
    "p5": [(1.18, -1.28, 2.14), (3.12, -1.66, 2.95), (3.45, -2.30, 2.55), (3.50, -3.18, 0.85), (2.62, -4.02, -RIDE)],
}
# Shoulder, elbow, wrist and tip of each claw. Its own right one is the big one.
CLAWS = {
    "right": ([(1.02, 1.00, 2.15), (2.50, 1.90, 2.50), (3.18, 2.75, 2.20), (0.20, 3.65, -0.35)], 1.0, 1.0),
    "left": ([(1.02, 1.00, 2.15), (2.12, 1.92, 2.38), (2.35, 2.68, 1.95), (0.80, 3.55, -0.20)], 0.67, 0.56),
}
# Where each eye's stalk is rooted, in the inner end of its dish, and the way it stands.
EYES = ((0.50, 1.40, 3.58), (0.42, 0.40, 1.62))


def reach(points, lengths, rounds=40):
    """Move the joints as little as it takes to give every part its own length, with both ends held."""
    p = np.array(points, float)
    first, last = p[0].copy(), p[-1].copy()
    for _ in range(rounds):
        p[-1] = last
        for i in range(len(p) - 2, -1, -1):
            d = p[i] - p[i + 1]
            p[i] = p[i + 1] + d * lengths[i] / np.linalg.norm(d)
        p[0] = first
        for i in range(len(p) - 1):
            d = p[i + 1] - p[i]
            p[i + 1] = p[i] + d * lengths[i] / np.linalg.norm(d)
    return p


def frame(a, b, up):
    """Along the part, then its broad side as near `up` as it can be, then its thin side."""
    x = (b - a) / np.linalg.norm(b - a)
    y = up - x * (up @ x)
    y /= np.linalg.norm(y)
    return np.stack([x, y, np.cross(x, y)])
