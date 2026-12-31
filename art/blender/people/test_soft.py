"""Check the soft-line fit on a small synthetic mesh, without Blender or ICT."""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import soft

SPOKES = 16


def disc(rows=5):
    """Rings of vertices round a hole, one millimetre apart, joined by quads."""
    angle = np.linspace(0, 2 * np.pi, SPOKES, endpoint=False)
    points = np.vstack(
        [
            np.column_stack(
                ((4 + k) * np.cos(angle), (4 + k) * np.sin(angle), 0 * angle)
            )
            for k in range(rows)
        ]
    )
    faces = [
        [
            k * SPOKES + i,
            k * SPOKES + (i + 1) % SPOKES,
            (k + 1) * SPOKES + (i + 1) % SPOKES,
            (k + 1) * SPOKES + i,
        ]
        for k in range(rows - 1)
        for i in range(SPOKES)
    ]
    return points, faces


def lens(yaw):
    """A camera with no perspective, turned about the upright axis."""
    c, s = np.cos(np.radians(yaw)), np.sin(np.radians(yaw))
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


FACE = SimpleNamespace(
    rotation=lambda yaw, pitch, roll: lens(yaw),
    project=lambda p, camera: (
        (p @ lens(camera[0]).T)[:, :2] * [camera[3], -camera[3]] + camera[4:]
    ),
)
FRONT, TURNED = np.array([0, 0, 0, 2.0, 100, 100]), np.array([30, 0, 0, 2.0, 300, 100])


def circle(radius, camera):
    angle = np.linspace(0, 2 * np.pi, 90, endpoint=False)
    ring = radius * np.column_stack((np.cos(angle), np.sin(angle), 0 * angle))
    return FACE.project(ring, camera).tolist()


class Rows(unittest.TestCase):
    def test_rings_step_outward_one_row_at_a_time(self):
        points, faces = disc()
        loop = np.arange(SPOKES)
        for k, row in enumerate(soft.rings(faces, points, loop, 3), start=1):
            self.assertEqual(len(row), SPOKES)
            np.testing.assert_allclose(np.linalg.norm(points[row], axis=1), 4 + k)

    def test_rings_leave_the_inside_of_a_loop_alone(self):
        points, faces = disc()
        loop = np.arange(2 * SPOKES, 3 * SPOKES)
        first = soft.rings(faces, points, loop, 1)[0]
        np.testing.assert_allclose(np.linalg.norm(points[first], axis=1), 7)

    def test_nearest_marks_points_past_the_end_of_a_line(self):
        trace = np.array([[0.0, 0], [10, 0]])
        at, end = soft.nearest(np.array([[5.0, 3], [-2, 1], [12, -1]]), trace)
        np.testing.assert_allclose(at, [[5, 0], [0, 0], [10, 0]])
        self.assertEqual(end.tolist(), [False, True, True])


class Moves(unittest.TestCase):
    def line(self, **views):
        return [
            dict(name="ring", rows=np.arange(SPOKES), reach=4.0, closed=True, **views)
        ]

    def test_one_view_moves_a_row_in_its_own_plane(self):
        points, _ = disc()
        traced = self.line(front=circle(5, FRONT))
        ids, step, _ = soft.moves(points, traced, [FRONT, TURNED, FRONT], FACE)
        self.assertEqual(ids.tolist(), list(range(SPOKES)))
        np.testing.assert_allclose(step[:, 2], 0, atol=1e-9)
        outward = (step[:, :2] * points[ids, :2]).sum(1) / 4
        # One millimetre short of the line, less what stiffness holds back.
        np.testing.assert_allclose(outward, 1 / 1.1, atol=0.02)

    def test_views_that_disagree_move_depth_least(self):
        points, _ = disc()
        traced = self.line(front=circle(4, FRONT), three=circle(4.6, TURNED))
        _, step, _ = soft.moves(points, traced, [FRONT, TURNED, FRONT], FACE)
        self.assertLess(abs(step[:, 2]).max(), 0.35)

    def test_repeated_steps_reach_the_line(self):
        points, _ = disc()
        traced = self.line(front=circle(5, FRONT))
        for _ in range(8):
            ids, step, _ = soft.moves(points, traced, [FRONT, TURNED, FRONT], FACE)
            points[ids] += step
        soft.report(points, traced, [FRONT, TURNED, FRONT], FACE)
        _, view, at, _ = soft.LAST[0]
        self.assertEqual(view, 0)
        radius = np.linalg.norm((at - FRONT[4:]) / FRONT[3], axis=1)
        np.testing.assert_allclose(radius, 5, atol=0.02)


class Lining(unittest.TestCase):
    def test_lining_follows_the_skin_over_it_and_no_other(self):
        rng = np.random.default_rng(3)
        before = rng.uniform(-80, 80, (soft.LINING.stop, 3))
        near, far = soft.LINING.start, soft.LINING.start + 1
        before[7] = before[near] + [0.5, 0, 0]
        before[far] = [500, 500, 500]
        after = before.copy()
        after[7] += [0, 2.0, 0]
        soft.carry(before, after)
        self.assertGreater(after[near, 1] - before[near, 1], 1.8)
        np.testing.assert_allclose(after[far], before[far])


if __name__ == "__main__":
    unittest.main()
