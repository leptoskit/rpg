"""The boy: eight, curious, never still. Builds him from nothing.

    blender --background --factory-startup --python-exit-code 1 --python art/blender/boy.py -- \\
        SOURCES OUT [--draft] [--check]

SOURCES is the folder `art/fetch.py` fills. OUT gets the GLB files, the
textures and `boy.json` with the counts. `--draft` paints at half size.
`--check` looks for legs coming through the wrap in every clip.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np

import human
import paint
from kit import smoothstep, srgb

NAME = "boy"
TONE = "6B4430"
KNOT = 0.62  # where the wrap is tied, in radians from the front to his left
LEGS_IN = 8.5  # degrees the base body's splayed legs are brought together
HEAD_BACK = 0.014  # how far the head is brought back over the shoulders, in metres
CORD_SPLIT = (0.006, 0.42)  # where head and body textures meet, hidden by the cord
# How much texture each kind of surface gets, beside plain skin. See `person`.
DENSITY = {1: 1.7, 2: 1.3, 3: 0.45, 4: 0.7, 6: 1.0, 7: 0.9}


def HAIR(canon):
    """How thick his hair is, in metres: short at the sides, a little more on top."""
    return 0.0035 + 0.0045 * smoothstep(76, 84, canon[:, 1])


SOLE, KNEE, KNEE_AT = -81.7, -36.9, (15.8, -36.9, 3.2)  # on the base mesh, in centimetres
CHIN = 747  # the lowest vertex of the chin on the base mesh

# MakeHuman targets and how much of each. `both` targets run on left and right.
TARGETS = {
    "head/head-round": 0.45,
    "head/head-scale-horiz-incr": 0.12,
    "head/head-scale-vert-decr": 0.12,
    "forehead/forehead-nubian-incr": 0.30,
    "nose/nose-curve-concave": 0.45,
    "nose/nose-scale-vert-decr": 0.30,
    "nose/nose-point-width-incr": 0.35,
    "nose/nose-volume-incr": 0.10,
    "mouth/mouth-scale-horiz-incr": 0.30,
    "mouth/mouth-upperlip-volume-incr": 0.20,
    "mouth/mouth-lowerlip-volume-incr": 0.15,
    "mouth/mouth-angles-up": 0.55,
    "mouth/mouth-cupidsbow-incr": 0.25,
    "chin/chin-prominent-incr": 0.25,
    "chin/chin-height-incr": 0.15,
    "neck/neck-scale-horiz-decr": 0.45,
    "torso/torso-muscle-pectoral-decr": 0.60,
    "torso/torso-vshape-decr": 0.45,
    "torso/measure-shoulder-dist-decr": 0.35,
    "stomach/stomach-tone-decr": 0.30,
}
BOTH = {
    "eyes/{}-eye-scale-incr": 0.85,
    "eyes/{}-eye-height2-incr": 0.55,
    "eyes/{}-eye-height1-incr": 0.35,
    "cheek/{}-cheek-volume-incr": 0.10,
    "cheek/{}-cheek-bones-incr": 0.25,
    "ears/{}-ear-wing-incr": 0.75,
    "ears/{}-ear-scale-incr": 0.35,
    "hands/{}-hand-scale-incr": 0.35,
    "feet/{}-foot-scale-incr": 0.35,
    "arms/{}-upperarm-shoulder-muscle-decr": 0.50,
    "arms/{}-upperarm-muscle-decr": 0.30,
}

# Hand moves after the targets: where on the base (cm), how far it reaches, and
# the push (mm). x is mirrored, and a push along x goes outwards on both sides.
MOVES = [
    ((0.0, 79.5, 13.5), (6.0, 3.6, 5.0), (0.0, 1.5, 6.0)),  # a round, full forehead
    ((0.0, 82.0, 12.5), (8.0, 5.0, 6.0), (0.0, 4.0, 4.5)),  # that rises before it turns over
    ((6.4, 80.5, 6.0), (4.0, 4.5, 7.0), (5.0, 0.5, 0.0)),  # and a broad crown above the temples
    ((0.0, 65.4, 15.6), (2.2, 0.7, 1.2), (0.0, 1.3, -0.3)),  # lips just touch
    ((0.0, 66.9, 15.8), (2.4, 0.8, 1.2), (0.0, -0.3, -0.4)),
    ((5.4, 65.0, 9.5), (2.4, 2.8, 4.5), (-3.0, 0.8, 0.0)),  # less jaw at the sides
    ((0.0, 61.6, 9.0), (4.5, 1.6, 4.0), (0.0, 3.5, -2.0)),  # a clean line from chin to throat
    ((0.0, 59.0, 7.4), (4.0, 2.4, 3.0), (0.0, 0.0, -4.0)),  # and a slim neck
    ((4.8, 60.0, 1.5), (2.0, 3.0, 5.0), (-3.0, 0.0, 0.0)),
    ((3.4, 74.9, 14.3), (2.6, 1.0, 2.5), (0.0, 0.8, 0.3)),  # brows a little lifted: he wants to know
]

HEADS_TALL = 5.5


def targets(base):
    # Lean, as a boy who runs everywhere is, but not thin.
    offsets = 0.5 * base.age(8.0) + 0.5 * base.age(8.0, weight="minweight")
    for name, amount in TARGETS.items():
        offsets += amount * base.target(name)
    for name, amount in BOTH.items():
        for side in "lr":
            offsets += amount * base.target(name.format(side))
    return offsets


def shape(base):
    """The sculpted boy, in metres, for every vertex of the base."""
    points = (base.positions + targets(base)) * human.SCALE
    canon = base.positions * 10
    points = human.push(points, canon, MOVES)
    # Chest and belly are plain skin: no detail there, whatever he wears.
    for name in ("breast/nipple-size-incr", "breast/nipple-point-incr", "stomach/stomach-navel-in"):
        moved = np.linalg.norm(base.target(name), axis=1)
        points = human.calm(points, base.groups["body"][:, :, 0], moved > 0.02 * moved.max())
    # A child's chest is flat, and stays flat when his arms come forward.
    x, y, z = np.abs(canon[:, 0]), canon[:, 1], canon[:, 2]
    chest = (x < 15.5) & (y > 22) & (y < 53) & (z > 2.5)
    inward = np.minimum.reduce([(15.5 - x) / 3, (53 - y) / 5, (y - 22) / 6, (z - 2.5) / 3, np.ones(len(x))])
    fade = 0.95 * smoothstep(0, 1, inward)[:, None]
    points += fade * (human.calm(points, base.groups["body"][:, :, 0], chest) - points)
    points = fingertips(base, points, canon)
    # A child's head is large for his body. Grow it from the top of the neck,
    # easing in along the neck so the shoulders keep their size.
    body = points[: human.BODY_VERTICES]
    chin = points[CHIN, 1]
    height, head = np.ptp(body[:, 1]), body[:, 1].max() - chin
    grow = (HEADS_TALL * head - height) / ((1 - HEADS_TALL) * head)
    pivot = np.array([0.0, chin - 0.012, 0.012])
    share = np.clip((canon[:, 1] - 57.5) / 5.5, 0, 1)
    share = (share * share * (3 - 2 * share))[:, None]
    near = (np.abs(canon[:, 0]) < 12)[:, None]
    points = points + (points - pivot) * grow * share * near
    # Carried over the shoulders, not poked forward: that is how old men stand.
    return points - share * near * (0, 0, HEAD_BACK)


def fingertips(base, points, canon):
    """The base has an adult's fingers, narrowing to long nails. His are short, and round at the end."""
    out = points.copy()
    for s in "lr":
        ends = [[base.vertices[f"joint-{s}-finger-{f}-{k}"] for k in (3, 4)] for f in range(1, 6)]
        where = [[canon[cube].mean(0) for cube in pair] for pair in ends]
        gap = np.stack([np.linalg.norm(canon - a - np.clip((canon - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)[:, None] * (b - a), axis=1) for a, b in where])
        for f, (joint, tip) in enumerate(ends):
            mine = (gap.argmin(0) == f) & (gap[f] < 1.6)
            a, b = points[joint].mean(0), points[tip].mean(0)
            t = (points[mine] - a) @ (b - a) / ((b - a) @ (b - a))
            axis = a + t[:, None] * (b - a)
            wider = 1 + (0.16 if f == 0 else 0.34) * smoothstep(0.0, 0.75, t)
            out[mine] = axis + (points[mine] - axis) * wider[:, None] - (b - a) * (0.14 * smoothstep(0.2, 1.0, t) * t)[:, None]
    return out


def waist_and_hem(base, points):
    """Where the wrap is tied, just under the navel, and where it ends, at the knee."""
    hips = points[base.vertices["joint-pelvis"], 1].mean()
    spine = points[base.vertices["joint-spine-3"], 1].mean()
    knee = points[base.vertices["joint-l-knee"], 1].mean()
    return hips + 0.62 * (spine - hips), knee + 0.012


def masks(base):
    """Per-vertex paint masks, taken from what each target moves."""
    def moved(name):
        amount = np.linalg.norm(base.target(name), axis=1)
        return amount / amount.max()

    return {
        "upper_lip": moved("mouth/mouth-upperlip-volume-incr"),
        "lower_lip": moved("mouth/mouth-lowerlip-volume-incr"),
    }


def skin(c, normal, masks, head):
    """His skin and hair: colour, roughness, height, and how open it is to light."""
    color, rough, height = paint.skin(c, masks, srgb(TONE))
    if not head:
        color, rough, height = paint.body(c, normal, masks, srgb(TONE), color, rough, height)
        return *paint.dust(c, color, rough, dusty(c)), height, np.ones(len(c))
    color, rough, height = paint.eyebrows(c, color, rough, height)
    # Somebody wiped his face with a dusty hand, and it was him.
    x, y = c[:, 0] - 4.6, c[:, 1] - 69.2
    along, across = 0.8 * x + 0.6 * y, 0.8 * y - 0.6 * x
    smear = np.exp(-((along / 1.9) ** 2) - (across / 1.0) ** 2) * (0.75 + 0.6 * paint.fbm(c, 0.9, 2, seed=77))
    color, rough = paint.dust(c, color, rough, 0.36 * smear * (c[:, 2] > 6))
    return paint.crop(c, color, rough, height)


def dusty(c):
    """Where a barefoot day leaves its dust: thick on the feet, gone by mid-shin, and on both knees."""
    up = (c[:, 1] - SOLE) / (KNEE - SOLE)
    knees = paint.blob(c, (KNEE_AT[0], KNEE_AT[1] - 1.0, KNEE_AT[2] + 5), (3.6, 4.0, 5))
    edge = up + 0.22 * paint.fbm(c, 0.22, 3, seed=76)
    return 0.48 * (1 - smoothstep(0.10, 0.62, edge)) + 0.28 * knees


def main():
    import clips
    import moves
    import person

    parser = argparse.ArgumentParser()
    parser.add_argument("sources")
    parser.add_argument("out")
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--library", nargs="*", default=[], help="GLB files of the Universal Animation Library")
    parser.add_argument("--borrow", nargs="*", default=[], help="clips to add from them, as they are")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    os.makedirs(options.out, exist_ok=True)
    at = lambda *path: os.path.join(options.sources, *path)
    boy = person.Person(sys.modules[__name__], person.Sources(
        at("mpfb2", "src", "mpfb", "data"), at("faceunits01", "targets", "faceunits"), at("visemes02", "targets", "visemes")))
    boy.assemble()
    levels = boy.levels()
    scale = 2 if options.draft else 1
    paths = boy.textures(options.out, 1024 // scale, 2048 // scale)
    played = moves.moves(boy.skeleton)
    if options.borrow:
        library = clips.Library(*options.library)
        played += [clips.borrowed(name, boy.skeleton, library) for name in options.borrow]
    if options.check:
        boy.covered(played)
    report = [
        boy.write(os.path.join(options.out, "boy.glb"), [(0, levels[0])], paths, played),
        boy.write(os.path.join(options.out, "boy_lods.glb"), list(enumerate(levels)), paths, played),
    ]
    with open(os.path.join(options.out, "boy.json"), "w") as file:
        json.dump(report, file, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
