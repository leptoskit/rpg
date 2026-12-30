"""Ship the desktop mip chains from 1K down, keeping the mesh and tile maps."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import sheets

# Both columns use level 1 and the same camera in glTF metres.
CAMERAS = {
    "feet": ([0.05, 1.27, -2.52], [0.49, -0.02, -3.60], 40),
    "hull": ([2.94, 0.14, -7.38], [4.08, -0.56, -8.29], 38),
    "post": ([-0.66, 1.37, -5.54], [-1.21, 1.67, -6.16], 40),
}


def compare(out, bench):
    """Use the shipped block-compressed colours, including the small tint variants."""
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp)
        for label, source in (("1K", out / "web"), ("2K", out / "shared")):
            case = folder / label
            case.mkdir()
            for file in source.iterdir():
                if file.suffix in (".glb", ".ktx2", ".exr") or file.name == "ground.json":
                    shutil.copyfile(file, case / file.name)
            look = json.loads((source / "look.json").read_text())
            look["model"] = "landing_lod1.glb"
            look["cameras"] = {
                name: {"eye": eye, "target": target, "fov_degrees": fov} for name, (eye, target, fov) in CAMERAS.items()
            }
            (case / "look.json").write_text(json.dumps(look, indent=2) + "\n")
        rows = []
        for camera in CAMERAS:
            pair = []
            for label in ("1K", "2K"):
                frame = out / f"engine_{camera}_{label.lower()}.png"
                subprocess.run(
                    [
                        bench,
                        "shot",
                        folder / label,
                        "--camera",
                        camera,
                        "--size",
                        "1920x1080",
                        "--plain",
                        "--out",
                        frame,
                    ],
                    env={**os.environ, "RAYON_NUM_THREADS": "4"},
                    timeout=120,
                    check=True,
                )
                dest = folder / frame.name
                sheets.label(
                    frame, dest, f"ENGINE    /    {camera.upper()}    /    {label}    /    L1    /    BC", 1920
                )
                pair.append(dest)
            row = folder / f"engine_{camera}.png"
            sheets.magick(*pair, "+append", row)
            rows.append(row)
        sheets.magick(*rows, "-append", out / "engine_web_sheet.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--bench", type=Path, required=True, help="Path to a release rpg-look binary")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else None)
    compare(args.out.resolve(), args.bench.resolve())
