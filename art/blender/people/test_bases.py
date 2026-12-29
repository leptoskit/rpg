"""Exercise the published bind and two fitted identities in headless Blender.

Set PEOPLE_SOURCES to the unpacked people-study/downloads directory.
Run with blender -b -t 4 --factory-startup --python-exit-code 1 -P test_bases.py.
"""

import os
import sys
import unittest
from pathlib import Path

import numpy as np


@unittest.skipUnless(
    "bpy" in sys.modules and "PEOPLE_SOURCES" in os.environ,
    "requires Blender and the MHR art pack",
)
class ShapeBind(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import bases
        import dad

        cls.bases = bases
        cls.shapes = (dad.BODY, [-1.25, 1.6, -0.3, 0.4])

    def test_original_bind(self):
        for shape, mode in ((self.shapes[0], "mean"), ([0.0], "fitted")):
            original = self.bases.body(shape)
            fitted = self.bases.body(shape, joints=mode)
            for i in (0, 1, 3, 4):
                np.testing.assert_array_equal(original[i], fitted[i])
            self.assertEqual(list(original[2]), list(fitted[2]))
            np.testing.assert_array_equal(
                list(original[2].values()), list(fitted[2].values())
            )

    def test_fractional_depth_survives_affine_resize(self):
        vertices, faces, pivots, *_ = self.bases.body([0.0])
        scale = np.array([0.84, 0.94, 1.06])
        shift = np.array([0.034, -0.026, 0.015])
        source = {key: pivots[key] for key in ("l_uparm", "r_foot", "c_spine1")}
        result = self.bases.fit_joints(
            vertices, vertices * scale + shift, faces, source
        )
        for key, point in source.items():
            np.testing.assert_allclose(result[key], point * scale + shift, atol=1e-6)

    def test_joint_lengths_and_containment(self):
        from mathutils import Vector
        from mathutils.bvhtree import BVHTree

        # These source pivots drive the skin. The world origin, eye targets
        # and tongue controls are not joints of the village skeleton.
        markers = {
            "body_world",
            "c_jaw_null",
            "c_head_null",
            "l_eye_null",
            "r_eye_null",
        }
        lengths = []
        for shape in self.shapes:
            vertices, faces, pivots, *_ = self.bases.body(shape, joints="fitted")
            tree = BVHTree.FromPolygons(
                vertices.tolist(), faces.tolist(), all_triangles=True
            )
            for name, point in pivots.items():
                if name in markers or name.startswith("c_tongue"):
                    continue
                with self.subTest(shape=shape, joint=name):
                    hit, normal, _, _ = tree.find_nearest(point)
                    self.assertLess(normal.dot(Vector(point) - hit), 0.0)
            lengths.append(np.linalg.norm(pivots["l_uparm"] - pivots["l_lowarm"]))
            mean = self.bases.body(shape)[2]
            print(
                "Pivot change (mm)",
                shape,
                {
                    name: round(
                        1000 * float(np.linalg.norm(pivots[name] - mean[name])), 2
                    )
                    for name in ("l_uparm", "l_lowarm", "l_upleg", "l_lowleg")
                },
            )
        self.assertGreater(abs(lengths[0] - lengths[1]), 0.001)


if __name__ == "__main__":
    if "PEOPLE_SOURCES" not in os.environ or "bpy" not in sys.modules:
        raise RuntimeError(__doc__)
    suite = unittest.main(argv=[__file__], exit=False)
    if not suite.result.wasSuccessful():
        raise RuntimeError("Joint regression")
