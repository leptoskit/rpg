"""Four proofs of Dad's cloth, each level against the nearest.

    blender -b -t 4 --factory-startup --python-exit-code 1 \
      -P art/blender/people/dad_proof.py -- skin CLIPS.glb [CLIPS.glb ...] --actors final/dad_L?.glb
    ... -- hem adult_5.glb --actors final/dad_L?.glb
    ... -- shoulder adult_5.glb --actors final/dad_L?.glb
    ... -- belt engine_belt_L1.png engine_belt_L2.png

`skin` fails if skin stands outside the cloth over it in any clip past level 1.
It prints levels 0 and 1, whose cloth lies as close to him as it did, for comparison. `hem` sets
the lower edge of the cloth against level 0. `shoulder` sets the outline of the
cloth over his left shoulder against level 1, from five sides. `belt` fails if
a crop of his belt, captured in the engine, has a dark patch that the same crop
of level 1 has not. Level 2 once showed the inside of a folded corner there.
"""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

sys.path.insert(0, str(Path(__file__).resolve().parent))
import far_cover
from efiong_proof import lattice

# Skin through the cloth in one frame that fails the proof, in cm².
BARE = 1.0
# How far the hem may lie from level 0, on the whole and at any one place, and
# how far one crossing may hang from the two beside it, in metres.
HEM_MEAN, HEM_MOST, TOOTH = 0.008, 0.012, 0.030
# How far the outline may lie from level 1 on the whole, and how deep a notch
# beside it may be, in metres. That is two pixels at 6 m and one at 20 m.
OUTLINE, NOTCH = {"2": 0.008, "3": 0.0135}, 0.010
# How much of a belt crop may be a dark patch, in percent.
PATCH = 0.05
SIDES = (-40, -15, 10, 35, 180)


def cloth(actor, pitch=0.012):
    """One level without its fringe, which hangs below the hem and hides nothing."""
    him = far_cover.Dressed(actor, pitch)
    uv = him.field(him.part["attributes"]["TEXCOORD_0"])
    him.faces = him.faces[np.ptp(uv[him.faces], axis=1).max(1) > 1e-6]
    return him


def skin(args):
    """Measure the skin outside the cloth, in each clip and at each level."""
    poses = far_cover.Poses(args.actors[0], args.clips, args.step)
    failed = False
    for actor in args.actors:
        him = cloth(actor)
        far = actor.stem[-1] in "23"
        # The worst frame with the weights the cloth is cut for, then as the
        # engine plays a clip that has none. See Dressed.gaps for the legs.
        worst = {}
        for name, rows in poses.clips.items():
            for row in rows:
                *_, bare, left = him.gaps(row, 0)
                kinds = [("fitted", bare)]
                if not row[3]:
                    kinds = [("unweighted", bare), ("legs astray", left)]
                for kind, places in kinds:
                    key = (name in far_cover.DEEP, kind, name)
                    area = 1e4 * him.area[[i for i, *_ in places]].sum()
                    worst[key] = max(worst.get(key, (-1, 0)), (area, row[0]))
        for deep in (False, True):
            for kind in ("fitted", "unweighted", "legs astray"):
                found = {
                    n: w for (d, k, n), w in worst.items() if (d, k) == (deep, kind)
                }
                if not found:
                    continue
                name = max(found, key=found.get)
                area, frame = found[name]
                over = sum(w[0] > BARE for w in found.values())
                counted = far and not deep and kind != "legs astray"
                failed |= counted and over > 0
                print(
                    f"{actor.name} {'deep bends' if deep else 'clips':10s} {kind:11s}",
                    f"most {area:6.2f} cm2 in {name} at {frame:.0f},",
                    f"{over} of {len(found)} clips over {BARE} cm2",
                    "" if counted else "(not counted)",
                    flush=True,
                )
    if failed:
        raise SystemExit("Skin stands outside his cloth")


def posed(args):
    """The cloth of each level as he stands, and in the widest part of his stride."""
    poses = far_cover.Poses(args.actors[0], args.clips[:1], 4)
    frames = [("idle", poses.clips["idle"][0])]
    walk = [row for row in poses.clips["walk_wrapped"] if row[3]]
    names = [poses.names.index("foot_" + side) for side in "lr"]

    def stride(row):
        feet = row[1][names][:, :, 3]
        return np.linalg.norm(feet[0] - feet[1])

    frames.append(("walk", max(walk, key=stride)))
    for actor in args.actors:
        him = cloth(actor)
        for name, (_, joints, weights, _) in frames:
            points = him.pose(joints, weights)[0]
            # Measure from the axis of his chest. A stride carries him forwards.
            chest = joints[him.names.index("spine_03")] @ [0, 0, 1.3, 1]
            yield actor, him, name, points - chest * [1, 1, 0]


