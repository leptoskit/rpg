"""A cotton wrap: one long cloth taken round the waist, rolled and knotted.

The cloth is built round a body it is given, and closes itself inside, so a
camera under the hem sees cloth and nothing else. The body beneath is never
modelled: `human` faces between waist and hem are thrown away.

`v` runs down the cloth in metres and `u` along it, which is also its texture
space, so stripes are straight on the cloth and bend with its folds.
"""

from dataclasses import dataclass

import numpy as np
from kit import smoothstep


@dataclass
class Sheet:
    """A grid of points (rows, columns, 3) with cloth coordinates (…, 2)."""

    name: str
    points: np.ndarray
    cloth: np.ndarray
    closed: bool = False

    def faces(self):
        rows, columns = self.points.shape[:2]
        i, j = np.meshgrid(np.arange(columns - 1), np.arange(rows - 1))
        a = (j * columns + i).ravel()
        return np.stack([a, a + columns, a + columns + 1, a + 1], 1)


def girth(body, heights, angles, center):
    """How far the body reaches from `center` in each direction at each height."""
    directions = np.stack([np.sin(angles), np.cos(angles)], 1)
    out = np.empty((len(heights), len(angles)))
    for row, y in enumerate(heights):
        near = np.abs(body[:, 1] - y) < 0.022
        out[row] = ((body[near][:, [0, 2]] - center) @ directions.T).max(0)
    # Cloth bridges hollows and never follows a bump exactly.
    for _ in range(3):
        out = (np.roll(out, 1, 1) + 2 * out + np.roll(out, -1, 1)) / 4
        out[1:-1] = (out[:-2] + 2 * out[1:-1] + out[2:]) / 4
    return out


