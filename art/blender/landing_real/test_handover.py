"""What the guide tells the game about materials. Runs without Blender."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import handover


class CameraClasses(unittest.TestCase):
    def test_every_material_keeps_its_own_name(self):
        names = [
            "tidal bark PBR",
            "wax leaf PBR",
            "spent leaves PBR",
            "landing_ground_normal",
            "landing_ground_3_1_normal",
        ]
        found = handover.classes([{"name": name} for name in names])
        self.assertEqual(list(found), names)
        self.assertEqual(list(found.values()), ["solid", "brush", "debris", "solid", "solid"])

    def test_no_material_has_two_classes(self):
        names = [name for kind in handover.CAMERA.values() for name in kind]
        self.assertEqual(len(names), len(set(names)))

    def test_a_new_material_must_be_classed(self):
        with self.assertRaisesRegex(ValueError, "new bark PBR"):
            handover.classes([{"name": "new bark PBR"}])


if __name__ == "__main__":
    unittest.main()
