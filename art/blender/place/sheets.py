"""Label an ungraded image or pair it with its target at the same size."""

import os
import subprocess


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
