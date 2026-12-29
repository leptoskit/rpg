"""Assemble the Blender and render_model studies with Pillow, outside Blender."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from forest_pack import read
from PIL import Image, ImageDraw, ImageFont

# Common name, camera distance, aim height, pitch and vertical field of view.
VIEWS = {
    "ceiba": ("Silk-cotton", 33, 20, -35, 86),
    "shy": ("Shy leaf", 0.35, 0.06, 38, 44),
    "carried": ("Lifted with soil", 0.36, 0.04, 35, 46),
    "oil": ("Oil palm", 18, 7.6, -20, 54),
    "young": ("Young oil palm", 10, 2.7, -9, 50),
    "iroko": ("Iroko", 32, 16, -27, 68),
    "fork": ("Forked iroko", 32, 16, -27, 68),
    "mangrove": ("Red mangrove", 14, 4, -12, 50),
    "plantain": ("Plantain", 8, 2.48, -10, 49),
    "fern": ("Sword fern", 2.3, 0.29, 22, 49),
    "broad": ("Sweet prayer plant", 2.46, 0.58, 12, 49),
    "grass": ("Guinea grass", 0.96, 0.14, 22, 49),
    "patch": ("Twenty shy leaves", 1.6, 0.05, 45, 49),
}


def native(out, renderer):
    for name, (_, distance, height, pitch, fov) in VIEWS.items():
        model = name if name == "patch" else name + "_lod0"
        for time in [None, 0.17, 1, 6.6] if name in ("shy", "patch") else [None]:
            target = name + (f"-{time}" if time else "")
            clip = ["Shy", str(time)] if time else []
            subprocess.run(
                [
                    renderer,
                    out / "bc7" / (model + ".glb"),
                    out / ("native-" + target + ".png"),
                    *clip,
                    "--size",
                    "720x720",
                    "--distance",
                    str(distance),
                    "--aim-y",
                    str(height),
                    "--pitch",
                    str(pitch),
                    "--fov",
                    str(fov),
                ],
                check=True,
                timeout=30,
            )


def triangles(out, model):
    doc, _ = read(out / (model + ".glb"))
    return sum(
        doc["accessors"][p["indices"]]["count"] // 3
        for node in doc["nodes"]
        if "mesh" in node
        for p in doc["meshes"][node["mesh"]]["primitives"]
    )


def sheet(out, serif):
    ink, russet, cream, leaf = "#12392f", "#964124", "#f5f1e6", "#c3dc77"
    page = Image.new("RGB", (2448, 7400), cream)
    draw = ImageDraw.Draw(page)

    def label(x, y, text, size=26, color=ink, display=False):
        font = (
            ImageFont.truetype(str(serif), size)
            if display and serif
            else ImageFont.load_default(size)
        )
        draw.text((x, y), text, font=font, fill=color, anchor="lt")

    def photo(name, x, y, w, h, black=False):
        with Image.open(out / (name + ".png")) as image:
            picture = image.convert("RGBA")
        if black:
            alpha = picture.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
            picture = Image.new("RGBA", picture.size, "black")
            picture.putalpha(alpha)
        picture.thumbnail((w, h), Image.Resampling.LANCZOS)
        page.paste(
            picture,
            (x + (w - picture.width) // 2, y + (h - picture.height) // 2),
            picture,
        )

    def band(y, title, sub):
        draw.rectangle((0, y, 2448, y + 102), ink)
        label(64, y + 24, title, 48, cream, True)
        label(1290, y + 40, sub, 24, leaf)
        return y + 130

    y = band(
        0,
        "The Square and the spring",
        "FIRST VILLAGE    /    FIELD STUDIES    /    EYE HEIGHT  1.15 m",
    )
    for i, (name, title) in enumerate(
        [
            ("square", "01    The silk-cotton tree at sundown"),
            ("spring", "02    The last steps to the water"),
        ]
    ):
        x = 64 + i * 1170
        photo(name, x, y, 1150, 719)
        label(x, y + 740, title, 32, ink, True)
    y += 817
    if (out / "shade-before.png").exists():
        for i, (name, title) in enumerate(
            [
                ("shade-before", "Earlier root walls and swept clay"),
                ("shade", "Revised folds, root forks and worn seat"),
            ]
        ):
            x = 64 + i * 1170
            photo(name, x, y, 1150, 647)
            label(x, y + 665, title, 30, ink, True)
        y += 734
    y = band(
        y,
        "The shy leaf",
        "QUEST  01    /    FOLDS IN 0.34 s    /    OPENS AGAIN FROM 6 s",
    )
    for i, (name, title) in enumerate(
        [
            ("shy_lod0-full", "Open"),
            ("shy_lod0-half", "Half shut"),
            ("shy_lod0-closed", "Closed"),
            ("carried_lod0-full", "Lifted"),
            ("patch-full-4m", "Patch at 4 m"),
            ("patch-closed-4m", "Closed at 4 m"),
        ]
    ):
        photo(name, 64 + i * 390, y, 370, 370)
        label(64 + i * 390, y + 384, title, 27, russet)
    y += 456
    for i, name in enumerate(
        [
            "patch-full",
            "patch-half",
            "patch-closed",
            "native-patch",
            "native-patch-1",
            "native-patch-6.6",
        ]
    ):
        photo(name, 64 + i * 390, y, 370, 370)
    label(64, y + 390, "Blender     /     Twenty plants, one shared mesh", 27)
    label(
        1234, y + 390, "LeptosKit     /     At rest, at 1 second and at 6.6 seconds", 27
    )
    y = band(
        y + 466,
        "Plants of the first village",
        "TRIANGLES    /    BLENDER EEVEE    /    LEPTOSKIT  BC7",
    )
    labels = [
        "Full",
        "Detail",
        "Silhouette",
        "Level 1",
        "Level 2",
        "Flat picture",
        "LeptosKit",
    ]
    for i, title in enumerate(labels):
        label(351 + 290 * i, y, title, 24, russet)
    y += 52
    for name, (title, *_) in VIEWS.items():
        if name == "patch":
            continue
        draw.line((64, y, 2384, y), fill="#bebfb1", width=2)
        label(64, y + 99, title, 28, ink, True)
        t = [triangles(out, f"{name}_lod{i}") for i in range(3)]
        label(64, y + 151, " / ".join(f"{n:,}" for n in t), 20, russet)
        full = name + "_lod0-full"
        close = name + "_lod0-close"
        for i, file in enumerate(
            [
                full,
                close,
                full,
                name + "_lod1-full",
                name + "_lod2-full",
                name + "_lod3-full",
                "native-" + name,
            ]
        ):
            if i == 5 and not (out / (file + ".png")).exists():
                label(351 + i * 290, y + 130, "Cull", 22, "#687e68")
            else:
                photo(file, 351 + i * 290, y + 12, 278, 278, i == 2)
        y += 302
    y = band(
        y,
        "Across the village",
        "THE GREAT TREE AT 200 m    /    THE CREEK    /    SHARED TEXTURES",
    )
    for i, (name, title) in enumerate(
        [
            ("ceiba_lod0-far", "200 m"),
            ("mangrove_lod0-crawl", "Below the roots"),
            ("leaves", "Leaf atlas"),
            ("bark_color", "Bark"),
            ("distance", "Distance atlas"),
        ]
    ):
        photo(name, 64 + i * 468, y, 448, 448)
        label(64 + i * 468, y + 466, title, 24, russet)
    page.crop((0, 0, page.width, y + 540)).save(out / "forest-sheet.png")


def manifest(out):
    entries = []
    for folder in (out, out / "bc7", out / "astc"):
        for path in sorted(folder.iterdir()):
            if path.suffix in (".glb", ".mp4", ".ktx2") or path.name in {
                "forest-sheet.png",
                "leaves.png",
                "bark_color.png",
                "bark_normal.png",
                "bark_orm.png",
                "distance.png",
                "square.png",
                "spring.png",
                "shade.png",
            }:
                entries.append(
                    {
                        "url": path.relative_to(out).as_posix(),
                        "bytes": path.stat().st_size,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                        "licence": "Apache-2.0",
                        "author": "RPG project",
                    }
                )
    (out / "manifest.json").write_text(json.dumps(entries, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--renderer",
        type=Path,
        help="Path to the render_model binary. Omit to reuse captures.",
    )
    parser.add_argument(
        "--serif", type=Path, help="Optional local TrueType face for headings"
    )
    args = parser.parse_args()
    if args.renderer:
        native(args.out, args.renderer)
    sheet(args.out, args.serif)
    manifest(args.out)
