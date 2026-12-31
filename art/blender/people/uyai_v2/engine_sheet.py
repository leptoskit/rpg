"""Her head in the engine beside the drawing, through the cameras the fit found.

    python engine_sheet.py <viewer> <work> <run> <out folder> <v2.glb> <v1.glb>

<viewer> is the built head viewer, which draws with the shared light of
head_light.py. <work> is her folder outside Git, out/art/uyai-real/v2, and
<run> the folder in it that fit.py wrote.

Writes two sheets. At 130 px, where 130 px is her head from the chin to the
top of the drawn hair: the three views in open shade, in sun and against the
sun, each with the drawing first, the second head next and her first head
last. At 400 px: the three views of the second head in shade and in the
light of the drawing, beside the drawing, and her first head last.

The viewer's camera turns round her eyes as the fitted one does, 1.6 m away
where the fit stands at 1.32 m. The fitted pitch and roll, under one degree,
are left out.
"""

import subprocess
import sys
import tomllib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

viewer, work, run, out, second, first = (Path(a).resolve() for a in sys.argv[1:7])
run = work / sys.argv[3]
out.mkdir(parents=True, exist_ok=True)
shots = out / "shots"
shots.mkdir(exist_ok=True)
config = tomllib.loads((Path(__file__).resolve().parent / "fit.toml").read_text())
cameras = np.load(run / "fit.npz")["cameras"]
target = Image.open(work.parents[1] / "targets/target_uyai_turnaround.png").convert(
    "RGB"
)
VIEWS = (("front", "front"), ("three", "three-quarter"), ("side", "side"))
# Her eyes in the game's metres, and her head from chin to the top of the
# drawn hair in millimetres.
EYES = np.array([0.0, 0.883, 0.072])
HEAD = 183.0
# The sun of the shared light, and a sun behind her and to her right.
LIGHTS = {
    "shade": ("shade", ()),
    "sun": ("sun", ()),
    "against the sun": ("sun", ("--sun", "0.45,-0.35,0.82")),
    "light of the drawing": ("drawn", ()),
}
HEADS = {"second head, stand-in cap": second, "first head": first}
GAP = 4


def font(size):
    return ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", size)


def shot(glb, light, view, tall):
    """One view of one head. `tall` is her head's height in pixels."""
    i = [name for name, _ in VIEWS].index(view)
    yaw, _, _, scale, cx, cy = cameras[i]
    left, top, width, height = config["views"][view][:4]
    # The viewer takes the pixels of a head of 0.26 m.
    px = round(tall / HEAD * 260)
    grow = px / 260 / scale
    size = round(width * grow), round(height * grow)
    turn = np.radians(-yaw)
    right = np.array([np.cos(turn), 0.0, -np.sin(turn)])
    aim = EYES + right * (width / 2 - (cx - left)) / scale / 1000
    aim[1] -= (height / 2 - (cy - top)) / scale / 1000
    mode, extra = LIGHTS[light]
    # Both heads may be files of one name in folders of one name.
    head = "second" if glb == second else "first"
    name = "_".join((head, light.replace(" ", "-"), view, str(px)))
    done = sorted(shots.glob(name + "_*.png"))
    if not done:
        subprocess.run(
            [
                viewer,
                glb,
                shots / name,
                mode,
                str(px),
                ",".join(f"{v:.5f}" for v in aim),
                f"{-yaw:.2f}",
                "--size",
                f"{size[0]},{size[1]}",
                *extra,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            timeout=600,
        )
        done = sorted(shots.glob(name + "_*.png"))
    (picture,) = done
    return Image.open(picture).convert("RGB"), grow


def drawing(view, grow):
    left, top, width, height = config["views"][view][:4]
    panel = target.crop((left, top, left + width, top + height))
    return panel.resize(
        (round(width * grow), round(height * grow)), Image.Resampling.LANCZOS
    )


def sheet(tall, rows, columns, name, title):
    """A grid of pictures at one size.

    A row is (label, view, light) and a column (label, view, light, head). A
    cell takes its view and its light from its column where the column names
    one, and from its row otherwise. A column without a head is the drawing.
    """
    cells = []
    for _, row_view, row_light in rows:
        row = []
        for _, view, light, glb in columns:
            view, light = view or row_view, light or row_light
            if glb is None:
                row.append(drawing(view, shot(second, "shade", view, tall)[1]))
            else:
                row.append(shot(glb, light, view, tall)[0])
        cells.append(row)
    widths = [max(row[k].width for row in cells) for k in range(len(columns))]
    heights = [max(cell.height for cell in row) for row in cells]
    size = 12 if tall < 200 else 19
    text = font(size)
    lines = max(label.count("\n") + 1 for label, *_ in columns)
    side = 112 if tall < 200 else 190
    head = size + 14 + lines * (size + 4)
    page = Image.new(
        "RGB",
        (
            side + sum(widths) + GAP * len(widths),
            head + sum(heights) + GAP * len(heights),
        ),
        (24, 24, 24),
    )
    d = ImageDraw.Draw(page)
    d.text((8, 6), title, fill=(255, 255, 255), font=text)
    x = side
    for (label, *_), width in zip(columns, widths, strict=True):
        d.multiline_text(
            (x + 2, head - lines * (size + 4)), label, fill=(255, 255, 255), font=text
        )
        x += width + GAP
    y = head
    for (label, *_), row, height in zip(rows, cells, heights, strict=True):
        d.multiline_text((8, y + 6), label, fill=(255, 255, 255), font=text)
        x = side
        for cell, width in zip(row, widths, strict=True):
            page.paste(cell, (x, y))
            x += width + GAP
        y += height + GAP
    page.save(out / name)
    print(out / name, page.size, flush=True)
    return page


small = sheet(
    130,
    [(light, None, light) for light in ("shade", "sun", "against the sun")],
    [
        (
            "\n".join(("engine_" if glb else "target_", name, *label.split(", "))),
            view,
            None,
            glb,
        )
        for view, name in VIEWS
        for label, glb in (("drawing", None), *HEADS.items())
    ],
    "engine_uyai_v2_130.png",
    "Uyai, second head. 130 px from her chin to the top of the drawn hair. "
    "The drawing has one light, repeated in every row. The cap is a stand-in for hair.",
)
small.resize((small.width * 3, small.height * 3), Image.Resampling.NEAREST).save(
    out / "engine_uyai_v2_130_x3.png"
)
sheet(
    400,
    [(name, view, "shade") for view, name in VIEWS],
    [
        ("target_\ndrawing", None, None, None),
        ("engine_ second head, stand-in cap\nopen shade", None, None, second),
        (
            "engine_ second head, stand-in cap\nlight of the drawing",
            None,
            "light of the drawing",
            second,
        ),
        ("engine_ first head\nopen shade", None, None, first),
    ],
    "engine_uyai_v2_400.png",
    "Uyai, second head. 400 px from her chin to the top of the drawn hair. "
    "The cap is a stand-in for hair.",
)
