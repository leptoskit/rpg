"""Check the light heads are judged in.

python art/blender/people/test_head_light.py
"""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import head_light


def brightness(normal, **light):
    return head_light.ball(normal, **light) @ head_light.LUMA


OPEN, CLOSED, FRONT = [-1, 0, 0], [1, 0, 0], [0, 0, 1]


class Shade(unittest.TestCase):
    def test_the_closed_side_of_a_ball_is_at_most_three_times_darker(self):
        self.assertLess(brightness(OPEN), 3 * brightness(CLOSED))

    def test_the_bounce_is_what_lifts_it(self):
        self.assertGreater(brightness(OPEN, bounce=0), 7 * brightness(CLOSED, bounce=0))

    def test_the_open_side_still_compares_with_older_pictures(self):
        for side, most in ((OPEN, 0.01), (FRONT, 0.05)):
            old = brightness(side, bounce=0)
            self.assertLess(abs(brightness(side) / old - 1), most)

    def test_the_bounce_is_warm(self):
        red, green, blue = head_light.ball(CLOSED) - head_light.ball(CLOSED, bounce=0)
        self.assertGreater(red, green)
        self.assertGreater(green, blue)


class Sun(unittest.TestCase):
    def test_the_open_sky_has_no_bounce(self):
        d = np.array([[0, 1, 0], [1, 0, 0], [0, -1, 0]], float)
        np.testing.assert_array_equal(
            head_light.sky(d, sun=True), head_light.sky(d, sun=True, bounce=1)
        )
        np.testing.assert_allclose(
            head_light.sky(d, sun=True)[0], head_light.ZENITH * head_light.SUN_GAIN
        )


class Drawn(unittest.TestCase):
    """The light of the turnaround drawings."""

    def test_it_comes_from_the_front_on_her_left(self):
        left, right = (head_light.drawn([x, 0.2, 0.6]) for x in (0.6, -0.6))
        self.assertGreater(left @ head_light.LUMA, right @ head_light.LUMA)

    def test_behind_the_head_there_is_only_the_wall(self):
        np.testing.assert_allclose(head_light.drawn([0.0, 0, -1]), head_light.WALL)

    def test_it_is_warm_but_not_the_colour_of_skin(self):
        red, _, blue = head_light.drawn(
            head_light.KEY_FROM / np.linalg.norm(head_light.KEY_FROM)
        )
        self.assertTrue(1.1 < red / blue < 1.5)


class Panorama(unittest.TestCase):
    def test_rows_go_down_and_columns_turn_from_the_opening(self):
        picture = head_light.panorama(64, 32)
        self.assertEqual(picture.shape, (32, 64, 3))
        np.testing.assert_allclose(
            picture[0].mean(axis=0), head_light.sky([0.0, 1, 0]), rtol=0.1
        )
        middle = picture[16] @ head_light.LUMA
        # The opening is at -X, a little towards +Z, which the turn meets last.
        self.assertIn(int(middle.argmax()), range(52, 64))


if __name__ == "__main__":
    unittest.main()