def hem(args):
    """Compare the height of the lower edge all the way round him with level 0."""
    first, failed = {}, False
    sectors = np.radians(np.arange(0, 360, 15))
    for actor, him, name, points in posed(args):
        rim = np.flatnonzero(abs(him.drape[:, 1] - 0.65) < 1e-5)
        rim = rim[np.isin(rim, him.faces)]
        rim = rim[np.argsort(him.drape[rim, 0], kind="stable")]
        line = points[rim]
        t = np.linspace(0, 1, 9)[:-1, None, None]
        edge = (line[:-1] * (1 - t) + line[1:] * t).reshape(-1, 3)
        turn = np.arctan2(edge[:, 1], edge[:, 0])
        height = np.full(len(sectors), np.nan)
        for i, a in enumerate(sectors):
            near = abs((turn - a + np.pi) % (2 * np.pi) - np.pi) < np.radians(10)
            if near.any():
                height[i] = edge[near, 2].min()
        reference = first.setdefault(name, height)
        mean = np.nanmean(height - reference)
        # Where one end lies over the other the edge drops by a hand. That
        # step may turn to the next sector.
        beside = np.stack([np.roll(reference, n) for n in (-1, 0, 1)])
        above = height - np.fmax.reduce(beside)
        below = np.fmin.reduce(beside) - height
        most = np.nanmax(np.maximum(above, below).clip(0))
        # A tooth is how far one crossing of the edge hangs from its neighbours.
        z = line[:, 2]
        tooth = abs(z[1:-1] - (z[:-2] + z[2:]) / 2).max()
        bad = abs(mean) > HEM_MEAN or most > HEM_MOST or tooth > TOOTH
        failed |= bad
        print(
            f"{actor.name} {name:5s} hem {1000 * np.nanmean(height):.1f} mm up,",
            f"{1000 * mean:+.1f} mm from the first on the whole,",
            f"{1000 * most:.1f} mm at the most, deepest tooth {1000 * tooth:.1f} mm",
            "FAIL" if bad else "",
            flush=True,
        )
    if failed:
        raise SystemExit("The hem is not where level 0 has it")


def shoulder(args):
    """Compare the upper outline of the sash with level 1, column by column."""
    outlines, failed = {}, False
    column = 0.004
    for actor, him, name, points in posed(args):
        faces = him.faces[(him.drape[him.faces, 1] > 0.705).all(1)]
        which, mix = lattice(points[faces], column / 2, ends=True)
        place = np.einsum("nk,nkd->nd", mix, points[faces[which]])
        for side in SIDES:
            a = np.radians(side)
            across = place[:, 0] * np.cos(a) + place[:, 1] * np.sin(a)
            cell = np.round(across / column).astype(int) + 200
            top = np.full(400, -np.inf)
            np.maximum.at(top, cell, place[:, 2])
            outlines[actor.name, name, side] = top
    levels = [actor.name for actor in args.actors]
    near = next(n for n in levels if n.endswith("L1.glb"))
    for level in [n for n in levels if n[-5] in "23"]:
        for name in ("idle", "walk"):
            lines = []
            for side in SIDES:
                a, b = outlines[near, name, side], outlines[level, name, side]
                # The crest of the shoulder, where the cloth meets the sky.
                both = np.isfinite(a) & np.isfinite(b) & (a > a.max() - 0.09)
                gap = b[both] - a[both]
                keep = np.flatnonzero(np.isfinite(b) & (b > b.max() - 0.09))
                z = b[keep[0] : keep[-1] + 1]
                # How deep the outline dips between two higher places.
                left = np.maximum.accumulate(z)
                right = np.maximum.accumulate(z[::-1])[::-1]
                lines.append((abs(gap).mean(), (np.minimum(left, right) - z).max()))
            mean, notch = np.max(lines, axis=0)
            bad = mean > OUTLINE[level[-5]] or notch > NOTCH
            failed |= bad
            print(
                f"{level} {name:5s} shoulder outline {1000 * mean:.1f} mm from level 1",
                f"on the whole, deepest notch {1000 * notch:.1f} mm",
                "FAIL" if bad else "",
                flush=True,
            )
    if failed:
        raise SystemExit("His shoulder changes shape past level 1")


def brightness(path):
    """Average each 7 pixel window of a crop, so that weave and creases blend in."""
    image = bpy.data.images.load(str(path.resolve()))
    image.colorspace_settings.name = "Non-Color"
    width, height = image.size
    pixels = np.array(image.pixels[:]).reshape(height, width, image.channels)
    return sliding_window_view(
        pixels[:, :, :3] @ [0.2126, 0.7152, 0.0722], (7, 7)
    ).mean((2, 3))


def belt(args):
    """Look for a patch much darker than anything near it on the first crop.

    Take every crop in the game's engine from 6 m at twice 1080p, in one pose.
    """
    first, *others = args.pictures
    near = np.pad(brightness(first), 8, mode="edge")
    darkest = sliding_window_view(near, (17, 17)).min((2, 3))
    failed = []
    for path in others:
        ratio = brightness(path) / darkest
        share = 100 * (ratio < args.dark).mean()
        print(
            f"{path.name}: darkest {ratio.min():.2f} of the first nearby, "
            f"{share:.2f}% under {args.dark}",
            flush=True,
        )
        if share > PATCH:
            failed.append(path.name)
    if failed:
        raise SystemExit(f"A dark patch on his belt in {', '.join(failed)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    checks = parser.add_subparsers(dest="check", required=True)
    for run in (skin, hem, shoulder):
        one = checks.add_parser(run.__name__, help=run.__doc__)
        one.add_argument("clips", type=Path, nargs="+")
        one.add_argument("--actors", type=Path, nargs="+", required=True)
        one.add_argument(
            "--step", type=int, default=5, help="Most frames between poses"
        )
        one.set_defaults(run=run)
    one = checks.add_parser("belt", help=belt.__doc__)
    one.add_argument("pictures", type=Path, nargs="+", help="Level 1 first")
    one.add_argument(
        "--dark", type=float, default=0.7, help="Share of the first picture"
    )
    one.set_defaults(run=belt)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.run(args)


if __name__ == "__main__":
    main()
