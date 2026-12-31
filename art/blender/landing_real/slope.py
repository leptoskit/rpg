"""One bank with a shared row where Home can replace the distant ground."""

import layout
import numpy as np
import track
from kit import smoothstep
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt
from place.geometry import mesh


def inland(bank, ids, grid, soil, grade, level):
    # Constrain the yard boundary through the fan of triangles. The last
    # row of the Landing's tiles and both outside edges keep their spacing.
    seam, normals = track.profile()
    rim = np.vstack([seam[:, :2], [84, track.NORTH], [84, track.SOUTH]])
    edges = [(i, (i + 1) % len(rim)) for i in range(len(rim))]
    step = (0.32, 0.44, 0.61, 0.78)[level]
    y, offset = np.mgrid[-34:-5.1:step, -5:5:step]
    extra = np.column_stack([(track.trail(y) + offset).ravel(), y.ravel()])
    samples = np.vstack([grid[:, :, :2].reshape(-1, 2), extra])
    east, north = track.village(samples).T
    close = (np.minimum(abs(east - track.CUT), abs(east - 84)) < 0.12) & (north >= track.SOUTH) & (north <= track.NORTH)
    xy = np.vstack([track.local(rim), samples[~close]])
    vertices, _, faces, *_ = delaunay_2d_cdt([Vector(p) for p in xy], edges, [], 0, 1e-5)
    xy = np.asarray(vertices)
    faces = np.asarray(faces)
    x, y = xy.T
    east, north = track.village(xy).T
    height, uv, *_ = bank.surface(xy, prints=False)
    z = grade(x, y) + height - layout.ground(x, y)
    blend = smoothstep(2.8, 0, abs(east - track.CUT)) * smoothstep(track.SOUTH - 2, track.SOUTH, north)
    blend *= smoothstep(track.NORTH + 2, track.NORTH, north)
    # Wash cuts through the shoulder between roots, without lifting the
    # centre of the path or changing the seam with Home.
    shoulder = smoothstep(0.86, 2.12, abs(x - track.trail(y))) * smoothstep(-7, -12, y)
    shoulder *= smoothstep(5, 3, abs(x - track.trail(y))) * smoothstep(-36, -31, y)
    rill = 0.5 + 0.5 * np.sin(3.9 * y + 0.41 * np.cos(5.2 * x) + np.sin(1.21 * x))
    z += shoulder * (0.052 * np.sin(7.1 * x + 0.49 * y) - 0.127 * rill**4)
    z += blend * (np.interp(north, seam[:, 1], seam[:, 2]) - z)
    wear = smoothstep(1.78, 0.78, abs(x - track.trail(y)))
    colour = (0.34 + 0.68 * wear[:, None]) * [1, 0.86, 0.65]
    # The diagonal fan carries the last bank samples into the forest floor.
    across = -2 + (x + 2) * 16 / (11 - y)
    edge = bank.points[ids]
    z[y == -5] = np.interp(x[y == -5], edge[::-1, 0], edge[::-1, 2])
    tint = np.column_stack([np.interp(across, edge[::-1, 0], c) for c in bank.tint[ids][::-1].T])
    span = 5.1 + 1.23 * np.sin(1.47 * x) + 0.52 * np.cos(3.7 * x)
    colour = tint + (colour - tint) * smoothstep(0, span, -5 - y)[:, None]
    colour *= 1 - (shoulder * (0.17 + 0.32 * rill**3))[:, None]
    # The clay here wears the ground's own colour sheet, which a tint above one would have to brighten.
    colour = np.minimum(colour, 1)
    points = np.column_stack([xy, z])
    custom = np.zeros_like(points)
    for i, channel in enumerate(bank.normals[ids][::-1].T):
        custom[y == -5, i] = np.interp(x[y == -5], edge[::-1, 0], channel)
    join = (abs(east - track.CUT) < 1e-4) & (north >= track.SOUTH - 1e-4) & (north <= track.NORTH + 1e-4)
    row = np.flatnonzero(join)[np.argsort(north[join])]
    if len(row) != len(seam) or not np.allclose(north[row], seam[:, 1]):
        raise ValueError("Home join lost a sample")
    custom[row, :2] = normals[:, :2] @ track.ROTATION
    custom[row, 2] = normals[:, 2]
    cx, cy = track.village(xy[faces].mean(axis=1)).T
    yard = (cx > track.CUT) & (cx < 84) & (cy > track.SOUTH) & (cy < track.NORTH)
    for name, selection in [("clay beyond the landing", ~yard), ("clay beyond home preview", yard)]:
        used, inverse = np.unique(faces[selection], return_inverse=True)
        obj = mesh(name, soil, points[used], inverse.reshape(-1, 3), uv[used], colour[used])
        obj.data.normals_split_custom_set_from_vertices(custom[used].tolist())
        if selection is yard:
            obj["home_preview"] = True
    tree = BVHTree.FromPolygons(points, faces, all_triangles=True)

    def land(x, y):
        hit, *_ = tree.ray_cast((x, y, 10), (0, 0, -1))
        if hit is None:
            raise ValueError(f"Beyond inland clay at {(x, y)}")
        return hit.z

    return land
