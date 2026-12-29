"""Label the ungraded frames and pair them without rescaling the render."""

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from place.sheets import compare, label, magick

__all__ = ["compare", "final", "label", "magick"]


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


def shadows(out, width):
    """Identical native crops across the two foreground posts and the footpath."""
    crop = f"{round(width * 0.57)}x{round(width * 0.25)}+0+{round(width * 0.3125)}"
    images = []
    for level, source in [(0, "draft"), (2, "shadow_l2")]:
        image = out / f"cycles_path_l{level}.png"
        magick(out / f"cycles_{source}.png", "-crop", crop, "+repage", image)
        label(image, image, f"CYCLES    /    WIDE    L{level}", round(width * 0.57))
        images.append(image)
    magick(*images, "+append", out / "cycles_shadow_sheet.png")


def corner(out):
    target = out / "target_corner.png"
    magick(out.parent / "targets/target_01-landing.png", "-crop", "470x751+370+0", "+repage", target)
    label(target, target, "TARGET    /    FRONT POST", 470)
    source = out / "cycles_corner.png"
    label(source, source, "CYCLES    /    FRONT POST", 470)
    magick(target, source, "+append", out / "cycles_corner_sheet.png")


def waterline_details(out):
    """Compare each material at native scale without resampling either camera."""
    for camera, ref, detail, crop in (
        ("waterline", "02-waterline", "prints", "574x540+0+396"),
        ("waterline", "02-waterline", "bank", "675x475+0+240"),
        ("waterline", "02-waterline", "dugout", "754x496+910+0"),
        ("waterline", "02-waterline", "bed", "640x420+605+516"),
        ("waterline", "02-waterline", "post", "365x525+517+0"),
        ("waterline", "02-waterline", "wrack", "594x460+302+476"),
        ("wide", "01-landing", "crown", "608x381+1056+67"),
        ("wide", "01-landing", "branch", "460x240+605+0"),
    ):
        reference = out.parent / "targets" / f"target_{ref}.png"
        if not reference.is_file():
            continue
        pair = []
        for source, name in [(reference, "target"), (out / f"cycles_{camera}_plain.png", "cycles")]:
            pair.extend(
                [
                    "(",
                    source,
                    "-crop",
                    crop,
                    "+repage",
                    "-gravity",
                    "North",
                    "-background",
                    "#131612",
                    "-splice",
                    "0x32",
                    "-gravity",
                    "NorthWest",
                    "-font",
                    "DejaVu-Sans",
                    "-pointsize",
                    "15",
                    "-fill",
                    "#fff6dc",
                    "-annotate",
                    "+12+6",
                    f"{name.upper()}    /    {detail.upper()}",
                    ")",
                ]
            )
        magick(*pair, "+append", out / f"cycles_{detail}_sheet.png")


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
    if width == 1664:
        waterline_details(out)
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
