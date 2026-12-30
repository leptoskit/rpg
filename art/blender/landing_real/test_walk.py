"""Regression checks for the inspection cameras, in glTF metres."""

import unittest

import numpy as np

from . import walk


class LandingWalk(unittest.TestCase):
    def test_detail_sheet_keeps_the_captured_roof_angle(self):
        orbit = walk.orbit(lambda x, y: 0.0)
        views = walk.details(orbit)
        self.assertEqual(len(views), 6)
        self.assertEqual(len(orbit), 48)
        self.assertEqual(views["03_log_120"], orbit["03_log_120"])
        shot = views["49_roof_256"]
        self.assertAlmostEqual(shot["eye"][1], 1.4140842)
        self.assertGreater(shot["target"][1], shot["eye"][1])

    def test_opening_and_coverage(self):
        views = walk.orbit(lambda x, y: 0.0)
        self.assertEqual(len(views), 48)
        self.assertEqual(views["01_log_000"], walk.FIRST)
        for name, x, y in walk.SPOTS:
            directions = []
            for key, shot in views.items():
                if key.split("_")[1] != name:
                    continue
                eye = np.asarray(shot["eye"])
                direction = (shot["target"] - eye)[[0, 2]]
                directions.append(direction / np.linalg.norm(direction))
                if shot != walk.FIRST:
                    self.assertAlmostEqual(eye[1], 1.15)
                    self.assertAlmostEqual(np.linalg.norm(eye[[0, 2]] - [x, -y]), np.hypot(2.7 * np.cos(0.07), 0.60))
            self.assertEqual(len(directions), 6)
            np.testing.assert_allclose(np.sum(directions * np.roll(directions, 1, axis=0), axis=1), 0.5, atol=1e-6)

    def test_lens_clears_the_slope(self):
        def slope(x, y):
            return 2 * y

        views = walk.orbit(slope)
        raised = 0
        for key, shot in views.items():
            if key == "01_log_000":
                continue
            x, z, neg_y = shot["eye"]
            clearance = z - slope(x, -neg_y)
            self.assertGreaterEqual(clearance, 0.22 - 1e-8)
            raised += int(clearance < 0.221)
        self.assertGreater(raised, 0)
