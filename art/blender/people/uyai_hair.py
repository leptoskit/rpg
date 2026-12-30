"""Two small gathered puffs on the same curl atlas and draw as the scalp."""

import bmesh
import boy_game
import numpy as np
import tufts
from sculpt import smooth
from strands import norm, scatter


def growth(surface, landmarks):
    roots, beard, lengths = boy_game.curls(surface, landmarks)
    x, y, z = (surface[0] - landmarks[36:48].mean(0)).T
    # A slightly wandering parting from hairline to nape. The roots near
    # it are very short, with a few curls still crossing the bare skin.
    line = z - 0.071 + 0.012 * (x / 0.052) ** 2
    line += 0.0028 * np.sin(371 * x + 94 * y) + 0.0016 * np.sin(810 * x + 270 * z)
    front = smooth(0.068, 0.033, y) * smooth(-0.015, 0.008, line)
    roots = np.maximum(roots, 0.94 * front)
    lengths = np.maximum(lengths, 0.012 * front)
    distance = abs(x + 0.0014 * np.sin(y * 109) + 0.0007 * np.sin(183 * y + 0.5))
    part = smooth(0.00048, 0.0037, distance)
    roots = np.maximum(roots, 0.94 * smooth(0.095, 0.106, z))
    roots *= (0.265 + 0.735 * part) * smooth(-0.076, -0.048, z)
    lengths *= (0.36 + 0.24 * smooth(0.02, 0.071, abs(x))) * (0.28 + 0.72 * part)
    return roots, beard, lengths


def puff(side, level):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3 if level == 0 else 2, radius=1)
    bm.verts.index_update()
    n = np.array([v.co[:] for v in bm.verts])
    f = np.array([[v.index for v in face.verts] for face in bm.faces])
    bm.free()
    x, y, z = n.T
    r = (
        1
        + 0.06 * np.cos(6 * x + 4 * y) * np.sin(7 * z + side)
        + 0.055 * np.sin(8 * y + 3 * z)
    )
    p = n * r[:, None] * [0.034, 0.037, 0.039]
    p[:, 0] += side * 0.077
    p[:, 1] += 0.037 + 0.006 * side
    p[:, 2] += 0.951 + 0.005 * side
    return p, n, f


def fringe(append, p, n, faces, mask):
    """Small loose arcs falling forward onto the forehead, from actual roots."""
    rng = np.random.default_rng(65)
    area = smooth(0.00, -0.035, p[:, 1]) * smooth(0.966, 0.955, p[:, 2])
    area *= smooth(0.19, 0.32, mask) * smooth(0.073, 0.038, abs(p[:, 0]))
    root, normal = scatter(rng, (p, n, faces, None), area, 51)
    across = norm(np.cross(normal, [0, 0, 1]))
    down = np.cross(normal, across)
    t = np.linspace(0, 1, 9)[None, :]
    phase = t * rng.uniform(4.3, 7.5, (len(root), 1))
    r = rng.uniform(0.0014, 0.0031, (len(root), 1))
    u = r * (1 - np.cos(phase)) * rng.choice([-1, 1], (len(root), 1))
    v = r * np.sin(phase) + t * rng.uniform(0.0055, 0.0095, (len(root), 1))
    paths = (
        root[:, None] + across[:, None] * u[:, :, None] + down[:, None] * v[:, :, None]
    )
    paths += normal[:, None] * (0.0026 * np.sin(2.4 * t[:, :, None]) - 0.00018)
    side = norm(np.cross(np.gradient(paths, axis=1), normal[:, None]))
    offset = side * (1 - 0.73 * t[:, :, None]) * 0.000178
    points = np.stack([paths - offset, paths + offset], axis=2).reshape(-1, 3)
    base = (np.arange(len(root) * 9).reshape(-1, 9)[:, :-1] * 2).ravel()
    tri = base[:, None] + [0, 1, 3, 2]
    uv = np.tile(
        [[0.95, 0.95], [0.98, 0.95], [0.98, 0.98], [0.95, 0.98]], (len(tri), 1)
    )
    append(points, tri, uv, 4, np.repeat(normal, 18, axis=0), 0.52)


