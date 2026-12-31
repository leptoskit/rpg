"""Mma Nkoyo's cornrows, and the bun they are gathered into.

Her hair stands two centimetres off her skull. A bed of pulled hair fills the
lower half of that, and the rows lie in it. The rows that show in the drawing
are traced from it, and the rest are laid between them. Each one starts just
inside the hairline, among loose silver curls, and runs back to the bun. The
bun is the same braids wound round a ball behind her crown, each on its own
slant, so that they cross.

Lengths are metres from the middle of the eyes: +x is her left, +y is back and
+z is up.
"""

from itertools import pairwise

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from sculpt import smooth
from strands import norm

# The rows are cast on to the skull from here.
CENTRE = np.array([0.0, 0.074, 0.012])
# The bun, fitted as a ball to its outline in the profile and the front view.
BUN = np.array([0.0, 0.193, 0.099])
BUN_RADIUS = np.array([0.090, 0.084, 0.090])
# Half the width of a braid on the head, and of the braid in the bun.
BRAID, COIL = 0.0068, 0.0080
# How far the hair under the rows stands off the skull: on top, where they lie
# on the scalp; at the sides, where her head is widest; and at the nape.
BED = np.array([0.0025, 0.0155, 0.0264])
# A cornrow lies this much as high as a round braid of its width.
FLAT = 0.65
# Rows on each side of the nape, behind the last one traced.
NAPE = 2
# Two rows this far apart, a third of the way along, have another between.
WIDE = 0.026
# The rows end this far from the middle of the bun, as an angle seen from the
# middle of the head. The bun covers their ends.
GATHER = np.radians(29)
# The bun meets the head this far round from its top.
SEAT = np.radians(124)
NODES = 48
# Triangles in the whole groom at the closest level.
LIMIT = 26000


def inside(p, eye):
    """How far each point lies inside the hairline, in metres."""
    import nkoyo

    return 0.001 * nkoyo.scalp_edge(*(1000 * (p - eye)).T)[0]


def depth(p, eye):
    """How far the bed stands off the skull at each point."""
    across, back, up = (p - eye).T
    top, sides, nape = BED
    # From the side her hair is nearly flat over the top of her head, and
    # that is a centimetre higher than the rows where they begin.
    top = top + 0.0105 * smooth(0.045, 0.066, back)
    # It goes on rising to where the bun sits on it.
    top = top + 0.0055 * smooth(0.080, 0.100, back)
    # Her outline from the front is a finger wider than the skull behind the
    # temples, and less over the ears, where the rows are pulled back hard.
    close = smooth(0.045, 0.018, up) * smooth(0.135, 0.100, back)
    sides = sides - 0.0068 * close + 0.0015 * smooth(0.075, 0.095, up)
    bed = top + (sides - top) * smooth(0.030, 0.070, abs(across))
    # At the nape the hair is drawn up into the bun and stands off the neck.
    bed += (nape - bed) * smooth(0.125, 0.165, back) * smooth(0.045, 0.0, up)
    # It climbs from the hairline: short hair, then the rows.
    climb = 0.020 + 0.010 * smooth(0.060, 0.020, back)
    return bed * smooth(0.0, 1.0, inside(p, eye) / climb)


def root(tree, eye, angle):
    """The point on the skull just inside the hairline, this far round the crown."""
    import nkoyo

    turn = np.radians(angle)
    start = eye + [0, 0.072, 0.001 * (nkoyo.hair_edge(angle) + 14)]
    return np.array(tree.ray_cast(start, (np.sin(turn), -np.cos(turn), 0))[0])


def shell(o, L):
    """Her head swollen to the outside of her hair, for a line of sight to land on."""
    me = o.data
    p = np.array([v.co for v in me.vertices])
    n = np.array([v.normal for v in me.vertices])
    eye = L[36:48].mean(0)
    keep = inside(p, eye) > -0.03
    faces = [f.vertices[:] for f in me.polygons if all(keep[i] for i in f.vertices)]
    crest = depth(p, eye) + (0.45 + FLAT) * BRAID
    return (p + n * crest[:, None]).tolist(), faces


def sight(pixel, camera, R, eye):
    """Where a pixel of the drawing is seen from, and the way it looks."""
    import face

    turn = face.rotation(*camera[:3])
    across, up = (np.asarray(pixel) - camera[4:]) / [camera[3], -camera[3]]
    lens = np.array([[0, 0, face.DISTANCE], [across, up, -face.DISTANCE]])
    start, way = (lens @ turn @ R.T)[:, [0, 2, 1]] * [1, -1, 1] / 1000
    return eye + start, norm(way)


def traced(L, cameras, R, hair):
    """The rows drawn on the turnaround, as points on the hair of her left side."""
    import tomllib
    from pathlib import Path

    import nkoyo

    eye = L[36:48].mean(0)
    fit = tomllib.loads(Path(__file__).with_name(nkoyo.PROFILE_FIT).read_text())
    for row in fit["hair"]["row"]:
        camera = cameras[list(nkoyo.VIEWS).index(row["view"])]
        line = np.array(row["points"], float)
        run = np.r_[0, np.linalg.norm(np.diff(line, axis=0), axis=1).cumsum()]
        at = np.linspace(0, run[-1], int(run[-1] / 6) + 2)
        pixels = np.column_stack([np.interp(at, run, c) for c in line.T])
        hits = [hair.ray_cast(*sight(pixel, camera, R, eye))[0] for pixel in pixels]
        # A row may be drawn on over the bun, past the back of her head.
        seen = next((i for i, hit in enumerate(hits) if hit is None), len(hits))
        if seen < 1:
            raise ValueError("A traced row misses her hair")
        p = np.array(hits[:seen])
        # The profile may be drawn from either side. The rows are symmetric.
        p[:, 0] = abs(p[:, 0])
        yield p


