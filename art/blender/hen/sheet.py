"""Assemble native pixel crops after the two engine runs."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from place.sheets import label, magick


def glints(folder):
    """Measure new bright samples above both neighbours after a half-pixel pan."""

    def luma(view):
        return magick(
            folder / f"engine_{view}.png",
            "-gravity",
            "Center",
            "-crop",
            "162x128+0+0",
            "+repage",
            "-colorspace",
            "Gray",
            "-depth",
            "8",
            "gray:-",
        )

    yard, shift = luma("yard"), luma("shift")
    extra = [shift[i] - max(yard[i - 1 : i + 2]) for i in range(len(yard)) if i % 162 not in (0, 161)]
    print(
        f"{folder.name} | half-pixel pan | peak excess over three samples {max(extra)}/255 | "
        f"{sum(v > 32 for v in extra)}/{len(extra)} above 32"
    )


def compare(out):
    with TemporaryDirectory() as tmp:
        rows = []
        for pose, target in (("look", "740x489+110+0"), ("flap", "740x450+280+491")):
            folder = out / pose
            glints(folder)
            row = Path(tmp) / f"engine_{pose}.png"
            rows.append(row)
            tiles = []
            for source, crop, anchor, caption in [
                (out / "target_hens.png", target, "NorthWest", "TARGET   /   brown hen"),
                (folder / "cycles_near.png", "740x550+0+0", "Center", "CYCLES   /   1.5 m"),
                (folder / "engine_near.png", "740x550+0+0", "Center", "ENGINE   /   1.5 m"),
                (folder / "engine_yard.png", "360x550+0+0", "Center", "ENGINE   /   6 m"),
            ]:
                tile = Path(tmp) / source.name
                width = int(crop.split("x")[0])
                magick(
                    source,
                    "-gravity",
                    anchor,
                    "-crop",
                    crop,
                    "+repage",
                    "-gravity",
                    "center",
                    "-background",
                    "#161713",
                    "-extent",
                    f"{width}x550",
                    tile,
                )
                label(tile, tile, caption, width)
                tiles.append(tile)
            magick(*tiles, "+append", row)
        magick(*rows, "-append", out / "engine_brown_hen.png")


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
