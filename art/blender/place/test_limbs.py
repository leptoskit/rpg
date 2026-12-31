"""Run with Blender's Python: Blender -b -P art/blender/place/test_limbs.py"""

import math
import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "landing_real"), str(HERE.parent), str(HERE.parents[1])]
import mango
import mangrove
import trees
from place import oilpalm, plants, sight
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
    # Near the eye a grown palm spends on its bare stem: ledges, roots, ferns and fibre. A young one spends on
    # its leaflets, each of which is two sheets.
    PALMS = ((oilpalm.TALL, (17_500, 7_100, 1_700, 560)), (oilpalm.YOUNG, (19_500, 4_700, 1_100, 420)))
    WALK = np.array([[2.0, y, 1.3] for y in np.arange(-6, 6.01, 0.25)])  # A path two metres from a palm's foot.

    def test_every_level_fits_its_budget(self):
        for habit, most in self.PALMS:
            for level, limit in enumerate(most):
                with self.subTest(height=habit.height, level=level):
                    skin, leaves = oilpalm.grow(habit, level, 41)
                    count = len(skin.f) + len(leaves.f) + len(oilpalm.bunch(habit, level, 41).f)
                    self.assertLessEqual(count, limit)
                    self.assertTrue(np.isfinite(skin.p).all())
                    # Lichen is the one thing on a stem paler than the scan. The export moves it into the sheet.
                    self.assertLessEqual(np.max(skin.c), oilpalm.LICHEN.max(), "a tint paler than lichen")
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

    def test_leaflets_are_ragged(self):
        """No leaf is a comb. By turns its leaflets stand up from the rib and hang under it, no two neighbours
        are as long, and a few are torn short."""
        habit = oilpalm.YOUNG
        trunk = oilpalm.column(habit, 0)
        torn = total = 0
        for index, (_, *leaf, age) in enumerate(oilpalm.crown(habit, 0, trunk, np.random.default_rng([41, 97]))):
            _, path, reach, _ = oilpalm.stalk(habit, 0, *leaf)
            every = list(oilpalm.leaflets(path, reach, habit, habit.pairs[0], np.random.default_rng([41, index, 7])))
            torn += sum(one.torn for one in every)
            total += len(every)
            for hand in (-1, 1):
                side = sorted((one for one in every if one.hand == hand), key=lambda one: one.along)
                way = np.array([one.way for one in side])
                size = np.array([one.size for one in side])
                # The angle between each leaflet and the next. On a comb it is the bend of the rib and no more.
                apart = np.arccos(np.clip(np.einsum("ij,ij->i", way[:-1], way[1:]), -1, 1))
                with self.subTest(leaf=index, hand=hand):
                    self.assertGreater(np.median(apart), 0.12)
                    self.assertGreater(np.median(np.abs(np.diff(size)) / size[:-1]), 0.04)
        self.assertGreater(torn, 0.03 * total)
        self.assertLess(torn, 0.12 * total)

    def test_a_near_leaflet_has_two_sides(self):
        """Its upper side and its underside are two sheets on one outline, each seen from its own side only. So
        the faces of a near palm's leaves look every way in equal measure, and a far palm's sheets do not."""

        def lopsided(leaves):
            p, f = np.array(leaves.v), np.array(leaves.f)
            area = np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]])
            return np.linalg.norm(area.sum(0)) / np.linalg.norm(area, axis=1).sum()

        self.assertLess(lopsided(oilpalm.grow(oilpalm.YOUNG, 0, 41)[1]), 0.01)
        self.assertGreater(lopsided(oilpalm.grow(oilpalm.YOUNG, 1, 41)[1]), 0.05)
        self.assertEqual(oilpalm.young.wear(0), "palm leaflets")
        self.assertIn(oilpalm.young.wear(0), oilpalm.ONE_SIDED)
        self.assertIsNone(oilpalm.young.wear(1))
        self.assertIsNone(oilpalm.tall.wear(0))

    def test_two_palms_share_what_comes_out_the_same(self):
        """Each palm has its own shaded side, so its stem is its own. Their leaves are one mesh, and so are
        two stems too far off for the shade to show. The grove stores a mesh once, whatever it is called."""
        wears = bpy.data.materials.new("worn by a test")

        def prints(level, lee, cut=frozenset()):
            found = []
            for part, name in zip(oilpalm.grow(oilpalm.TALL, level, 41, cut, lee), ("stem", "leaves")):
                made = part.make(f"{name} {lee}", wears)
                found.append(plants.fingerprint(made.data))
                bpy.data.meshes.remove(made.data)
            return found

        (stem, leaves), (other_stem, other_leaves) = prints(0, 0.3), prints(0, 2.1)
        self.assertNotEqual(stem, other_stem)
        self.assertEqual(leaves, other_leaves)
        self.assertNotEqual(leaves, prints(0, 0.3, frozenset({2}))[1])
        self.assertEqual(prints(3, 0.3), prints(3, 2.1))
        self.assertNotEqual(prints(3, 0.3)[0], stem)

    def test_a_leaf_across_the_walk_is_lopped(self):
        """People cut the leaves that hang in their way. What is left of one is a stub, at every level."""
        habit = oilpalm.YOUNG
        cut = oilpalm.lopped(habit, 41, self.WALK)
        self.assertTrue(cut)
        self.assertLess(len(cut), habit.leaves)
        self.assertFalse(oilpalm.lopped(habit, 41, self.WALK + [8, 0, 0]))
        self.assertFalse(oilpalm.lopped(habit, 41, None))

        def clear(leaves):
            return np.linalg.norm(np.array(leaves.v)[:, None] - self.WALK[None], axis=-1).min()

        whole, kept = (oilpalm.grow(habit, 0, 41, some)[1] for some in (frozenset(), cut))
        self.assertLess(clear(whole), sight.CLEAR)
        self.assertGreater(clear(kept), sight.CLEAR - 0.15)  # A leaflet hangs a little outside its leaf's outline.
        for level in range(4):
            with self.subTest(level=level):
                self.assertLess(len(oilpalm.grow(habit, level, 41, cut)[1].f), len(oilpalm.grow(habit, level, 41)[1].f))
        # A palm is told where the walk is in its own metres, and cuts the same leaves whenever it is asked.
        palm = oilpalm.Palm(habit, "by the walk", self.WALK)
        self.assertEqual(palm.cut(41), cut)
        self.assertIs(palm.cut(41), palm.cut(41))

    def test_a_grown_stem_is_ledged_stained_and_rooted(self):
        """Below its leaf bases a grown palm is a stack of ledges, darker than the scan but for its lichen,
        green on the side the afternoon sun never reaches, with a mound of roots at the clay. A young palm has
        none of it."""
        habit = oilpalm.TALL
        low, high = habit.bare
        lee = 1.0
        skin, _ = oilpalm.grow(habit, 0, 41, lee=lee)
        trunk = oilpalm.column(habit, 0)

        def band(skin):
            p, c = np.array(skin.p), np.array(skin.c)
            angle, z = oilpalm.about(trunk, p)
            far = np.hypot(
                p[:, 0] - np.interp(z, trunk.path[:, 2], trunk.path[:, 0]),
                p[:, 1] - np.interp(z, trunk.path[:, 2], trunk.path[:, 1]),
            )
            # The stem itself, and not the roots or leaf bases that stand on it.
            on = (z > low + 0.2) & (z < high - 0.6) & (far < 0.32)
            return angle[on], z[on], c[on]

        angle, z, c = band(skin)
        self.assertGreater(len(np.unique(np.round(z, 3))), (high - low - 0.8) / oilpalm.LEDGE)
        # All round the stem the lip of a ledge stands out of the pocket above it, by a finger's breadth or more
        # where the ledge is whole.
        ring = np.array([[0.2 * math.cos(a), 0.2 * math.sin(a), 1.5] for a in np.linspace(0, math.tau, 48)])
        lip, pocket = (oilpalm.knobs(trunk, {"side": side, "ledge": 3})(ring) for side in (1, -1))
        self.assertGreater((lip - pocket).min(), 0)
        self.assertGreater((lip - pocket).max(), 0.08)
        pale = c.max(axis=1) > oilpalm.STEM.max()
        self.assertLess(c[~pale].mean(), 0.45)
        self.assertTrue(0.1 < pale.mean() < 0.4, "lichen lies in crusts: neither a speck nor a coat")
        away = np.cos(angle - lee)
        green = c[:, 1] - c[:, 0]
        self.assertGreater(green[away > 0.5].mean(), green[away < -0.5].mean() + 0.02)
        self.assertGreater(green.max(), 0.05)
        roots = [f for f in skin.f if max(skin.p[i][2] for i in f) < habit.boss + 0.05]
        self.assertGreater(len(roots), 3 * habit.roots)
        # The mound: the foot is half as wide again as the stem a stride up.
        self.assertGreater(trunk.width(oilpalm.along(trunk, 0)), 1.5 * trunk.width(oilpalm.along(trunk, 0.8)))
        young, _ = oilpalm.grow(oilpalm.YOUNG, 0, 41)
        self.assertLess(len(young.f), len(skin.f) / 2)

    def test_what_lodges_behind_the_old_leaf_bases(self):
        """Ferns and rags of fibre, between a man's reach and where no eye can tell them from leaves."""
        fern, frond = ([c / 1024 for c in cell] for cell in (oilpalm.plants.FERN, oilpalm.plants.FROND))
        leaves = oilpalm.grow(oilpalm.TALL, 0, 41)[1]
        p, (u, v) = np.array(leaves.v), np.array(leaves.uv).T
        ferns = (u > fern[0]) & (u < fern[2]) & (v > fern[1]) & (v < fern[3])
        self.assertGreater(ferns.sum(), 0)
        self.assertGreater(p[ferns, 2].min(), 1.0)
        self.assertLess(p[ferns, 2].max(), 5.8)
        rags = (u > frond[0]) & (u < frond[2]) & (v > frond[1]) & (v < frond[3]) & (p[:, 2] < 5.2)
        self.assertGreater(rags.sum(), 0)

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
        # The three behind the log have a wider cage, inside the same allowance.
        (mangrove.WIDE[mangrove.LOW], (14_684, 6_436, 2_966, 1_874), 1.6),
        (mangrove.WIDE[mangrove.TALL], (14_684, 6_436, 2_966, 1_874), 1.6),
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
