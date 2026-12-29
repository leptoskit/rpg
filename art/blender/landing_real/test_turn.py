"""Frustum bounds for the exported, instanced scene. Runs without Blender."""

import math
import unittest

from . import turn


class StoolTurn(unittest.TestCase):
    def test_all_headings_see_the_same_footing(self):
        views = dict(turn.cameras((-2, 0.1, -4)))
        self.assertEqual(len(views), 6)
        for index, view in enumerate(views.values()):
            self.assertEqual(view["eye"], [-2, 1.25, -4])
            angle = math.radians(index * 60)
            for delta in (-30, 0, 30):
                a = angle + math.radians(delta)
                point = (-2 + 10 * math.sin(a), 1.25, -4 - 10 * math.cos(a))
                self.assertTrue(turn.intersects([point], view))

    def test_transform_and_count_shared_instances(self):
        q = math.sqrt(0.5)
        box = {"min": [1, 0, 0], "max": [2, 1, 1]}
        node = {"mesh": 0, "rotation": [0, q, 0, q], "scale": [2, 1, 1], "translation": [0, 1, 0]}
        first = next(turn.corners(node, box))
        for actual, expected in zip(first, (0, 1, -2), strict=True):
            self.assertAlmostEqual(actual, expected)
        doc = {
            "nodes": [node, {**node, "extras": {"extension": True}}, {**node, "translation": [0, 1, 6]}],
            "accessors": [box, {"count": 12}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        }
        views = turn.counts(doc, dict(turn.cameras((0, 0, 0))))
        self.assertEqual(views["turn_000"], {"triangles": 8, "draws": 2, "extension_draws": 1})
        self.assertEqual(views["turn_180"], {"triangles": 4, "draws": 1, "extension_draws": 0})

    def test_box_can_span_the_frame_without_a_visible_corner(self):
        _, camera = next(turn.cameras((0, 0, 0)))
        self.assertTrue(turn.intersects([(-8, 1, -1), (8, 1, -1)], camera))
        self.assertFalse(turn.intersects([(-8, 1, 1), (8, 1, 1)], camera))

    def test_turn_limits_count_extra_placements_and_shared_triangles(self):
        stool = {"name": "stool", "translation": [0, 0, 0]}
        tree = {"name": "tree", "mesh": 0, "extras": {"extension": True}}
        doc = {
            "nodes": [stool] + [tree] * 60,
            "accessors": [{"min": [-1, 0, 5], "max": [1, 2, 6]}, {"count": 6}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1}]}],
        }
        self.assertEqual(turn.audit(doc)["turn_180"]["extension_draws"], 60)
        doc["nodes"].append(tree)
        with self.assertRaisesRegex(ValueError, "turn_180 exceeds 60 extra"):
            turn.audit(doc)
        doc["nodes"].pop()
        doc["accessors"][1]["count"] = 33000
        with self.assertRaisesRegex(ValueError, "turn_180 exceeds 650,000 triangles"):
            turn.audit(doc)
