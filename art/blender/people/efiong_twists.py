"""Efiong's short twists: soft ropes growing out of a dense, dark bed.

A rope is a core painted with coiled hair, inside a thin sleeve of loose coils.
The core carries the lumps of a two-strand twist and the shade between them.
The sleeve frays its outline from every side. The bed underneath is painted as
more ropes seen from above, so a gap shows hair and never the scalp.
"""

import tomllib
from pathlib import Path

import coils
import face
import numpy as np
import outline
import refine
import tufts
from efiong import VIEWS
from mathutils.kdtree import KDTree
from sculpt import smooth
from strands import norm, ringlets, scatter

DEPTHS = ((0.98,), (0.98,), (1.10,), (1.30,))
SHELL = (620, 420, 330, 140)
# Ropes, spans along each one and sides around it.
ROPES = ((190, 4, 4), (140, 3, 4), (90, 2, 4), (40, 2, 3))
PIGMENT = np.array((0.200, 0.172, 0.166))
GROUND = 0.52
# Keep minified, nearly edge-on tufts from reading as straight lines.
HOOK_CUTOFF = 0.49
TILE = tufts.TILE
BROW = (0.124, 0.089, 0.068)
core = tufts.core
# The strips of the atlas that wrap round a rope: metres along, metres round.
STRIP = (0.236, 0.026)
CORE, SLEEVE = 768, 768 + TILE
# The bed repeats over this many metres, on this many texels.
BED = (0.069, 512)


def hairline(normals, rotation, cameras):
    """Where the drawing's hair ends, carried onto the skull by its cameras.

    Returns the edge function that coils.groom takes: metres inside the line.
    The side view decides wherever the skin turns away from the front.
    """
    config = tomllib.loads(Path(__file__).with_name("efiong_fit.toml").read_text())
    around = {
        "side": [[100, 560], [-200, 500], [-200, -200], [700, -200], [560, 90]],
        "front": [[600, 345], [840, 200], [840, -200], [-200, -200], [-200, 330]],
    }
    turn = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])
    facing = normals @ turn.T @ rotation

    def edge(p, landmarks):
        q = (p - landmarks[36:48].mean(0)) @ turn.T @ rotation * 1000
        inside, share = [], []
        for view, camera in zip(("front", "side"), cameras[[0, 2]]):
            x, y, _, _ = VIEWS[view]
            # The side view shows his right. Fold his left over onto it.
            seen = q if view == "front" else np.column_stack((-abs(q[:, 0]), q[:, 1:]))
            image = face.project(seen, camera) - [x, y]
            line = np.array(config["hairline"][view], float)
            region = np.vstack((line, around[view]))
            far = np.linalg.norm(refine.nearest(image, line)[0] - image, axis=1)
            far *= 0.001 / camera[3]
            inside.append(np.where(outline.within(image, region), far, -far))
            if view == "front":
                span = smooth(line[:, 0].min(), line[:, 0].min() + 12, image[:, 0])
                span *= smooth(line[:, 0].max(), line[:, 0].max() - 12, image[:, 0])
                share.append(np.maximum(facing[:, 2], 0) ** 2 * span)
            else:
                share.append(0.02 + facing[:, 0] ** 2)
        return np.average(inside, axis=0, weights=share)

    return edge


def lengths(p, landmarks, edge):
    """The bed fills under the ropes, which make most of the depth themselves."""
    inside = edge(p, landmarks)
    return 0.0022 + 0.0076 * smooth(0.001, 0.015, inside)


def underlayer(lengths, mask, distance, density, level):
    """A bed without holes, frayed only over its last few millimetres."""
    whole = 1 + 3 * smooth(0.003, 0.011, distance)
    return lengths, density * smooth(0.10, 0.60, mask) * whole


