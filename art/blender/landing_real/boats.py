"""Hollowed trunks and their painters. Keep the water outside the hulls."""

from math import radians

import bpy
import layout as L
import numpy as np
from kit import noise, smoothstep
from mathutils import Euler
from place import plants
from place.geometry import Batch, link
from place.geometry import colour as vertex_colour
from place.materials import HULL, MANGROVE, material
from place.palm import cable, wrap


def profile(t, spec):
    beam = spec["beam"] * 0.5
    tip = abs(t)
    wide = min(0.156, beam * 0.36) + (beam - min(0.156, beam * 0.36)) * (1 - tip**2.3) ** 0.64
    wide *= 1 - 0.45 * smoothstep(0.87, 1, tip)
    rise = np.where(t > 0, spec["bow"], spec["stern"]) * tip**5
    keel = 0.62 * rise
    gunwale = spec["depth"] + 0.72 * rise
    return wide, keel, gunwale


def place(o, name):
    x, y, z, a, p, r = L.place_of(name)
    o.location = (x, y, z)
    o.rotation_euler = Euler((r, p, radians(a)))


def adze_flats(x, side, height, inset, seed):
    """Short overlapping bites into the hollow, with a steep exit across the grain."""
    # Work in the section's arc so a stroke runs over the turn of the bilge.
    u = x / 0.082
    v = (side * (0.64 + 0.36 * height) + 0.043 * np.sin(x * 4.3)) / 0.153
    d = np.zeros_like(x)
    for i, j in [(0, 0), (0.47, 0.53)]:
        a, b = np.floor(u + i), np.floor(v + j)
        offset = np.sin(a * 23 + b * 71 + seed)
        along = (u + i - a - 0.5) * 1.91 + 0.18 * offset
        down = (v + j - b - 0.5) * 1.83 + 0.23 * along * offset
        bite = np.maximum(0, 1 - along**4 - down**2) * (0.0045 + 0.0028 * offset)
        d = np.maximum(d, bite * (1 + 0.43 * down))
    return d * (inset == 1) * smoothstep(1, 0.91, height)


