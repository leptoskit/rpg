"""The clay sheets: the drawing, the new clay with the traced lines over it, the new clay plain, and her present head.

Also the view from her brother's height, the faces alone at twice the size,
and the clay lit like the drawing beside the drawing.

    python sheet.py <work> <run> <out folder>

<work> is her folder outside Git, out/art/uyai-real/v2.
"""

import sys
import tomllib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

work = Path(sys.argv[1]).resolve()
run, out = work / sys.argv[2], work / sys.argv[3]
out.mkdir(exist_ok=True)
config = tomllib.loads((Path(__file__).resolve().parent / "fit.toml").read_text())
target = Image.open(work.parents[1] / "targets/target_uyai_turnaround.png").convert(
    "RGB"
)
font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 19)
VIEWS = (("front", "front"), ("three", "three-quarter"), ("side", "side"))
LINE = (0, 235, 255)
HAIR = (255, 150, 0)


def traced(picture, view):
    left, top = config["views"][view][:2]
    d = ImageDraw.Draw(picture)
    to = lambda p: [tuple(q) for q in np.asarray(p, float)[:, :2] - [left, top]]
    for arc in config["outlines"][view].values():
        d.line(to(arc), fill=LINE, width=2)
    for _, trace in config["outlines"]["lids"].get(view, {}).values():
        d.line(to([*trace, trace[0]]), fill=LINE, width=2)
    for line in config["soft"]["line"]:
        if view in line:
            d.line(to([*line[view], line[view][0]]), fill=LINE, width=2)
    for name, arc in (config["shown"] | config["ears"]).items():
        if name.startswith(view):
            d.line(to(arc), fill=LINE, width=2)
    d.line(to(config["hairline"][view]), fill=HAIR, width=2)
    return picture


def label(picture, text):
    d = ImageDraw.Draw(picture)
    box = d.textbbox((10, 8), text, font=font)
    d.rectangle((box[0] - 6, box[1] - 4, box[2] + 6, box[3] + 4), fill=(20, 20, 20))
    d.text((10, 8), text, fill=(255, 255, 255), font=font)
    return picture


rows = []
for kind in ("target", "lines", "new", "old"):
    row = []
    for view, name in VIEWS:
        left, top, width, height = config["views"][view]
        if kind == "target":
            p = label(
                target.crop((left, top, left + width, top + height)),
                f"TARGET drawing, {name}",
            )
        elif kind == "lines":
            p = label(
                traced(Image.open(run / f"cycles_new_{view}.png").convert("RGB"), view),
                f"CYCLES clay, head v2, traced lines over it, hairline orange, {name}",
            )
        elif kind == "new":
            p = label(
                Image.open(run / f"cycles_new_{view}.png").convert("RGB"),
                f"CYCLES clay, head v2, {name}",
            )
        else:
            p = label(
                Image.open(run / f"cycles_old_{view}.png").convert("RGB"),
                f"CYCLES clay, her present head (v1), {name}",
            )
        row.append(p)
    strip = Image.new(
        "RGB", (sum(p.width for p in row), max(p.height for p in row)), (190, 190, 190)
    )
    x = 0
    for p in row:
        strip.paste(p, (x, 0))
        x += p.width
    rows.append(strip)
sheet = Image.new("RGB", (rows[0].width, sum(r.height for r in rows)), (190, 190, 190))
y = 0
for r in rows:
    sheet.paste(r, (0, y))
    y += r.height
sheet.save(out / "cycles_uyai_head_v2_clay_sheet.png")
pair = [
    label(Image.open(run / f"cycles_{key}_boy.png").convert("RGB"), text)
    for key, text in (
        ("new", "CYCLES clay, head v2, from her brother's eye height"),
        ("old", "CYCLES clay, her present head (v1), same view"),
    )
]
both = Image.new("RGB", (pair[0].width * 2, pair[0].height))
both.paste(pair[0], (0, 0))
both.paste(pair[1], (pair[0].width, 0))
both.save(out / "cycles_uyai_head_v2_brother_height.png")
# The faces alone, twice the size, for judging the forms.
close = []
for view, name in VIEWS:
    left, top, width, height = config["views"][view]
    box = {
        "front": (170, 150, 550, 560),
        "three": (170, 150, 550, 560),
        "side": (250, 150, 630, 560),
    }[view]
    cells = [
        label(
            target.crop(
                (left + box[0], top + box[1], left + box[2], top + box[3])
            ).resize((760, 820), Image.LANCZOS),
            f"TARGET drawing, {name}",
        ),
        label(
            traced(Image.open(run / f"cycles_new_{view}.png").convert("RGB"), view)
            .crop(box)
            .resize((760, 820), Image.LANCZOS),
            f"CYCLES clay v2 + traced lines, {name}",
        ),
        label(
            Image.open(run / f"cycles_new_{view}.png")
            .convert("RGB")
            .crop(box)
            .resize((760, 820), Image.LANCZOS),
            f"CYCLES clay v2, {name}",
        ),
    ]
    strip = Image.new("RGB", (760 * 3, 820))
    for i, c in enumerate(cells):
        strip.paste(c, (760 * i, 0))
    close.append(strip)
faces = Image.new("RGB", (760 * 3, 820 * 3))
for i, s in enumerate(close):
    faces.paste(s, (0, 820 * i))
faces.save(out / "cycles_uyai_head_v2_clay_faces.png")
# Lit like the drawing, with the drawing over it.
pairs = []
for view, name in VIEWS:
    left, top, width, height = config["views"][view]
    pairs.append(
        (
            label(
                target.crop((left, top, left + width, top + height)),
                f"TARGET drawing, {name}",
            ),
            label(
                Image.open(run / f"cycles_new_{view}_lit.png").convert("RGB"),
                f"CYCLES clay, head v2, lit like the drawing, {name}",
            ),
        )
    )
lit = Image.new(
    "RGB", (sum(a.width for a, _ in pairs), 2 * pairs[0][0].height), (190, 190, 190)
)
x = 0
for above, below in pairs:
    lit.paste(above, (x, 0))
    lit.paste(below, (x, above.height))
    x += above.width
lit.save(out / "cycles_uyai_head_v2_clay_lit.png")
print("Wrote", *(str(p) for p in sorted(out.glob("*.png"))), sep="\n")
