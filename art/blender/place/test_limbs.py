"""Run with Blender's Python: Blender -b -P art/blender/place/test_limbs.py"""

import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "landing_real"), str(HERE.parent), str(HERE.parents[1])]
import mango
import mangrove
import trees
from place import oilpalm
from place.geometry import Batch
from place.habit import PIPE
from place.limbs import Branch, Detail, Side, Skin
from woodland import cards
from woodland.views import BUSH, SAPLING, SIZE


def fork(angle, width=0.1):
    """One limb, `angle` degrees off a straight bole."""
    a = np.radians(angle)
    path = np.linspace([0, 0, 1], [1.5 * np.sin(a), 0, 1 + 1.5 * np.cos(a)], 20)
    return skin([Side(1, Branch(path, np.linspace(width, 0.02, 20)))])


def skin(limbs):
    """A bole of radius 0.2 and what grows from it."""
    bole = Branch(np.linspace([0, 0, 0], [0, 0, 3], 40), np.linspace(0.2, 0.05, 40), limbs)
    wood = Skin(Detail())
    n = 20
    turn = np.arange(n) * 2 * np.pi / n
    points = np.column_stack([0.2 * np.cos(turn), 0.2 * np.sin(turn), np.zeros(n)])
    u = np.column_stack([np.arange(n), np.arange(1, n + 1)]) * 2 / n
    wood.grow(bole, wood.ring(points, (1, 1, 1), u, np.zeros(n)), 0)
    return wood


def edges(faces):
    """How often each directed edge is used."""
    return Counter((f[i], f[(i + 1) % 3]) for f in faces for i in range(3))


class Closed(unittest.TestCase):
    def closed(self, skin, rim=0):
        used = edges(skin.f)
        self.assertEqual(max(used.values()), 1, "two faces turn the same way over one edge")
        alone = [(a, b) for a, b in used if (b, a) not in used]
        self.assertEqual(len(alone), rim, "the skin has a hole")


class Limbs(Closed):
    def test_one_closed_skin(self):
        for angle in (28, 45, 70, 90):
            for width in (0.03, 0.1, 0.17):
                with self.subTest(angle=angle, width=width):
                    self.closed(fork(angle, width), 20)

    def test_faces_look_outward(self):
        skin = fork(50)
        p, f = np.array(skin.p), np.array(skin.f)
        # The volume of a mesh with outward faces is positive. The open foot lies at zero.
        volume = np.einsum("ij,ij->i", p[f[:, 0]], np.cross(p[f[:, 1]], p[f[:, 2]])).sum() / 6
        self.assertGreater(volume, 0.15)

    def test_grain_breaks_only_on_whole_strips(self):
        """Neighbouring faces agree on the bark, or differ by strips whose edges match."""
        skin = fork(45)
        ridge = {i for i, c in enumerate(skin.c) if max(c) < 0.5}
        seen = {}
        for ids, uv in zip(skin.f, skin.uv):
            for i, (u, v) in zip(ids, uv):
                seen.setdefault(i, []).append((u * 4, v))
        # A limb ends in one point, the last corner of every face around it.
        tips = {f[2] for f in skin.f} - {i for f in skin.f for i in f[:2]}
        self.assertEqual(len(tips), 2)
        for i in seen.keys() - ridge - tips:
            u, v = np.array(seen[i]).T
            self.assertLess(np.ptp(v), 1e-5)
            off = u - u[0]
            self.assertLess(np.abs(off - np.round(off)).max(), 1e-5)

    def test_two_limbs_leave_from_one_node(self):
        for turn in (100, 140, 180):
            with self.subTest(turn=turn):
                a = np.radians(turn)
                ends = [1.2, 0, 1.9], [1.2 * np.cos(a), 1.2 * np.sin(a), 1.8]
                pair = [Side(1, Branch(np.linspace([0, 0, 1], end, 20), np.linspace(0.09, 0.02, 20))) for end in ends]
                self.closed(skin(pair), 20)

    def test_limbs_cannot_share_a_collar(self):
        limbs = [Side(z, Branch(np.linspace([0, 0, z], [1.5, 0, z + 0.4], 20), np.full(20, 0.08))) for z in (1.0, 1.05)]
        with self.assertRaisesRegex(ValueError, "starts inside the fork"):
            skin(limbs)


