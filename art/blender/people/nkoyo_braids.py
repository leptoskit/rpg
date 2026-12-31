"""Mma Nkoyo's cornrows, and the bun they are gathered into.

Her hair stands two centimetres off her skull. A bed of pulled hair fills the
lower half of that, and the rows lie in it. Every row starts just inside the
hairline and runs straight to the bun, like a line of longitude to a pole. The
bun is one long braid wound round a ball that sits behind her crown.

Lengths are metres from the middle of the eyes: +x is her left, +y is back and
+z is up.
"""

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from sculpt import smooth
from strands import norm

# The rows are cast on to the skull from here.
CENTRE = np.array([0.0, 0.074, 0.012])
# The bun, fitted as a ball to its outline in the profile and the front view.
BUN = np.array([0.0, 0.186, 0.099])
BUN_RADIUS = np.array([0.090, 0.084, 0.090])
# Half the width of a braid on the head, and of the braid in the bun.
BRAID, COIL = 0.0075, 0.0080
# How far the bed of pulled hair stands off the skull.
BED = 0.0120
ROWS = 32
# The rows end this far from the middle of the bun, as an angle seen from the
# middle of the head. The bun covers their ends.
GATHER = np.radians(29)
# The bun meets the head this far round from its top.
SEAT = np.radians(124)
NODES = 60


def inside(p, eye):
    """How far each point lies inside the hairline, in metres."""
    import nkoyo

    return 0.001 * nkoyo.scalp_edge(*(1000 * (p - eye)).T)[0]


def depth(p, eye):
    """How far the bed stands off the skull at each point."""
    across, back, up = (p - eye).T
    # At the nape the hair is drawn up into the bun and stands off the neck.
    # Over the ears the rows are pulled back hard and bulge.
    drawn = 1 + 1.2 * smooth(0.125, 0.165, back) * smooth(0.045, 0.0, up)
    drawn += 0.5 * smooth(0.050, 0.072, abs(across)) * smooth(0.075, 0.050, up)
    # In front it climbs slowly from the hairline: short hair, then the rows.
    climb = 0.020 + 0.022 * smooth(0.060, 0.020, back)
    return BED * drawn * smooth(0.0, 1.0, inside(p, eye) / climb)


def starts(tree, eye):
    """Roots evenly spaced round the hairline, a centimetre inside it."""
    import nkoyo

    angle = np.linspace(-180, 180, 721)
    turn = np.radians(angle)
    height = 0.001 * (nkoyo.hairline(angle) + 9)
    origin = eye + np.column_stack((0 * turn, 0.072 + 0 * turn, height))
    ahead = np.column_stack((np.sin(turn), -np.cos(turn), 0 * turn))
    loop = np.array([tree.ray_cast(a, d)[0] for a, d in zip(origin, ahead)], float)
    along = np.r_[0, np.linalg.norm(np.diff(loop, axis=0), axis=1).cumsum()]
    # Half a step from the middle, so a parting runs down the forehead.
    at = (np.arange(ROWS) + 0.5) * along[-1] / ROWS
    at = (np.interp(0, angle, along) + at) % along[-1]
    return np.column_stack([np.interp(at, along, c) for c in loop.T]), along[-1]


def rows(o, L):
    """Each cornrow as points above the skull, the way out of it, and a radius."""
    tree = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    eye = L[36:48].mean(0)
    centre = eye + CENTRE
    axis = norm(BUN - CENTRE)
    across = np.array([1.0, 0, 0])
    over = np.cross(axis, across)
    roots, length = starts(tree, eye)
    print("Hairline", round(length * 1000), "mm,", ROWS, "rows", flush=True)
    t = np.linspace(0, 1, NODES)
    for root in roots:
        toward = norm(root - centre)
        tilt = np.arccos(np.clip(toward @ axis, -1, 1))
        around = np.arctan2(toward @ over, toward @ across)
        polar = tilt + (GATHER - tilt) * t
        ray = np.outer(np.cos(polar), axis) + np.sin(polar)[:, None] * (
            np.cos(around) * across + np.sin(around) * over
        )
        hits = [tree.ray_cast(centre, d)[0] for d in ray]
        if any(hit is None for hit in hits):
            raise ValueError("A cornrow left the skull")
        p = np.array(hits)
        for _ in range(12):
            p[1:-1] = 0.25 * (p[:-2] + 2 * p[1:-1] + p[2:])
        out = norm(p - centre)
        run = np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
        # A row starts as a wisp and is full within a few centimetres.
        radius = BRAID * (0.3 + 0.7 * smooth(0, 0.035, run))
        lift = depth(p, eye) + 0.45 * radius
        yield p + out * lift[:, None], out, radius


def bun(L):
    """One braid wound from the top of the bun down to where it meets the head."""
    eye = L[36:48].mean(0)
    axis = norm(BUN - CENTRE)
    across = np.array([1.0, 0, 0])
    over = np.cross(axis, across)
    reach = BUN_RADIUS.mean() - COIL
    turns = reach * SEAT / (2 * COIL * 0.94)
    polar = np.linspace(np.radians(6), SEAT, int(turns * 40))
    around = 2 * np.pi * turns * polar / SEAT
    # The windings are not laid by a machine.
    polar = polar + 0.035 * np.sin(1.7 * around) + 0.02 * np.sin(0.61 * around + 1)
    out = (
        np.outer(np.cos(polar), axis)
        + np.outer(np.sin(polar) * np.cos(around), across)
        + np.outer(np.sin(polar) * np.sin(around), over)
    )
    p = eye + BUN + out * (BUN_RADIUS - COIL)
    return p, out, np.full(len(polar), COIL)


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


def mass(o, L, material):
    """The bed, the cornrows and the bun as plain forms, to check their bulk."""
    from model import mesh

    points, faces, count = [], [], 0
    parts = [(*row, 6, False) for row in rows(o, L)] + [(*bun(L), 8, True)]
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
