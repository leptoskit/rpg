"""How much of the picture a thing takes, checked on shapes whose share is known."""

import math
import unittest

import numpy as np

from . import sight


def wall(distance, left, right, low=-1.0, high=1.0):
    """Two triangles that stand `distance` in front of an eye at the origin that looks along X. The sides
    are in the picture's own measure: minus one is its left or lower edge, one its right or upper edge."""
    tall = distance * math.tan(sight.FOV / 2)
    wide = tall * sight.ASPECT
    # The picture's right is the eye's minus Y.
    a, b, c, d = (
        [distance, -left * wide, low * tall],
        [distance, -right * wide, low * tall],
        [distance, -right * wide, high * tall],
        [distance, -left * wide, high * tall],
    )
    return np.array([[a, b, c], [a, c, d]])


class Sight(unittest.TestCase):
    EYE = np.zeros(3)
    AHEAD = np.array([1.0, 0.0, 0.0])

    def test_half_a_picture_is_half(self):
        self.assertAlmostEqual(sight.view(wall(3, -1, 0), self.EYE, self.AHEAD), 0.5)
        self.assertAlmostEqual(sight.view(wall(3, -1, 1), self.EYE, self.AHEAD), 1.0)
        # The picture is asked at 32 by 18 places, so a share is right to about one row of them.
        self.assertAlmostEqual(sight.view(wall(3, -0.5, 0.5, -0.52, 0.52), self.EYE, self.AHEAD), 0.26, delta=0.03)

    def test_distance_does_not_change_what_fills_the_same_angle(self):
        near, far = (sight.view(wall(d, -0.5, 0.25), self.EYE, self.AHEAD) for d in (1.5, 4))
        self.assertAlmostEqual(near, far)

    def test_what_is_behind_the_eye_takes_nothing(self):
        self.assertEqual(sight.view(wall(-3, -1, 1), self.EYE, self.AHEAD), 0)
        self.assertEqual(sight.view(wall(3, 1.5, 2.5), self.EYE, self.AHEAD), 0)

    def test_the_walker_may_turn_to_face_it(self):
        """A leaf beside the path takes its share when he looks at it, though he walks past looking ahead."""
        beside = wall(3, -0.5, 0.5, -0.52, 0.52) @ np.array([[0.0, 1, 0], [-1, 0, 0], [0, 0, 1]])
        self.assertEqual(sight.view(beside, self.EYE, self.AHEAD), 0)
        # Off the middle of a flat picture a thing takes a little more of it than in the middle.
        share = sight.fill(beside, [self.EYE])
        self.assertGreater(share, 0.23)
        self.assertLess(share, 0.32)

    def test_a_leaf_in_his_face_is_all_of_the_picture(self):
        sliver = np.array([[[0.5, 0.0, 0.0], [0.5, 0.01, 0.0], [0.5, 0.0, 0.01]]])
        self.assertLess(np.linalg.norm(sliver[0, 0]), sight.CLEAR)
        self.assertEqual(sight.fill(sliver, [self.EYE]), 1.0)

    def test_the_worst_place_on_the_walk_counts(self):
        sheet = wall(4, -0.6, 0.6, -0.6, 0.6)
        far, near = np.array([0.3, 0, 0]), np.array([1.5, 0, 0])
        both = sight.fill(sheet, [far, near])
        self.assertAlmostEqual(both, sight.fill(sheet, [near]))
        self.assertGreater(both, sight.fill(sheet, [far]))
        self.assertGreater(both, sight.QUARTER)

    def test_nothing_far_off_is_asked(self):
        self.assertEqual(sight.fill(wall(sight.REACH + 0.5, -1, 1), [self.EYE]), 0)
        self.assertEqual(sight.fill(np.zeros((0, 3, 3)), [self.EYE]), 0)
        self.assertEqual(sight.fill(wall(3, -1, 1), np.zeros((0, 3))), 0)


if __name__ == "__main__":
    unittest.main()
