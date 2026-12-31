"""The Spring's ground: red clay on the path, dark earth under the trees, pebbles under the water.

The clay and the earth are the Landing's three layers, laid out by this place's own mask. The engine wets them
from the mask's red, so no colour here is darkened for water. The pool's bed is a part of its own, of scanned
river pebbles. It ends at the waterline, which runs along edges of the mesh.
"""

import json
import math

import bpy
import layout
import numpy as np
from kit import fbm, noise, smoothstep
from place import materials
from place.earth import LAYERS, png, press, tiles_mesh
from place.geometry import Batch, mesh
from place.surface import GROUND_RESPONSE

# The square the mask covers, in 4 m tiles: its first corner, and how many tiles each way. The path runs up the
# middle of a column of tiles, so that no print is cut by a join.
CORNER, SHAPE, TILE = np.array([-18.0, -10.0]), (7, 7), 4.0
SIDE = SHAPE[0] * TILE
MASK = 2048
GROUND = {
    "mask": "spring_mask.png",
    "origin_xz": [float(CORNER[0]), float(-CORNER[1])],
    "size_m": SIDE,
    "layers": LAYERS,
    "normal_scale": 0.39,
    **GROUND_RESPONSE,
}
REPEAT = 2.0  # Metres of ground to one repeat of a layer.
PEBBLES, PEBBLES_WIDE = "ganges_river_pebbles", 2.16
# Rain runs down the middle of the path to the water, and stands in three hollows on the way:
# (x, y, half its length, half its width, depth).
PUDDLES = [(0.14, -2.7, 0.36, 0.2, 0.014), (-0.2, -0.95, 0.27, 0.17, 0.012), (0.22, -5.4, 0.31, 0.16, 0.010)]
RED = np.array([0.78, 0.47, 0.31])  # Laterite: the path is redder and darker than the Landing's silt.
HUMUS = np.array([0.36, 0.28, 0.21])
BED = np.array([0.80, 0.64, 0.47])


def tile(i, j):
    return f"spring_ground_{i}_{j}"


def steps(start, heading, count, stride, scale, force, seed):
    """One person's footprints: (x, y, heading, which foot, size, weight) for `earth.press`."""
    rng = np.random.default_rng(seed)
    way = np.array([math.cos(heading), math.sin(heading)])
    across = np.array([-way[1], way[0]])
    out = []
    for k in range(count):
        foot = 1 if k % 2 else -1
        x, y = np.asarray(start) + way * stride * k + across * foot * 0.085 * scale + rng.normal(0, 0.014, 2)
        out.append((x, y, heading + foot * 0.11 + rng.normal(0, 0.05), foot, scale, force))
    return out


# Somebody came for water this morning and went back up, and a child came down beside her.
PRINTS = [
    *steps((0.42, -4.3), math.radians(93), 9, 0.61, 1.0, 0.62, 3),
    *steps((-0.46, 0.75), math.radians(-88), 8, 0.63, 1.0, 0.7, 4),
    *steps((-0.08, -3.4), math.radians(86), 9, 0.43, 0.76, 0.5, 5),
]
SOFT = -1.6  # Nearer the water than this the clay is soft, and a foot leaves its toes.


def standing(xy):
    """Depth of the rain's channel and of the water that stands in the hollows, at each point."""
    x, y = np.asarray(xy, float).T
    middle = 0.16 * np.sin(0.83 * y + 0.4) + 0.07 * np.sin(2.1 * y + 1.0)
    runs = smoothstep(-9.5, -7.0, y) * smoothstep(1.3, 0.6, y)
    rill = 0.011 * np.exp(-(((x - middle) / 0.075) ** 2)) * runs
    pools = np.zeros(len(x))
    for px, py, long, wide, deep in PUDDLES:
        d = np.hypot((x - px - 0.1 * np.sin(3 * y)) / wide, (y - py) / long)
        pools = np.maximum(pools, deep * smoothstep(1.0, 0.45, d))
    return rill, pools