def drape(body, waist, hem, knot_angle=0.62, columns=52, rows=11, seed=3):
    """The wrap for a body standing at rest, and how far once round it is.

    Angles run from the front to his left.
    """
    rng = np.random.default_rng(seed)
    band = body[np.abs(body[:, 1] - waist) < 0.03]
    center = (band[:, [0, 2]].max(0) + band[:, [0, 2]].min(0)) / 2
    overlap = 0.42
    turn = 2 * np.pi + overlap
    s = np.linspace(0, 1, columns + 1)
    s = s - 0.35 * np.sin(2 * np.pi * s) / (2 * np.pi)  # both ends lie near the knot, where the folds are
    # The free edge falls from the knot and swings a little forward.
    angles = knot_angle - overlap * 0.55 + turn * s

    down = np.linspace(0, 1, rows)
    heights = waist + (hem - waist) * down
    reach = girth(body, heights, angles, center)
    # Once past the widest point the cloth hangs: it may not tuck back in under it.
    hang = np.maximum.accumulate(reach, axis=0)
    reach = reach + (hang - reach) * 0.70

    # Folds gather at the knot, die at the waist and open towards the hem.
    from_knot = np.angle(np.exp(1j * (angles - knot_angle)))
    folds = np.zeros((rows, columns + 1))
    for count, size in ((6, 0.0040), (11, 0.0034), (17, 0.0016)):
        phase = rng.uniform(0, 2 * np.pi)
        lean = 0.9 * np.exp(-np.abs(from_knot)) * np.sign(from_knot)
        folds += size * np.sin(count * angles + phase + lean * 3 * down[:, None])
    folds *= (0.15 + 0.85 * down[:, None] ** 0.8)
    gather = 0.0065 * np.exp(-((from_knot / 0.6) ** 2)) * np.sin(from_knot * 17) * np.exp(-1.3 * down[:, None])
    ease = 0.006 + 0.003 * down[:, None]
    lap = 0.007 * smoothstep(1 - overlap * 1.4 / turn, 1 - overlap * 0.6 / turn, s)
    radius = reach + ease + folds + gather + lap

    # The hem is not level: the loose corner dips, the far side rides up.
    dip = 0.030 * smoothstep(0.86, 1.0, s) - 0.012 * np.exp(-(((s - 0.45) / 0.2) ** 2)) + 0.004 * np.sin(5 * angles + 1)
    y = heights[:, None] - dip * down[:, None] ** 1.6
    along = np.concatenate([[0], np.cumsum(np.hypot(*(np.diff(radius[rows // 2] * f(angles)) for f in (np.sin, np.cos))))])

    once = np.interp([knot_angle, knot_angle + 2 * np.pi], angles, along)
    along = along - once[1]
    round_ = once[1] - once[0]

    def ring(r, y, v):
        points = np.stack([center[0] + r * np.sin(angles), np.broadcast_to(y, r.shape), center[1] + r * np.cos(angles)], -1)
        return points, np.stack([along, np.broadcast_to(v, r.shape)], -1)

    # The top is rolled outward into a band.
    top = radius[0]
    roll = 1 + 0.35 * np.sin(3 * angles + 0.7) * 0.4
    tall = 0.030 + 0.004 * np.sin(2 * angles + 1)
    profile = [
        (top - 0.012, waist - 0.022, -0.115),
        (top - 0.004, waist + 0.004, -0.085),
        (top + 0.004 * roll, waist + 0.009, -0.075),
        (top + 0.012 * roll, waist - 0.001, -0.062),
        (top + 0.0135 * roll, waist - tall * 0.55, -0.044),
        (top + 0.010 * roll, waist - tall, -0.028),
        (top + 0.002, waist - tall - 0.001, -0.022),
    ]
    rings = [ring(*p) for p in profile]
    start = 1 + int(np.argmax(heights[1:] < waist - 0.040))
    length = np.concatenate([[0], np.cumsum(np.full(rows - 1, (waist - hem) / (rows - 1)))])
    rings += [ring(radius[k], y[k], length[k] + dip * down[k] ** 1.6) for k in range(start, rows)]
    outer = Sheet("outer", np.stack([p for p, _ in rings]), np.stack([c for _, c in rings]))

    # Inside: a turned hem, a few centimetres of lining, then a floor of cloth.
    last = radius[-1]
    low, low_v = y[-1], length[-1] + dip
    lining = [ring(last - 0.0035, low - 0.0005, low_v + 0.004)]
    for up in (0.035, 0.075):
        k = int(np.argmin(np.abs(heights - (hem + up))))
        lining.append(ring(radius[k] - 0.006 - 0.05 * up, low + up, low_v + 0.004 + up))
    for shrink, up in ((0.72, 0.100), (0.36, 0.110), (0.02, 0.112)):
        points, cloth = ring((last - 0.01) * shrink, np.full_like(last, hem + up), low_v + up + (1 - shrink) * 0.08)
        lining.append((points, cloth))
    lining.reverse()
    inner = Sheet("inner", np.stack([p for p, _ in lining])[::-1], np.stack([c for _, c in lining])[::-1])

    knot_row = radius[0]
    k = int(np.argmin(np.abs(from_knot)))
    out = np.array([np.sin(knot_angle), 0, np.cos(knot_angle)])
    side = np.array([np.cos(knot_angle), 0, -np.sin(knot_angle)])
    anchor = np.array([center[0], waist - 0.012, center[1]]) + out * (knot_row[k] + 0.016)
    return [outer, inner] + knot(anchor, out, side), round_


def tube(path, wide, thick, up, columns=8):
    """A flattened loop of cloth swept along a path."""
    path = np.asarray(path, dtype=float)
    along = np.gradient(path, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    across = np.cross(along, up)
    across /= np.linalg.norm(across, axis=1, keepdims=True)
    face = np.cross(across, along)
    a = np.linspace(0, 2 * np.pi, columns + 1)
    ring = np.stack([np.cos(a), np.sign(np.sin(a)) * np.abs(np.sin(a)) ** 0.8], 1)
    wide, thick = np.broadcast_to(wide, len(path)), np.broadcast_to(thick, len(path))
    points = path[:, None] + (ring[None, :, :1] * wide[:, None, None]) * across[:, None] + (
        ring[None, :, 1:] * thick[:, None, None]) * face[:, None]
    run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    cloth = np.stack(np.broadcast_arrays(run[:, None], 0.10 + 0.5 * np.abs(np.linspace(-1, 1, columns + 1)) * wide[:, None] * 2), -1)
    return points, cloth


def knot(anchor, out, side):
    """A half knot with two ends of different lengths."""
    up = np.array([0.0, 1.0, 0.0])

    def at(s, y, o):
        return anchor + side * s + up * y + out * o

    lump = [at(-0.030, 0.004, -0.010), at(-0.020, 0.010, 0.000), at(-0.007, 0.012, 0.008), at(0.007, 0.004, 0.011),
            at(0.018, -0.008, 0.005), at(0.026, -0.016, -0.008)]
    wrapped = [at(0.004, 0.026, -0.010), at(0.006, 0.020, 0.006), at(0.003, 0.006, 0.0165), at(-0.002, -0.010, 0.014),
               at(-0.005, -0.022, 0.002)]
    long_end = [at(0.006, -0.010, 0.004), at(0.012, -0.030, 0.009), at(0.018, -0.062, 0.012), at(0.022, -0.100, 0.013),
                at(0.021, -0.138, 0.015), at(0.018, -0.168, 0.018)]
    short_end = [at(-0.006, -0.010, 0.004), at(-0.018, -0.028, 0.008), at(-0.030, -0.054, 0.010), at(-0.038, -0.084, 0.013),
                 at(-0.041, -0.108, 0.017)]
    parts = [
        ("knot", lump, [0.010, 0.014, 0.0165, 0.016, 0.013, 0.009], [0.006, 0.010, 0.012, 0.012, 0.009, 0.005], up),
        ("knot", wrapped, [0.008, 0.010, 0.011, 0.010, 0.007], [0.004, 0.006, 0.006, 0.006, 0.004], side),
        ("long", long_end, [0.009, 0.013, 0.019, 0.024, 0.028, 0.030], [0.006, 0.006, 0.005, 0.004, 0.0035, 0.002], -out),
        ("short", short_end, [0.008, 0.012, 0.017, 0.021, 0.024], [0.006, 0.006, 0.005, 0.004, 0.002], -out),
    ]
    return [Sheet(name, *tube(path, wide, thick, facing)) for name, path, wide, thick, facing in parts]
