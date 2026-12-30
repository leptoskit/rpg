"""Assemble the Blender proofs, strips, silent reel and local asset manifest.

    python3 art/blender/goat_sheet.py OUT [--font PATH] [--title-font PATH]

Requires ImageMagick and ffmpeg with drawtext. Run after goat_review.py and
the engine look. All URLs in the manifest are relative to the manifest.
"""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

ORDER = [
    "idle",
    "chew",
    "graze",
    "walk",
    "climb",
    "roof_walk",
    "roof_trot",
    "ridge",
    "roof_brace",
    "bleat",
    "brace",
    "alert",
    "watch",
    "trot",
    "trot_chew",
    "run",
    "carried",
    "sneeze",
    "descend",
    "seek",
    "settle",
    "rest",
]
INK = "#243632"
PAPER = "#f4efdf"
RUST = "#9a4c32"


def run(args):
    subprocess.run(args, check=True, timeout=240)


def manifest(out):
    assets = []
    for p in sorted([*out.glob("village_doe*.glb"), *out.glob("goat_*.png"), *out.glob("guard.png")]):
        assets.append(
            {
                "url": p.name,
                "author": "RPG art team",
                "licence": "Apache-2.0",
                "bytes": p.stat().st_size,
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
            }
        )
    (out / "goat.json").write_text(json.dumps(assets, indent=2) + "\n")


def movie(out, frames, font):
    # Concatenate exact frame counts, without duplicating the closing key.
    lines = []
    filters = ["pad=960:660:0:0:0x243632"]
    for name in ORDER:
        start = len(lines)
        count = frames[name]
        loops = {"walk": 3, "trot": 4, "run": 4}.get(name, 1)
        lines.extend([f"file 'frames/{name}/{f:04}.png'" for f in range(count)] * loops)
        text = {
            "ridge": "The goat on the roof",
            "descend": "The last ledge",
            "seek": "Looking for Uyai",
            "settle": "No sound of sweeping",
            "watch": "Listening",
            "carried": "In Uko’s arms",
        }.get(name, name.capitalize())
        filters.append(
            f"drawtext=fontfile='{font}':text='{text}':fontsize=24:fontcolor=0xf4efdf:x=24:y=618:"
            f"enable='between(n,{start},{len(lines) - 1})'"
        )
    filters.append(
        f"drawtext=fontfile='{font}':text='EEVEE   /   30 FPS':fontsize=16:fontcolor=0xe2c18b:x=w-tw-24:y=622"
    )
    playlist = out / "frames.txt"
    playlist.write_text("\n".join(lines) + "\n")
    run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-f",
            "concat",
            "-r",
            "30",
            "-i",
            playlist,
            "-vf",
            ",".join(filters),
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            "4",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            out / "goat.mp4",
        ]
    )