def survey(xy):
    """The ground at each point: its height, the mask's four channels, its tint and how far it is from the water."""
    xy = np.asarray(xy, float)
    p = layout.flat(xy)
    dry = -layout.depth(xy)
    ragged = 0.2 * fbm(p, 1.1, 3, seed=14) + 0.07 * noise(p, 6.0, 15)
    # The path spreads where he steps down to the stones.
    half = 0.7 + 0.35 * smoothstep(-2.5, 0.8, xy[:, 1])
    clay = smoothstep(half + 0.2, half - 0.15, layout.to_line(xy, layout.PATH) + ragged)
    # The goat and the boy have worn thinner lines across the bank.
    lines = np.minimum.reduce([layout.to_line(xy, line) for line in layout.walks()])
    trail = smoothstep(0.34, 0.08, lines + 0.7 * ragged)
    bare = np.maximum(clay, 0.4 * trail)
    rill, pools = standing(xy)
    damp = 0.5 + 0.08 * noise(p, 0.7, 21)
    damp += (0.6 + 0.22 * smoothstep(-8.0, 0.0, xy[:, 1]) - damp) * clay
    damp = np.maximum(damp, smoothstep(0.55, 0.05, dry))
    damp = np.maximum(damp, np.maximum(0.95 * smoothstep(0, 0.006, rill), smoothstep(0, 0.004, pools)))
    wear = (clay * (0.55 + 0.25 * noise(p, 1.9, 23)) + 0.3 * trail).clip(0, 1)
    # Green picks the Landing's third layer, its reddest earth, for what feet keep bare. Under the trees the
    # second layer shows, tinted dark. The mask runs on under the water, so the waterline stays soaked as it blurs.
    # No standing water is marked yet. Under the crowns the engine's water still mirrors the open sky, so a
    # puddle shows as a pale disc. The hollows stay soaked, and take their water when the engine shades it.
    mask = np.column_stack([damp.clip(0, 1), bare, wear, np.zeros(len(xy))])
    bumps = 0.05 * fbm(p, 0.4, 4, seed=3) * smoothstep(0.2, 1.5, dry)
    z = layout.ground(xy[:, 0], xy[:, 1]) + bumps - 0.035 * clay * smoothstep(0.0, 0.5, dry)
    red = RED * (0.9 + 0.1 * fbm(p, 0.8, 3, seed=31))[:, None]
    humus = HUMUS * (0.85 + 0.15 * fbm(p, 1.7, 3, seed=33))[:, None]
    tint = (red + (humus - red) * (1 - bare)[:, None]).clip(0, 1)
    return z, mask, tint, dry


def land(xy):
    """Height of the ground under each point, for whatever stands on it."""
    return survey(np.atleast_2d(np.asarray(xy, float)[..., :2]))[0]


def fine(xy):
    """Relief finer than the mesh, in metres up: prints, the rain's channel, hollows, crumbs and litter."""
    xy = np.asarray(xy, float)
    p = layout.flat(xy)
    _, mask, _, dry = survey(xy)
    earth = 1 - mask[:, 1]
    rill, pools = standing(xy)
    pressed = press(xy[:, 0], xy[:, 1], np.zeros(len(xy)), PRINTS, soft_from=SOFT)
    crumbs = 0.0016 * fbm(p, 9.0, 3, seed=41) * (1 - earth)
    litter = (0.0045 * fbm(p, 13.0, 3, seed=43) + 0.002 * noise(p, 47.0, 44)) * earth
    return (crumbs + litter - rill - pools - pressed) * smoothstep(0.0, 0.1, dry)


