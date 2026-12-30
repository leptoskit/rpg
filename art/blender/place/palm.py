"""Split leaf courses, weaving, poles and lashings."""

import math

import numpy as np
from kit import srgb

from . import blades
from .geometry import Batch, unit

UP = np.array([0.0, 0.0, 1.0])


def pole(batch, start, end, r, rng, level, tint=(0.87, 0.78, 0.64), *, peeled=False):
    a, b = np.array(start), np.array(end)
    length = np.linalg.norm(b - a)
    count = max(5, int(length * 14 / (1 + level)))
    t = np.linspace(0, 1, count)
    middle = np.sin(t * np.pi)
    p = a + (b - a) * t[:, None] + np.outer(middle, rng.uniform(-0.022, 0.022, 3))
    p += np.outer(np.sin(3.5 * np.pi * t), rng.uniform(-0.008, 0.008, 3))
    radii = r * (1.07 - 0.17 * t + 0.039 * np.sin(t * 19) + rng.normal(0, 0.009 if peeled else 0.024, count))
    c = np.array(tint) * rng.uniform(0.78, 1.12)
    stain = np.clip((p[:, 2] - p[0, 2]) / 0.21, 0, 1) if b[2] > a[2] + 0.5 else t * 0 + 1
    sides = max(6, round(240 * r / (1 + level)))
    if peeled and b[2] > a[2] + 1:
        sides = max(sides, 22 // (1 + level))
    batch.tube(
        p,
        radii,
        c * (0.125 + 0.875 * stain[:, None, None]) * (1 + 1.12 * np.exp(-(((p[:, 2:3, None] - 1.07) / 0.21) ** 2))),
        sides,
        1.45,
        rough=0.009 if peeled else 0.043,
    )
    if level == 0 and length > 1.3 and r > 0.04:
        for i in rng.integers(2, count - 2, 3):
            angle = rng.uniform(0, 6.28)
            q = unit(angle) * r
            root = p[i] + q * 0.8
            batch.tube(
                [root, root + q * 0.33 + [0, 0, 0.018], root + q * 0.48 + [0, 0, 0.032]],
                [r * 0.42, r * 0.32, r * 0.19],
                c * 0.74,
                9,
                1.8,
                rough=0.1,
            )


def cable(batch, path, r, level, tint=(0.52, 0.35, 0.16)):
    p = np.asarray(path)
    if level:
        batch.tube(p, r, tint, 5)
        return
    axis = np.gradient(p, axis=0)
    axis /= np.linalg.norm(axis, axis=1, keepdims=True).clip(0.0001)
    # Choose a stable frame for a horizontal wrap or a suspended line.
    ref = [0, 0, 1] if abs(axis[:, 2]).max() < 0.94 else [1, 0, 0]
    u = np.cross(axis, ref)
    u /= np.linalg.norm(u, axis=1, keepdims=True).clip(0.0001)
    v = np.cross(axis, u)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    for strand in range(3):
        a = (s * 2 * np.pi / (r * 5.2) + strand * 2 * np.pi / 3)[:, None]
        line = p + r * 0.49 * (u * np.cos(a) + v * np.sin(a))
        batch.tube(line, r * 0.59, np.array(tint) * (0.88 + 0.095 * strand), 5)


def wrap(batch, at, r, level, turns=4, cord=0.010, skew=0.016):
    t = np.linspace(0, turns * 2 * np.pi, turns * (45 if not level else 13) + 1)
    p = np.column_stack(
        [(r + cord) * np.cos(t), (r + cord) * np.sin(t), (t / np.pi - turns) * cord + skew * np.cos(t + 0.5)]
    )
    cable(batch, p + at, cord, level)
    t = np.linspace(0, 2 * np.pi, 40 if not level else 13)
    cable(
        batch,
        np.column_stack([(r + cord * 2.45) * np.cos(t), (r + cord * 2.45) * np.sin(t), -r * 0.61 * np.cos(t)]) + at,
        cord,
        level,
    )


def split_tip(batch, points, colour, uv, seed):
    """Split the last handspan along the fold, keeping the original triangle count."""
    rng = np.random.default_rng(seed)
    root = len(points) - 3
    batch.grid(points[: root + 1], colour[: root + 1], uv[: root + 1])
    for half, sign in ((slice(0, 2), -1), (slice(1, 3), 1)):
        strip = points[root:, half].copy()
        # The halves shear apart, twist and usually break at different lengths.
        bend = rng.uniform(-0.035, 0.043)
        tip = rng.uniform(-0.061, 0.056)
        for i, f in enumerate((0.0, 0.37, 1.0)):
            strip[i] += [sign * f * 0.009, tip * f, bend * f * f]
            mid = strip[i].mean(axis=0)
            strip[i] = mid + (strip[i] - mid) * (1 - 0.93 * f)
        batch.grid(strip, colour[root:, half], uv[root:, half])


def folded_end(verge, rng, level, t, side, base, *, samples=6):
    """Fold one split end over a batten running along local X."""
    x, y, z = base
    # Stagger the tied ends as well as the loose tips.
    stagger = 0.083 * math.sin(103 * t + side) + 0.031 * math.sin(741 * t)
    z += stagger
    tip = rng.uniform(0.15, 0.395) + 0.61 * stagger
    width = rng.uniform(0.009, 0.024) * (level + 1)
    rows = []
    for q in np.linspace(0, 1, samples):
        p = np.array([x + side * tip * 0.45 * q, y - 0.153 * q, z - tip * (0.49 * q + 0.71 * q * q)])
        taper = 1 - 0.94 * q**3
        roll = q * math.sin(761 * t) * 1.25
        v = np.array([width * math.cos(roll), width * math.sin(roll), 0.007]) * taper
        p += [0.022 * math.sin(t * 487) * q**2, 0, 0.039 * math.cos(t * 314) * q**3]
        rows.append([p - v, p - np.array([0, 0.008, 0.003]) * taper, p + v])
    tint = srgb(rng.choice(["967248", "ad8859", "765432", "cda36c", "644326"])) * rng.uniform(0.72, 1.24)
    if level == 0:
        # Curl the cut ends over the top batten. A few of the
        # fibres peel a little way clear of the main strip.
        rows.insert(0, np.array(rows[0]) + [-side * 0.032, 0.083, -0.037])
        if math.sin(t * 197) > 0:
            thread = np.array(rows[2:])[:, :2]
            u = np.linspace(0, 1, len(thread))[:, None]
            thread[:, 1] = thread[:, 0] * 0.87 + thread[:, 1] * 0.13
            thread += (u**2 * [0.028 * math.sin(t * 529), -0.018, -0.074])[:, None]
            verge.grid(thread, tint * 0.81, blades.straw_uv(thread, int(t * 93)))
    verge.grid(rows, tint * np.linspace(0.48, 1.1, len(rows))[:, None, None], blades.straw_uv(rows, int(t * 741)))


def mat_of_leaves(rng, level, variant, *, count=None, overlap=30, tints=None):
    leaves = Batch()
    if count is None:
        count = [18, 11, 5, 2][level]
    for i in range(count):
        x = 0.32 * ((i + rng.uniform(-0.34, 0.34)) / count - 0.5)
        width = rng.uniform(0.016, 0.025) * overlap / count
        length = rng.uniform(0.35, 0.49)
        split = rng.uniform(-0.014, 0.014)
        fall = rng.uniform(0.016, 0.058)
        roll = rng.uniform(-0.23, 0.23)
        t = np.linspace(0, 1, [5, 4, 3, 2][level])
        colours = ["a57d4e", "bc8749", "80572f", "d6a865", "bc9465", "744e30"]
        tint = srgb(rng.choice(colours)) * rng.uniform(0.74, 1.1)
        if tints is not None:
            tint *= tints[i]
        v = np.array([-1, 0, 1] if level < 2 else [-1, 1])
        tt, vv = np.meshgrid(t, v, indexing="ij")
        half = width * (1 - rng.uniform(0.05, 0.83) * tt**6)
        p = np.stack(
            [
                x + split * tt**2 + vv * half + np.sin(tt * 5 + i) * 0.003,
                tt * length + vv * rng.uniform(-0.023, 0.023) * tt**4,
                0.002 * np.sin(7 * tt + i)
                - fall * tt**4
                + roll * vv * half
                + (1 - abs(vv)) * 0.0032
                + rng.uniform(-0.008, 0.008),
            ],
            -1,
        )
        # Retain the Landing seed sequence after switching to fixed UVs.
        rng.random(2)
        uv = np.empty((*tt.shape, 2))
        uv[..., 0] = ((variant + i) % 16 + 0.5 + 0.456 * vv) / 32
        uv[..., 1] = 0.012 + 0.976 * tt
        p[:, :, 2] += half * vv * tt**2 * math.sin(2.81 * i + variant) * 0.94
        colour = tint * (0.76 + 0.24 * tt[..., None]) * (1 + 0.12 * vv[..., None])
        if level < 2 and (i + variant) % 4:
            split_tip(leaves, p, colour, uv, 8820 + variant * 32 + i)
        else:
            p[-1] = p[-1].mean(axis=0) + 0.12 * (p[-1] - p[-1].mean(axis=0))
            leaves.grid(p, colour, uv)
    return leaves


def basket(b, at, radius, height, level, rng):
    count = [30, 22, 16, 12][level]

    def point(angle, t, delta):
        radial = radius * (0.87 + 0.132 * math.sin(math.pi * 0.79 * t) + 0.023 * math.sin(angle * 3))
        return at + unit(angle) * (radial + delta) + UP * (height * t + 0.007 * math.sin(angle * 2))

    for a in np.arange(count) * 2 * math.pi / count:
        b.tube([point(a, t, 0) for t in (0, 0.32, 0.69, 1)], 0.007, [1.23, 0.91, 0.59], 4)
    rows = max(5, int(height / (0.014 + level * 0.008)))
    for j, t in enumerate(np.linspace(0, 1, rows)):
        first = len(b.uv)
        p = [point(i * 2 * math.pi / count, t, (-1) ** (i + j) * 0.006) for i in range(count + 1)]
        b.tube(
            p,
            (0.012 if j in (0, rows - 1) else 0.0069) + level * 0.002,
            np.array([1.62, 1.08, 0.63]) * rng.uniform(0.68, 1.47),
            5 if level == 0 else 3,
        )
        if b.weld:
            # Each course comes from a different length of cane.
            b.uv[first:] = np.asarray(b.uv[first:]) + [(0.317 * j) % 1, (0.577 * j) % 1]
    b.tube([at, at + UP * 0.016], radius * 0.90, [0.57, 0.44, 0.33], count)
