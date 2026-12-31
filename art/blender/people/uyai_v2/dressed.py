"""Uyai's second head in her skin, on her dressed body, as one file for the engine.

    PEOPLE_SOURCES=<downloads> blender -b -t 4 --factory-startup --python-exit-code 1 \
        -P dressed.py -- <art> <run> <output> [--size 1024]

<art> is out/art, <run> the folder that fit.py wrote fit.npz in, and <output>
a new folder for uyai_L0.glb. Nothing of her first pack is written.

The recipe is her first head's, uyai_head.build, with four differences. The
head is the fitted one. Her brows are rooted under the drawn brow lines. Her
eyes are the size of the drawn ones and look at the viewer, as the drawing
does, where her first head looks up at her brother. And her hair is not built
yet: a close dark cap inside the drawn hairline stands in for it, which is
the scalp layer of her first hair without its puffs, fringe and loose hooks.
"""

import argparse
import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

PEOPLE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PEOPLE))
sys.dont_write_bytecode = True
import coils
import game
import model
import notices
import studio
import uyai
import uyai_game
import uyai_hair
import uyai_head
import uyai_rig
import uyai_wrap
from sculpt import smooth

# Her eyes, in millimetres of the game: up, and forward.
ANCHOR = np.array([0.0, 883.0, 72.0])
# The drawn iris is 33.5 px across where a millimetre is 3.05 px: 5.5 mm from
# its middle. game.eyes keeps the iris rim inside its next ring at 0.51 rad,
# which on her 11.2 mm globe is 5.47 mm, so hers stops just short of the drawing.
IRIS = 0.0053
# Where both eyes look: straight ahead at their own height, at the viewer's
# distance in the pictures she is judged in.
GAZE = (0.0, -1.67, 0.0)
# strands.brows roots the middle of a brow 2.4 mm under its line. The traced
# line is the top edge of a brow whose middle is 1.3 mm under that edge.
BROW_LIFT = 0.0011
# The drawn brows are fullest from the middle to the nose and thin out at the
# tail. Her first head thins them towards the nose.
INNER_BROW = (1.0, 1.0)
# Pigment of her upper and her lower lip, linear, set by lips.py against the
# skin beside them in the drawing: warmer than her first head's.
LIPS = ((0.120, 0.034, 0.020), (0.160, 0.048, 0.023))
# Height of the stand-in cap over the scalp, in metres.
CAP = 0.004


def metres(points):
    """Millimetres from her eyes, Y up and Z forward, to the game's metres."""
    return model.swap((np.asarray(points, float) + ANCHOR) / 1000)


def portrait(fit):
    """The fitted head in place of the one uyai.portrait sculpts."""

    def build(_scan, _fitted, faces, clay):
        v = metres(fit["new"])
        skin = [q for q in faces[:11144] if v[q, 2].min() > 0.75]
        lining = faces[11144:14034]
        obj = model.mesh("Face", v[:14062], skin + lining, clay, 0)
        obj.data.attributes.new("part", "INT", "FACE").data.foreach_set(
            "value", [0] * len(skin) + [1] * len(lining)
        )
        return obj, v

    return build


def hairline(fit):
    """The scalp of skin.masks with the drawn hairline as its front edge.

    The drawn line runs from the front of one ear over the forehead to the
    other. Round the back of the head, where no view of the drawing shows
    the skin, the scalp stays the shared one.
    """
    line = metres(fit["hairline"])

    def mask(p, landmarks, scalp):
        head = p[:, 2] > landmarks[8, 2]
        depth = p[head & (p[:, 2] > landmarks[27, 2] + 0.03), 1]
        middle = (depth.min() + depth.max()) / 2

        def turn(q):
            # Degrees round the head from the middle of the forehead.
            return np.degrees(np.arctan2(abs(q[:, 0]), middle - q[:, 1]))

        order = np.argsort(turn(line))
        height = np.interp(turn(p), turn(line)[order], line[order, 2])
        drawn = smooth(-0.001, 0.002, p[:, 2] - height) * head
        side = smooth(turn(line).max() - 4, turn(line).max() + 8, turn(p))
        return (1 - side) * drawn + side * scalp

    return mask


def growth(surface, landmarks):
    """An even, close cover over the whole scalp."""
    crown, face, _ = coils.groom(surface, landmarks)
    # The shared groom carries hair down in front of the ear. Hers stops
    # at the drawn line.
    behind = surface[0][:, 1] - landmarks[36:48, 1].mean()
    front = smooth(0.070, 0.058, behind)
    crown -= front * np.maximum(0, crown - surface[3]["scalp"])
    return crown, face, np.full(len(crown), CAP)


class Cap(uyai_hair.Puffs):
    """Only the layers that lie on the scalp. A stand-in until her hair is built."""

    @staticmethod
    def cards(append, p, n, faces, mask, distance, level):
        pass


def build(args):
    fit = np.load(args.run / "fit.npz")
    digest = hashlib.sha256(
        (args.run / "fit.npz").read_bytes() + Path(__file__).read_bytes()
    ).hexdigest()[:8]
    args.output.mkdir(parents=True, exist_ok=True)
    # The baked maps are kept by the shared scripts that made them, not by the
    # shape of the head or by what this file passes, so every fit and every
    # state of this file has its own folder for them.
    work = args.output / ("maps_" + digest)
    work.mkdir(exist_ok=True)
    profile = SimpleNamespace(
        **{k: v for k, v in vars(uyai).items() if not k.startswith("__")}
    )
    profile.portrait = portrait(fit)
    profile.hairline = hairline(fit)
    profile.IRIS_RADIUS = IRIS
    profile.GAZE = GAZE
    brows = metres(fit["brows"]) + [0, 0, BROW_LIFT]
    notices.copy(args.art, args.output)
    sc = studio.new(4)
    sc.cycles.device = "CPU"
    items = uyai_head.build(
        sc,
        work,
        args.size,
        0,
        clean=True,
        profile=profile,
        growth=growth,
        tufts=Cap,
        brows=brows,
        inner_brow=INNER_BROW,
        lips=LIPS,
    )
    _, _, marks, _, _, joints, *_ = items
    arm = uyai_rig.skeleton(sc, args.art.parent / "motion/ready/child_6.glb", joints)
    fabric = uyai_wrap.dress(args.art / "uyai-real", arm, 0)
    stand = uyai_rig.stand(sc, arm)
    args.level = 0
    args.stage = "walk"
    game.build(
        args,
        sc,
        work,
        arm,
        stand,
        *items,
        profile=profile,
        outfit=[fabric],
        hem_motion=None,
        offset=14062,
    )
    uyai_game.finish(args.output / "uyai_L0.glb", 0, marks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("art", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--size", type=int, choices=(1024, 2048), default=2048)
    build(parser.parse_args(sys.argv[sys.argv.index("--") + 1 :]))