def onward(d, heading, pole):
    """Carry a row on over the head, turning to the bun, until the bun covers it."""
    out = []
    for _ in range(160):
        if np.arccos(np.clip(d @ pole, -1, 1)) < GATHER:
            break
        toward = norm(pole - (pole @ d) * d)
        heading = norm(0.86 * heading + 0.14 * toward)
        d = norm(d + 0.03 * heading)
        heading = norm(heading - (heading @ d) * d)
        out.append(d)
    return np.array(out).reshape(-1, 3)


def rows(o, L, cameras, R):
    """Each cornrow as points above the skull, the way out of it, and a radius.

    They come in order round the head, from the middle of the forehead by her
    left ear to the nape and back by her right.
    """
    import nkoyo

    tree = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    eye = L[36:48].mean(0)
    centre = eye + CENTRE
    pole = norm(BUN - CENTRE)
    hair = BVHTree.FromPolygons(*shell(o, L))
    left = []
    for p in traced(L, cameras, R, hair):
        d = norm(p - centre)
        toward = norm(pole - (pole @ d[-1]) * d[-1])
        heading = norm(d[-1] - d[-4]) if len(d) > 3 else toward
        left.append(np.vstack((d, onward(d[-1], heading, pole))))
    # Behind the last traced row the nape is hidden in every view. Its rows
    # rise straight to the bun, as far apart as the others.
    last = nkoyo.scalp_edge(*(1000 * (p[0] - eye)))[1]
    for angle in np.linspace(last, 180, NAPE + 2)[1:]:
        d = norm(root(tree, eye, angle) - centre)
        toward = norm(pole - (pole @ d) * d)
        left.append(np.vstack((d[None], onward(d, toward, pole))))

    def seated(d):
        """A row in the bed, from the way each of its points lies from the middle."""
        d = d.copy()
        for _ in range(6):
            d[1:-1] = norm(0.25 * (d[:-2] + 2 * d[1:-1] + d[2:]))
        hits = [tree.ray_cast(centre, way)[0] for way in d]
        if any(hit is None for hit in hits):
            raise ValueError("A cornrow left the skull")
        p = np.array(hits)
        p = p + d * (depth(p, eye) + 0.45 * BRAID)[:, None]
        # Every row has the same number of points, evenly spaced along it.
        _, p, d = resample(None, p, d, count=NODES)
        return p, norm(d)

    # Behind her ear and at the nape the drawing has more rows than could be
    # traced. Where two are further apart than two braids, one lies between:
    # at the nape the eye went between two rows and out to the sky behind.
    left = [seated(d) for d in left]
    whole = left[:1]
    for a, b in pairwise(left):
        if np.linalg.norm(a[0][NODES // 3] - b[0][NODES // 3]) > WIDE:
            whole.append(seated(norm(a[1] + b[1])))
        whole.append(b)
    right = [seated(d * [-1, 1, 1]) for _, d in whole[-2:0:-1]]
    courses = [(p, d, np.full(NODES, BRAID)) for p, d in whole + right]
    gaps = [
        np.linalg.norm(a[0][len(a[0]) // 3] - b[0][len(b[0]) // 3])
        for a, b in zip(courses, courses[1:] + courses[:1])
    ]
    print(
        "Rows",
        len(courses),
        "apart at a third of the way, mm:",
        np.round(1000 * np.array(gaps)).astype(int).tolist(),
        flush=True,
    )
    return courses


def tube(p, out, radius, sides, whole):
    """A round tube, or the upper part of one lying in the bed."""
    along = norm(np.gradient(p, axis=0))
    side = norm(np.cross(out, along))
    up = norm(np.cross(along, side))
    span = np.pi if whole else 0.62 * np.pi
    angle = np.linspace(-span, span, sides + 1)
    normal = (
        np.cos(angle)[:, None] * up[:, None] + np.sin(angle)[:, None] * side[:, None]
    )
    points = p[:, None] + radius[:, None, None] * normal
    index = np.arange(len(p) * (sides + 1)).reshape(len(p), -1)[:-1, :-1]
    faces = index.reshape(-1, 1) + [0, sides + 1, sides + 2, 1]
    return points.reshape(-1, 3), faces


def bed(o, L):
    """The skull inside the hairline, raised by the depth of the pulled hair."""
    eye = L[36:48].mean(0)
    me = o.data
    p = np.array([v.co for v in me.vertices])
    n = np.array([v.normal for v in me.vertices])
    keep = inside(p, eye) > -0.002
    faces = [f.vertices[:] for f in me.polygons if all(keep[i] for i in f.vertices)]
    used = np.unique(np.concatenate(faces))
    index = np.full(len(p), -1)
    index[used] = np.arange(len(used))
    raised = p[used] + n[used] * depth(p[used], eye)[:, None]
    return raised, [[int(index[i]) for i in f] for f in faces]


def mass(o, L, material, cameras, R):
    """The bed, the cornrows and the bun as plain forms, to check their bulk."""
    from model import mesh

    points, faces, count = [], [], 0
    courses = rows(o, L, cameras, R)
    parts = [(*row, 6, False) for row in courses]
    parts += [(*wound, 8, True) for wound in windings(L)]
    for p, out, radius, sides, whole in parts:
        v, f = tube(p, out, radius, sides, whole)
        points.append(v)
        faces.append(f + count)
        count += len(v)
    hair = mesh("Braids", np.vstack(points), np.vstack(faces).tolist(), material, 0)
    under = mesh("Bed", *bed(o, L), material, 1)
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=32, ring_count=16, radius=1, location=L[36:48].mean(0) + BUN
    )
    core = bpy.context.object
    core.name = "Bun core"
    core.scale = BUN_RADIUS - 1.6 * COIL
    core.data.materials.append(material)
    for polygon in core.data.polygons:
        polygon.use_smooth = True
    return hair, under, core


# One crossing of the plait takes this much of a row, and a ring of the solid
# braid is cut this often along it. The braids of the bun are thicker.
PITCH, RING = 0.0090, 0.0027
BUN_PITCH, BUN_RING = 0.0135, 0.0045
# The share of white hairs in each bundle of the three plaits on the sheet,
# and the first pixel row of each. Her silver is threaded through every
# strand in locks, a little more in one strand than the next. One white
# strand among dark ones showed as dashes from across a room. In the drawing
# a sixth of a row's first third is as pale as a white hair and a fifth of
# it is dark, and more white than this made the rows a grey cap.
GREYING = {
    "silver": ((0.31, 0.25, 0.18), 0),
    "mixed": ((0.24, 0.18, 0.12), 192),
    "dark": ((0.05, 0.03, 0.03), 384),
}
PLAIT_ROWS = 192
# What her dark hair keeps of the plait's own black: a brown.
PIGMENT = (0.66, 0.465, 0.36)
# On the pictures of loose hair, a strand's alpha is its rank. The lowest rank
# keeps this much, and the ground under combed hair has a little more, so
# that it is the last thing to go.
LEAST, GROUND = 0.15, 0.20
# Where the plain brown of her brows is on the sheet: the middle of a strip
# wide enough that no small copy of the sheet mixes another colour into it.
# Beside a strip of silver, her brows went pale from across a room.
BROW = (0.84, 0.965)
# Each braid of the bun goes once round the ball. In degrees: how far its
# circle lies from its own pole, how far that pole leans from the axis of the
# bun, and towards where. Then how deep it lies under the surface of the bun,
# in mm. The last three go over the top instead, across the others.
WOUND = (
    (15, 5, 40, 2.5),
    (30, 8, 250, 4.0),
    (45, 6, 130, 2.5),
    (63, 10, 310, 4.0),
    (76, 8, 200, 2.5),
    (94, 8, 60, 4.0),
    (107, 7, 280, 2.5),
    (120, 6, 150, 4.0),
    (82, 68, 25, 1.0),
    (96, 68, 25, 1.0),
    (88, 86, 118, 1.5),
)
# The braids under those are a picture on the ball, which lies this far under
# the surface of the bun. A braid is a half tube, open below, so its edges go
# into the ball: one that stood over it could be seen through from the side.
# They run round a pole of their own, which leans this far from the axis and
# towards here.
BALL = COIL + 0.0005
UNDER = np.radians((62, 200))
# A braid of the bun is out of sight this far below where the bun is seated.
HIDDEN = np.radians(8)


def lean(tilt, turn):
    """A pole that leans from the axis of the bun, and two ways across it."""
    axis = norm(BUN - CENTRE)
    across = np.array([1.0, 0, 0])
    way = np.cos(turn) * across + np.sin(turn) * np.cross(axis, across)
    pole = np.cos(tilt) * axis + np.sin(tilt) * way
    first = norm(np.cross(pole, way))
    return pole, first, np.cross(pole, first)


def windings(L, tree=None):
    """The braids of the bun, each as points, the way out, and a radius.

    Given her head, a braid stops where it would go into it.
    """
    eye = L[36:48].mean(0)
    axis = norm(BUN - CENTRE)
    t = np.linspace(0, 2 * np.pi, 361)[:-1]
    for *angles, sunk in WOUND:
        polar, tilt, turn = np.radians(angles)
        pole, first, second = lean(tilt, turn)
        out = np.cos(polar) * pole + np.sin(polar) * (
            np.outer(np.cos(t), first) + np.outer(np.sin(t), second)
        )
        p = eye + BUN + out * (BUN_RADIUS - COIL - 0.001 * sunk)
        # All of them go on past the seat of the bun, into the hair on her
        # head: one that ended short of it left a pit where it went down.
        seen = np.arccos(np.clip(out @ axis, -1, 1)) < SEAT + HIDDEN
        if tree is not None:
            middle = eye + CENTRE
            reach = np.linalg.norm(p - middle, axis=1)
            for i, way in enumerate((p - middle) / reach[:, None]):
                hit = tree.ray_cast(middle, way)[0]
                skull = 0.0 if hit is None else np.linalg.norm(np.array(hit) - middle)
                seen[i] &= reach[i] > skull + 0.005
        if seen.all():
            # It closes on itself where it shows least, and its end is
            # tucked under its start.
            start = np.argmin(out @ axis)
            out, p = np.roll(out, -start, axis=0), np.roll(p, -start, axis=0)
            tuck = 0.007 * np.linspace(0, 1, 24)[:, None]
            out, p = (
                np.vstack((out, out[:24])),
                np.vstack((p, p[:24] - out[:24] * tuck)),
            )
        else:
            # Both ends go down into the hair on her head. Keep the longest
            # stretch that shows.
            starts = np.flatnonzero(seen & ~np.roll(seen, 1))
            runs = [int(np.argmin(np.roll(seen, -i))) for i in starts]
            start, run = max(zip(starts, runs), key=lambda pair: pair[1])
            out, p = (
                np.roll(out, -start, axis=0)[:run],
                np.roll(p, -start, axis=0)[:run],
            )
            ends = np.minimum(np.arange(run), run - 1 - np.arange(run)) / 20
            p = p - out * (0.012 * smooth(1.0, 0.0, ends))[:, None]
        yield p, out, np.full(len(p), COIL)


def thinned(share):
    """The vertex alpha that lets this share of a picture's strands through."""
    import silver

    share = np.clip(share, 0, 1)
    kept = silver.CUTOFF / (LEAST + (1 - LEAST) * (1 - share))
    return np.where(share > 0.01, kept, 0.0)


def sheet(folder):
    """Every picture on her head: three plaits, the loose hair and plain strips."""
    import coils
    import nkoyo_strands as loose
    import plait
    import silver

    rgb = np.zeros((1024, 1024, 3))
    cover = np.zeros((1024, 1024))
    normal = np.tile([0.5, 0.5, 1.0], (1024, 1024, 1))
    for share, row in GREYING.values():
        tint, ridge, _, alpha, _, _ = plait.bake(share, PIGMENT)
        band = slice(row, row + PLAIT_ROWS)
        rgb[band] = tint.reshape(PLAIT_ROWS, -1, 1024, 3).mean(1)
        normal[band] = ridge.reshape(PLAIT_ROWS, -1, 1024, 3).mean(1)
        cover[band] = alpha.reshape(PLAIT_ROWS, -1, 1024).mean(1)
    rgba, facing, rank = loose.photograph(folder)
    top = slice(576, 960)
    alpha = rgba[top, :, 3].astype(float)
    strand = rank[top, :, 1].astype(float).clip(0, 1)
    order = (rank[top, :, 0] / np.maximum(strand, 1e-4)).clip(0, 1)
    tone = rgba[top, :, :3] / np.maximum(alpha, 1e-4)[:, :, None]
    tone = silver.spread(tone, alpha > 0.5)
    facing = silver.spread(facing[top].astype(float), alpha > 0.5)
    # Light passes from one pale hair to the next many more times than the
    # render follows it. Lift the hollows, and leave the brightest turns.
    light = tone.max(axis=2, keepdims=True).clip(1e-4)
    tone = tone * plait.SILVER[0] * np.tanh(1.45 * light / plait.SILVER[0]) / light
    # A strand of low rank is the first to go as a card thins out.
    kept = strand * (LEAST + (1 - LEAST) * order)
    x, y, wide, high = loose.COMBED
    under = (slice(y - 576, y - 576 + high), slice(x, x + wide))
    kept[under] = np.maximum(kept[under], GROUND)
    for x, y in loose.CURLS:
        # Whole curls stand on a card. Their roots are in the shade.
        card = (slice(y - 576, y - 576 + loose.CURL), slice(x, x + loose.CURL))
        rise = (np.arange(loose.CURL) + 0.5) / loose.CURL
        tone[card] *= (0.70 + 0.30 * smooth(0.0, 0.5, rise))[:, None, None]
        edge = strand[card].copy()
        edge[:2], edge[-2:], edge[:, :2], edge[:, -2:] = 0, 0, 0, 0
        kept[card] = edge
    facing[:, :, 2] = np.maximum(facing[:, :, 2], 0.25)
    rgb[top], cover[top] = tone, kept
    normal[top] = 0.5 + 0.5 * norm(facing * [0.8, 0.8, 1])
    rgb[960:, 768:960], cover[960:, 768:960] = (0.070, 0.052, 0.042), 1
    rgb[960:, 960:], cover[960:, 960:] = (0.040, 0.030, 0.026), 1
    rgb = rgb / silver.HEADROOM
    image = bpy.data.images.new("Fibre density", 1024, 1024, alpha=True)
    # Store an sRGB file from linear light.
    srgb = np.where(
        rgb <= 0.0031308, rgb * 12.92, 1.055 * rgb.clip(1e-6) ** (1 / 2.4) - 0.055
    )
    pixels = np.dstack((srgb.clip(0, 1), cover.clip(0, 1)))
    image.pixels.foreach_set(pixels.astype("f").ravel())
    image.alpha_mode = "CHANNEL_PACKED"
    image.filepath_raw = str(folder / "Fibre density.png")
    image.file_format = "PNG"
    image.save()
    # Smaller copies of the sheet must let as much through as this one does.
    # Each square is its left edge, its top edge from the top of the sheet, its
    # size, and the alpha at which most cards that use it are cut.
    x, y, size = loose.FUZZ
    squares = {"fuzz": [x, 1024 - y - size, size, 0.70]}
    x, y, wide, high = loose.COMBED
    for i in range(wide // high):
        squares[f"combed{i}"] = [x + high * i, 1024 - y - high, high, 0.15]
    for i, (x, y) in enumerate(loose.CURLS):
        squares[f"curl{i}"] = [x, 1024 - y - loose.CURL, loose.CURL, silver.EDGE]
    image["alphaTiles"] = {k: [float(v) for v in at] for k, at in squares.items()}
    image["alphaRidge"] = 1.6
    relief = coils.texture(
        "Fibre normal", np.dstack((normal, np.ones((1024, 1024)))), folder, True
    )
    material = coils.material((image, relief), "Curls and fibres", silver.CUTOFF, 0.74)
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.52
    shader.inputs["Specular IOR Level"].default_value = 0.245
    # A braid is open below. Seen along the scalp, its inside is in view.
    material.use_backface_culling = False
    return material


def put(groom, points, faces, uv, normals, tint, sky, cover=1.0):
    """Add four-sided faces, each turned to face the way its hair does."""
    uv = uv.reshape(-1, 4, 2).copy()
    faces = faces.copy()
    a, b, c = (points[faces[:, k]] for k in range(3))
    back = (np.cross(b - a, c - a) * normals[faces].sum(1)).sum(1) < 0
    faces[back] = faces[back, ::-1]
    uv[back] = uv[back, ::-1]
    groom.add(points, faces, uv.reshape(-1, 2), normals, tint, cover, sky)


def resample(step, p, *fields, count=None):
    """The same course cut into even lengths, with whatever is carried along it."""
    run = np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
    at = np.linspace(0, run[-1], count or max(2, int(np.ceil(run[-1] / step)) + 1))
    cut = lambda a: np.column_stack(
        [np.interp(at, run, c) for c in np.asarray(a, float).reshape(len(p), -1).T]
    )
    return at, cut(p), *(cut(f) for f in fields)


def braid(
    groom,
    p,
    out,
    radius,
    grey,
    phase,
    sides,
    pitch,
    ring,
    shade=1.0,
    edge=0.85,
    flat=1.0,
):
    """A solid plait: the three strands cross in the form, not only the picture.

    `grey` runs from 1, where the hair is silver, to 0, where it is dark.
    `shade` darkens it, as one number or one for each point. `edge` is what
    its sides keep of that, where it turns down beside its neighbour. `flat`
    is its height as a share of a round braid's.
    """
    import plait

    shade = np.broadcast_to(np.asarray(shade, float), len(p))
    along, p, out, radius, grey, shade = resample(ring, p, out, radius, grey, shade)
    ahead = norm(np.gradient(p, axis=0))
    side = norm(np.cross(out, ahead))
    up = norm(np.cross(ahead, side))
    turn = phase + along / pitch
    point, normal = plait.lobes(p, radius, up, side, turn, sides, None)
    if flat < 1:
        # Pressed down towards the head, and its normals turned to match.
        rise = ((point - p[:, None]) * up[:, None]).sum(2)
        point = point - up[:, None] * (rise * (1 - flat))[:, :, None]
        lift = (normal * up[:, None]).sum(2)
        normal = norm(normal + up[:, None] * (lift * (1 / flat - 1))[:, :, None])
    rings = len(p) - 1
    index = np.arange((rings + 1) * (sides + 1)).reshape(rings + 1, -1)[:-1, :-1]
    faces = index.reshape(-1, 1) + [0, sides + 1, sides + 2, 1]
    # Stay inside the gutter of the sheet where the repeat comes round.
    step = np.minimum(1.0, np.diff(turn))
    start = (turn[0] + np.r_[0, step.cumsum()[:-1]]) % plait.PAIRS
    u = 128 + 128 * np.stack([start, start + step, start + step, start], axis=1)
    angle = np.linspace(-np.pi / 2, np.pi / 2, sides + 1)
    v = PLAIT_ROWS * (0.5 + angle / plait.ANGLE)
    # Each ring takes the plait nearest its share of white hair, and the
    # tint carries it the rest of the way.
    middle = 0.5 * (grey[:-1, 0] + grey[1:, 0])
    row = np.select([middle > 0.62, middle > 0.24], [0, PLAIT_ROWS], 2 * PLAIT_ROWS)
    uv = np.empty((rings, sides, 4, 2))
    uv[:, :, :, 0] = u[:, None]
    uv[:, :, :, 1] = row[:, None, None] + np.stack([v[:-1], v[:-1], v[1:], v[1:]], 1)
    tint = shade * (0.80 + 0.20 * smooth(0.0, 0.5, grey))
    crest = np.cos(angle)[None]
    put(
        groom,
        point.reshape(-1, 3),
        faces,
        uv.reshape(-1, 2) / 1024,
        normal.reshape(-1, 3),
        (tint * (edge + (1 - edge) * crest)).ravel(),
        (0.55 + 0.40 * crest * np.ones_like(tint)).ravel(),
    )


def valleys(groom, courses, rng):
    """Combed hair between each row and the next, parted down the middle.

    It is as silver as the rows it goes into, and closed from a centimetre
    in: the braids lie on it, and the parting is a line of scalp at the
    bottom of a shallow groove. Open, it showed the scalp two centimetres
    down, and the rows stood over that like pegs.
    """
    import nkoyo_strands as loose

    x, y, _, high = loose.COMBED
    period = loose.COMBED_PERIOD
    span = period * high / loose.COMBED_REPEAT
    for i, (p, out, radius, grey, bare) in enumerate(courses):
        q, away, size, pale, _ = courses[(i + 1) % len(courses)]
        length = np.linalg.norm(np.diff(p, axis=0), axis=1).sum()
        rings = int(np.ceil(length / 0.0068)) + 1
        _, a, n, radius, grey = resample(None, p, out, radius, grey, count=rings)
        _, b, m, size, pale = resample(None, q, away, size, pale, count=rings)
        gap = np.linalg.norm(b - a, axis=1)[:, None]
        across = (b - a) / gap
        # Each edge goes up inside its braid, which is open below: nothing
        # can then be seen under the edge of the braid but this hair.
        normal = norm(n + m)
        edges = (
            a + across * np.minimum(0.9 * radius, 0.46 * gap) + n * 0.12 * radius,
            b - across * np.minimum(0.9 * size, 0.46 * gap) + m * 0.12 * size,
        )
        parting = 0.5 * (edges[0] + edges[1]) - normal * 0.35 * BRAID
        points = np.stack([edges[0], parting, edges[1]], axis=1)
        run = np.r_[0, np.linalg.norm(np.diff(parting, axis=0), axis=1).cumsum()]
        index = np.arange(rings * 3).reshape(rings, 3)[:-1, :-1]
        faces = index.reshape(-1, 1) + [0, 3, 4, 1]
        start = ((run[:-1] + rng.random() * period) / period) % 1
        u = np.stack([start, start + np.diff(run) / period], axis=1)
        u = x + loose.COMBED_GUTTER + loose.COMBED_REPEAT * u.clip(0, 1.49)
        # The picture is as wide as the hair it shows. A narrow gap has only
        # the foot of it.
        reach = np.linalg.norm(points[:, [0, 2]] - parting[:, None], axis=2)
        v = np.zeros((rings, 3))
        v[:, [0, 2]] = (reach / span).clip(0.2, 1.0)
        v = y + 2 + (high - 4) * v
        uv = np.empty((rings - 1, 2, 4, 2))
        uv[:, :, :, 0] = u[:, None, [0, 1, 1, 0]]
        uv[:, :, :, 1] = np.stack([v[:-1, :-1], v[1:, :-1], v[1:, 1:], v[:-1, 1:]], 2)
        # Single hairs first, then all of them and the roots under them.
        cover = np.maximum(thinned(0.4 + 0.6 * smooth(0.0, 0.010, run)), 1 - bare)
        shade = np.stack([grey, 0.5 * (grey + pale), pale], axis=1).reshape(rings, 3)
        tint = (0.24 + 0.40 * smooth(0.0, 0.7, shade)) * [0.92, 0.80, 0.92]
        put(
            groom,
            points.reshape(-1, 3),
            faces,
            uv.reshape(-1, 2) / 1024,
            np.repeat(normal, 3, axis=0),
            tint.ravel(),
            # The partings are open to the sky where the rows are still low.
            (
                np.array([0.46, 0.50, 0.46]) + 0.25 * smooth(0.045, 0.010, run)[:, None]
            ).ravel(),
            np.repeat(cover, 3),
        )


def ball(groom, centre, radius, rng):
    """The braids under the ones that stand clear: a ball with their picture on it.

    They go round it on a slant of their own, so the solid braids cross them.
    """
    import plait

    pole, first, second = lean(*UNDER)
    count = round(np.pi * radius.mean() / (2 * COIL))
    side = np.radians(35)
    low = 2 * PLAIT_ROWS + PLAIT_ROWS * (0.5 - 0.5 * np.pi / plait.ANGLE)
    high = 2 * PLAIT_ROWS + PLAIT_ROWS * (0.5 + 0.5 * np.pi / plait.ANGLE)
    edges = np.linspace(0, np.pi, count + 1)
    # Two bands meet on one circle, but each cuts it into its own number of
    # faces, which leaves cracks. Each band goes a little way under the next.
    lap = 0.0015 / radius.mean()
    for i, (near, far) in enumerate(pairwise(edges)):
        # One crossing of the plait to each face along the band.
        around = 2 * np.pi * radius.mean() * np.sin(0.5 * (near + far))
        faces = max(6, int(np.ceil(around / BUN_PITCH)))
        t = 2 * np.pi * (rng.random() + np.arange(faces + 1) / faces)
        wheel = np.outer(np.cos(t), first) + np.outer(np.sin(t), second)
        points, normals = [], []
        for polar, sign in ((near - lap, -1), (far + lap, 1)):
            out = np.cos(polar) * pole + np.sin(polar) * wheel
            down = -np.sin(polar) * pole + np.cos(polar) * wheel
            points.append(centre + out * (radius - 0.0004 * (i % 2)))
            # Turn the light at each edge as the side of a round braid would.
            normals.append(np.cos(side) * out + sign * np.sin(side) * down)
        index = np.arange(faces)[:, None] + [0, 1, faces + 2, faces + 1]
        start = (rng.integers(plait.PAIRS) + np.arange(faces)) % plait.PAIRS
        uv = np.empty((faces, 4, 2))
        uv[:, :, 0] = 128 + 128 * (start[:, None] + [0, 1, 1, 0])
        uv[:, :, 1] = [low, low, high, high]
        put(
            groom,
            np.vstack(points),
            index,
            uv.reshape(-1, 2) / 1024,
            np.vstack(normals),
            # They are in the shade of the braids over them. As light as
            # those, the bun was one woven dome and no braid stood apart.
            0.46,
            0.30,
        )


def scalp(o, L):
    """The skin where her loose curls lie, as triangles, and how they lie there."""
    import nkoyo

    me = o.data
    p = np.array([v.co for v in me.vertices])
    n = np.array([v.normal for v in me.vertices])
    x, y, z = 1000 * (p - L[36:48].mean(0)).T
    above, angle = nkoyo.scalp_edge(x, y, z)
    keep = (z - nkoyo.curl_edge(angle) > -6) & (above < 34)
    # The hairline runs round the ear, and no hair grows on it.
    ear = np.zeros(len(p), "f")
    me.attributes["ear"].data.foreach_get("value", ear)
    thick, pale, rise, behind = nkoyo.loose(x, y, z)
    keep &= ear * behind < 0.3
    faces = [f.vertices[:] for f in me.polygons if all(keep[i] for i in f.vertices)]
    corners = [(f[0], f[k], f[k + 1]) for f in faces for k in range(1, len(f) - 1)]
    # They are thickest where the rows begin, and thin out towards the face.
    thick = thick * (0.5 + 0.5 * smooth(0.3, 1.0, rise))
    return p, n, thick, pale, np.array(corners)


def mat(groom, p, f, n, share, tint, sky, seed):
    """Lay the picture of loose curls flat on these triangles of the scalp."""
    import nkoyo_strands as loose

    x, y, _ = loose.FUZZ
    # Take the plane of each face, so that no curl is stretched round a bend.
    face = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
    axes = np.array([[1, 2], [0, 2], [0, 1]])[abs(face).argmax(axis=1)]
    q = np.take_along_axis(p[f], axes[:, None, :], axis=2) / loose.FUZZ_PERIOD
    q = q + np.array([0.37, 0.61]) * seed
    q -= np.floor(q.mean(axis=1))[:, None]
    edge = loose.FUZZ_GUTTER / loose.FUZZ_REPEAT - 0.004
    uv = loose.FUZZ_GUTTER + loose.FUZZ_REPEAT * q.clip(-edge, 1 + edge) + [x, y]
    # Each triangle owns its corners. Its picture starts somewhere else
    # than its neighbour's.
    ids = f.ravel()
    groom.add(
        p[ids],
        np.arange(len(ids)).reshape(-1, 3),
        uv / 1024,
        n[ids],
        tint[ids],
        thinned(share)[ids],
        sky,
    )


def fuzz(groom, o, L):
    """Loose curls on the skin round her hairline.

    The finest of them are painted on the skin, where they stay soft at any
    distance. These lie a millimetre over that, few and dim, so that the
    edge of her hair has some depth close to.
    """
    p, n, thick, pale, f = scalp(o, L)
    raised = p + n * (0.0010 * smooth(0.0, 0.3, thick))[:, None]
    mat(groom, raised, f, n, 0.30 * thick, 0.11 + 0.17 * pale, 0.8, 1)


def curls(groom, o, L, rng, count=160):
    """Single curls that stand clear of the skin and break the edge of her hair."""
    import nkoyo_strands as loose

    eye = L[36:48].mean(0)
    p, n, thick, pale, f = scalp(o, L)
    area = np.linalg.norm(
        np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]), axis=1
    )
    chance = area * thick[f].mean(axis=1)
    pick = rng.choice(len(f), 8 * count, p=chance / chance.sum())
    weight = rng.dirichlet(np.ones(3), len(pick))[:, :, None]
    base = (p[f[pick]] * weight).sum(1)
    normal = norm((n[f[pick]] * weight).sum(1))
    silver = (pale[f[pick]] * weight[:, :, 0]).sum(1)
    # Keep them a little apart, as many as will fit.
    kept = []
    for i, point in enumerate(base):
        if all(np.linalg.norm(point - base[j]) > 0.0065 for j in kept):
            kept.append(i)
        if len(kept) == count:
            break
    base, normal, silver = base[kept], normal[kept], silver[kept]
    # They lean the way the hair is drawn back, towards the bun.
    back = eye + BUN - base
    back = norm(back - (back * normal).sum(1)[:, None] * normal)
    size = rng.uniform(0.009, 0.015, (len(base), 1))
    up = norm(0.45 * normal + 0.80 * back + rng.normal(0, 0.18, base.shape))
    side = norm(np.cross(up, normal))
    swing = rng.uniform(-0.9, 0.9, (len(base), 1))
    side = np.cos(swing) * side + np.sin(swing) * np.cross(up, side)
    groom.cards(
        base - 0.0008 * normal,
        up * size,
        side * 0.5 * size,
        np.array(loose.CURLS)[rng.integers(len(loose.CURLS), size=len(base))],
        loose.CURL,
        normal,
        rng.uniform(0.30, 0.56, len(base)) * (0.25 + 0.75 * silver),
        0.85,
    )


def flyaways(groom, lines, rng, count, start, end=1.0, sizes=(0.010, 0.015), lift=0.8):
    """Hairs that have worked loose of the braids, between these shares of their length.

    `lift` is how far they stand out of the braid, against how far they lie along it.
    """
    import nkoyo_strands as loose

    base, up, side, normal, tint = [], [], [], [], []
    for _ in range(count):
        p, out, radius, grey = lines[rng.integers(len(lines))]
        i = rng.integers(int(start * len(p)), int(end * len(p)) - 2)
        ahead = norm(p[i + 1] - p[i])
        size = rng.uniform(*sizes)
        rise = norm(lift * out[i] + rng.uniform(-0.7, 0.7) * ahead)
        base.append(p[i] + 0.55 * radius[i] * out[i])
        up.append(rise * size)
        side.append(norm(np.cross(rise, np.cross(out[i], ahead))) * 0.5 * size)
        normal.append(out[i])
        tint.append(rng.uniform(0.26, 0.45) + 0.28 * smooth(0.2, 0.8, grey[i]))
    groom.cards(
        np.array(base),
        np.array(up),
        np.array(side),
        np.array(loose.CURLS)[rng.integers(len(loose.CURLS), size=count)],
        loose.CURL,
        np.array(normal),
        np.array(tint),
        0.8,
    )


def brows(groom, tree, L, rng):
    """Thin dark arches of flat hairs, each brow on its own traced landmarks."""
    import silver

    # Her right brow is the shorter and the more arched. The left runs on, flat.
    for marks, sign, end in ((L[21:16:-1], -1, 0.80), (L[22:27], 1, 1.0)):
        count = 110
        # From the inner end to the tail. The arch is thickest a third along.
        s = end * rng.beta(1.1, 1.25, count)
        t = np.linspace(0, 1, 4)
        thick = 0.0030 * np.interp(s / end, [0, 0.3, 0.7, 1], [0.85, 1.0, 0.6, 0.25])
        # The traced line is the top of her brow, which is a band 5 mm deep
        # at its thickest, with skin showing between its hairs.
        rise = rng.uniform(-1.6, 0.3, count) * thick
        reach = rng.uniform(0.0040, 0.0068, count) * (1 - 0.3 * s)
        # Inner hairs stand up. Further out they lie along the arch, and
        # those above and below it lean in to its middle.
        middle = rise / thick + 0.65
        lean = np.interp(s, [0, 0.25, 1], [0.9, 0.30, -0.10]) - 0.4 * middle
        lean += rng.normal(0, 0.12, count)
        base = np.column_stack(
            [np.interp(s * 4, np.arange(5), marks[:, i]) for i in range(3)]
        )
        ahead = np.column_stack(
            [np.interp(s * 4, np.arange(5), np.gradient(marks[:, i])) for i in (0, 2)]
        )
        ahead /= np.linalg.norm(ahead, axis=1)[:, None]
        over = np.column_stack((-ahead[:, 1], ahead[:, 0])) * sign
        turn = lean[:, None] * (1 - 0.35 * t)
        step = (
            ahead[:, None] * np.cos(turn)[:, :, None]
            + over[:, None] * np.sin(turn)[:, :, None]
        )
        flat = (base[:, [0, 2]] + over * rise[:, None])[:, None] + np.cumsum(
            step * (reach / 3)[:, None, None], axis=1
        )
        path = np.empty((count, 4, 3))
        for hair, line in zip(path, flat):
            for point, (x, z) in zip(hair, line):
                hit = tree.ray_cast((x, base[0, 1] - 0.05, z), (0, 1, 0), 0.12)[0]
                if hit is None:
                    raise ValueError("A brow hair missed the head")
                point[:] = hit
        path[:, :, 1] -= 0.0003 + 0.0006 * np.sin(np.pi * 0.6 * t)
        width = rng.uniform(0.00030, 0.00046, (count, 1)) * np.linspace(1, 0.3, 4)
        silver.ribbons(groom, path, width, rng.uniform(0.5, 1.0, count), BROW, L[27])


def build(o, L, folder, growth, cameras, R):
    """The whole groom as one game mesh, in the layout every head shares."""
    import coils
    import nkoyo
    import silver

    tree = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    rng = np.random.default_rng(2611)
    eye = L[36:48].mean(0)
    groom = silver.Groom()
    counted = [0]

    def tally(name):
        total = sum(sum(len(face) - 2 for face in part[1]) for part in groom.parts)
        print(name, total - counted[0], "triangles", flush=True)
        counted[0] = total

    courses, lines = [], []
    for i, (p, out, radius) in enumerate(rows(o, L, cameras, R)):
        run = np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
        # A row starts on the scalp under her loose curls, and is whole a
        # centimetre on. Thin for longer, it read as a peg.
        grown = smooth(0.0, 0.012, run)
        low = (1 - grown) * 0.8 * (depth(p, eye) + 0.45 * radius)
        p, radius = p - out * low[:, None], radius * (0.72 + 0.28 * grown)
        # Behind her ears the hair is thick and dark right to its edge.
        bare = nkoyo.loose(*(1000 * (p[0] - eye)))[1]
        # Mostly silver for the first third of it, and dark by the bun. Some
        # rows have a little more than others, and some keep it longer. The
        # rows over her forehead keep it nearly to the bun: from the front the
        # drawing's crown is silver all the way up.
        front = smooth(0.105, 0.045, p[0, 1] - eye[1])
        most = rng.uniform(0.80, 1.0) * (0.8 + 0.2 * front) * (0.3 + 0.7 * bare)
        keeps = rng.uniform(0.85, 1.2) * (0.6 + 0.4 * front)
        far, near = 0.125 + 0.050 * front**2, 0.030 + 0.030 * front**2
        grey = most * smooth(far * keeps, near * keeps, run)
        courses.append((p, out, radius, grey, bare))
        lines.append((p, out, radius, grey))
        # The rows at the nape are seen only from behind.
        nape = p[0, 2] < eye[2]
        sides, ring = (3, 1.4 * RING) if nape else (4, RING)
        # Its first centimetre is in the shade of the curls over it.
        shade = 0.75 + 0.25 * smooth(0.0, 0.014, run)
        braid(
            groom, p, out, radius, grey, 1.37 * i, sides, PITCH, ring, shade, flat=FLAT
        )
    tally("Rows")
    valleys(groom, courses, rng)
    tally("Valleys")
    wound = list(windings(L, tree))
    for i, (p, out, radius) in enumerate(wound):
        # One or two of them still have silver in them.
        grey = np.full(len(p), 0.34 if i in (2, 9) else 0.12)
        # Each one turns down into the dark between it and the next.
        braid(groom, p, out, radius, grey, 2.3 * i, 4, BUN_PITCH, BUN_RING, 0.9, 0.55)
        lines.append((p, out, radius, grey))
    ball(groom, eye + BUN, BUN_RADIUS - BALL, rng)
    tally("Bun")
    fuzz(groom, o, L)
    tally("Curls on the skin")
    curls(groom, o, L, rng)
    flyaways(groom, lines, rng, 36, 0.25)
    # Most of what has worked loose is the silver, where the rows begin.
    flyaways(groom, lines[: len(courses)], rng, 64, 0.04, 0.45, (0.008, 0.012), 0.5)
    # And the curls she never braided in lie over the first of each row. They
    # lie: standing, they put a roll a centimetre proud along her hairline.
    flyaways(groom, lines[: len(courses)], rng, 56, 0.0, 0.14, (0.011, 0.016), 0.35)
    tally("Curls on cards")
    brows(groom, tree, L, rng)
    silver.lashes(groom, L, rng)
    tally("Brows and lashes")
    return coils.assemble(groom.parts, [sheet(folder)], limit=LIMIT)
