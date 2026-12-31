"""Her lips against the skin beside them, in the drawing and in an engine picture.

    python lips.py <work> <run> <engine picture of the front panel>

The rule is in docs/character-portraits.md: sample the upper lip and the skin
above it, then the lower lip and the chin, under one light, and keep the ratios
of display luma and of blue to green within five points of the drawing's.

The engine picture is the front panel as engine_sheet.py frames it, at any
size, in the light of the drawing. Both pictures are read at the same places,
which are her fitted landmarks through the front camera.
"""

import os
import sys
import tomllib
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, os.environ.get("PEOPLE_SHARED") or str(HERE.parent))
import face

# Millimetres round each place that are read.
PATCH = 1.2
LUMA = np.array([0.2126, 0.7152, 0.0722])


def places(head, lm):
    """Where to read, in her millimetres, as lists of points to pool."""
    at = {k: head[lm[k]] for k in (8, 32, 34, 50, 51, 52, 57, 62, 66)}
    return {
        "upper lip": [(at[51] + at[62]) / 2],
        # Either side of the groove under the nose, which holds its own shadow.
        "skin above": [(at[50] + at[32]) / 2, (at[52] + at[34]) / 2],
        "lower lip": [(at[57] + at[66]) / 2],
        # Past the fold under the lip.
        "chin": [at[57] + 0.55 * (at[8] - at[57])],
    }


def read(picture, pixels, radius):
    """Median display colour of the discs round `pixels`."""
    rgb = np.asarray(picture, float)
    y, x = np.mgrid[: rgb.shape[0], : rgb.shape[1]]
    inside = np.zeros(rgb.shape[:2], bool)
    for px, py in pixels:
        inside |= np.hypot(x - px, y - py) <= radius
    return np.median(rgb[inside], axis=0)


def measure(picture, spots, scale):
    out = {}
    for name, pixels in spots.items():
        colour = read(picture, pixels, max(1.5, PATCH * scale))
        out[name] = (colour @ LUMA, colour[2] / colour[1], colour)
    return out


def ratios(m):
    return np.array(
        [
            m["upper lip"][0] / m["skin above"][0],
            m["lower lip"][0] / m["chin"][0],
            m["upper lip"][1] / m["skin above"][1],
            m["lower lip"][1] / m["chin"][1],
        ]
    )


def main():
    work, run, engine = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3])
    config = tomllib.loads((HERE / "fit.toml").read_text())
    fit = np.load(work / run / "fit.npz")
    lm = [int(i) for i in np.load(work / "v1anchors.npz")["lm"]]
    camera = fit["cameras"][0]
    left, top, width, _ = config["views"]["front"][:4]
    drawn = Image.open(work.parents[1] / "targets/target_uyai_turnaround.png")
    game = Image.open(engine).convert("RGB")
    grow = game.width / width
    spots = {
        name: face.project(np.array(points), camera)
        for name, points in places(fit["new"], lm).items()
    }
    pictures = {
        "target": measure(drawn.convert("RGB"), spots, camera[3]),
        "engine": measure(
            game,
            {k: (v - [left, top]) * grow for k, v in spots.items()},
            camera[3] * grow,
        ),
    }
    for label, m in pictures.items():
        for name, (luma, blue, colour) in m.items():
            print(
                f"{label} {name:10} luma {luma:5.1f}  blue/green {blue:.2f}  "
                f"rgb {colour.round().astype(int).tolist()}"
            )
    names = (
        "luma, upper lip over skin above",
        "luma, lower lip over chin",
        "blue/green, upper lip over skin above",
        "blue/green, lower lip over chin",
    )
    want, have = ratios(pictures["target"]), ratios(pictures["engine"])
    for name, a, b in zip(names, want, have, strict=True):
        print(f"{name:38} target {a:.3f} engine {b:.3f} points {100 * (b - a):+.1f}")
    for label, m in pictures.items():
        ordered = all(c[0] >= c[1] >= c[2] for _, _, c in m.values())
        print(f"{label}: red >= green >= blue at every place: {ordered}")


if __name__ == "__main__":
    main()
