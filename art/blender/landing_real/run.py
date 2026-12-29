"""Fetch pinned scans, build the set, make both comparison sheets. See art/readme.md."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import handover
import sheets

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parents[2] / "assets/landing-scans.json"


def scans(out):
    library = json.loads(MANIFEST.read_text())["scans"]
    root = out / "scans"
    root.mkdir(parents=True, exist_ok=True)
    for record in library.values():
        if record["licence"] != "CC0-1.0":
            raise ValueError("Unreviewed licence")
        for entry in record["files"]:
            url = entry["url"]
            name = Path(url).name
            folder = root / Path(name).stem
            if not folder.exists():
                with tempfile.TemporaryDirectory(dir=root) as tmp:
                    saved = Path(tmp) / name
                    subprocess.run(
                        [
                            "curl",
                            "--fail",
                            "--silent",
                            "--show-error",
                            "--max-time",
                            "90",
                            "--max-filesize",
                            str(entry["bytes"]),
                            url,
                            "-o",
                            saved,
                        ],
                        check=True,
                        timeout=95,
                    )
                    check(saved, entry)
                    folder.mkdir()
                    saved.rename(folder / name)
            check(folder / name, entry)


def check(file, entry):
    if file.stat().st_size != entry["bytes"] or hashlib.sha256(file.read_bytes()).hexdigest() != entry["sha256"]:
        raise ValueError(f"Bad scan {file.name}")


def pack(out):
    # The shader decodes sRGB itself. Store even colour blocks as UNORM.
    meta = json.loads((out / "ground.json").read_text())
    names = ["landing_mask", *[f"{key}_{kind}" for key in meta["layers"] for kind in ("colour", "normal", "surface")]]
    for name in names:
        normal = name.endswith("_normal")
        with tempfile.TemporaryDirectory(dir=out) as tmp:
            basis = Path(tmp) / "in.ktx2"
            dest = out / (name + ".ktx2")
            subprocess.run(
                [
                    "ktx",
                    "create",
                    "--format",
                    "R8G8B8A8_UNORM",
                    "--assign-tf",
                    "linear",
                    "--assign-primaries",
                    "bt709",
                    "--generate-mipmap",
                    "--mipmap-filter",
                    "lanczos4",
                    "--encode",
                    "uastc",
                    "--threads",
                    "4",
                    "--uastc-quality",
                    "1",
                    *(["--normal-mode"] if normal else []),
                    out / (name + ".png"),
                    basis,
                ],
                check=True,
                timeout=180,
            )
            subprocess.run(
                ["ktx", "transcode", "--target", "bc5" if normal else "bc7", basis, dest], check=True, timeout=90
            )
            subprocess.run(["ktx", "validate", dest], check=True, timeout=30)
            print(dest.name, dest.stat().st_size, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--blender", default=shutil.which("blender") or "/Applications/Blender.app/Contents/MacOS/Blender"
    )
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--width", type=int, default=1664)
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--scans-only", action="store_true")
    parser.add_argument(
        "--reuse-terrain", action="store_true", help="Reuse a completed bake for camera or prop iterations"
    )
    args = parser.parse_args()
    out = args.out.resolve()
    scans(out)
    if args.scans_only:
        print("All scan lengths and SHA-256 digests verified.")
        return
    if not args.reuse_terrain and not shutil.which("ktx"):
        parser.error("Install ktx-tools and put ktx on PATH.")

    def blender(script, *options):
        subprocess.run(
            [
                args.blender,
                "-b",
                "--factory-startup",
                "-t",
                "4",
                "--python-exit-code",
                "1",
                "-P",
                HERE / script,
                "--",
                out,
                *options,
            ],
            check=True,
            timeout=2400,
            env={**os.environ, "OPENBLAS_NUM_THREADS": "4", "VECLIB_MAXIMUM_THREADS": "4", "OMP_NUM_THREADS": "4"},
        )

    blender("sky.py")
    if not args.reuse_terrain:
        blender("terrain.py")
        pack(out)
    else:
        meta = json.loads((out / "ground.json").read_text())
        for key in [
            meta["mask"],
            *[f"{layer}_{kind}.ktx2" for layer in meta["layers"] for kind in ("colour", "normal", "surface")],
        ]:
            if not (out / key).is_file():
                raise FileNotFoundError(out / key)
    for level in (3, 2, 1):
        blender("build.py", "--only-model", "--level", str(level))
    blender(
        "build.py",
        "--export",
        "--details",
        "--width",
        str(args.width),
        "--samples",
        str(args.samples),
        *(["--gpu"] if args.gpu else []),
    )
    sheets.final(out)
    handover.write(out)


if __name__ == "__main__":
    main()
