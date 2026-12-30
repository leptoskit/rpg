"""Exercise the Blender export boundary without creating a full scene."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from . import tints


class Mesh:
    def __init__(self, rgba):
        self.name = "pole"
        self.materials = [SimpleNamespace(name="wood")]
        self.rgba = np.array(rgba, dtype=np.float32)
        self.color_attributes = {"tint": SimpleNamespace(data=self)}

    def __len__(self):
        return len(self.rgba)

    def foreach_get(self, key, dest):
        dest[:] = self.rgba.ravel()

    def foreach_set(self, key, source):
        self.rgba[:] = source.reshape(-1, 4)


class TintExport(unittest.TestCase):
    def test_shared_peak_and_restoration_on_error(self):
        a = Mesh([[2, 1, 0.5, 0.75]])
        b = Mesh([[0.5, 0, 0, 1]])
        with self.assertRaisesRegex(RuntimeError, "export failed"), tints.normalise([a, b]) as peaks:
            self.assertEqual(peaks, {"wood": 2})
            np.testing.assert_array_equal(a.rgba[0], [1, 0.5, 0.25, 0.75])
            np.testing.assert_array_equal(b.rgba[0], [0.25, 0, 0, 1])
            raise RuntimeError("export failed")
        np.testing.assert_array_equal(a.rgba[0], [2, 1, 0.5, 0.75])
        np.testing.assert_array_equal(b.rgba[0], [0.5, 0, 0, 1])

    def test_multiple_materials_on_one_mesh(self):
        bowl = Mesh([[0.75, 0.5, 0.125, 1]])
        bowl.materials.append(SimpleNamespace(name="paint"))
        with tints.normalise([bowl]) as peaks:
            self.assertEqual(peaks, {"wood": 1, "paint": 1})
        brighter = Mesh([[2, 1, 0.5, 1]])
        with self.assertRaisesRegex(ValueError, "different tint gains"), tints.normalise([brighter, bowl]):
            self.fail("Incompatible gain across the same vertex buffer")
        np.testing.assert_array_equal(brighter.rgba[0], [2, 1, 0.5, 1])

    def test_forbid_out_of_range_colours_at_writer(self):
        for value in (1.0001, -0.001, np.inf, np.nan):
            with self.assertRaisesRegex(ValueError, "pole"):
                tints.check(np.array([[0, value, 0, 1]]), "pole")
        with self.assertRaisesRegex(ValueError, "pole"), tints.normalise([Mesh([[2, 1, 0, 1.1]])]):
            self.fail("invalid alpha reached the exporter")

    def test_only_overflowing_texel_loses_brightness(self):
        rgb, count = tints.lift(np.array([[0.8, 0.4, 0.2], [0.1, 0.2, 0.4]]), 2)
        self.assertEqual(count, 1)
        np.testing.assert_allclose(rgb, [[1, 0.5, 0.25], [0.2, 0.4, 0.8]])

    def test_one_image_with_two_material_gains(self):
        doc = {
            "buffers": [{}],
            "bufferViews": [{"byteLength": 4}, {"byteOffset": 4, "byteLength": 4}],
            "textures": [{"source": 0}],
            "images": [{"name": "wood", "bufferView": 0, "mimeType": "image/png"}],
            "materials": [
                {"name": name, "pbrMetallicRoughness": {"baseColorTexture": {"index": 0}}} for name in ("cane", "pole")
            ],
        }

        def encode(source, target, gain):
            self.assertEqual(source.read_bytes(), b"wood")
            self.assertEqual(gain, 2)
            target.write_bytes(b"albedo")
            return 0, 1

        with tempfile.TemporaryDirectory() as tmp, patch.object(tints, "amplify", encode):
            data = tints.apply(doc, b"woodmesh", {"cane": 1.5, "pole": 2}, Path(tmp) / "test.glb", {})
        self.assertEqual(data, b"albedo\0\0mesh")
        self.assertEqual(doc["bufferViews"][1]["byteOffset"], 8)
        self.assertEqual(len(doc["images"]), 1)
        self.assertEqual(doc["materials"][0]["pbrMetallicRoughness"]["baseColorFactor"], [0.75, 0.75, 0.75, 1])
