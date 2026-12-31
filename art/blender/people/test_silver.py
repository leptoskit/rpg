"""Check the grey groom on small flat patches of skin.

blender -b -t 4 --factory-startup --python-exit-code 1 -P art/blender/people/test_silver.py
"""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import silver
import texture_mips


class Cards(unittest.TestCase):
    def setUp(self):
        self.count = 12
        rng = np.random.default_rng(3)
        self.root = np.column_stack(
            (rng.uniform(0, 0.1, (self.count, 2)), np.zeros(self.count))
        )
        self.groom = silver.Groom()
        self.groom.cards(
            self.root + [0, 0, 0.001],
            np.tile([0, 0, 0.01], (self.count, 1)),
            np.tile([0.004, 0, 0], (self.count, 1)),
            np.tile(silver.BEARD_TUFTS[0], (self.count, 1)),
            silver.TUFT,
            np.tile([0, -1.0, 0], (self.count, 1)),
            np.linspace(0.4, 1, self.count),
            0.9,
            bind=self.root,
        )

    def test_both_faces_follow_one_skin_point(self):
        self.assertEqual(len(self.groom.parts), 2)
        for points, *_, bind in self.groom.parts:
            bind = bind.reshape(self.count, 4, 3)
            np.testing.assert_array_equal(bind, np.repeat(self.root[:, None], 4, 1))
            self.assertLess(
                np.ptp(points.reshape(self.count, 4, 3)[:, :, 1], axis=1).max(), 1e-12
            )

    def test_faces_look_opposite_ways_under_the_same_light(self):
        facing = []
        for points, faces, _, normals, *_ in self.groom.parts:
            p = points[faces - faces.min()]
            facing.append(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])[:, 1])
            np.testing.assert_array_equal(
                normals, np.tile([0, -1, 0], (4 * self.count, 1))
            )
        self.assertTrue((facing[0] * facing[1] < 0).all())

    def test_a_card_has_one_tint(self):
        # A small card can cover a sample far from the pixel centre.
        # Extrapolating a pale tip there gives a white flash.
        for part in self.groom.parts:
            np.testing.assert_array_equal(
                np.ptp(part[4].reshape(self.count, 4, 4), axis=1), 0
            )

    def test_pictures_stay_inside_their_tile(self):
        x, y = silver.BEARD_TUFTS[0]
        for part in self.groom.parts:
            uv = part[2].reshape(-1, 2) * silver.SIZE - [x, y]
            self.assertGreater(uv.min(), 0)
            self.assertLess(uv.max(), silver.TUFT)

    def test_hair_that_faces_the_sky_gives_up_blue(self):
        groom = silver.Groom()
        n = np.array([[0, -1.0, 0], [0, 0, 1.0]])
        groom.add(n * 0, np.array([[0, 1, 0]]), n[:, :2], n, 0.8, 1.0, 1.0)
        colour = groom.parts[0][4]
        np.testing.assert_allclose(colour[0, :3], 0.8 * silver.HEADROOM)
        self.assertGreater(colour[1, 0], colour[1, 1])
        self.assertGreater(colour[1, 1], colour[1, 2])


