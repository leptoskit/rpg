"""Check the two crossed planes of a curl on a small, flat cheek."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tufts


class CurlBinding(unittest.TestCase):
    def setUp(self):
        self.patch = np.array([[0, 0, 0.003], [0.1, 0, 0.003], [0, 0.1, 0.003]])
        self.surface = (
            self.patch,
            np.tile([0, 0, 1], (3, 1)),
            np.array([[0, 1, 2]]),
            np.ones(3),
            np.full(3, 0.015),
        )

    def test_both_planes_follow_one_skin_point(self):
        append = Mock()
        skin = self.patch - [0, 0, 0.003]
        tufts.cards(append, *self.surface, 0, count=12, skin=skin)
        points, _, _, _, normals, _, _, bind = append.call_args.args
        roots = bind.reshape(2, 12, 4, 3)
        np.testing.assert_array_equal(roots[0], roots[1])
        np.testing.assert_array_equal(roots, np.repeat(roots[:, :, :1], 4, axis=2))
        bases = points.reshape(2, 12, 4, 3)[:, :, :2].mean(axis=2)
        np.testing.assert_allclose(
            bases - [0, 0, 0.003 - 0.00039], roots[:, :, 0], atol=1e-10
        )
        self.assertGreater(normals[:, 2].min(), 0.99)

    def test_scalp_keeps_static_roots(self):
        append = Mock()
        tufts.cards(append, *self.surface, 0, count=12)
        points, _, _, _, _, _, _, bind = append.call_args.args
        self.assertIsNone(bind)
        self.assertEqual(points.shape, (12 * 2 * 4, 3))

    def test_silver_tips_cannot_extrapolate_past_white(self):
        append = Mock()
        tufts.cards(append, *self.surface, 0, count=12, silver=True)
        _, _, _, _, _, visibility, colour, _ = append.call_args.args
        for values in (visibility, colour[:, :3]):
            per_card = values.reshape(24, 4, -1)
            np.testing.assert_array_equal(np.ptp(per_card, axis=1), 0)

    def test_no_whiskers_inside_an_open_mouth(self):
        import etebom

        # Same mask and position in the closed pose. The second sample
        # belongs to the oral lining, revealed only when the jaw opens.
        points = np.tile([0, -0.014, -0.089], (2, 1))
        attr = {"scalp": np.zeros(2), "beard": np.ones(2), "lip": np.zeros(2)}
        landmarks = np.zeros((68, 3))
        landmarks[8, 2] = -0.11
        _, beard, _ = etebom.growth(
            (points, None, None, attr), landmarks, np.array([11247, 11248])
        )
        np.testing.assert_array_equal(beard, [1, 0])

    def test_silver_locks_bend_away_from_the_crest(self):
        roots = np.column_stack((np.linspace(0, 0.10, 501), np.zeros((501, 2))))
        crest, normals = tufts.clump(roots, np.tile([0, 0, 1], (len(roots), 1)))
        slopes = np.gradient(crest, roots[:, 0])
        np.testing.assert_allclose(np.linalg.norm(normals, axis=1), 1)
        self.assertGreater(np.ptp(crest), 0.8)
        self.assertLess(np.corrcoef(slopes, normals[:, 0])[0, 1], -0.99)
