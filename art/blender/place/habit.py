"""How a tree puts on wood: bent centre lines, girth shed at each fork, swellings and scars."""

import math

import numpy as np
from kit import smoothstep

from .geometry import unit
from .limbs import Branch, Detail, Side, normal

UP = np.array([0.0, 0.0, 1.0])
PIPE = 2.35  # A fork's limbs together carry the wood of the stem below it, at this power of the radius.
DETAIL = (
    Detail(least=0.15),
    Detail(row=3.6, least=0.17, blend=2, crotch=4, thinnest=4, facet=0.10),
    Detail(row=6, least=0.34, blend=1, crotch=2, thinnest=4, facet=0.17),
    Detail(row=9, least=0.60, blend=1, crotch=2, thinnest=4, facet=0.26),
)


def spline(points, step):
    """A centripetal curve through every point, resampled evenly."""
    p = np.asarray(points, float)
    p = np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        t1 = np.linalg.norm(b - a) ** 0.5
        t2 = t1 + np.linalg.norm(c - b) ** 0.5
        t3 = t2 + np.linalg.norm(d - c) ** 0.5
        t = np.linspace(t1, t2, 24, endpoint=False)[:, None]
        l = (a * (t1 - t) + b * t) / t1
        m = (b * (t2 - t) + c * (t - t1)) / (t2 - t1)
        r = (c * (t3 - t) + d * (t - t2)) / (t3 - t2)
        l, r = (l * (t2 - t) + m * t) / t2, (m * (t3 - t) + r * (t - t1)) / (t3 - t1)
        out.append((l * (t2 - t) + r * (t - t1)) / (t2 - t1))
    out = np.vstack([*out, p[-2:-1]])
    along = np.r_[0, np.cumsum(np.linalg.norm(np.diff(out, axis=0), axis=1))]
    s = np.linspace(0, along[-1], max(3, round(along[-1] / step) + 1))
    return np.column_stack([np.interp(s, along, out[:, k]) for k in range(3)])


def girth(branch, base, tip):
    """Wood above a side shoot is thinner by what that shoot feeds."""
    s, e = branch.along, PIPE
    shed = np.zeros(len(s))
    for kid in branch.kids:
        if kid.branch.end != "tip":
            continue
        w = kid.branch.width(0)
        shed += w**e * smoothstep(kid.at - 0.6 * w, kid.at + 1.6 * w, s)
    rest = base**e - tip**e - shed[-1]
    if rest < 0:
        shed *= (base**e - tip**e) / shed[-1]
        rest = 0
    branch.radius = np.maximum(tip, (base**e - shed - rest * s / s[-1]).clip(0) ** (1 / e))


def nearest(branch, point):
    i = int(np.argmin(np.linalg.norm(branch.path - point, axis=1)))
    return branch.along[i]


def scars(branch, places, tint):
    """Old wounds: the bark has closed over a branch that was shed or cut."""
    for s, angle, width, length, end in places:
        d = branch.direction(s)
        side = normal(np.cross(d, UP if abs(d[2]) < 0.8 else unit(0.3)))
        out = math.cos(angle) * side + math.sin(angle) * np.cross(d, side)
        start = branch.at(s)
        reach = branch.width(s) + length
        away = normal(out + d * (0.10 if end == "scar" else 0.55))
        path = start + np.linspace(0, reach, 5)[:, None] * away
        if end == "broken":
            path += np.linspace(0, 1, 5)[:, None] ** 2 * UP * length * 0.22
        branch.kids.append(Side(s, Branch(path, width * np.linspace(1, 0.86, 5), end=end, tint=tint)))


def lumps(p):
    """Slow swellings. A limb is never quite round."""
    x, y, z = np.asarray(p).T
    broad = np.sin(5.1 * z + 3.2 * x + 1.7) * np.sin(7.3 * x - 5.7 * y + 0.6)
    fine = np.sin(9.7 * z - 6.1 * y + 0.4) * np.sin(13.3 * y + 11.1 * x)
    return 0.095 * broad + 0.065 * fine
