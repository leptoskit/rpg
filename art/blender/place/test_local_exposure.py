"""Reference values for the local exposure study, independent of Blender."""

import unittest

import numpy as np

from .local_exposure import NATURAL, chosen, correction, mean


class LocalExposure(unittest.TestCase):
    def test_reflected_box(self):
        grid = np.arange(5 * 9, dtype=float).reshape(5, 9)
        padded = np.pad(grid, 2, mode="reflect")
        windows = np.lib.stride_tricks.sliding_window_view(padded, (5, 5))
        np.testing.assert_allclose(mean(grid, 2), windows.mean(axis=(-2, -1)))

    def test_uniform_fields(self):
        for stops, gain in [(-6, 1.5), (-2.75, 1.5), (-1, 0.45), (-0.6, 0), (1.5, -0.125), (4, 0)]:
            with self.subTest(stops=stops):
                rgb = np.full((18, 32, 3), 0.18 * 2**stops, dtype=np.float32)
                np.testing.assert_allclose(correction(rgb), gain, atol=1e-6)

    def test_a_scenes_own_curve(self):
        # The Spring's: the sun on its floor is sixteen times the shade round it.
        own = {"curve": [[-2.75, 1.5], [-1, 0.45], [-0.6, 0], [1, 0], [2.5, -1.2], [4, -1.5]], "limits": [-1.5, 1.5]}
        self.assertIs(chosen({"local_exposure": own}), own)
        for said in ({}, {"local_exposure": True}, {"local_exposure": False}):
            self.assertIs(chosen(said), NATURAL)
        for stops, gain in [(-6, 1.5), (-0.6, 0), (1, 0), (1.75, -0.6), (2.5, -1.2), (4, -1.5), (7, -1.5)]:
            with self.subTest(stops=stops):
                rgb = np.full((18, 32, 3), 0.18 * 2**stops, dtype=np.float32)
                np.testing.assert_allclose(correction(rgb, own), gain, atol=1e-6)

    def test_bright_edge_and_black(self):
        rgb = np.zeros((45, 80, 3), dtype=np.float32)
        rgb[:, 40:] = 8
        # No light may bleed into the black side, or dim this bright sky.
        exposed = rgb * np.exp2(correction(rgb)[..., None])
        np.testing.assert_allclose(exposed, rgb)
