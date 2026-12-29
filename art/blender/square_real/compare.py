"""Put both shipped looks beside the Cycles cameras and the single wide target."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from place.sheets import label, magick


def compare(out, bench):
    width, height = map(int, magick("identify", "-format", "%w %h", out / "cycles_wide.png").split())
    target = out / "target_03-square.png"
    # Only the wide view has concept art. Use it for context at both details.
    label(out.parent / "targets" / target.name, target, "TARGET   /   SQUARE   /   WIDE", width)
    for view in ("wide", "post", "root"):
        panels = []
        for level, package in enumerate(("shared", "web")):
            folder = out / package
            look = json.loads((folder / "look.json").read_text())
            if look["model"] != f"square_lod{level}.glb" or "draw" not in look["sky"]:
                raise ValueError(f"Wrong level or no outdoor light in {package}")
            name = f"engine_lod{level}_{view}"
            raw = out / f"{name}_plain.png"
            subprocess.run(
                [bench, "shot", folder, "--camera", view, "--size", f"{width}x{height}", "--plain", "--out", raw],
                env={**os.environ, "RAYON_NUM_THREADS": "4"},
                timeout=180,
                check=True,
            )
            path = out / f"{name}.png"
            label(raw, path, f"ENGINE   /   {view.upper()}   /   L{level}   /   {package.upper()}", width)
            panels.append(path)
        sheet = out / f"engine_{view}_sheet.png"
        magick("(", target, out / f"cycles_{view}.png", "+append", ")", "(", *panels, "+append", ")", "-append", sheet)
        print("Compared", view, width, height, sheet.name, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--bench", default="rpg-look")
    args = parser.parse_args()
    compare(args.out.resolve(), args.bench)