def alpha_tiles():
    """Squares of the atlas that keep their coverage in every mip."""
    tiles = {
        key: [x, y, size, HOOK_CUTOFF]
        for key, (x, y, size, _) in tufts.alpha_tiles().items()
        if int(key) < 8
    }
    row = 256 - 2 * TILE
    for i in range(1024 // TILE):
        tiles[str(8 + i)] = [float(i * TILE), float(row), float(TILE), HOOK_CUTOFF]
    return tiles


def soften(field, steps):
    for step in steps:
        for axis in (0, 1):
            field = 0.5 * field + 0.25 * (
                np.roll(field, step, axis) + np.roll(field, -step, axis)
            )
    return field


def curls(rng, count, metres, wide, high):
    """Short pieces of coil, dropped anywhere on a tile that repeats both ways."""
    paths = ringlets(
        rng,
        np.zeros((count, 3)),
        np.tile([0.0, 0.0, 1.0], (count, 1)),
        [1, 0, 0] + rng.normal(0, 0.75, (count, 3)),
        np.full(count, 0.0058),
        0.00140,
        0.0036,
        1,
        46,
    )[:, 8:, :2]
    paths = (paths - paths.mean(1, keepdims=True)) / metres
    paths += rng.uniform(0, 1, (count, 1, 2)) * [1, high / wide]
    if high < wide:
        # Lay copies on both sides of the seam, and cut the middle one out.
        paths = np.concatenate([paths + [0, k * high / wide] for k in range(3)])
        return coils.raster(paths, wide, True)[high : 2 * high]
    return coils.raster(paths, wide, True)


def fleece(rng, count, metres, wide, high):
    """Layers of coils. The upper ones hide the lower and shade them."""
    height = np.zeros((high, wide))
    for layer in range(3):
        strand = curls(rng, count, metres, wide, high)
        height = np.maximum(height, np.clip(2.1 * strand, 0, 1) * (0.5 + 0.25 * layer))
    return height, np.clip(
        1 - 1.2 * np.maximum(soften(height, (1, 1, 2, 3)) - height, 0), 0.62, 1
    )


def twist():
    """How far the surface of a rope stands out: two strands wound together."""
    v, u = np.mgrid[:TILE, :1024] / [[[TILE]], [[1024]]]
    turn = 2 * np.pi
    u = u + 0.0070 * np.sin(turn * 7 * u + 1.7) + 0.0045 * np.sin(turn * (19 * u + v))
    lump = abs(np.sin(turn * (12 * u + v)))
    # No two lumps of a rope are the same size, and some hardly part.
    deep = 0.62 + 0.38 * np.sin(turn * (17 * u - v) + 0.6)
    return 1 - deep * (1 - lump**0.6)


def overhead():
    """The bed: ropes lying across one another, on a tile that repeats."""
    metres, size = BED
    coverage, _, _ = coils.overhead()
    rng = np.random.default_rng(5023)
    y, x = np.mgrid[:size, :size] * metres / size
    top = np.zeros((size, size))
    for i in range(130):
        at, angle = rng.uniform(0, metres, 2), rng.uniform(0, 2 * np.pi)
        long, thick = rng.uniform(0.009, 0.016), rng.uniform(0.0036, 0.0052)
        dx, dy = (
            (g - c + metres / 2) % metres - metres / 2 for g, c in zip((x, y), at)
        )
        along = dx * np.cos(angle) + dy * np.sin(angle)
        across = dy * np.cos(angle) - dx * np.sin(angle)
        across = across + 0.0011 * np.sin(along * 420 + i)
        lump = 0.84 + 0.16 * abs(np.sin(along * 450 + across * 300 + i))
        far = np.hypot(np.maximum(abs(along) - long / 2, 0), across) / (thick * lump)
        dome = np.sqrt(np.clip(1 - far**2, 0, 1))
        top = np.maximum(top, dome * (0.45 + 0.55 * i / 130))
    hair, shade = fleece(rng, 1150, metres, size, size)
    hollow = np.clip(1 - 1.9 * np.maximum(soften(top, (2, 4, 8, 12)) - top, 0), 0.2, 1)
    return coverage, top * (0.72 + 0.28 * hair), hollow * shade


def project(alpha, raster):
    tufts.project(alpha, raster)
    alpha[CORE:SLEEVE] = 1
    # The loose hairs stand on the lumps and leave the grooves open.
    loose = curls(np.random.default_rng(4667), 270, STRIP[0], 1024, TILE)
    alpha[SLEEVE:960] = np.clip(2.3 * loose, 0, 1) * smooth(0.05, 0.50, twist())


def shade(rgb, height, visibility):
    rgb[:768] *= (visibility * (0.42 + 1.10 * height))[:, :, None]
    rng = np.random.default_rng(77)
    hair, hollow = fleece(rng, 1350, STRIP[0], 1024, TILE)
    lump = twist()
    tone = hollow * (0.76 + 0.30 * hair) * (0.46 + 0.60 * lump)
    rgb[CORE:SLEEVE] = PIGMENT * tone[..., None] * 1.18
    # Light passes through the single hairs of a sleeve, and turns brown.
    noise = rng.uniform(0.88, 1.12, (TILE, 1024, 1))
    rgb[SLEEVE:960] = PIGMENT * [1.18, 1.10, 1.03] * noise


def roots(surface, mask, eye, count):
    # Start the hanging forelock at the front edge. Choose the next root
    # out in the largest gap so partings don't follow mesh or texture rows.
    rng = np.random.default_rng(1607)
    p, n = scatter(rng, surface, mask**4, 5400)
    # The sides end in short fuzz: no rope starts by an ear or a temple.
    bare = surface[0][mask < 0.08]
    border = KDTree(len(bare))
    for i, point in enumerate(bare):
        border.insert(point, i)
    border.balance()
    x, _, z = (p - eye).T
    side = smooth(0.040, 0.062, abs(x)) * (1 - smooth(0.030, 0.080, z))
    inside = np.array([border.find(point)[2] for point in p])
    clear = inside > 0.004 + 0.018 * side
    p, n, inside = p[clear], n[clear], inside[clear]
    start = np.argmin(np.linalg.norm(p - eye - [0.000, 0.002, 0.068], axis=1))
    keep = [start]
    distance = np.full(len(p), np.inf)
    while len(keep) < count:
        distance = np.minimum(distance, np.linalg.norm(p - p[keep[-1]], axis=1))
        keep.append(np.argmax(distance * rng.uniform(0.74, 1, len(p))))
    # Start just under the top of the bed, so the whole rope shows.
    lift = 0.0066 * smooth(0.002, 0.016, inside[keep])
    return p[keep] + lift[:, None] * n[keep], n[keep]


def centre_lines(p, n, eye, t, rng):
    """Where each rope runs, from inside the bed to its tip."""
    count = len(p)
    x, y, z = (p - eye).T
    top = smooth(0.030, 0.088, z)
    side = smooth(0.045, 0.068, abs(x)) * (1 - top)
    back = smooth(0.085, 0.135, y) * (1 - top)
    front = smooth(0.030, 0.004, y) * (1 - side)
    # The drawing stands 15 to 20 mm of bed off the skull, and ropes to 45.
    length = 0.023 + 0.002 * top + 0.005 * side + 0.004 * back - 0.004 * front
    length *= rng.uniform(0.76, 1.14, count)
    # They shorten over the ears and at the nape.
    short = 0.36 + 0.34 * back
    length *= short + (1 - short) * smooth(-0.030, 0.052, z)
    fall = 0.10 + 0.62 * side + 0.60 * back - 0.06 * top
    ahead = norm(n + rng.normal(0, 0.36, p.shape) - fall[:, None] * [0, 0, 1])
    # Over the ears they sweep back as well as down.
    ahead = norm(ahead + side[:, None] * [0, 0.34, 0])
    # A rope that lies flatter than this sinks into the bed.
    rise = 0.62 - 0.28 * np.maximum(side, back) - (ahead * n).sum(1)
    ahead = norm(ahead + n * np.maximum(0, rise)[:, None])
    across = norm(np.cross(ahead, rng.normal(size=p.shape)))
    t = t[None, :, None]
    reach = length[:, None, None]
    bend = rng.normal(0, 0.24, p.shape)
    bend[:, 2] -= 0.08 + 0.20 * side + 0.26 * back
    mid = p[:, None] + (t * reach - 0.002) * ahead[:, None]
    mid += t**2 * reach * bend[:, None]
    # A slow wave along the rope, then a hook in its last third.
    phase = rng.uniform(0, 2 * np.pi, (count, 1, 1))
    mid += 0.0019 * np.sin(4.2 * t + phase) * smooth(0, 0.3, t) * across[:, None]
    hook = smooth(0.62, 1.0, t) ** 1.5 * rng.uniform(0.001, 0.0105, (count, 1, 1))
    away = norm(across + 0.8 * np.cross(ahead, across)) - 0.45 * ahead
    mid += hook * away[:, None]
    # One thin twist hangs over the middle of the forehead.
    s = t[0]
    mid[0] = p[0] + np.hstack(
        [
            0.0022 * np.sin(7 * s),
            -0.0125 * np.sin(1.9 * s) - 0.001,
            0.004 * np.sin(3.1 * s) - 0.030 * s**1.3,
        ]
    )
    return mid, across


def grow(append, surface, crown, landmarks, level):
    count, spans, sides = ROPES[level]
    eye = landmarks[36:48].mean(0)
    p, n = roots(surface, crown, eye, count)
    rng = np.random.default_rng(7126)
    # The last rings gather at the end, which is blunt and round.
    t = np.append(np.linspace(0, 0.76, spans - 1), [0.93, 1.0])
    mid, across = centre_lines(p, n, eye, t, rng)
    # Fewer ropes further away have to be thicker to cover the same bed.
    radius = rng.uniform(0.0047, 0.0063, count) * (1, 1.15, 1.4, 2.0)[level]
    radius[0] = 0.0030
    size = radius[:, None] * np.interp(
        t, [0, 0.3, 0.76, 0.93, 1], [0.92, 1, 1.04, 0.84, 0.28]
    )
    size *= rng.uniform(0.83, 1.17, size.shape)
    ahead = norm(np.gradient(mid, axis=1))
    u = norm(np.cross(ahead, across[:, None] + 0.31 * n[:, None]))
    v = np.cross(ahead, u)
    # Dark where it leaves the bed, open to the sky at its end.
    out = smooth(0.12, 0.90, t)
    tone = rng.uniform(0.82, 1.16, (count, 1))
    value = (0.52 + 0.48 * out) * tone
    light = np.broadcast_to(0.20 + 0.78 * out, value.shape)
    start = rng.uniform(0.004, 0.70, (count, 1))
    # The first side comes back at the end for the seam in the UVs.
    turn = np.arange(sides + 1) * 2 * np.pi / sides
    spin = np.arange(count)[:, None] * 2.4 + 1.35 * np.arange(spans + 1)
    spoke = np.cos(turn - spin[..., None])[..., None] * u[:, :, None]
    spoke = spoke + np.sin(turn - spin[..., None])[..., None] * v[:, :, None]
    step = np.linalg.norm(np.diff(mid, axis=1), axis=2)
    far = np.pad(np.cumsum(step, axis=1), ((0, 0), (1, 0))) / STRIP[0] + start
    shape = spoke.shape[:3]
    at = np.arange(np.prod(shape)).reshape(shape)
    quads = [at[:, :-1, :-1], at[:, :-1, 1:], at[:, 1:, 1:], at[:, 1:, :-1]]
    faces = np.stack(quads, -1).reshape(-1, 4)
    # The core closes to a point just inside the open end of its sleeve.
    closed = size * np.append(np.full(spans, 0.84), 0.0)
    for row, girth in ((CORE, closed), (SLEEVE, size * 1.22)):
        if row == CORE and level > 1:
            continue
        ring = mid[:, :, None] + girth[..., None, None] * spoke
        # Keep off the neighbours of the strip by a texel and a half.
        band = np.linspace(row + 1.5, row + TILE - 1.5, sides + 1) / 1024
        uv = np.stack(np.broadcast_arrays(far[:, :, None], band), -1)
        grey = np.broadcast_to(value[:, :, None], shape).ravel()
        append(
            ring.reshape(-1, 3),
            faces,
            uv.reshape(-1, 2)[faces],
            3,
            norm(spoke + 0.38 * n[:, None, None]).reshape(-1, 3),
            np.broadcast_to(light[:, :, None], shape).ravel(),
            np.column_stack((grey, grey, grey, np.ones(len(grey)))),
        )
