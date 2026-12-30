"""Check the packed models and assemble native pixel crops."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gpu_textures
from place.sheets import label, magick


def check_models(folder):
    """Only the two pigment maps may differ between the desktop birds."""
    shared = None
    packed = None
    for coat in ("brown", "grey"):
        for suffix in (".glb", ".bc7.glb"):
            path = folder / (coat + "_hen" + suffix)
            doc, binary = gpu_textures.read(path)

            views = []
            for entry in doc["bufferViews"]:
                start = entry.get("byteOffset", 0)
                views.append(memoryview(binary)[start : start + entry["byteLength"]])
            streams = [views[a["bufferView"]] for a in doc["accessors"]]
            data = (doc["accessors"], doc["animations"], doc["skins"], streams)
            if shared is not None and data != shared:
                raise ValueError(f"Geometry or motion changed in {path.name}")
            shared = data
            if suffix == ".bc7.glb":
                maps = {image["name"].removeprefix("grey_"): views[image["bufferView"]] for image in doc["images"]}
                if packed is not None:
                    changed = {k for k in maps if maps[k] != packed[k]}
                    if changed != {"coat_color", "quills_color"}:
                        raise ValueError(f"Unexpected coat differences {changed}")
                packed = maps
    print(f"Four GLBs | {len(streams)} identical data streams | two distinct colour maps")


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
    check_models(out)
    with TemporaryDirectory() as tmp:
        rows = []
        for pose, target in (("look", "740x489+110+0"), ("flap_up", "740x450+280+491"), ("peck", "740x489+860+0")):
            coat = "grey" if pose == "peck" else "brown"
            folder = out / pose
            glints(folder)
            row = Path(tmp) / f"engine_{pose}.png"
            rows.append(row)
            tiles = []
            for source, crop, anchor, caption in [
                (out / "target_hens.png", target, "NorthWest", f"TARGET   /   {coat} hen"),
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
                if coat == "grey" and source.name == "target_hens.png":
                    magick(tile, "-flop", tile)
                label(tile, tile, caption, width)
                tiles.append(tile)
            magick(*tiles, "+append", "+repage", row)
        magick(*rows, "-append", "+repage", out / "engine_hens.png")


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