class Puffs:
    """Pass the union of scalp and gathered ends to the boy's hook scatter."""

    DEPTHS = tufts.DEPTHS
    SHELL = tufts.SHELL
    GROUND = tufts.GROUND
    HOOK_CUTOFF = tufts.HOOK_CUTOFF
    underlayer = tufts.underlayer
    core = tufts.core
    alpha_tiles = tufts.alpha_tiles
    shade = tufts.shade
    project = tufts.project

    @staticmethod
    def cards(append, p, n, faces, mask, distance, level):
        if level == 0:
            fringe(append, p, n, faces, mask)
        for side in (-1, 1):
            q, normal, tri = puff(side, level)
            # A dark tight bed and a broken outer layer. Each triangle
            # takes its own projection axis so the curls keep their scale.
            axis = np.argmax(abs(normal[tri].mean(1)), axis=1)
            uv = (
                np.take_along_axis(
                    q[tri], np.array([[1, 2], [0, 2], [0, 1]])[axis, None, :], axis=2
                )
                / 0.069
            )
            uv -= np.floor(uv.mean(1))[:, None, :]
            for scale, shade, coverage, light in (
                (-0.0032, 0.20, 2.1, 0.54),
                (0, 0.30, 1.09, 0.70),
            ):
                coords = np.clip(
                    (uv + scale * 46) * 0.5 + [0.25, 0.125],
                    [0.004, 0.004],
                    [0.996, 0.746],
                )
                tint = np.tile([shade, shade, shade, coverage], (len(q), 1))
                append(q + scale * normal, tri, coords, 0, normal, light, tint)
            faces = np.vstack([faces, tri + len(p)])
            p, n = np.vstack([p, q]), np.vstack([n, normal])
            mask = np.r_[mask, np.ones(len(q))]
            distance = np.r_[distance, np.full(len(q), 0.018)]

        def ends(points, faces, uv, slot, normals, light, rgba):
            cards = points.reshape(-1, 4, 3)
            start = cards[:, :2].mean(1)
            puff_edge = smooth(0.062, 0.083, abs(start[:, 0])) * smooth(
                -0.015, 0.024, start[:, 1]
            )
            lift = smooth(0.931, 0.991, start[:, 2])
            rough = np.sin(700 * start[:, 0] + 296 * start[:, 1] + 510 * start[:, 2])
            cards[:, 2:] += (cards[:, 2:] - cards[:, :2][:, ::-1]) * (
                puff_edge * (0.10 + 0.45 * lift + 0.27 * rough)
            )[:, None, None]
            for edge in (cards[:, :2], cards[:, 2:]):
                edge += (
                    0.22
                    * puff_edge[:, None, None]
                    * (edge.mean(1, keepdims=True) - edge)
                )
            rgba[:, 3] *= 0.61 + 0.062 * np.repeat(puff_edge, 4)
            rgba[:, :3] *= np.repeat(1 + 0.36 * puff_edge, 4)[:, None]
            append(points, faces, uv, slot, normals, light, rgba.copy())
            if level == 0:
                # A few fine offset hooks at the light-catching outer edge.
                chosen = np.flatnonzero((puff_edge > 0.87) & (lift > 0.39))
                chosen = chosen[np.linspace(0, len(chosen) - 1, 64, dtype=int)]
                ids = (chosen[:, None] * 4 + np.arange(4)).ravel()
                extra = 0.68 * cards[chosen] + 0.32 * start[chosen, None]
                extra += np.array([0.0019, -0.0022, 0.0015])
                append(
                    extra.reshape(-1, 3),
                    np.arange(len(ids)).reshape(-1, 4),
                    uv[chosen],
                    slot,
                    normals[ids],
                    light[ids],
                    rgba[ids],
                )

        tufts.cards(ends, p, norm(n), faces, mask, distance, level)
