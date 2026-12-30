"""Exercise mip selection on a real block-compressed chain without Blender."""

import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from . import web


@unittest.skipUnless(shutil.which("ktx"), "requires KTX-Software")
class WebDelivery(unittest.TestCase):
    def test_1k_cutout_keeps_every_mip_from_512_down(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shared = root / "shared"
            shared.mkdir()
            (shared / "ground.json").write_text('{"mask":"mask.ktx2","tiles":[]}')
            leaf = shared / "litter_colour.ktx2"
            levels = []
            for i in range(11):
                path = root / f"{i}.raw"
                path.write_bytes(bytes([i]) * (16 * max(1, 256 >> i) ** 2))
                levels.append(path)
            create = ["ktx", "create", "--raw", "--format", "BC7_SRGB_BLOCK"]
            dimensions = ["--width", "1024", "--height", "1024", "--levels", "11"]
            subprocess.run([*create, *dimensions, *levels, leaf], timeout=30, check=True)
            with patch.object(web.footprint, "measure"):
                web.build(root, "landing", 1, widths={leaf.name: 512})
            data = (root / "web" / leaf.name).read_bytes()
            self.assertEqual(struct.unpack_from("<II", data, 20), (512, 512))
            self.assertEqual(struct.unpack_from("<I", data, 40)[0], 10)
            for i, path in enumerate(levels[1:]):
                self.assertEqual(web.blocks(data, i), path.read_bytes())