def hull(name, spec, level, wood):
    # Sections run continuously round the outside, over the worn lip and back
    # through the hollow. The visible inner floor lies below the tide.
    rows = ([155, 72, 44, 22] if name in ("canoe_long", "canoe_efiong") else [68, 47, 36, 19])[level]
    across = [30, 18, 12, 8][level]
    t = np.linspace(-1, 1, rows + 1)
    rng = np.random.default_rng(spec["seed"])
    wide, keel, rail = profile(t, spec)
    half = spec["length"] / 2
    a = np.linspace(-np.pi / 2, np.pi / 2, across + 1)
    y = np.sin(a)
    bottom = 1 - np.cos(a) ** 0.78
    side = np.r_[y, 1, 1, y[::-1], -1, -1, y[0]]
    inset = np.r_[np.zeros_like(a), 0.18, 0.74, np.ones_like(a), 0.74, 0.18, 0]
    height = np.r_[bottom, 1.019, 1.015, bottom[::-1], 1.016, 1.018, 1]
    x = t[:, None] * half * (1 - 0.016 * inset) - 0.225 * (1 - height) * np.sign(t[:, None]) * abs(t[:, None]) ** 7
    y = side * (wide[:, None] - np.minimum(0.069, 0.64 * wide[:, None]) * inset)
    z = keel[:, None] + (rail - keel)[:, None] * height + 0.064 * inset * (1 - height)
    points = np.stack([x, y, z], -1)
    marks = noise(points.reshape(-1, 3) * [0.5, 1.2, 1.4], 15, spec["seed"]).reshape(x.shape)
    # Scraped ridges inside the hollow. The polished lip loses material
    # unevenly where the paddle has rubbed against it for years.
    cuts = noise(points.reshape(-1, 3) * [1.5, 1.0, 0.66], 19, spec["seed"] + 88).reshape(x.shape)
    bites = adze_flats(x, side, height, inset, spec["seed"])
    y += 0.0024 * marks + 0.003 * np.sin(x * 2.9) + side * (bites + 0.0017 * inset * cuts)
    z -= bites * (1 - height) + 0.005 * smoothstep(0.51, 0.85, cuts) * smoothstep(0.9, 1, height)
    z += 0.0014 * marks
    points = np.stack([x, y, z], -1)
    age = spec["age"]
    tint = (0.786 + 0.15 * age) * np.array([1, 0.94, 0.83])
    flakes = noise(points.reshape(-1, 3), 19, 101).reshape(x.shape)
    # The algae cling to the outside of floating hulls, just above the tide.
    _, _, rise, _, pitch, roll = L.place_of(name)
    waterline = z * np.cos(pitch) * np.cos(roll) + y * np.sin(roll) * np.cos(pitch) - x * np.sin(pitch) + rise - L.WATER
    band = waterline + 0.031 * marks + 0.028 * flakes
    wet = (1 - inset) * smoothstep(0.157, 0.119, band)
    stain = 1 - 0.935 * wet
    # Traces of dried silt from the previous tide remain just above
    # the glossy band. Break the deposit where the grain is worn smooth.
    trace = (1 - inset) * np.exp(-(((band - 0.153) / 0.012) ** 2)) * smoothstep(-0.23, 0.48, cuts)
    moss = wet * smoothstep(0.031, 0.074, band) * smoothstep(-0.37, 0.53, flakes + 0.32 * marks)
    wear = smoothstep(0.11, 0.61, flakes + 0.53 * marks) * (1.18 - 0.73 * inset) * stain
    colour = tint * stain[..., None] * (1 + 0.28 * marks[..., None]) + wear[..., None] * [0.74, 0.56, 0.38]
    colour += moss[..., None] * [0.071, 0.118, 0.025] + trace[..., None] * [0.34, 0.28, 0.17]
    colour[:, height >= 1] = (0.88 + 0.29 * marks[:, height >= 1, None]) * [1.0, 0.95, 0.90]
    # Anchor the UVs to the rail. A running sum by row previously bent
    # the grain through a full turn as the bow narrowed.
    span = np.linalg.norm(np.diff(points, axis=1, prepend=points[:, :1]), axis=-1)
    arc = np.cumsum(span, axis=1)
    outside = np.minimum(arc, arc[:, across : across + 1] - arc)
    end = 2 * across + 3
    inside = np.minimum(arc - arc[:, across + 3 : across + 4], arc[:, end : end + 1] - arc)
    wrap = np.where(inset == 0, -outside - 0.044, np.where(inset == 1, inside + 0.044, (inset - 0.5) * 0.086))
    wrap[:, -1] = wrap[:, 0]
    uv = np.stack([0.5 + 0.427 * wrap, x * 0.53 + 0.08 * spec["seed"]], -1)
    b = Batch()
    b.grid(points, colour, uv)
    for end in (0, -1):
        k = len(b.v)
        centre = np.mean(points[end], axis=0)
        b.v.append(centre)
        b.c.append(tint)
        b.uv.append((0.03, 0.5))
        # Split the UV seam so the end grain never stretches along the hull.
        start = k + 1
        for point in points[end]:
            b.v.append(point)
            b.uv.append((0.03 + 0.26 * (point[1] - centre[1]), 0.5 + 0.26 * (point[2] - centre[2])))
            b.c.append(tint)
        for i in range(len(side) - 1):
            b.f.append((k, start + i + 1, start + i) if end == 0 else (k, start + i, start + i + 1))
    for k, t0 in enumerate(np.linspace(-0.56, 0.56, spec["thwarts"])):
        w, _, h = profile(t0, spec)
        x0 = t0 * half
        z0 = h - 0.076 + rng.uniform(-0.01, 0.01)
        # Hewn thwarts with a clipped corner at the gunwale.
        rect = np.array(
            [
                [-0.085, -0.013],
                [-0.069, -0.025],
                [0.078, -0.025],
                [0.085, -0.014],
                [0.082, 0.021],
                [0.073, 0.024],
                [-0.076, 0.024],
                [-0.085, 0.017],
                [-0.085, -0.013],
            ]
        )
        b.grid([[[x0 + dx, v, z0 + dz + 0.016 * v] for dx, dz in rect] for v in (w - 0.02, 0, -w + 0.02)], tint * 1.67)
    if name == "canoe_mended":
        for x0 in np.linspace(-0.37, 0.43, 12):
            b.tube(
                [[x0, -0.09, 0.028], [x0 + 0.011, 0, -0.009], [x0 + 0.026, 0.105, 0.022]], 0.009, [1.63, 1.32, 0.74], 6
            )
    o = b.make(name, wood)
    gloss = np.zeros((len(b.v), 3))
    gloss[: wet.size] = wet.reshape(-1, 1)
    vertex_colour(o.data, "hull_wet", gloss)
    o.data.color_attributes.active_color_index = 0
    o.data.color_attributes.render_color_index = 0
    smooth = np.ones(len(b.f), bool)
    # Adze flats inside the hollow, continuous outer skin.
    smooth[: rows * (len(side) - 1) * 2] = np.tile(np.repeat(inset[:-1] < 0.7, 2), rows)
    o.data.polygons.foreach_set("use_smooth", smooth)
    place(o, name)
    return o


