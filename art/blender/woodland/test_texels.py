"""Guard the 1440p limit without starting Blender."""

import math
import unittest

from .texels import REACH, focal_limit, projected
from .views import SIZE


class TreeDensity(unittest.TestCase):
    def setUp(self):
        # A front-facing triangle ten metres beyond the camera's north limit.
        z = -REACH[2] - 10
        self.points = [(0, 0, z), (1, 0, z), (0, 1, z)]

    def test_perspective_corners(self):
        self.assertAlmostEqual(focal_limit(90), 720 * (2 + (16 / 9) ** 2))

    def test_sheared_uvs(self):
        # Off-axis shear stretches a diagonal more than either texture axis.
        uv = [(0, 0), (1 / SIZE, 0), (1 / SIZE, 1 / SIZE)]
        self.assertAlmostEqual(projected(*self.points, *uv, 10), (1 + math.sqrt(5)) / 2)
        self.assertAlmostEqual(projected(*self.points, uv[0], uv[2], uv[1], 10), (1 + math.sqrt(5)) / 2)

    def test_closest_point_can_fall_inside_an_edge(self):
        z = -REACH[2] - 1
        points = [(-24, 0, z), (24, 0, z), (24, 1, z)]
        self.assertAlmostEqual(projected(*points, (0, 0), (1, 0), (1, 1), SIZE), 48)

    def test_camera_and_degenerate_uvs_fail(self):
        with self.assertRaisesRegex(ValueError, "in reach"):
            projected((0, 3, 0), *self.points[1:], (0, 0), (1, 0), (0, 1), 10)
        with self.assertRaisesRegex(ValueError, "Degenerate"):
            projected(*self.points, (0, 0), (1, 1), (0.5, 0.5), 10)

    def test_checks_exported_indexed_triangles_with_interleaved_attributes(self):
        import io
        import struct
        from contextlib import redirect_stdout

        from .texels import check

        # One glTF vertex contains position, UV and a trailing float.
        attributes = {"POSITION": 0, "TEXCOORD_0": 1}
        doc = {
            "nodes": [{"name": "woodland", "mesh": 0}],
            "meshes": [{"primitives": [{"attributes": attributes, "indices": 2}]}],
            "accessors": [
                {"bufferView": 0, "type": "VEC3", "componentType": 5126, "count": 3},
                {"bufferView": 0, "type": "VEC2", "componentType": 5126, "count": 3, "byteOffset": 12},
                {"bufferView": 1, "type": "SCALAR", "componentType": 5123, "count": 3},
            ],
            "bufferViews": [
                {"byteOffset": 4, "byteStride": 24, "byteLength": 72},
                {"byteOffset": 76, "byteLength": 6},
            ],
        }
        cameras = {"wide": {"fov_degrees": 28}}

        def model(span):
            vertices = b"".join(
                struct.pack("<6f", *position, x * span, y * span, 1)
                for position, (x, y) in zip(self.points, ((0, 0), (1, 0), (0, 1)), strict=True)
            )
            return io.BytesIO(b"HEAD" + bytes(4) + vertices + struct.pack("<3H", 0, 2, 1))

        with redirect_stdout(io.StringIO()):
            check(model(0.3), doc, 4, cameras)
            with self.assertRaisesRegex(ValueError, "one pixel"):
                check(model(0.1), doc, 4, cameras)
        doc["nodes"][0]["scale"] = [2, 2, 2]
        with self.assertRaisesRegex(ValueError, "world metres"):
            check(model(0.3), doc, 4, cameras)
