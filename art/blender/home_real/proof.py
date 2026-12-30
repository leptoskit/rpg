"""Draw both views and all five wall states from the packed meshes."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from place.sheets import magick


def clay(path):
    """Mean sRGB of three sunlit 30 px squares between the strokes."""
    # The two references are one row taller than the renderer output.
    width, height = map(int, magick("identify", "-format", "%w %h", path).split())
    if width != 1672 or height not in (940, 941):
        raise ValueError(f"Unexpected wall camera dimensions in {path}")
    rgb = magick(path, "-depth", "8", "rgb:-")
    pixels = []
    for x, y in [(960, 410), (995, 435), (1240, 365)]:
        for j in range(y, y + 30):
            start = 3 * (1672 * j + x)
            pixels.extend(rgb[start : start + 90])
    mean = [round(sum(pixels[i::3]) / 2700, 1) for i in range(3)]
    print(path.name, "sunlit clay", mean, flush=True)
    return mean


def sheet(out, review, engine):
    packed = out / "shared"
    layout = json.loads((packed / "placement.json").read_text())
    maps = layout["wall_materials"]
    initial = layout["default_state"]
    look = json.loads((packed / "look.json").read_text())
    look["figures"] = json.loads((review / "look.json").read_text())["figures"]
    with tempfile.TemporaryDirectory(dir=out) as directory:
        scene = Path(directory)
        (scene / "look.json").write_text(json.dumps(look))
        (scene / "approach").symlink_to(review / "approach")
        # Bind a different set of three maps without touching the release.
        for source in packed.iterdir():
            if source.name != "look.json" and source.name not in maps[initial].values():
                (scene / source.name).symlink_to(source)
        panels = []
        for camera, state in [("arrive", initial), *(("wall", s) for s in maps)]:
            for role, uri in maps[initial].items():
                link = scene / uri
                link.unlink(missing_ok=True)
                link.symlink_to(packed / maps[state][role])
            shot = out / f"engine_{camera}_{state}.png"
            subprocess.run(
                [
                    engine,
                    "shot",
                    scene,
                    "--camera",
                    camera,
                    "--size",
                    "1672x940",
                    "--contact-shadows",
                    "on",
                    "--out",
                    shot,
                ],
                check=True,
                timeout=90,
            )
            panel = scene / shot.name
            magick(
                shot,
                "-font",
                "DejaVu-Sans",
                "-pointsize",
                "24",
                "-fill",
                "#fff6dc",
                "-undercolor",
                "#121712de",
                "-gravity",
                "NorthEast",
                "-annotate",
                "+10+10",
                f"  {state.replace('_', ' ').upper()}  ",
                panel,
            )
            panels.append(panel)
        target = clay(out / "target_home_wall.png")
        for path in (out / "cycles_wall.png", out / "engine_wall_wet.png"):
            if any(abs(a - b) > 10 for a, b in zip(target, clay(path), strict=True)):
                raise ValueError(f"Sunlit clay misses the reference in {path.name}")
        rows = []
        for i in range(0, len(panels), 2):
            row = scene / f"row{i}.png"
            magick(*panels[i : i + 2], "+append", row)
            rows.append(row)
        magick(*rows, "-append", "-strip", "-quality", "95", out / "engine_home.jpg")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("engine", type=Path)
    args = parser.parse_args()
    sheet(args.out.resolve(), args.review.resolve(), args.engine.resolve())
