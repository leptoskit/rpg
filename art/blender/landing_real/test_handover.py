"""What the guide tells the game about materials and nodes. Runs without Blender."""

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
            "tied meshes PBR",
            "landing_ground_normal",
            "landing_ground_3_1_normal",
        ]
        found = handover.classes([{"name": name} for name in names])
        self.assertEqual(list(found), names)
        self.assertEqual(list(found.values()), ["solid", "brush", "debris", "net", "ground", "ground"])

    def test_no_material_has_two_classes(self):
        names = [name for kind in handover.CAMERA.values() for name in kind]
        self.assertEqual(len(names), len(set(names)))

    def test_a_new_material_must_be_classed(self):
        with self.assertRaisesRegex(ValueError, "new bark PBR.*ground, solid, brush, net, debris"):
            handover.classes([{"name": "new bark PBR"}])


def model(nodes, materials=("dried palm PBR", "gable leaves PBR", "landing_ground_normal")):
    """A document with one mesh for each material, and nodes as (name, index of its mesh)."""
    return {
        "materials": [{"name": name} for name in materials],
        "meshes": [{"primitives": [{"material": i}]} for i in range(len(materials))],
        "nodes": [{"name": name, "mesh": mesh} for name, mesh in nodes] + [{"name": "eave fringe.900"}],
    }


class NodeExceptions(unittest.TestCase):
    def setUp(self):
        self.rules = handover.EXCEPTIONS
        handover.EXCEPTIONS = {"brush": ("eave fringe", "palm verge")}

    def tearDown(self):
        handover.EXCEPTIONS = self.rules

    def test_each_copy_is_listed_by_its_own_name(self):
        found = handover.exceptions(model([("palm verge", 0), ("eave fringe.001", 0), ("eave fringe", 0), ("roof", 0)]))
        self.assertEqual(found, {"eave fringe": "brush", "eave fringe.001": "brush", "palm verge": "brush"})

    def test_a_name_is_matched_whole(self):
        found = handover.exceptions(model([("palm verge", 0), ("eave fringe", 0), ("eave fringe beam", 0)]))
        self.assertNotIn("eave fringe beam", found)

    def test_a_rule_without_a_node_stops_the_build(self):
        with self.assertRaisesRegex(ValueError, "palm verge"):
            handover.exceptions(model([("eave fringe", 0)]))

    def test_a_rule_that_changes_nothing_stops_the_build(self):
        with self.assertRaisesRegex(ValueError, "brush by its material already"):
            handover.exceptions(model([("eave fringe", 0), ("palm verge", 1)]))

    def test_no_node_has_two_classes(self):
        names = [name for kind in self.rules.values() for name in kind]
        self.assertEqual(len(names), len(set(names)))
        self.assertLessEqual(set(self.rules), set(handover.CAMERA))


if __name__ == "__main__":
    unittest.main()