def bake(out):
    """The mask, a normal map for each tile, and the list of both that the game reads."""
    q = (np.arange(MASK) + 0.5) * SIDE / MASK
    rows = []
    for band in np.array_split(CORNER[1] + q, 16):
        x, y = np.meshgrid(CORNER[0] + q, band)
        xy = np.column_stack([x.ravel(), y.ravel()])
        mask = survey(xy)[1]
        rows.append(mask.reshape(len(band), MASK, 4))
    png(out / GROUND["mask"], np.concatenate(rows))
    folder = out / "terrain"
    folder.mkdir(exist_ok=True)
    tiles = []
    for i, j in np.ndindex(SHAPE):
        x, y = CORNER + TILE * np.array([i, j])
        near = i in (3, 4, 5) and j <= 4
        size = 1024 if i == 4 and j in (1, 2) else 512 if near else 128
        step = TILE / size
        a = (np.arange(-1, size + 1) + 0.5) * step
        u, v = np.meshgrid(x + a, y + a)
        up = fine(np.column_stack([u.ravel(), v.ravel()])).reshape(u.shape)
        dy, dx = np.gradient(up, step)
        n = np.stack([-dx, -dy, np.ones_like(dx)], axis=-1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        file = folder / (tile(i, j) + "_normal.png")
        png(file, (0.5 + 0.5 * n)[-2:0:-1, 1:-1])
        tiles.append(
            {"node": tile(i, j), "origin_xz": [float(x), float(-y)], "size": size, "normal": str(file.relative_to(out))}
        )
    (out / "ground.json").write_text(json.dumps({**GROUND, "width_m": TILE, "tiles": tiles}, indent=2) + "\n")
    print("Mask and", len(tiles), "tile normals", flush=True)


def scanned(name, out, key, strength=1.0):
    """A plain scanned surface: colour, normal and the occlusion, roughness and metal map, under the tint."""
    mat = materials.material(name, rough=0.6)
    tree = mat.node_tree
    shader = tree.nodes["Principled BSDF"]
    sockets = []
    for kind in ("diff", "nor_gl", "arm"):
        tex = tree.nodes.new("ShaderNodeTexImage")
        stem = f"{key}_{kind}_2k"
        tex.image = bpy.data.images.load(str(out / "scans" / stem / (stem + ".jpg")), check_existing=True)
        if kind != "diff":
            tex.image.colorspace_settings.name = "Non-Color"
        sockets.append(tex.outputs[0])
    base = materials.mix(tree, sockets[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    tree.links.new(base, shader.inputs["Base Color"])
    bump = tree.nodes.new("ShaderNodeNormalMap")
    bump.inputs["Strength"].default_value = strength
    tree.links.new(sockets[1], bump.inputs["Color"])
    tree.links.new(bump.outputs[0], shader.inputs["Normal"])
    tree.links.new(materials.channels(tree, sockets[2])[1], shader.inputs["Roughness"])
    return mat


def soil(out):
    """Earth beyond the mask, under the thicket: the dry layer alone, as on the Landing's inland slope."""
    mat = materials.material("inland clay", rough=0.88)
    tree = mat.node_tree
    shader = tree.nodes["Principled BSDF"]
    sockets = []
    for name in ("compacted_diff", "compacted_nor_gl", "dry_clay_arm"):
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(out / (name + ".png")), check_existing=True)
        if sockets:
            tex.image.colorspace_settings.name = "Non-Color"
        sockets.append(tex.outputs[0])
    base = materials.mix(tree, sockets[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    tree.links.new(base, shader.inputs["Base Color"])
    bump = tree.nodes.new("ShaderNodeNormalMap")
    bump.inputs["Strength"].default_value = 0.39
    tree.links.new(sockets[1], bump.inputs["Color"])
    tree.links.new(bump.outputs[0], shader.inputs["Normal"])
    tree.links.new(materials.channels(tree, sockets[2])[1], shader.inputs["Roughness"])
    shader.inputs["Specular IOR Level"].default_value = 0.017
    return mat


def build(out, level):
    """The tiles of earth, the bed, and the coarse ground beyond them. Hands back a function for its height."""
    step = 0.125 * 2**level
    n = round(SIDE / step) + 1
    gx, gy = np.meshgrid(CORNER[0] + np.arange(n) * step, CORNER[1] + np.arange(n) * step)
    xy = np.column_stack([gx.ravel(), gy.ravel()])
    # Move the points beside the waterline on to it, so that the shore runs along edges and not across them.
    # Points on a join between two tiles stay, so that each tile keeps its square.
    inside, nudge = layout.depth(xy), 0.01
    slope = np.column_stack([layout.depth(xy + [nudge, 0]) - inside, layout.depth(xy + [0, nudge]) - inside]) / nudge
    joins = round(TILE / step)
    index = np.arange(n)
    on_join = ((index[None, :] % joins == 0) | (index[:, None] % joins == 0)).ravel()
    shore = (np.abs(inside) < 0.72 * step) & ~on_join
    xy[shore] -= (inside[:, None] * slope / np.maximum((slope**2).sum(1, keepdims=True), 0.25))[shore]
    z, mask, tint, dry = survey(xy)
    z[shore] = layout.WATER + 0.004
    under = (dry < 0) | shore
    mask[shore, 0] = 1
    v = np.arange(n * n).reshape(n, n)[:-1, :-1].ravel()
    faces = np.concatenate([np.column_stack((v, v + 1, v + n + 1)), np.column_stack((v, v + n + 1, v + n))])
    wet = under[faces].all(1)
    points = np.column_stack([xy, z])

    clay = materials.material("spring clay", out, materials.CLAY, mud_key=materials.MUD)
    tiles_mesh(points, faces[~wet], xy / REPEAT, tint, mask[:, :3], clay, tile, CORNER, SHAPE)
    ids, local = np.unique(faces[wet], return_inverse=True)
    deep = -dry[ids]
    silted = smoothstep(0.35, 0.0, deep)[:, None]
    grain = (0.86 + 0.14 * fbm(layout.flat(xy[ids]), 1.3, 3, seed=51))[:, None]
    bed = (BED + (HUMUS - BED) * silted) * grain
    mesh(
        "spring_bed",
        scanned("spring pebbles", out, PEBBLES),
        points[ids],
        local.reshape(-1, 3),
        xy[ids] / PEBBLES_WIDE,
        bed,
    )

    # Beyond the mask the thicket hides the ground. It starts a hand lower under the tiles' edge, so that no
    # gap shows where a coarse edge meets a fine one.
    x = np.unique(np.r_[layout.spread(-40, 38, CORNER[0], CORNER[0] + SIDE, 2.0, 3.0), CORNER[0], CORNER[0] + SIDE])
    y = np.unique(np.r_[layout.spread(-44, 44, CORNER[1], CORNER[1] + SIDE, 2.0, 3.0), CORNER[1], CORNER[1] + SIDE])
    fx, fy = np.meshgrid(x, y)
    far = np.column_stack([fx.ravel(), fy.ravel()])
    beyond = np.maximum(np.abs(far - (CORNER + SIDE / 2)).max(1) - SIDE / 2, 0)
    height, _, tint, _ = survey(far)
    height -= 0.07 * smoothstep(2.0, 0.0, beyond)
    batch = Batch()
    batch.grid(
        np.column_stack([far, height]).reshape(*fx.shape, 3),
        tint.reshape(*fx.shape, 3),
        (far / REPEAT).reshape(*fx.shape, 2),
    )
    middle = np.asarray(batch.v)[np.asarray(batch.f)].mean(1)[:, :2]
    keep = np.abs(middle - (CORNER + SIDE / 2)).max(1) > SIDE / 2 - 1.5
    batch.f = [f for f, k in zip(batch.f, keep, strict=True) if k]
    batch.make("spring_far", soil(out))
    return points, faces
