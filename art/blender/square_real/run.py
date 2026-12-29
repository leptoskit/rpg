"""Build the Square, its Cycles comparisons and both engine packages."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import audit
from place import footprint, sheets, sources, web

# 60 tile normals, dry clay, leaf atlas, six scan maps, two sapwood maps and self occlusion.
# Three tree maps, the scanned blade on the verge and the dry palm fibres.
# Colour, bevel normals and roughness for the family posts.
TEXTURES = 81
FILE_LIMIT = 128_000_000
WALK = ("approach", "crossing", "step")
VIEWS = ("wide", "post", "root", "opening", "earth", *WALK)
WEB_VIEWS = ("wide", "post", *WALK)


def finish(out):
    for folder in [out, out / "shared"]:
        for level in range(4):
            audit.inspect(folder / f"square_lod{level}.glb")
        audit.check_pivots(folder)
    canopy = audit.crown(out / "square_lod0.glb")
    if canopy != audit.crown(out / "square_lod1.glb"):
        raise ValueError("The great tree changed cover between L0 and L1")
    print("Matching L0 and L1 canopy", canopy[1], flush=True)
    woodland = audit.crown(out / "square_lod0.glb", "woodland")
    if woodland != audit.crown(out / "square_lod1.glb", "woodland"):
        raise ValueError("The forest cover changed between L0 and L1")
    print("Matching L0 and L1 forest", woodland[1], flush=True)
    footprint.measure(out / "shared", "square", TEXTURES)
    web.build(out, "square", TEXTURES, full_size=("woodland_colour.ktx2", "woodland_normal.ktx2", "woodland_arm.ktx2"))
    for folder, level, limit in [("shared", 0, 95_000_000), ("web", 1, 35_000_000)]:
        data = json.loads((out / folder / "sizes.json").read_text())
        size = data["levels"][level]["zstd"]
        if size > limit:
            raise ValueError(f"{folder} level {level} is {size} bytes on the wire")
        if any(f["disk"] >= FILE_LIMIT for f in data["resources"].values()):
            raise ValueError(f"Oversize file in {folder}")
    for level in range(4):
        name = f"square_lod{level}.glb"
        audit.inspect(out / "web" / name)
        if (out / "web" / name).read_bytes() != (out / "shared" / name).read_bytes():
            raise ValueError(f"Mesh changed during downshift of {name}")
    files = [out / file for file in ("look.json", "ground.json", "cycles_sky.exr")]
    files.extend(
        out / file
        for file in (
            "cycles_wide_nobounce.png",
            "cycles_wide_nobounce_plain.png",
            "sky_share.json",
            "sky_share_lod1.json",
            "cycles_sky_share_lod1.png",
            "cycles_horizon_lod1.png",
            "cycles_sky_share.png",
            "cycles_horizon.png",
        )
    )
    for view in VIEWS:
        files.extend([out / f"cycles_{view}.png", out / f"cycles_{view}_plain.png"])
    for view in WEB_VIEWS:
        image = f"cycles_{view}.png"
        sheet = out / f"cycles_{view}_levels.png"
        sheets.magick(out / image, out / "lod1" / image, "+append", sheet)
        files.extend([out / "lod1" / image, out / "lod1" / f"cycles_{view}_plain.png", sheet])
    if (out.parent / "targets/target_03-square.png").exists():
        files.extend([out / "cycles_wide_sheet.png", out / "lod1/cycles_wide_sheet.png"])
    for pattern in ("square_lod?.glb", "square_lod?.json", "*.ktx2", "terrain/*_normal.png"):
        files.extend(sorted(out.glob(pattern)))
    for file in files:
        if file.stat().st_size >= FILE_LIMIT:
            raise ValueError(f"{file.name} exceeds the Square file budget")
    sources.seal(out, files, True, True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--blender", default=shutil.which("blender") or "/Applications/Blender.app/Contents/MacOS/Blender"
    )
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--width", type=int, default=1664)
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument(
        "--finish", action="store_true", help="Recheck packed levels, build web mips and seal the files"
    )
    args = parser.parse_args()
    if sys.version_info < (3, 14) or not shutil.which("ktx") or not (args.finish or shutil.which("gltfpack")):
        parser.error("Use Python 3.14 with ktx and gltfpack on PATH")
    out = args.out.resolve()
    sources.scans(out)
    sources.woodland(out)

    def blender(action, *options):
        subprocess.run(
            [
                args.blender,
                "-b",
                "--factory-startup",
                "--disable-autoexec",
                "-t",
                "4",
                "--python-exit-code",
                "1",
                "-P",
                HERE / "build.py",
                "--",
                out,
                action,
                *options,
            ],
            env={**os.environ, "OPENBLAS_NUM_THREADS": "4", "VECLIB_MAXIMUM_THREADS": "4", "OMP_NUM_THREADS": "4"},
            timeout=2400,
            check=True,
        )

    if not args.finish:
        blender("sky")
        blender("bake")
        for level in (0, 1):
            blender("meter", "--level", str(level), *(["--gpu"] if args.gpu else []))
            blender(
                "render",
                "--level",
                str(level),
                "--width",
                str(args.width),
                "--samples",
                str(args.samples),
                *(["--gpu"] if args.gpu else []),
                *(["--no-bounce"] if level == 0 else []),
                "--views",
                *(VIEWS if level == 0 else WEB_VIEWS),
            )
        for level in reversed(range(4)):
            blender("export", "--level", str(level))
        blender("pack")
    finish(out)


if __name__ == "__main__":
    main()
