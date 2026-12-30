"""blender -b -t 4 --factory-startup --python-exit-code 1 -P test_skin_pack.py"""

import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skin_pack as pack


class SkinPackTest(unittest.TestCase):
    def test_two_independent_bc4_channels_and_edge_padding(self):
        # An alternating row hits both endpoints. Little-endian index 1 is low.
        level = np.array([[[10, 200], [80, 20]]], dtype=np.uint8)
        xy = pack.bc5(level)
        self.assertEqual(xy[:2], bytes([80, 10]))
        self.assertEqual(xy[8:10], bytes([200, 20]))
        for start, expected in [(2, [1, 0, 0, 0]), (10, [0, 1, 1, 1])]:
            codes = int.from_bytes(xy[start : start + 6], "little")
            self.assertEqual([(codes >> (3 * i)) & 7 for i in range(16)], expected * 4)

    def test_ear_stays_on_its_uv_island(self):
        # A single-channel array without the trailing axis transposes on write.
        texels = np.full((16, 16), 255, np.uint8)
        texels[:4, 8:12] = 9
        with TemporaryDirectory() as folder, patch.object(pack, "SIZE", 16):
            tmp = Path(folder)
            image = pack.pack_depth(texels, tmp, 16)
            pixels = pack.texture_mips.pixels(tmp / "depth.png")
            np.testing.assert_array_equal(np.rint(255 * pixels[:, :, 1]), texels)
            offset, length = pack.struct.unpack_from("<QQ", image, 80)
            blocks = np.frombuffer(image, "V16", count=length // 16, offset=offset)
            self.assertEqual(np.flatnonzero(blocks != blocks[0]).tolist(), [2])

    def test_only_skin_changes(self):
        base = {
            "index": 1,
            "extensions": {"KHR_texture_transform": {"offset": [0.2, 0.1]}},
        }
        cloth = {"name": "Handwoven cotton", "normalTexture": {"index": 2}}
        mat = {
            "name": "Skin • atlas",
            "normalTexture": {"index": 0},
            "pbrMetallicRoughness": {"baseColorTexture": base},
        }
        doc = {
            "materials": [cloth, mat],
            "textures": [{"extensions": {pack.BASIS: {"source": i}}} for i in range(3)],
            "images": [{"bufferView": i} for i in range(3)],
            "buffers": [{"byteLength": 48}],
            "bufferViews": [
                {"buffer": 0, "byteOffset": i * 16, "byteLength": 16} for i in range(3)
            ],
            "extensionsUsed": [pack.BASIS],
            "extensionsRequired": [pack.BASIS],
        }
        rgb = np.array([[[0, 0, 0], [106, 66, 45]]], dtype="f") / 255
        optics = pack.attenuation(rgb)
        self.assertAlmostEqual(optics[0], 0.001593656)
        result = pack.update(
            doc, b"a" * 16 + b"b" * 16 + b"c" * 16, b"n" * 32, b"t" * 16, optics
        )
        self.assertEqual(result, b"n" * 32 + b"b" * 16 + b"c" * 16 + b"t" * 16)
        self.assertEqual(pack.view(doc, result, 1), b"b" * 16)
        self.assertEqual(doc["extensionsRequired"], [pack.BASIS])
        self.assertNotIn("extensions", cloth)
        self.assertEqual(
            mat["extensions"][pack.SCATTER]["multiscatterColorTexture"], base
        )
        self.assertEqual(
            mat["extensions"][pack.VOLUME]["thicknessTexture"], {**base, "index": 3}
        )
        self.assertEqual(
            mat["extensions"][pack.TRANSMISSION]["transmissionFactor"], 0.64
        )
        with self.assertRaisesRegex(ValueError, "opaque skin"):
            pack.update(doc, result, b"", b"", optics)
        mat["emissiveTexture"] = {"index": 1}
        with self.assertRaisesRegex(ValueError, "emissive"):
            pack.skin(doc)

    def test_reject_in_place_and_broken_seal(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            with self.assertRaises(FileExistsError):
                pack.convert(root, None, root / "nested", 0.08)
            (root / "SHA256SUMS").write_text("bad  person_L0.glb\n")
            (root / "person_L0.glb").write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "checksum"):
                pack.convert(root, None, root.with_suffix(".out"), 0.08)


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SkinPackTest)
    if not unittest.TextTestRunner(verbosity=2).run(suite).wasSuccessful():
        raise RuntimeError("Skin packing checks failed")
