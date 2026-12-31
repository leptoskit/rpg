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
from place.habit import PIPE
from place.limbs import Branch, Detail, Side, Skin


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

    def test_wood_thins_at_every_shoot(self):
        trunk, limbs, *_ = mango.skeleton()
        for limb in limbs.values():
            self.assertTrue((np.diff(limb.radius) <= 1e-9).all())
        fed = sum(limb.width(0) ** PIPE for i, limb in limbs.items() if i in (0, 4, 5))
        self.assertLess(fed, trunk.width(0) ** PIPE)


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


if __name__ == "__main__":
    sys.exit(not unittest.main(argv=[__file__], exit=False).result.wasSuccessful())
