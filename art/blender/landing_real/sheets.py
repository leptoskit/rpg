"""Label the ungraded frames and pair them without rescaling the render."""

import os
import shutil
import subprocess
import sys
from pathlib import Path


def magick(*args):
    return subprocess.check_output(["magick", *args], env={**os.environ, "MAGICK_THREAD_LIMIT": "4"}, timeout=90)


def label(source, output, caption, width):
    magick(
        source,
        "-resize",
        str(width),
        "-font",
        "DejaVu-Sans",
        "-pointsize",
        str(max(13, width // 61)),
        "-fill",
        "#fff6dc",
        "-undercolor",
        "#121712de",
        "-gravity",
        "NorthWest",
        "-annotate",
        "+10+10",
        f"  {caption}  ",
        output,
    )


def compare(out, source, name, reference, caption, engine=False):
    width = int(magick("identify", "-format", "%w", source))
    image = out / f"{name}.png"
    label(source, image, caption, width)
    target = out / ("target_" + reference.stem.removeprefix("target_") + ".png")
    if engine:
        target = reference
    else:
        label(reference, target, "TARGET    /    " + reference.stem.split("-")[-1].upper(), width)
    magick(target, image, "+append", out / f"{name}_sheet.png")


def round_sheet(out, index):
    compare(
        out,
        out / "cycles_draft.png",
        f"cycles_{index:02d}",
        out.parent / "targets/target_01-landing.png",
        f"CYCLES    /    LANDING     {index:02d}",
    )
    frames = sorted(out.glob("cycles_[0-9][0-9]_sheet.png"))
    magick(*[x for f in frames for x in ("(", f, "-resize", "1440", ")")], "-append", out / "progress.png")


if __name__ == "__main__":
    round_sheet(Path(sys.argv[1]), int(sys.argv[2]))


def overlay(out):
    source = out / "cycles_draft.png"
    width = int(magick("identify", "-format", "%w", source))
    magick(
        out.parent / "targets/target_01-landing.png",
        "-resize",
        str(width),
        source,
        "-compose",
        "blend",
        "-define",
        "compose:args=50,50",
        "-composite",
        "-compose",
        "over",
        "-font",
        "DejaVu-Sans",
        "-pointsize",
        "15",
        "-fill",
        "white",
        "-undercolor",
        "#111b",
        "-annotate",
        "+8+23",
        "  CYCLES    /    TARGET    50%  ",
        out / "cycles_overlay.png",
    )


def corner(out):
    target = out / "target_corner.png"
    magick(out.parent / "targets/target_01-landing.png", "-crop", "470x751+370+0", "+repage", target)
    label(target, target, "TARGET    /    FRONT POST", 470)
    source = out / "cycles_corner.png"
    label(source, source, "CYCLES    /    FRONT POST", 470)
    magick(target, source, "+append", out / "cycles_corner_sheet.png")


def final(out):
    """Make camera-matched sheets and a native crop of the front joint."""
    targets = out.parent / "targets"
    width = int(magick("identify", "-format", "%w", out / "cycles_draft.png"))
    for source, camera, ref in [("draft", "wide", "01-landing"), ("edge", "waterline", "02-waterline")]:
        frame = out / f"cycles_{source}.png"
        target = targets / f"target_{ref}.png"
        name = f"cycles_{camera}"
        shutil.copyfile(frame, out / f"{name}_plain.png")
        if target.is_file():
            compare(out, frame, name, target, "CYCLES    /    " + camera.upper())
        else:
            label(frame, out / f"{name}.png", "CYCLES    /    " + camera.upper(), width)
    for source, caption in [("spray", "MANGROVE LEAVES"), ("clue", "NET AND SPEAR"), ("neutral", "NEUTRAL LIGHT")]:
        image = out / f"cycles_{source}.png"
        label(image, image, "CYCLES    /    " + caption, width)
    if (targets / "target_01-landing.png").is_file():
        magick(
            out / "cycles_draft.png", "-resize", "1664", "-crop", "470x751+370+0", "+repage", out / "cycles_corner.png"
        )
        corner(out)
        magick(targets / "target_01-landing.png", "-crop", "620x325+1044+70", "+repage", out / "target_leaves.png")
        label(out / "target_leaves.png", out / "target_leaves.png", "TARGET    /    FOLIAGE DETAIL", 620)
        magick(
            out / "target_leaves.png",
            out / "cycles_spray.png",
            "-gravity",
            "center",
            "-background",
            "#171714",
            "+append",
            out / "cycles_leaves_sheet.png",
        )
        overlay(out)