def bail(water):
    # Cut a closed solid just inside the hollow. Its bottom follows the
    # rising keel, so the surface survives under the projecting bow.
    for name, (_, spec) in L.CANOES.items():
        hull = bpy.data.objects.get(name)
        if hull is None or name == "canoe_mended":
            continue
        t = np.linspace(-0.985, 0.985, 64)
        wide, keel, rail = profile(t, spec)
        rings = []
        for f, w, b, h in zip(t, wide, keel, rail):
            x = f * spec["length"] * 0.5 - 0.19 * np.sign(f) * abs(f) ** 7
            w = max(0.008, w - 0.02)
            rings.append(
                [
                    (x, -w, h + 0.3),
                    (x, -w, h * 0.69),
                    (x, -w * 0.74, b + 0.085),
                    (x, 0, b + 0.022),
                    (x, w * 0.74, b + 0.085),
                    (x, w, h * 0.69),
                    (x, w, h + 0.3),
                ]
            )
        data = bpy.data.meshes.new("bailer")
        n = len(rings[0])
        faces = [
            (j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i)
            for j in range(len(t) - 1)
            for i in range(n)
        ]
        faces += [tuple(reversed(range(n))), tuple(range(n * (len(t) - 1), n * len(t)))]
        data.from_pydata([p for row in rings for p in row], [], faces)
        data.update()
        tool = link("cycles_bailer", data)
        place(tool, name)
        tool.hide_render = True
        tool.display_type = "WIRE"
        cut = water.modifiers.new("keep water outside " + name, "BOOLEAN")
        cut.operation = "DIFFERENCE"
        cut.object = tool


def build(out, level):
    wood = material("blackened dugout", out, HULL)
    for name, (_, spec) in L.CANOES.items():
        hull(name, spec, level, wood)
    stakes = Batch()
    cord = material("palm cord", rough=0.77)
    rng = np.random.default_rng(610)
    for name, (x, y), tip in [
        ("painter_long", L.STAKE, (4.342, 7.61, -0.273)),
        ("painter_efiong", L.SECOND, (0.286, 24.396, -0.404)),
    ]:
        line = Batch()
        tie = np.array([x + 0.01, y, -0.407])
        mooring(stakes, line, x, y, tie, np.array(tip), rng, level)
        line.make(name, cord, tie)
    # A mooring stake is a mangrove pole.
    stakes.make("moorings", material("waterlogged stakes", out, MANGROVE))


def stake(wood, x, y, level):
    # A hewn top with radial checks. Recess narrow slivers of the outside
    # and carry the same split across the end grain to the centre.
    sides = [64, 32, 20, 14][level]
    angle = np.linspace(0, 2 * np.pi, sides + 1)
    axis = np.column_stack([np.cos(angle), np.sin(angle), angle * 0])
    grain = np.cos(7 * angle + 1.4) + 0.52 * np.sin(13 * angle)
    splits = np.zeros_like(angle)
    for a in [0.31, 1.38, 2.96, 3.71, 4.53, 5.41]:
        splits += np.exp(-(((angle - a) / 0.088) ** 2))
    heights = np.r_[np.linspace(-1.42, -0.24, [22, 15, 10, 7][level]), -0.179, -0.157]
    rows, colours, uv = [], [], []
    for h in heights:
        t = (h + 1.42) / 1.265
        lip = smoothstep(-0.25, -0.155, h)
        spine = np.array([x - 0.014 + 0.038 * t, y + np.sin(t * 5.7) * 0.005, h])
        radius = 0.063 - 0.006 * t + 0.0027 * grain + 0.0011 * np.sin(9 * angle + 16 * t)
        row = spine + (radius - 0.006 * splits * lip)[:, None] * axis
        row[:, 2] += lip * (0.003 * grain - 0.016 * splits)
        rows.append(row)
        uv.append(np.column_stack((angle * 0.077 + 0.26, 1.25 * h + 0.026 * np.sin(2 * angle))))
        dark = smoothstep(-0.024, 0.154, h - L.WATER + 0.018 * grain)
        tone = (1 + 0.16 * grain) * (1 - 0.72 * splits * lip)
        colours.append(tone[:, None] * (0.17 + 0.83 * dark[:, None]) * [1.54, 1.21, 0.875])
    wood.grid(rows, colours, np.asarray(uv))
    centre = np.array([x + 0.024, y, -0.157])
    crown = [rows[-1], centre + 0.66 * (rows[-1] - centre), centre + 0.003 * axis]
    tint = (1 - 0.91 * splits[:, None]) * [2.4, 1.86, 1.21]
    wood.grid(crown, tint, (np.asarray(crown)[:, :, :2] - centre[:2]) * 2.05 + 0.43)


