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


class LeafTransmission(unittest.TestCase):
    def test_only_spent_blades_use_the_cutout_in_the_grain_set(self):
        from .surface import CUTOUTS, DIFFUSE_TRANSMISSION, leaf_transmission

        for name, amount in (
            ("dried palm", 0.395),
            ("gable leaves", 0.65),
            ("creek leaves", 0.42),
            ("spent leaves", 0.12),
        ):
            with self.subTest(name=name):
                self.assertEqual(name in CUTOUTS, name == "spent leaves")
                leaf = {"name": name + " PBR", "pbrMetallicRoughness": {"baseColorTexture": {"index": 2}}}
                leaf_transmission({"materials": [leaf], "extensionsUsed": []})
                response = leaf["extensions"][DIFFUSE_TRANSMISSION]
                self.assertEqual(response["diffuseTransmissionFactor"], amount)
                self.assertEqual(response["diffuseTransmissionColorTexture"], {"index": 2})

    def test_vertex_tinted_leaves_need_no_pigment_map(self):
        from .surface import (
            DIFFUSE_TRANSMISSION,
            SPECULAR_EXTENSION,
            leaf_transmission,
            specular,
        )

        for name, amount in (("wax leaf", 0.65), ("backlit leaves", 0.42), ("dried palm", 0.395)):
            with self.subTest(name=name):
                leaf = {"name": name + " PBR"}
                doc = {"materials": [leaf]}
                specular(doc)
                leaf_transmission(doc)
                self.assertIn(DIFFUSE_TRANSMISSION, doc["extensionsUsed"])
                self.assertEqual(leaf["extensions"][DIFFUSE_TRANSMISSION], {"diffuseTransmissionFactor": amount})
                self.assertAlmostEqual(leaf["extensions"][SPECULAR_EXTENSION]["specularFactor"], 1 - amount)

    def test_rebinds_leaf_colour_after_pack(self):
        from .surface import DIFFUSE_TRANSMISSION, leaf_transmission

        pigment = {"index": 10, "texCoord": 0}
        leaf = {"name": "tree profiles PBR", "pbrMetallicRoughness": {"baseColorTexture": pigment}}
        wood = {"name": "forest bark"}
        doc = {"materials": [leaf, wood], "extensionsUsed": []}
        for new_id in (10, 3):
            pigment["index"] = new_id
            leaf_transmission(doc)
            extension = leaf["extensions"][DIFFUSE_TRANSMISSION]
            self.assertEqual(extension["diffuseTransmissionFactor"], 0.4)
            self.assertEqual(extension["diffuseTransmissionColorTexture"], pigment)
            self.assertEqual(doc["extensionsUsed"], [DIFFUSE_TRANSMISSION])
            self.assertNotIn("extensions", wood)
