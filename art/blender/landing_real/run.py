"""Fetch pinned scans, build the set, make both comparison sheets. See art/readme.md."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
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


def lock(out, shared, dad=False, web=False):
    """Seal only the deliverables, after the final labels and reports are written."""
    files = [
        out / name
        for name in (
            "look.json",
            "ground.json",
            "cycles_sky.exr",
            "cycles_wide.png",
            "cycles_waterline.png",
            "cycles_wide_plain.png",
            "cycles_wide_honest.png",
            "cycles_waterline_plain.png",
        )
    ]
    for pattern in ("landing_lod?.glb", "landing_lod?.json", "*.ktx2", "terrain/*_normal.png"):
        files.extend(sorted(out.glob(pattern)))
    if dad:
        files.append(out / "dad_with_paddle.glb")
    for package, enabled in (("shared", shared), ("web", web)):
        if not enabled:
            continue
        for pattern in ("*.glb", "*.json", "*.ktx2", "cycles_sky.exr"):
            files.extend(sorted((out / package).glob(pattern)))
    with (out / "locked.sha256").open("w") as manifest:
        for file in files:
            with file.open("rb") as f:
                digest = hashlib.file_digest(f, "sha256").hexdigest()
            manifest.write(f"{digest}  {file.relative_to(out).as_posix()}\n")
    print("Locked", len(files), "files")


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
    parser.add_argument("--shared", action="store_true", help="Also write external KTX2 textures and meshopt GLBs")
    parser.add_argument("--web", action="store_true", help="Build both shared folders, including the web texture set")
    parser.add_argument("--bench", type=Path, help="With --web, compare both sets using the release rpg-look binary")
    parser.add_argument(
        "--dad", type=Path, help="Copy the seated Dad GLB with a local paddle pivot and use it in Cycles"
    )
    parser.add_argument(
        "--reuse-terrain", action="store_true", help="Reuse a completed bake for camera or prop iterations"
    )
    args = parser.parse_args()
    if args.bench and not args.web:
        parser.error("--bench requires --web")
    args.shared |= args.web
    if args.shared and sys.version_info < (3, 14):
        parser.error("--shared requires Python 3.14 for compression.zstd")
    if args.shared and not shutil.which("gltfpack"):
        parser.error("--shared requires gltfpack 1.3 on PATH")
    out = args.out.resolve()
    scans(out)
    if args.scans_only:
        print("All scan lengths and SHA-256 digests verified.")
        return
    if (args.shared or not args.reuse_terrain) and not shutil.which("ktx"):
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

    if args.reuse_terrain:
        meta = json.loads((out / "ground.json").read_text())
        if any(meta.get(k) != v for k, v in handover.GROUND_RESPONSE.items()):
            raise ValueError("Ground material changed. Run without --reuse-terrain to rebake the roughness maps.")
        for key in [
            "dry_clay_arm.png",
            meta["mask"],
            *[f"{layer}_{kind}.ktx2" for layer in meta["layers"] for kind in ("colour", "normal", "surface")],
        ]:
            if not (out / key).is_file():
                raise FileNotFoundError(out / key)
    blender("sky.py")
    if not args.reuse_terrain:
        blender("terrain.py")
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
        *(["--dad", str(args.dad.resolve())] if args.dad else []),
    )
    sheets.final(out)
    handover.write(out)
    if args.shared or not args.reuse_terrain:
        blender(
            "shared.py", *(["--reuse-terrain"] if args.reuse_terrain else []), *(["--shared"] if args.shared else [])
        )
    if args.shared:
        import footprint

        footprint.measure(out / "shared")
    if args.web:
        import web

        web.build(out)
        if args.bench:
            blender("web.py", "--bench", args.bench.resolve())
    lock(out, args.shared, bool(args.dad), args.web)


if __name__ == "__main__":
    main()
