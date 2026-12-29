"""Test the exporter checks without Blender or a full scene."""

import unittest

from .surface import check_normal_scales, normal_scales


class NormalScales(unittest.TestCase):
    def test_default_is_one_only_for_a_bound_map(self):
        doc = {"materials": [{"name": "bark", "normalTexture": {"index": 0}}, {"name": "leaf"}]}
        self.assertEqual(normal_scales(doc), {"bark": 1})
        check_normal_scales(doc, {"bark": 1})
        with self.assertRaisesRegex(ValueError, "leaf"):
            check_normal_scales(doc, {"leaf": 1})

    def test_shared_texture_keeps_each_materials_strength(self):
        doc = {
            "materials": [
                {"name": "tile", "normalTexture": {"index": 0, "scale": 0.3899999857}},
                {"name": "veranda", "normalTexture": {"index": 0, "scale": 0.85}},
            ]
        }
        expected = {"tile": 0.39, "veranda": 0.85}
        check_normal_scales(doc, expected)
        for slot in ({"index": 0}, {"index": 0, "scale": 0.39}):
            with self.subTest(slot=slot), self.assertRaisesRegex(ValueError, "veranda"):
                doc["materials"][1]["normalTexture"] = slot
                check_normal_scales(doc, expected)
