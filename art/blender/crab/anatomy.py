"""The shape of a ghost crab, four centimetres across the shell.

`X` runs to the crab's left, `f` forward from the middle of its shell, and `z` up from the ground. Widths and
joints were measured from the drawing, seen from above and from the front. Lengths are in centimetres.
"""

import numpy as np
from curves import spline

HALF = 1.80  # Half the front edge, from the middle to the point outside the eye.

# --- The shell -----------------------------------------------------------

# The front face: its columns run from the middle out, and its rows from the brow down to the breastplate.
COLUMN = [0, 0.20, 0.34, 0.46, 0.80, 1.2, 1.5, 1.7, HALF]
ROW = [0, 0.12, 0.30, 0.42, 0.50, 0.70, 0.86, 1]
FORWARD = [
    [1.80, 1.80, 1.73, 1.56, 1.59, 1.62, 1.55, 1.42, 1.32],  # the brow
    [1.66, 1.65, 1.52, 1.16, 1.02, 1.06, 1.16, 1.27, 1.25],  # the roof of the eye's hollow
    [1.50, 1.50, 1.38, 1.05, 0.92, 0.96, 1.10, 1.24, 1.23],  # its floor
    [1.50, 1.51, 1.47, 1.45, 1.53, 1.54, 1.45, 1.31, 1.22],  # the rim below it
    [1.53, 1.54, 1.50, 1.47, 1.52, 1.51, 1.42, 1.27, 1.16],
    [1.50, 1.50, 1.48, 1.45, 1.42, 1.35, 1.23, 1.10, 1.00],
    [1.36, 1.36, 1.34, 1.31, 1.25, 1.12, 0.98, 0.84, 0.76],
    [0.95, 0.95, 0.95, 0.94, 0.90, 0.82, 0.70, 0.60, 0.55],
]
HEIGHT = [
    [3.66, 3.70, 3.82, 3.94, 4.01, 3.98, 4.00, 4.09, 4.17],
    [3.50, 3.53, 3.68, 3.86, 3.93, 3.90, 3.92, 4.02, 4.07],
    [3.33, 3.34, 3.38, 3.46, 3.40, 3.42, 3.60, 3.88, 3.94],
    [3.23, 3.23, 3.28, 3.38, 3.30, 3.30, 3.50, 3.78, 3.86],
    [3.09, 3.09, 3.11, 3.16, 3.14, 3.16, 3.30, 3.48, 3.54],
    [2.50, 2.50, 2.50, 2.51, 2.53, 2.58, 2.66, 2.73, 2.75],
    [2.02, 2.02, 2.02, 2.02, 2.04, 2.09, 2.16, 2.26, 2.31],
    [1.70, 1.70, 1.70, 1.70, 1.72, 1.77, 1.84, 1.91, 1.93],
]
NARROW = [1, 1, 1, 1, 1, 0.98, 0.87, 0.76]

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
        columns = spline(COLUMN, np.transpose(table), np.abs(x))  # (N, rows)
        out[:, k] = _rows(columns, v)
    out[:, 0] = x * spline(ROW, NARROW, v)
    return out


def _rows(columns, v):
    """Each point has a column of its own. Read it at that point's `v`."""
    out = np.empty(len(v))
    for value in np.unique(v):
        at = v == value
        out[at] = spline(ROW, columns[at].T, np.array([value]))[0]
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
    # The stomach and the gills swell under the shell, with a waist between them.
    x, f = np.abs(p[:, 0]), p[:, 1]
    swell = lambda cx, cf, rx, rf: np.exp(-(((x - cx) / rx) ** 2) - ((f - cf) / rf) ** 2)
    lift = 0.055 * swell(0, 0.65, 0.75, 0.6) + 0.06 * swell(1.15, -0.45, 0.6, 0.8) + 0.03 * swell(0, -0.75, 0.4, 0.4)
    p[:, 2] += (lift - 0.045 * swell(0.62, -0.15, 0.16, 0.6)) * (1 - a**6) * (1 - b**6)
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


def jaw(u, v):
    """One of the two plates that close its mouth, on its left. The other is its mirror."""
    x = 0.012 + (0.56 - 0.13 * v**2) * u
    p = front(0.5 + x / (2 * HALF), 0.455 + 0.40 * v)
    dome = (1 - np.abs(2 * u - 1) ** 4) * (1 - np.abs(2 * v - 1) ** 6)
    p[:, 1] += 0.105 * dome - 0.03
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

# Upper arm, wrist, foot blade and claw of each leg, front to back, against the second one.
LEGS = {
    "p2": ((2.35, 0.95, 1.95, 1.60), 0.86),
    "p3": ((2.75, 1.00, 2.30, 1.80), 1.00),
    "p4": ((2.70, 1.00, 2.30, 1.80), 1.00),
    "p5": ((2.05, 0.80, 1.90, 1.65), 0.76),
}
# The shell was measured first, and then found to ride this much higher above the ground.
RIDE = 0.6
# Hip, knee, ankle, claw and tip, as (out, forward, up). The tip stands on the ground.
STAND = {
    "p2": [(1.46, 0.28, 2.12), (3.24, 1.38, 3.02), (3.95, 2.03, 2.52), (4.35, 2.85, 0.90), (4.02, 3.52, -RIDE)],
    "p3": [(1.56, -0.25, 2.12), (3.72, 0.70, 3.65), (4.68, 0.75, 3.15), (5.50, 0.55, 1.05), (5.25, 0.00, -RIDE)],
    "p4": [(1.50, -0.80, 2.12), (3.87, -0.30, 3.65), (4.52, -0.85, 3.10), (5.20, -1.68, 1.05), (4.88, -2.52, -RIDE)],
    "p5": [(1.18, -1.28, 2.14), (3.12, -1.66, 3.05), (3.45, -2.30, 2.65), (3.50, -3.18, 0.95), (2.62, -4.02, -RIDE)],
}
# Shoulder, elbow, wrist and tip of each claw. Its own right one is the big one.
CLAWS = {
    "right": ([(1.02, 1.00, 2.15), (2.50, 1.90, 2.62), (3.18, 2.75, 2.42), (0.20, 3.65, 0.10)], 1.0, 1.0),
    "left": ([(1.02, 1.00, 2.15), (2.12, 1.92, 2.48), (2.35, 2.68, 2.12), (0.80, 3.55, 0.15)], 0.67, 0.56),
}
EYES = ((0.41, 1.44, 3.56), (0.48, 0.22, 1.66))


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
