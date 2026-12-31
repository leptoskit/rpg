"""Seat the two overlapping ends of Dad's wrapper over the fixed thighs."""

import cloth
import numpy as np
from sculpt import smooth
from skin_from_target import sample


def drape(person, pose, placed, shape, *, fitted=None):
    """Arrange the visible 85 cm below the tied fold and press the palms last.

    fitted is the wearer's whole body and the seat, both as they are in this
    pose. With them the slack beside and behind the thighs is laid in broad
    folds that clear both, and the outer end lies clear of the cloth under
    it. Without them the slack stays as the cloth fell, which leaves a
    crumpled band where the two ends meet it, and the two ends share one
    place wherever a palm presses them.
    """
    v, u = np.mgrid[0 : 1 : complex(shape[0]), 0 : 1 : complex(shape[1])]
    h, w = placed.shape[:2]
    grid = sample(placed, np.stack((u * (w - 1), v * (h - 1)), 2)).astype(float)
    flat = np.stack((u * 1.54, v * 0.85), 2)
    x, y, z = grid.transpose(2, 0, 1)
    # Clearance as the calves pivot back on rising.
    x += (
        np.sign(x)
        * smooth(0.04, 0.12, abs(x))
        * smooth(0.4, 0.16, z)
        * smooth(-0.13, -0.30, y)
        * 0.026
    )
    for top in (False, True):
        # Express the fold pitch in the 74 intervals of the master cut.
        j = (1 - u if top else u) * 74
        overlap = smooth(22, 12, j) * smooth(0, 0.20, v)
        s = v * 0.85
        across = (1 if top else -1) * (
            0.111
            - 0.0180 * j
            - 0.061 * np.sin(3.9 * v - 0.46) * smooth(0.1, 0.54, s)
            + 0.007 * np.cos(0.85 * j + 3 * v)
        )
        rise = smooth(0.04, 0.22, s)
        side = smooth(0.14, 0.20, abs(across))
        # Each warp turns over the knee and hangs from there. The outer
        # one starts farther around the hip and ends in a diagonal edge.
        along = (
            s
            - 0.028
            - 0.075 * side
            - 0.013 * np.cos(j * 0.40)
            - (0.135 if top else 0.071) * smooth(15, -1, j)
        )
        stations = [0, 0.07, 0.16, 0.28, 0.345, 0.39, 0.43, 0.50, 0.64, 0.85]
        front = np.interp(
            along,
            stations,
            [
                -0.126,
                -0.181,
                -0.27,
                -0.385,
                -0.447,
                -0.477,
                -0.485,
                -0.477,
                -0.446,
                -0.420,
            ],
        )
        height = np.interp(
            along,
            stations,
            [0.616, 0.57, 0.557, 0.537, 0.529, 0.498, 0.461, 0.393, 0.258, 0.15],
        )
        fold = 0.014 * np.sin(j * 1.18 + v * 5) + 0.009 * np.sin(j * 0.87 - v * 3)
        bend = smooth(0.285, 0.441, along)
        height += ((0.006 if top else -0.003) + fold) * (1 - bend)
        front -= ((0.008 if top else -0.004) + fold) * bend
        front += side * 0.066 * rise
        height -= side * 0.04 * rise
        height += 0.009 * smooth(0.33, 0.41, -front) * smooth(0.49, 0.43, -front)
        height -= (
            0.054
            * smooth(0.094, 0.022, abs(across))
            * np.exp(-(((front + 0.33) / 0.046) ** 2))
        )
        guide = np.stack((across, front, height), 2)
        grid += overlap[:, :, None] * (guide - grid)
    y += smooth(0.39, 0.225, z) * smooth(-0.32, -0.22, y) * 0.031
    z -= 0.013 * smooth(0.082, 0.02, abs(x)) * np.exp(-(((y + 0.333) / 0.052) ** 2))

    def slack(x, y):
        return 0.007 * float(smooth(0.073, 0.03, abs(x)))

    pressed = cloth.settle_pose(
        person, pose, ["hand_l", "hand_r"], points=grid, flat=flat, ease=slack
    )
    if not fitted:
        return smooth_sides(pressed, flat)
    fair(pressed, flat, loose(pressed, u, v), fitted)
    pressed = cloth.settle_pose(
        person, pose, ["hand_l", "hand_r"], points=pressed, flat=flat, ease=slack
    )
    part(pressed, flat)
    return pressed


def loose(grid, u, v):
    """How far each crossing may move when the slack is laid in folds.

    Not at all where an end was laid by hand, nor where the cloth lies on
    such an end or under it: the two layers of the overlap stay as they were.
    """
    j = np.minimum(u, 1 - u) * 74
    # The first row is tied into the fold at his waist.
    free = smooth(11, 17, j) * smooth(0.0, 0.05, v)
    for half in (u < 0.5, u >= 0.5):
        laid = grid[(j <= 12) & ~half]
        gap = np.linalg.norm(grid[half][:, None] - laid[None], axis=2).min(1)
        free[half] *= smooth(0.025, 0.05, gap)
    return free