class Clumps(unittest.TestCase):
    def setUp(self):
        self.count = 40
        rng = np.random.default_rng(5)
        self.seat = np.column_stack(
            (rng.uniform(0, 0.1, (self.count, 2)), np.zeros(self.count))
        )
        up = np.tile([0, 0, 1.0], (self.count, 1))
        # As large as a clump gets on a head, and as small.
        radius = np.linspace(0.0025, 0.0075, self.count)
        self.groom = silver.Groom()
        silver.clump(
            self.groom,
            rng,
            self.seat,
            silver.norm(up + rng.normal(0, 0.22, (self.count, 3))),
            up,
            radius,
            0.62 * radius,
            np.ones(self.count),
            0.74,
            bind=self.seat,
        )
        (self.part,) = self.groom.parts

    def test_a_clump_is_solid_from_outside(self):
        points, faces = self.part[:2]
        corner = points[faces - faces.min()]
        out = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
        seat = np.repeat(self.seat, len(faces) // self.count, axis=0)
        self.assertTrue((((corner.mean(axis=1) - seat) * out).sum(axis=1) > 0).all())
        # Nothing is cut out of it: a hole in a clump is a dark fleck.
        self.assertGreater(self.part[4][:, 3].min(), silver.CUTOFF / silver.EDGE)

    def test_its_picture_stays_inside_the_body(self):
        uv = self.part[2].reshape(-1, 2) * silver.SIZE
        self.assertGreater(uv.min(), 0)
        self.assertLess(uv.max(), silver.BODY)

    def test_a_clump_follows_one_skin_point(self):
        bind = self.part[-1].reshape(self.count, -1, 3)
        np.testing.assert_array_equal(
            bind, np.repeat(self.seat[:, None], bind.shape[1], axis=1)
        )

    def test_the_foot_is_in_shade(self):
        tint = self.part[4][:, :3].max(axis=1).reshape(self.count, -1)
        self.assertTrue((tint[:, 0] > tint[:, -1]).all())


class Pictures(unittest.TestCase):
    def test_tiles_do_not_overlap(self):
        used = np.zeros((silver.SIZE, silver.SIZE), int)
        used[: silver.BODY, : silver.BODY] += 1
        for corners, size in (
            (silver.CROWN_TUFTS + silver.BEARD_TUFTS, silver.TUFT),
            (silver.SINGLES + silver.LOOPS, silver.SINGLE),
        ):
            for x, y in corners:
                self.assertLessEqual(max(x, y) + size, silver.SIZE)
                used[y : y + size, x : x + size] += 1
        for u, v in (silver.BROW, silver.LASH):
            self.assertEqual(used[int(v * silver.SIZE), int(u * silver.SIZE)], 0)
        self.assertEqual(used.max(), 1)

    def test_the_coat_repeats(self):
        offset = silver.nearest_lock(np.array([[0.02, 0.5], [1.02, 0.5], [0.02, -0.5]]))
        np.testing.assert_allclose(offset, offset[[0, 0, 0]], atol=1e-12)

    def test_share_of_the_coat(self):
        ranks = np.linspace(0.2, 1, 101)
        cover = silver.coverage(ranks, np.array([0.0, 0.3, 1.0]))
        self.assertEqual(cover[0], 0)
        alpha = np.linspace(0.2, 1, 4001)
        for tint, share in zip(cover[1:], (0.3, 1.0), strict=True):
            self.assertAlmostEqual(
                (alpha * tint >= silver.CUTOFF - 1e-9).mean(), share, delta=0.01
            )

    def test_sparse_fibres_outlast_a_dense_lock(self):
        # Both halves hold fibres 3 px wide, crowded on the left. At a
        # quarter of the size a plain cut keeps the crowd as one plate.
        tile = np.ones((192, 192, 4), np.float32)
        x = np.arange(192)
        tile[..., 3] = np.where(x < 96, x % 5 < 3, x % 13 < 3)
        kept = {}
        for ridge in (0.0, 1.6):
            mips = texture_mips.levels(
                tile,
                "colour",
                silver.CUTOFF,
                tiles={"a": (0, 0, 192, silver.EDGE)},
                ridge=ridge,
            )
            third = [m for m, _ in zip(mips, range(3), strict=False)][2]
            row = third[24, :, 3] / 255 >= silver.EDGE
            kept[ridge] = row[24:].sum()
        self.assertGreater(kept[1.6], kept[0.0])
        self.assertGreaterEqual(kept[1.6], 6)


class Growth(unittest.TestCase):
    def test_no_whiskers_inside_an_open_mouth(self):
        import etebom

        # Same mask and position in the closed pose. The second sample
        # belongs to the oral lining, revealed only when the jaw opens.
        points = np.tile([0, -0.014, -0.089], (2, 1))
        attr = {"scalp": np.zeros(2), "beard": np.ones(2), "lip": np.zeros(2)}
        landmarks = np.zeros((68, 3))
        landmarks[8, 2] = -0.11
        _, beard, _ = etebom.growth(
            (points, None, None, attr), landmarks, np.array([11247, 11248])
        )
        np.testing.assert_array_equal(beard, [1, 0])

    def test_a_low_lid_still_closes(self):
        import etebom

        # Rest and blink together must travel as far as a full ICT blink.
        for across in (0.02, 0.05):
            moved = etebom.BLINK + (1 - etebom.BLINK) * etebom.blink_travel(across)
            self.assertGreater(moved, 1.03)


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