def sheet(out, frames, font, serif, before):
    pics = out / "pictures"
    strips = out / "strips"
    strips.mkdir(exist_ok=True)
    width = 2520
    height = 3376 + 150 * len(ORDER) + 685 + (2814 if before else 0)
    page = ["magick", "-size", f"{width}x{height}", "xc:" + PAPER, "-gravity", "northwest"]

    def label(text, x, y, size, color=INK, face=font):
        page.extend(["-font", face, "-pointsize", str(size), "-fill", color, "-annotate", f"+{x}+{y}", text])

    def place(path, x, y, w, h):
        page.extend(
            [
                "(",
                path,
                "-resize",
                f"{w}x{h}^",
                "-gravity",
                "center",
                "-extent",
                f"{w}x{h}",
                ")",
                "-gravity",
                "northwest",
                "-geometry",
                f"+{x}+{y}",
                "-composite",
            ]
        )

    def row(y, h, tiles):
        w = 2400 // len(tiles)
        for i, (name, caption) in enumerate(tiles):
            x = 65 + i * w
            picture = "engine.png" if name == "engine" else f"cycles_{name}.png"
            place(pics / picture, x, y, w - 10, h)
            label(caption, x, y + h + 12, 26)

    label("That goat.", 64, 32, 94, INK, serif)
    label("THE VILLAGE     /     PROLOGUE", 1882, 69, 30, RUST)
    label(
        "West African dwarf doe     /     45 cm at the shoulder     /     42 bones     /     22 clips",
        68,
        158,
        32,
    )
    place(pics / "cycles_roof.png", 65, 232, 1440, 844)
    place(pics / "cycles_face.png", 1517, 232, 937, 844)
    label("The family roof, golden hour", 65, 1091, 28)
    label("Eye and muzzle", 1517, 1091, 28)
    row(
        1160,
        377,
        [("front", "Front"), ("side", "Profile"), ("back", "Back"), ("boy", "From 1.15 m"), ("black", "Silhouette")],
    )
    row(
        1614,
        423,
        [
            ("lod0", "LOD 0     /     44,144 triangles"),
            ("lod1", "LOD 1     /     14,416"),
            ("lod2", "LOD 2     /     4,904"),
            ("lod3", "LOD 3     /     1,424"),
            ("engine", "LeptosKit     /     4 draws"),
        ],
    )
    row(2114, 364, [("flex", "Trot"), ("reach", "Extension"), ("neck", "Grazing"), ("kneel", "Folding down")])
    label("Movement", 65, 2550, 58, INK, serif)
    label("Ten samples per action    /    30 fps    /    Duration in frames", 1512, 2580, 29, RUST)
    for j, name in enumerate(ORDER):
        y = 2660 + j * 150
        count = frames[name]
        files = [out / "frames" / name / f"{round(i * (count - 1) / 9):04}.png" for i in range(10)]
        strip = strips / (name + ".png")
        run(["magick", *files, "-resize", "216x135", "+append", strip])
        label(name, 68, y + 27, 36, INK, serif)
        label(f"{count} frames", 69, y + 79, 24, RUST)
        place(strip, 294, y, 2160, 135)
    y = 2678 + len(ORDER) * 150
    place(pics / "cycles_wall.png", 65, y, 1140, 620)
    label("No sound of sweeping", 1260, y + 26, 61, INK, serif)
    label("The second look lasts longer. She folds her knees first", 1262, y + 147, 34)
    label("and lowers her head last.", 1262, y + 195, 34)
    for i, (name, caption) in enumerate([("distance20", "The belt at 20 m"), ("distance30", "Silhouette at 30 m")]):
        x = 1260 + i * 600
        page.extend(
            [
                "(",
                pics / f"cycles_{name}.png",
                "-gravity",
                "center",
                "-crop",
                "192x94+0+0",
                "+repage",
                "-sample",
                "300%",
                ")",
                "-gravity",
                "northwest",
                "-geometry",
                f"+{x}+{y + 275}",
                "-composite",
            ]
        )
        label(caption + "    /    3× crop", x, y + 572, 26)
    y += 716
    label("Up close", 65, y, 57, INK, serif)
    row(
        y + 97,
        516,
        [
            ("feet", "Split hooves and dewclaws"),
            ("tail", "Pale tips"),
            ("ear", "Backlit ear     /     Cycles"),
        ],
    )

    def picture_for(folder, view):
        path = folder / "pictures" / f"cycles_{view}.png"
        return path if path.exists() else folder / "pictures" / f"{view}.png"

    if before:
        y += 716
        label("Anatomy", 65, y, 57, INK, serif)
        label("SAME CAMERAS AND LIGHT     /     ORIGINAL ABOVE, REVISION BELOW", 1190, y + 27, 29, RUST)
        for i, (folder, caption) in enumerate([(before, "Before"), (out, "After")]):
            top = y + 100 + 648 * i
            for j, view in enumerate(("clay-side", "clay-back", "clay-boy")):
                place(picture_for(folder, view), 65 + 800 * j, top, 790, 636)
            top = y + 1420 + 490 * i
            for j, view in enumerate(("clay-legs", "side", "boy", "face")):
                place(picture_for(folder, view), 65 + 600 * j, top, 590, 475)
            top = y + 2456 + i * 148
            label(caption, 65, top + 39, 39, INK, serif)
            place(folder / "strips" / "run.png", 294, top, 2160, 135)
    run([*page, "-depth", "8", out / "cycles_goat-sheet.png"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--font", default="/System/Library/Fonts/Helvetica.ttc")
    parser.add_argument("--title-font", default="/System/Library/Fonts/Supplemental/Georgia.ttf")
    parser.add_argument("--before", type=Path, help="Earlier proof directory with matching clay views and a run strip")
    parser.add_argument("--sheet-only", action="store_true")
    parser.add_argument("--manifest-only", action="store_true")
    opts = parser.parse_args()
    out = opts.out.resolve()
    if opts.manifest_only:
        manifest(out)
        return
    frames = json.loads((out / "lengths.json").read_text())
    assert set(frames) == set(ORDER)
    if not opts.sheet_only:
        movie(out, frames, opts.font)
    sheet(out, frames, opts.font, opts.title_font, opts.before)
    manifest(out)


if __name__ == "__main__":
    main()
