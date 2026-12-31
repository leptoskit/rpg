"""The approach in village metres, and clearance through the two bends."""

import unittest

import numpy as np

from . import track


class Track(unittest.TestCase):
    def test_village_approach(self):
        stops = [(45.6, 97.7), (49, 97.9), (53.5, 103.9), (56.3, 109), (62.4, 111.2), (63.8, 114.5)]
        points = track.local(stops)
        np.testing.assert_allclose(track.village(points), stops)
        np.testing.assert_allclose(points[4], [2.733, -21.378], atol=0.001)

    def test_seam(self):
        xyz, normal = track.profile()
        np.testing.assert_array_equal(xyz[:, 0], 62)
        np.testing.assert_array_equal(xyz[:, 1], np.arange(104, 130.5, 0.5))
        np.testing.assert_allclose(np.linalg.norm(normal, axis=1), 1)
        np.testing.assert_allclose(normal[:, 0], 0)
        self.assertTrue(np.all(normal[:, 2] > 0))

    def test_his_route_passes_every_stop_he_walks_between(self):
        route = track.route(0.25)
        stops = {name: np.array([x, y]) for name, x, y in track.SPOTS}
        for leg in track.LEGS:
            for name in leg:
                self.assertLess(np.linalg.norm(route - stops[name], axis=1).min(), 1e-9, name)
        for y in track.STATIONS:
            self.assertLess(np.linalg.norm(route - [track.trail(y), y], axis=1).min(), 1e-9, y)
        # Within a leg no two points are further apart than the step. A longer gap is the way to the next leg.
        gaps = np.linalg.norm(np.diff(route, axis=0), axis=1)
        self.assertLessEqual(int((gaps > 0.25 + 1e-9).sum()), len(track.LEGS))

    def test_bend_between_corners(self):
        quads = np.array([[[2, -24], [2.6, -24], [2, -15], [2.6, -15]], [[4, -21], [5, -21], [4, -11], [5, -11]]])
        dx = track.setback(quads, 1.6)
        for quad, offset in zip(quads, dx, strict=True):
            x, y = quad.T
            centre = track.trail(np.linspace(y.min(), y.max(), 101))
            self.assertTrue(np.all((x.max() + offset <= centre - 1.599) | (x.min() + offset >= centre + 1.599)))
        np.testing.assert_allclose(track.setback(quads + [100, 0], 1.6), 0)