def part(grid, flat, gap=0.004, passes=8):
    """Lift the outer end off the cloth it lies on, and press that down, until they are gap apart.

    The last columns are the outer end, and the first are what it lies on.
    Each pass moves every crossing of one that is closer than gap to the
    face of the other, each half the way, and restores the lengths. Where
    the outer end is tucked well under the other at his waist it stays so.
    """
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from thread_length import constrain

    rows, cols = grid.shape[:2]
    # The outer end as far as it was laid by hand, and the inner one past
    # where the hand let go of it.
    inner, outer = round(0.35 * cols), cols - round(0.22 * cols)
    # Out from him, over his lap and down in front of his knees.
    outward = Vector((0, -0.6, 0.8))
    tucked = -0.012

    def sheet(first, last):
        wide = last - first
        faces = [
            (i, i + 1, i + 1 + wide, i + wide)
            for i in range(wide * (rows - 1))
            if (i + 1) % wide
        ]
        return BVHTree.FromPolygons(grid[:, first:last].reshape(-1, 3).tolist(), faces)

    def closest():
        """How far each crossing of the outer half stands off the inner, where it lies on it."""
        under = sheet(0, inner)
        for point in grid[:, outer:].reshape(-1, 3):
            hit, normal, _, _ = under.find_nearest(Vector(point), 0.03)
            if hit is None:
                continue
            if normal.dot(outward) < 0:
                normal = -normal
            apart = Vector(point) - hit
            off = apart.dot(normal)
            if off > tucked and (apart - off * normal).length < 0.012:
                yield off

    before = min(closest(), default=np.inf)
    moved = set()
    for _ in range(passes):
        for other, first, last, side in (
            (sheet(0, inner), outer, cols, 1),
            (sheet(outer, cols), 0, inner, -1),
        ):
            for row in range(rows):
                for col in range(first, last):
                    point = Vector(grid[row, col])
                    hit, normal, _, _ = other.find_nearest(point, 0.03)
                    if hit is None:
                        continue
                    if normal.dot(outward) < 0:
                        normal = -normal
                    apart = point - hit
                    off = side * apart.dot(normal)
                    beside = (apart - apart.dot(normal) * normal).length
                    if tucked < off < gap and beside < 0.012:
                        grid[row, col] += side * 0.5 * (gap - off) * np.array(normal)
                        moved.add((row, col))
        constrain(grid, flat)
    print(
        "Parted the overlap at",
        len(moved),
        "crossings, least gap mm",
        round(1000 * float(before), 1),
        "then",
        round(1000 * float(min(closest(), default=np.inf)), 1),
        flush=True,
    )


def solid(obj):
    """How far a point is outside a closed posed object, and the way out of it."""
    from itertools import pairwise

    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    shown = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = shown.to_mesh()
    points = [obj.matrix_world @ vertex.co for vertex in mesh.vertices]
    faces = [polygon.vertices[:] for polygon in mesh.polygons]
    shown.to_mesh_clear()
    tree = BVHTree.FromPolygons(points, faces)
    # Whichever way its faces are wound, the volume they enclose says which side is out.
    volume = sum(
        points[face[0]].dot(points[a].cross(points[b]))
        for face in faces
        for a, b in pairwise(face[1:])
    )
    sign = 1.0 if volume > 0 else -1.0

    def outside(point):
        hit, normal, _, _ = tree.find_nearest(Vector(point), 0.12)
        if hit is None:
            return np.inf, None, None
        return sign * (Vector(point) - hit).dot(normal), hit, sign * normal

    return outside


def fair(grid, flat, free, obstacles, room=0.004, passes=400):
    """Let the slack lie in broad folds, clear of the body and the seat.

    Restoring thread lengths alone leaves the slack as a zigzag one crossing
    wide. Each pass takes that out of the cloth, as its stiffness in bending
    would, pushes it out of what it has entered, and restores the lengths.
    free is how far each crossing may move. Where it is nothing the crossing
    stays exactly where it was, and so does what is sat on.
    """
    from thread_length import constrain

    solids = [solid(obj) for obj in obstacles]
    free = np.array(free, dtype=float)
    for index in np.ndindex(free.shape):
        if free[index] and all(s(grid[index])[0] < 2 * room for s in solids):
            free[index] = 0
    held = free[:, :, None]
    start = grid.copy()

    def bent(points):
        wide = np.pad(points, ((1, 1), (1, 1), (0, 0)), mode="edge")
        around = wide[1:-1, :-2] + wide[1:-1, 2:] + wide[:-2, 1:-1] + wide[2:, 1:-1]
        return around / 4 - points

    for step in range(passes):
        # Out with the shortest waves, and back with the long ones they took along.
        grid += 0.5 * held * bent(grid)
        grid -= 0.52 * held * bent(grid)
        if step % 2 == 0 or step == passes - 1:
            for index in zip(*np.nonzero(free), strict=True):
                for outside in solids:
                    off, hit, normal = outside(grid[index])
                    if off < room:
                        grid[index] = hit + normal * room
        constrain(grid, flat)
        grid[free == 0] = start[free == 0]
    moved = np.linalg.norm(grid - start, axis=2)
    print(
        "Faired folds",
        int(np.count_nonzero(free)),
        "crossings, moved mm mean",
        round(1000 * float(moved[free > 0].mean()), 1),
        "most",
        round(1000 * float(moved.max()), 1),
        flush=True,
    )


def smooth_sides(grid, flat):
    """Take the points off the two flanks, keeping the front overlap."""
    from thread_length import constrain

    x, _, z = grid.transpose(2, 0, 1)
    flank = smooth(0.122, 0.17, abs(x)) * smooth(0.536, 0.432, z)
    for _ in range(4):
        mid = grid[1:-1, 1:-1]
        mean = (
            grid[1:-1, :-2] + grid[1:-1, 2:] + grid[:-2, 1:-1] + grid[2:, 1:-1]
        ) * 0.25
        mid += 0.56 * flank[1:-1, 1:-1, None] * (mean - mid)
    constrain(grid, flat)
    return grid
