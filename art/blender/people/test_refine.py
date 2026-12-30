"""Check the outline refit on an egg, without Blender or the face scans."""

import unittest
from types import SimpleNamespace

import numpy as np
import outline
import refine

DISTANCE = 1320


def rotation(yaw, pitch, roll):
    s, c = np.sin(np.radians(yaw)), np.cos(np.radians(yaw))
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def project(p, camera):
    q = p @ rotation(*camera[:3]).T
    scale = [camera[3], -camera[3]]
    return q[:, :2] * scale / (1 - q[:, 2:] / DISTANCE) + camera[4:]


FACE = SimpleNamespace(DISTANCE=DISTANCE, rotation=rotation, project=project)
FRONT = np.array([0, 0, 0, 2.0, 300, 300])


def egg(width):
    """A closed grid of quads. ``width`` scales only its lower half."""
    rows, columns = 25, 36
    up = np.linspace(0.05, np.pi - 0.05, rows)
    turn = np.arange(columns) * 2 * np.pi / columns
    t, a = np.meshgrid(up, turn, indexing="ij")
    y = 90 * np.cos(t)
    x = 60 * np.sin(t) * np.sin(a) * np.where(y < 0, width, 1)
    points = np.column_stack(
        (x.ravel(), y.ravel(), (60 * np.sin(t) * np.cos(a)).ravel())
    )
    faces = [
        (
            r * columns + c,
            (r + 1) * columns + c,
            (r + 1) * columns + (c + 1) % columns,
            r * columns + (c + 1) % columns,
        )
        for r in range(rows - 1)
        for c in range(columns)
    ]
    return points, faces


def jaw(width):
    """Pixels down the right and up the left of the lower half."""
    t = np.linspace(np.pi / 2 + 0.15, np.pi - 0.3, 12)
    side = np.column_stack((60 * width * np.sin(t), 90 * np.cos(t), 0 * t))
    return [project(side * [s, 1, 1], FRONT) for s in (1, -1)]


class Refit(unittest.TestCase):
    def setUp(self):
        self.points, self.faces = egg(1.0)
        self.surface = outline.Surface(self.faces, np.ones(len(self.points), bool))

    def miss(self, points, width):
        found = [
            outline.match(self.surface, points, FRONT, FACE, arc, inside=(300, 300))
            for arc in jaw(width)
        ]
        return np.concatenate([m["distance"] for m in found]) / FRONT[3]

    def test_sign_says_which_side(self):
        self.assertGreater(self.miss(self.points, 0.8).mean(), 5)
        self.assertLess(self.miss(self.points, 1.2).mean(), -5)

    def test_bend_reaches_a_narrow_jaw_and_stays_symmetric(self):
        view = {
            "inside": (300, 300),
            "arcs": [(arc, 1.0) for arc in jaw(0.8)],
            "marks": [(0, *project(self.points[:1], FRONT)[0], 1.0)],
        }
        options = {
            "steps": 10,
            "camera": [50, 50, 50, 500, 20, 20],
            "tolerance": 3.0,
            "controls": 60,
            "pool_end": len(self.points),
            "hold": 0.02,
            "anchor": 0,
            "free_depth": -500,
            "depth": 0.05,
            "bend": 1.0,
        }
        moved, _ = refine.bend(
            self.points, self.surface, [view], [FRONT], FACE, options
        )
        self.assertLess(np.abs(self.miss(moved, 0.8)).mean(), 1.0)
        shift = moved - self.points
        columns = 36
        row = np.arange(18 * columns, 19 * columns)
        partner = 18 * columns + (-np.arange(columns)) % columns
        np.testing.assert_allclose(shift[row], shift[partner] * [-1, 1, 1], atol=1e-6)
        # Sideways only: one front view says nothing about depth.
        self.assertLess(np.abs(shift[:, 2]).max(), 1.5)

    def test_within_follows_a_hollow_outline(self):
        notch = [[0, 0], [10, 0], [10, 10], [5, 4], [0, 10]]
        points = [[5, 2], [5, 6], [1, 7], [9, 7], [-1, 5], [11, 5]]
        found = outline.within(points, notch).tolist()
        self.assertEqual(found, [True, False, True, True, False, False])

    def test_globe_moves_as_one_and_the_lid_follows(self):
        rng = np.random.default_rng(4)
        way = rng.normal(size=(770, 3))
        way /= np.linalg.norm(way, axis=1, keepdims=True)
        head = np.zeros((11248 + 2 * 770, 3)) + [0, 0, -400]
        globes = ((11248, 12018), (12018, 12788))
        lids = (11000, 11001)
        for (a, b), x, lid in zip(globes, (32, -32), lids, strict=True):
            head[a:b] = way * 12 + [x, 0, 0]
            head[lid] = [x, 0, 12.5]
        moved = refine.seat_eyes(
            head, head, globes, ((368, 300), (232, 300)), FRONT, FACE
        )
        for (a, b), x, lid in zip(globes, (34, -34), lids, strict=True):
            centre, radius = refine.ball(moved[a:b])
            self.assertAlmostEqual(radius, 12, places=5)
            self.assertAlmostEqual(centre[0], x, delta=0.4)
            self.assertAlmostEqual(np.linalg.norm(moved[lid] - centre), 12.5, places=5)


if __name__ == "__main__":
    unittest.main()
