"""An enlarged crop of the drawing with a labelled grid and any traced lines over it.

look.py --image drawing.png out.png x y w h scale [--grid 10] [--lines file.json name,name] [--points file.npz key idx,idx]
Grid labels are pixels of the whole drawing.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

COLOURS = [
    (0, 255, 255),
    (255, 0, 255),
    (255, 255, 0),
    (0, 255, 0),
    (255, 128, 0),
    (255, 255, 255),
    (80, 160, 255),
    (255, 60, 60),
]


def main():
    a = argparse.ArgumentParser()
    a.add_argument("out")
    a.add_argument("box", type=float, nargs=4)
    a.add_argument("scale", type=float)
    a.add_argument("--grid", type=int, default=10)
    a.add_argument("--label", type=int, default=2)
    a.add_argument("--lines", nargs="*", default=[])
    a.add_argument("--points", nargs="*", default=[])
    a.add_argument("--image", required=True)
    a.add_argument("--dots", action="store_true")
    a.add_argument("--grey", action="store_true")
    args = a.parse_args()
    x, y, w, h = args.box
    s = args.scale
    picture = Image.open(args.image).convert("RGB").crop((x, y, x + w, y + h))
    if args.grey:
        picture = picture.convert("L").convert("RGB")
    picture = picture.resize((round(w * s), round(h * s)), Image.LANCZOS)
    d = ImageDraw.Draw(picture, "RGBA")
    font = ImageFont.load_default()
    g = args.grid
    if g:
        for gx in range(int(np.ceil(x / g) * g), int(x + w), g):
            major = (gx // g) % args.label == 0
            d.line(
                [((gx - x) * s, 0), ((gx - x) * s, h * s)],
                fill=(255, 255, 255, 70 if major else 28),
            )
            if major:
                d.text(
                    ((gx - x) * s + 2, 2),
                    str(gx),
                    fill=(255, 255, 255, 255),
                    font=font,
                    stroke_width=1,
                    stroke_fill=(0, 0, 0, 255),
                )
        for gy in range(int(np.ceil(y / g) * g), int(y + h), g):
            major = (gy // g) % args.label == 0
            d.line(
                [(0, (gy - y) * s), (w * s, (gy - y) * s)],
                fill=(255, 255, 255, 70 if major else 28),
            )
            if major:
                d.text(
                    (2, (gy - y) * s + 2),
                    str(gy),
                    fill=(255, 255, 255, 255),
                    font=font,
                    stroke_width=1,
                    stroke_fill=(0, 0, 0, 255),
                )
    k = 0
    for spec in args.lines:
        path, _, names = spec.partition(":")
        data = json.loads(Path(path).read_text())
        for name in names.split(",") if names else data:
            if name not in data:
                continue
            p = (np.array(data[name], float)[:, :2] - [x, y]) * s
            colour = COLOURS[k % len(COLOURS)]
            k += 1
            d.line([tuple(q) for q in p], fill=(*colour, 230), width=1)
            if args.dots:
                for q in p:
                    d.ellipse(
                        [q[0] - 2, q[1] - 2, q[0] + 2, q[1] + 2], outline=(*colour, 255)
                    )
            d.text(
                (p[0][0] + 3, p[0][1] - 10),
                name,
                fill=(*colour, 255),
                font=font,
                stroke_width=1,
                stroke_fill=(0, 0, 0, 255),
            )
    for spec in args.points:
        path, key, ids = spec.split(":")
        p = np.load(path)[key]
        for i in [int(v) for v in ids.split(",")] if ids else range(len(p)):
            q = (p[i, :2] - [x, y]) * s
            d.ellipse([q[0] - 2, q[1] - 2, q[0] + 2, q[1] + 2], fill=(0, 255, 0, 255))
            if ids:
                d.text(
                    (q[0] + 3, q[1] - 4),
                    str(i),
                    fill=(0, 255, 0, 255),
                    font=font,
                    stroke_width=1,
                    stroke_fill=(0, 0, 0, 255),
                )
    picture.save(args.out)


main()
