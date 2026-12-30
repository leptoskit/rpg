"""A west door beside the picture, and the cook house across the path."""

import courses
import numpy as np
from belongings import stool
from hall import dais
from kit import noise
from place import blades
from place.geometry import Batch
from place.palm import pole
from survey import AT, WEST

MAIN = (WEST, 74, 111.0, 123.0)


def panel(b, xy, z, normal, uv=None):
    p = np.empty((len(z), len(xy), 3))
    p[:, :, :2] = xy
    p[:, :, 2] = z[:, None]
    n = np.broadcast_to(normal, xy.shape)
    grain = noise(p.reshape(-1, 3), 1.86, 321).reshape(p.shape[:2])
    depth = 0.094 * np.exp(-(((z - 0.15) / 0.21) ** 2))
    p[:, :, :2] += (0.018 * grain + depth[:, None])[:, :, None] * n
    if uv is None:
        u = np.r_[0, np.linalg.norm(np.diff(xy, axis=0), axis=1).cumsum()]
        # The unpainted four metres supply plaster for the reverse and side walls.
        u = 1 - np.abs((u / 4 + 1) % 2 - 1)
        v = 0.46 - np.abs((z - 0.15) / 4 - 0.41)
        uv = np.stack(np.meshgrid(u.clip(0.002, 0.998), v.clip(0.002, 0.498)), axis=-1)
    tint = np.array([0.88, 0.84, 0.79]) * (1 + 0.083 * grain)[:, :, None]
    b.grid(p, tint, uv)


def west(wall, picture, patch, level):
    # Split the wall once. No overlapping faces. The print area has its own one-metre UVs.
    n = [16, 12, 8, 4][level]
    for start, end in [(-1.84, 0), (0, 2.5), (2.5, 3.5), (3.5, 4), (4, 8)]:
        u = np.linspace(start, end, round((end - start) * n) + 1)
        xy = np.column_stack((np.full(len(u), WEST), 121 - u))
        for low, high in [(0.15, 0.4), (0.4, 1.4), (1.4, 2.15)]:
            z = np.linspace(low, high, round((high - low) * n) + 1)
            if start == 2.5 and low == 0.4:
                panel(patch, xy, z, [-1, 0], np.stack(np.meshgrid(u - 2.5, z - 0.4), axis=-1))
            else:
                row = 2 if start >= 4 else 0
                uv = np.stack(
                    np.meshgrid(
                        np.abs(u - 2 * row).clip(0.005, 3.995) / 4, (z - 0.15).clip(0.005, 1.995) / 4 + row / 4
                    ),
                    axis=-1,
                )
                panel(picture, xy, z, [-1, 0], uv)
        # Continue the bare left end around the corner and into the eave.
        z = np.linspace(2.15, 2.84, n)
        crown = np.stack(np.meshgrid(np.abs(u).clip(0.005, 3.995) / 4, (4.15 - z).clip(0.005, 1.995) / 4), axis=-1)
        panel(wall, xy, z, [-1, 0], crown if start < 4 else None)


