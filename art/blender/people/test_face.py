"""Check the profile solver with a small synthetic mesh, without Blender or ICT."""

import importlib.util
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np


def solver():
    # The real module loads its mesh and landmark indices on import.
    spec = importlib.util.spec_from_file_location(
        "face", Path(__file__).with_name("face.py")
    )
    module = importlib.util.module_from_spec(spec)
    vertices = np.array(
        [[-5.0, -6.0, -3.0], [-5.0, 6.0, -3.0], [5.0, 6.0, 3.0], [5.0, -6.0, 3.0]]
    )
    bases = SimpleNamespace(
        ICT=Path(),
        identity=lambda: (vertices, vertices[None] * 0.025),
        topology=lambda: [[0, 1, 2, 3]],
    )
    with (
        patch.dict("sys.modules", bases=bases),
        patch.object(
            Path, "read_text", return_value='{"idx_to_landmark_verts": [0, 1, 2, 3]}'
        ),
    ):
        spec.loader.exec_module(module)
    module.L = list(range(4)) * 12
    return module


face = solver()


class ProfileFit(unittest.TestCase):
    points = np.array([[-5, 0], [-2, 6], [3, 0], [7, 6], [-1, 2], [2, 2]])
    edges = np.array([[0, 1], [3, 2], [4, 5]])

    def test_one_portrait_keeps_unseen_cameras_at_rest(self):
        start = np.array([[yaw, 0, 0, 2, 50, 50] for yaw in (0, 32, 90)], float)
        target = SimpleNamespace(
            EXTRA=[],
            START=start,
            ANATOMY=[(0, 1, 0, 10, 1)],
            FRONT={},
            THREE={0: (42, 61), 1: (59, 60), 2: (59, 40), 3: (42, 41)},
            PROFILE={},
        )
        with (
            patch.object(face, "IDS", np.repeat(face.IDS, 100, axis=0)),
            patch.object(face, "delta", return_value=np.zeros_like(face.V)),
        ):
            _, _, cameras = face.fit(target)
        np.testing.assert_allclose(cameras[[0, 2]], start[[0, 2]])
        self.assertFalse(np.allclose(cameras[1], start[1]))

    def test_visible_edge_for_both_directions(self):
        for sign, expected in ((-1, [-4, -3]), (1, [13 / 3, 17 / 3])):
            edges, t = face._profile_edges(self.edges, self.points, [2, 4], sign)
            p = face._between(self.points, *edges.T, t)
            np.testing.assert_allclose(p, np.column_stack([expected, [2, 4]]))

    def test_missing_outline(self):
        with self.assertRaisesRegex(ValueError, "row 7"):
            face._profile_edges(self.edges, self.points, [7], 1)

    def test_projection_derivative(self):
        rng = np.random.default_rng(27)
        points = rng.normal(0, 20, (10, 3))
        directions = rng.normal(size=(100, 10, 3))
        camera = np.array([35, 0.6, -1, 2.1, 32, 40])
        image = face.project(points, camera)
        result = face._projection_jacobian(points, directions, camera, image, 1)
        h = 1e-5
        for i, d in enumerate(directions):
            derivative = (
                face.project(points + h * d, camera)
                - face.project(points - h * d, camera)
            ) / (2 * h)
            np.testing.assert_allclose(result[:, :, i], derivative, atol=1e-7)
        self.assertFalse(result[:, :, 100:106].any())
        self.assertFalse(result[:, :, 112:].any())

    def test_prior_survives_repeated_edge_searches(self):
        cameras = np.array([[angle, 0, 0, 1, 10, 10] for angle in [0, 35, 90]])
        marks = [dict(enumerate(face.project(face.V, cam))) for cam in cameras]
        target = SimpleNamespace(
            VIEWS={"side": (0, 0, 20, 20)},
            START=cameras,
            EXTRA=[],
            FRONT=marks[0],
            THREE=marks[1],
            PROFILE=marks[2],
        )
        # Three traced rows and one prior. Mixing the edge indices with the
        # prior changes the residual dimension on the second iteration.
        config = {
            "fit": {
                "rest": {},
                "views": [1, 1, 1],
                "prior": [[2, 0, 0, 11, 1]],
                "identity": 1,
                "outline": 1,
            },
            "side": {
                "size": [20, 20],
                "facing": "right",
                "arcs": {"chin": [[7, 14], [10, 14], [13, 14]]},
            },
        }
        with patch.object(face, "_profile_edges", wraps=face._profile_edges) as search:
            identity, _, lenses = face.fit_profile(target, config)
        self.assertGreaterEqual(search.call_count, 2)
        self.assertTrue(np.isfinite(lenses).all())
        self.assertGreater(identity[0], 0)


if __name__ == "__main__":
    unittest.main()