class BushMango(unittest.TestCase):
    def test_every_level_fits_its_budget(self):
        old = (17_730, 9_474, 5_610, 5_394)
        for level, was in enumerate(old):
            skin, leaves, _ = mango.tree(level)
            count = len(skin.f) + len(leaves.f)
            self.assertLessEqual(count, was * (1.5 if level < 2 else 1), f"level {level}")
            self.assertTrue(np.isfinite(skin.p).all())
            self.assertLessEqual(np.max(skin.c), 1)

    def test_the_eye_decides_how_a_spray_is_made(self):
        """Single leaves cost more than a curled card, and that more than a flat one. Far from his eye a tree
        that knows its place gives some sprays up, so it is lighter there than one that does not."""
        shared = len(mango.tree(0)[1].f)
        arm, stride, far = (len(mango.canopy(0, lambda p, d=d: d).f) for d in (1.0, 2.3, 99.0))
        self.assertGreater(arm, stride)
        self.assertGreater(stride, far)
        self.assertLess(far, shared)

    def test_single_leaves_stay_on_their_stalk(self):
        p, along, size = np.array([0.2, 0.1, 2.0]), np.array([0.3, 0.1, 1.0]), 0.5
        for spray in range(4):
            with self.subTest(spray=spray):
                whole, single = Batch(), Batch()
                x, y = (spray % 2) * 256, 512 + (spray // 2) * 256
                mango.leaf_card(whole, p, along, size, 0.4, (1, 1, 1), (x, y, x + 256, y + 256))
                mango.leaf_spray(single, p, along, size, 0.4, np.ones(3), spray, np.random.default_rng(spray))
                self.assertEqual(len(single.f), 2 + 9 * 3)
                points, uv = np.array(single.v), np.array(single.uv) * 1024
                self.assertTrue(((uv >= [x, y]) & (uv <= [x + 256, y + 256])).all(), "a leaf is cut from its own cell")
                # The whole card lies in one plane. Each leaf's joint is in it, on the stalk, wherever the leaf turns.
                corners = np.array(whole.v)
                flat = np.cross(corners[1] - corners[0], corners[2] - corners[0])
                flat /= np.linalg.norm(flat)
                joints = points[4::5]
                np.testing.assert_allclose((joints - corners[0]) @ flat, 0, atol=1e-9)
                self.assertGreater(np.abs((points - corners[0]) @ flat).max(), 0.02, "the leaves all lie in the card")

    def test_wood_thins_at_every_shoot(self):
        trunk, limbs, *_ = mango.skeleton()
        for limb in limbs.values():
            self.assertTrue((np.diff(limb.radius) <= 1e-9).all())
        fed = sum(limb.width(0) ** PIPE for i, limb in limbs.items() if i in (0, 4, 5))
        self.assertLess(fed, trunk.width(0) ** PIPE)


class OilPalms(unittest.TestCase):
    PALMS = ((oilpalm.TALL, (15_000, 7_000, 1_700, 560)), (oilpalm.YOUNG, (14_100, 4_700, 1_100, 420)))

    def test_every_level_fits_its_budget(self):
        for habit, most in self.PALMS:
            for level, limit in enumerate(most):
                with self.subTest(height=habit.height, level=level):
                    skin, leaves = oilpalm.grow(habit, level, 41)
                    count = len(skin.f) + len(leaves.f) + len(oilpalm.bunch(habit, level, 41).f)
                    self.assertLessEqual(count, limit)
                    self.assertTrue(np.isfinite(skin.p).all())
                    self.assertLessEqual(np.max(skin.c), 1, "a tint brighter than the scan")
                    # Every point of a leaf knows how far it is from the leaf's foot, or it would not sway with it.
                    self.assertEqual(len(leaves.reach), len(leaves.v))

    def test_leaf_bases_stand_out_of_the_stem(self):
        """The stem with its bases holds more than the bare stem, so their faces look outward."""
        for habit, _ in self.PALMS:
            with self.subTest(height=habit.height):
                clad, bare = (self.volume(oilpalm.grow(habit, level, 41)[0]) for level in (0, 2))
                self.assertGreater(clad, 0)
                self.assertGreater(bare, 0)
                self.assertGreater(clad, 0.9 * bare)

    def test_a_near_palm_has_no_cutout_and_a_far_one_has_no_leaflets(self):
        """Where his eye is among the leaves each leaflet is modelled and veined. Overhead a cutout carries the
        mass, and far off there is nothing else."""
        frond = [c / 1024 for c in oilpalm.plants.FROND]

        def cutouts(leaves):
            u, v = np.array(leaves.uv).T
            return int(((u > frond[0]) & (u < frond[2]) & (v > frond[1]) & (v < frond[3])).sum())

        self.assertEqual(cutouts(oilpalm.grow(oilpalm.YOUNG, 0, 41)[1]), 0)
        self.assertGreater(cutouts(oilpalm.grow(oilpalm.TALL, 0, 41)[1]), 0)
        far = oilpalm.grow(oilpalm.YOUNG, 3, 41)[1]
        self.assertEqual(cutouts(far), len(far.v))

    @staticmethod
    def volume(skin):
        p, f = np.array(skin.p), np.array(skin.f)
        return np.einsum("ij,ij->i", p[f[:, 0]], np.cross(p[f[:, 1]], p[f[:, 2]])).sum() / 6


class Mangroves(Closed):
    TREES = (
        # The tree by the log and the tree by the shelter may spend 1.6 times their old triangles near the eye.
        (mangrove.OLD, (18_496, 7_388, 3_090, 1_822), 1.6),
        (mangrove.LOW, (14_684, 6_436, 2_966, 1_874), 1.6),
        (mangrove.TALL, (14_684, 6_436, 2_966, 1_874), 1.5),
    )

    def test_roots_and_limbs_are_one_closed_skin(self):
        for habit, *_ in self.TREES:
            for level in range(4):
                with self.subTest(seed=habit.seed, level=level), mock.patch.object(Skin, "twig"):
                    self.closed(mangrove.tree(habit, level)[0])

    def test_every_level_fits_its_budget(self):
        for habit, old, near in self.TREES:
            for level, was in enumerate(old):
                with self.subTest(seed=habit.seed, level=level):
                    skin, leaves = mangrove.tree(habit, level)
                    self.assertLessEqual(len(skin.f) + len(leaves.f), was * (near if level == 0 else 1.5))
                    self.assertTrue(np.isfinite(skin.p).all())
                    self.assertLessEqual(np.max(skin.c), 1)

    def test_every_root_goes_to_ground(self):
        for habit, *_ in self.TREES:
            trunk, bodies = mangrove.scaffold(habit)
            _, roots = mangrove.props(habit, 0, trunk)
            self.assertGreaterEqual(len(habit.roots), 10)
            for root in (*roots, *mangrove.hang(habit, bodies, 0)[:1]):
                self.assertLess(root.path[-1][2], mangrove.LEVEL - 0.1)

    def test_the_cage_thins_as_the_tree_shrinks(self):
        for habit, *_ in self.TREES:
            trunk, _ = mangrove.scaffold(habit)
            left = [len(mangrove.props(habit, level, trunk)[1]) for level in range(4)]
            self.assertEqual(left, sorted(left, reverse=True))
            self.assertLessEqual(left[1], 0.6 * left[0])
            self.assertGreater(left[3], 0)

    def test_the_gable_tree_carries_its_boughs_in_its_skin(self):
        # Where each bough bends and ends, as the Landing asks for them.
        boughs = [[(2.3, -0.1, 3.3), (5.04, -0.27, 3.93)], [(1.65, -0.4, 2.85), (3.70, -0.80, 2.65)]]
        boughs = [[np.array(p) for p in line] for line in boughs]
        for level in range(4):
            with self.subTest(level=level), mock.patch.object(Skin, "twig"):
                skin, _ = mangrove.tree(mangrove.TALL, level, boughs)
                self.closed(skin)
                # The two plain tubes they replace had 608 triangles at every level.
                self.assertLessEqual(len(skin.f) - len(mangrove.tree(mangrove.TALL, level)[0].f), 608 * 1.5)
        trunk, _ = mangrove.scaffold(mangrove.TALL)
        first, second = mangrove.frame(mangrove.TALL, trunk, boughs)
        self.assertTrue(any(kid.branch is first for kid in trunk.kids))
        self.assertIs(first.kids[0].branch, second)
        self.assertLess(second.width(0), first.width(first.kids[0].at))

    def test_the_leaning_tree_is_one_closed_skin_on_its_roots(self):
        for level in range(4):
            with self.subTest(level=level), mock.patch.object(Skin, "twig"):
                skin, *_ = trees.leaner(level)
                self.closed(skin)
        # The plain tube and the stems it replaces had 6,056 triangles: 340, 3,168 and 2,548.
        skin, twigs, _ = trees.leaner(0)
        self.assertLessEqual(len(skin.f) + len(twigs.f), 6_056 * 1.5 - 2_464)


class NearProfiles(unittest.TestCase):
    def planted(self):
        """A bush 2 m from the walk and a sapling 9 m from it, each one sheet."""
        g = Batch()
        cards.plant(g, BUSH, np.array([2.0, 0, 0]), 0.3, 5, 0.4, [0.7, 0.8, 0.6], eye=(0, 4, 1))
        cards.plant(g, SAPLING, np.array([9.0, 0, 0]), 0.3, 6, 0.4, [0.7, 0.8, 0.6], eye=(0, 4, 1))
        return g

    def test_a_profile_knows_its_own_view(self):
        g = self.planted()
        uv = np.array(g.uv).reshape(-1, 2, 2, 2)
        self.assertEqual(cards.view(uv[0]), (BUSH, 5))
        self.assertEqual(cards.view(uv[1]), (SAPLING, 6))

    def test_only_the_one_by_the_walk_is_stood_up(self):
        g = self.planted()
        flat = np.array(g.v)
        cards.cross(g, [[0, y, 1.3] for y in np.arange(-3, 3, 0.25)], 2.6)
        points, uv, faces = np.array(g.v), np.array(g.uv), np.array(g.f)
        # Two folded views of 3 by 3 points for the bush, then the sapling's sheet as it was.
        self.assertEqual((len(points), len(faces)), (18 + 4, 16 + 2))
        np.testing.assert_allclose(points[18:], flat[4:])
        bush = points[:18].reshape(2, 3, 3, 3)
        # Both views stand on the foot of the sheet and keep its height and half width.
        np.testing.assert_allclose(bush[:, :, 1], np.broadcast_to(bush[0, :, 1], (2, 3, 3)), atol=1e-9)
        np.testing.assert_allclose(bush[0, 0, 1], flat[:2].mean(axis=0), atol=1e-9)
        np.testing.assert_allclose(bush[0, 2, 1], flat[2:4].mean(axis=0), atol=1e-9)
        wings = np.linalg.norm(bush[:, :, [0, 2]] - bush[:, :, [1, 1]], axis=-1)
        np.testing.assert_allclose(wings, np.linalg.norm(flat[1] - flat[0]) / 2)
        # No three wings lie in one sheet: seen from anywhere level with it, some wing shows its face.
        spread = (bush[:, 1, [0, 2]] - bush[:, 1, [1, 1]]).reshape(4, 3)
        spread /= np.linalg.norm(spread, axis=1, keepdims=True)
        for a in np.radians(np.arange(0, 360, 5)):
            look = np.array([np.cos(a), np.sin(a), 0])
            self.assertGreater(np.linalg.norm(np.cross(spread, look), axis=1).max(), 0.6)
        # The second view is the one a quarter turn round, and both keep to their own cells.
        cells = uv[:18].reshape(2, 9, 2) * SIZE
        for k, index in enumerate((5, 7)):
            x, y = BUSH.cell(index)
            np.testing.assert_allclose(cells[k].min(axis=0), [x, SIZE - y - BUSH.height_px])
            np.testing.assert_allclose(cells[k].max(axis=0), [x + BUSH.width_px, SIZE - y])


if __name__ == "__main__":
    sys.exit(not unittest.main(argv=[__file__], exit=False).result.wasSuccessful())