def mooring(stakes, line, x, y, tie, tip, rng, level):
    stake(stakes, x, y, level)
    first = len(line.v)
    wrap(line, tie, 0.061, level, 4, 0.011)
    start = tie + [0, 0, 0.004]
    start += 0.048 * (tip - start) / np.linalg.norm(tip - start)
    t = np.linspace(0, 1, 94 if level == 0 else 12)[:, None]
    cable(line, start + (tip - start) * t - [0, 0, 1] * np.sin(t * np.pi) * 0.054, 0.013, level)
    wrap(line, tip, 0.081, level, 3, 0.011)
    tail = np.array([x + 0.061, y - 0.046, -0.42])
    cable(
        line,
        tail + np.array([[0.014 * np.sin(t * 4), 0.023 * t, -0.126 * t * t] for t in np.linspace(0, 1, 25)]),
        0.007,
        level,
    )
    if not level:
        for i in range(46):
            a = rng.uniform(0, 6.28)
            p = np.array([x + 0.011 + 0.076 * np.sin(a), y + 0.076 * np.cos(a), rng.uniform(-0.444, -0.38)])
            q = p + rng.normal(0, 0.013, 3)
            line.tube(
                [p, q, q + rng.normal(0, 0.014, 3) - [0, 0, 0.021]],
                [0.0018, 0.0011, 0.00046],
                [0.52, 0.34, 0.18],
                3,
            )
    for i, point in enumerate(line.v[first:], first):
        fibres = 0.49 + 0.21 * np.sin(156 * point[2] + 39 * point[0]) + rng.uniform(-0.17, 0.17)
        line.c[i] = np.asarray(line.c[i]) * fibres * [1.0, 0.95, 1.03]


def caught_leaf():
    """Air held along the waterline of the newer canoe by a fallen blade."""
    import scene
    from place.geometry import unit

    rng = np.random.default_rng(454)
    p = np.array([0.719, 23.792, L.WATER + 0.003])
    axis = unit(-0.39)
    side = unit(1.18)
    leaf = Batch()
    rings = Batch()
    rows = []
    for t in np.linspace(-1, 1, 17):
        w = 0.041 * (1.001 - t * t) ** 0.67
        c = p + axis * t * 0.105 + [0, 0, 0.011 * t * t]
        rows.append([c - side * w + [0, 0, 0.005], c, c + side * w + [0, 0, 0.003]])
    spots = np.random.default_rng(73).uniform(0.57, 1.47, (17, 3, 1))
    spots[[3, 9, 13], [0, 2, 0]] *= 0.11
    leaf.grid(rows, spots * [0.72, 0.41, 0.052], plants.uv(plants.BLADE, 3, len(rows)))
    leaf.make("cycles_trapped_leaf", bpy.data.objects["wrack"].active_material)
    theta = np.linspace(0, 2 * np.pi, 11)
    for i in range(83):
        r = rng.uniform(0.0014, 0.0064)
        q = p + axis * rng.normal(0.01, 0.084) + side * rng.normal(0.048, 0.012)
        rings.tube([q + [np.cos(t) * r, np.sin(t) * r, 0.0008] for t in theta], r * 0.164, 1, 3, caps=False)
    rings.make("cycles_air", scene.flat("trapped air", (0.36, 0.33, 0.265), 0.043))