def shell(wall, floor, frame, straw, level, main):
    bounds = MAIN if main else (63.6, 73, 104.1, 106.8)
    x0, x1, y0, y1 = bounds
    start = x0 - (1.05 if main else 0)
    dais(
        floor,
        level if main else min(3, level + 1),
        [(start + x1) / 2, (y0 + y1) / 2],
        [(x1 - start) / 2 + 0.24, (y1 - y0) / 2 + 0.22],
        0.19,
        0.15,
    )
    h = 2.84 if main else 2.98
    rng = np.random.default_rng(764 + main)

    def run(a, b, base=0.15):
        axis = np.subtract(b, a)
        length = np.linalg.norm(axis)
        normal = np.array([axis[1], -axis[0]]) / length
        xy = np.linspace(a, b, max(3, round(length * [11, 7, 4, 2][level])))
        panel(wall, xy, np.linspace(base, h, [28, 17, 11, 7][level]), normal)

    r = 0.16
    for j, (x, y) in enumerate([(x0 + r, y0 + r), (x1 - r, y0 + r), (x1 - r, y1 - r), (x0 + r, y1 - r)]):
        theta = np.linspace(j + 2, j + 3, 8 - level) * np.pi / 2
        normal = np.stack((np.cos(theta), np.sin(theta)), axis=-1)
        panel(wall, [x, y] + r * normal, np.linspace(0.15, h, [28, 17, 11, 7][level]), normal)
    run((x0 + r, y0), (x1 - r, y0))
    run((x1, y0 + r), (x1, y1 - r))

    def post(a, b, d):
        pole(frame, a, b, d, rng, level)

    if main:
        run((x1 - r, y1), (x0 + r, y1))
        # Clay return under the high ridge, north of the open yard.
        run((x1, 119), (82, 119))
        run((82, 119), (82, y1))
        run((82, y1), (x1, y1))
        dais(floor, min(3, level + 2), [78, 121], [4.14, 2.21], 0.19, 0.14)
        run((x0, 111.98), (x0, y0 + r))
        run((x0, 113), (x0, 111.98), 2.21)
        # The jamb turns into the doorway. Its foot, face and return share
        # the same flare, including where the plaster meets the step.
        for y, sign in [(111.98, 1), (113, -1)]:
            z = np.linspace(0.12, 2.22, 22 - level * 4)
            q = np.linspace(0, 1, 9 - level)
            turn = np.minimum(q * 2, 1) * np.pi / 2
            profile = np.column_stack(
                (0.07 * (1 - np.cos(turn)) + np.maximum(0, q - 0.5) * 0.68, sign * (0.065 * np.sin(turn) - 0.037))
            )
            xy = np.array([x0, y]) + profile
            p = np.empty((len(z), len(q), 3))
            p[:, :, :2] = xy
            p[:, :, 2] = z[:, None]
            foot = 0.11 * np.exp(-(((z - 0.15) / 0.21) ** 2))
            p[:, :, 0] -= foot[:, None] * (1 - q) + 0.017
            p[:, :, 1] += sign * foot[:, None] * 0.13
            p[:, :, 0] += 0.008 * noise(p.reshape(-1, 3), 4, 302).reshape(p.shape[:2])
            uv = np.stack(np.meshgrid(0.985 - q * 0.112, (z - 0.12) * 0.218 + 0.01), axis=-1)
            if sign > 0:
                p, uv = p[:, ::-1], uv[:, ::-1]
            wall.grid(p, [0.80, 0.77, 0.72], uv)
            post([x0 - 0.032, y, 0.132], [x0 - 0.032, y, 2.24], 0.052)
        post([x0 - 0.032, 111.88, 2.22], [x0 - 0.032, 113.10, 2.22], 0.055)
        for y in [111.35, 122.61]:
            post([65.96, y, 0.142], [66.01, y + rng.uniform(-0.06, 0.06), 2.71], rng.uniform(0.062, 0.071))
        post([66.01, 110.8, 2.61], [66.01, 123.27, 2.61], 0.074)
    else:
        run((x0, y1 - r), (x0, y0 + r))
        run((x1 - r, y1), (67.8, y1))
        run((66.6, y1), (x0 + r, y1))
        run((67.8, y1), (66.6, y1), 2.21)
        for x in [67.8, 66.6]:
            post([x, y1 + 0.04, 0.14], [x, y1 + 0.04, 2.21], 0.058)
        post([66.45, y1 + 0.04, 2.22], [67.94, y1 + 0.04, 2.22], 0.058)
        for x in [64, 68, 72.6]:
            post([x, y1 + 0.89, -0.03], [x + 0.04, y1 + 0.86, 2.45], 0.069)
        post([63.5, 107.68, 2.37], [73.1, 107.68, 2.37], 0.068)
    courses.build(straw, frame, level, main, bounds)


def build(level, clay, timber, straw, paint, state):
    wall, frame, roof, picture, patch = Batch(), Batch(), Batch(), Batch(), Batch()
    floor = Batch(weld=True)
    for main in [True, False]:
        shell(wall, floor, frame, roof, level, main)
    west(wall, picture, patch, level)
    floor.c = np.asarray(floor.c) * [1.24, 1.45, 1.62]
    floor.make("step", clay)
    wall.make("walls", paint)
    picture.make("painted_wall", paint)
    patch.make("wall_clay", state, AT["wall_clay"])
    frame.c = np.asarray(frame.c) * [0.43, 0.325, 0.24]
    frame.make("posts", timber)
    blades.weathered(roof).make("home_roof", straw)
    stool(timber, "stool", (66.54, 118.52, 0.15), 0.38, level, 17)
    import bpy

    mesh = bpy.data.objects["stool"].data
    tint = mesh.color_attributes["tint"]
    rgba = np.empty((len(tint.data), 4), np.float32)
    tint.data.foreach_get("color", rgba.ravel())
    rgba[:, :3] *= [0.38, 0.243, 0.19]
    tint.data.foreach_set("color", rgba.ravel())
