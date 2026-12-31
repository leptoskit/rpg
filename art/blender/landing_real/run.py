"""Fetch pinned scans, build the set, make both comparison sheets. See art/readme.md."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import handover
import sheets

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from place.sources import scans, seal, woodland
from place.surface import GROUND_RESPONSE


def lock(out, shared, dad=False, web=False, *, proof=False):
    """Seal only the deliverables, after the final labels and reports are written."""
    files = [
        out / name
        for name in (
            "look.json",
            "home_join.json",
            "ground.json",
            "cycles_sky.exr",
            "cycles_wide.png",
            "cycles_waterline.png",
            "cycles_wide_plain.png",
            "cycles_wide_honest.png",
            "cycles_waterline_plain.png",
        )
    ]
    for pattern in (
        "landing_lod?.glb",
        "landing_lod?.json",
        "landing_lod?.tints.json",
        "*.ktx2",
        "terrain/*_normal.png",
    ):
        files.extend(sorted(out.glob(pattern)))
    if dad:
        files.append(out / "dad_with_paddle.glb")
    if proof:
        for name in ("turn_sheet", "turn_comparison", "turn_details", "film_sheet"):
            files.append(out / f"engine_{name}.png")
    seal(out, files, shared, web)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--blender", default=shutil.which("blender") or "/Applications/Blender.app/Contents/MacOS/Blender"
    )
    parser.add_argument("--gpu", action="store_true")
    parser.add_argument("--width", type=int, default=1664)
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--shadow-pair", action="store_true", help="Compare the path shadows at levels 0 and 2")
    parser.add_argument("--scans-only", action="store_true")
    study = parser.add_mutually_exclusive_group()
    study.add_argument("--mud-study", action="store_true", help="Compare three CC0 scans at the waterline and stop")
    study.add_argument(
        "--relief-study", action="store_true", help="Compare raised and filtered clods at the same scale"
    )
    parser.add_argument("--shared", action="store_true", help="Also write external KTX2 textures and meshopt GLBs")
    parser.add_argument("--web", action="store_true", help="Build both shared folders, including the web texture set")
    parser.add_argument("--bench", type=Path, help="With --web, compare both sets using the release rpg-look binary")
    parser.add_argument("--proof", type=Path, help="Compare the drawings, Cycles and desktop using rpg-look")
    parser.add_argument(
        "--dad", type=Path, help="Copy the seated Dad GLB with a local paddle pivot and use it in Cycles"
    )
    parser.add_argument("--boy", type=Path, help="Show the boy at the passing step of Walk in Cycles")
    parser.add_argument(
        "--reuse-terrain", action="store_true", help="Reuse a completed bake for camera or prop iterations"
    )
    args = parser.parse_args()
    if args.bench and not args.web:
        parser.error("--bench requires --web")
    args.shared |= args.web or args.proof is not None
    if args.proof and args.width != 1664:
        parser.error("The proof uses the drawings' 1664 × 936 framing")
    if args.shared and sys.version_info < (3, 14):
        parser.error("--shared requires Python 3.14 for compression.zstd")
    if args.shared and not shutil.which("gltfpack"):
        parser.error("--shared requires gltfpack 1.3 on PATH")
    out = args.out.resolve()
    if args.proof:
        for file in (
            args.proof,
            out.parent / "targets/target_01-landing.png",
            out.parent / "targets/target_02-waterline.png",
            out.parent / "targets/target_01-landing-inland.png",
            out.parent / "targets/target_01-landing-right.png",
        ):
            if not file.is_file():
                parser.error(f"Missing proof input: {file}")
        os.environ["RPG_SAVE_EXR"] = "1"
    bank = (handover.BANK_SCAN, handover.BANK_RELIEF)
    if args.mud_study:
        bank += ("mud_forest",)
    scans(out, bank=bank)
    woodland(out)
    if args.scans_only:
        print("All scan lengths and SHA-256 digests verified.")
        return
    if (
        not (args.mud_study or args.relief_study)
        and (args.shared or not args.reuse_terrain)
        and not shutil.which("ktx")
    ):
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

    if args.mud_study or args.relief_study:
        blender("mud_study.py", *(["--gpu"] if args.gpu else []), *(["--relief"] if args.relief_study else []))
        return
    if args.reuse_terrain:
        meta = json.loads((out / "ground.json").read_text())
        expected = {
            "bank_scan": handover.BANK_SCAN,
            "bank_relief": handover.BANK_RELIEF,
            "clay_tint": handover.CLAY_TINT,
            "normal_scale": handover.GROUND_NORMAL_SCALE,
            **GROUND_RESPONSE,
        }
        if any(meta.get(k) != v for k, v in expected.items()):
            raise ValueError("Ground material changed. Run without --reuse-terrain to rebake the mask and layers.")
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
    if not args.reuse_terrain or not all(
        (out / file).is_file()
        for file in ("leaves.png", "woodland_colour.png", "woodland_normal.png", "woodland_arm.png")
    ):
        blender("horizon.py")
    render = [
        "--width",
        str(args.width),
        "--samples",
        str(args.samples),
        *(["--gpu"] if args.gpu else []),
        *(["--dad", str(args.dad.resolve())] if args.dad else []),
        *(["--boy", str(args.boy.resolve())] if args.boy else []),
    ]
    for level in (3, 2, 1):
        if level == 2 and args.shadow_pair:
            blender("build.py", "--export", "--level", "2", "--shadow", *render)
        else:
            blender("build.py", "--only-model", "--level", str(level))
    blender(
        "build.py",
        "--export",
        "--details",
        *(["--turn"] if args.proof else []),
        *render,
    )
    sheets.final(out)
    if args.shadow_pair:
        sheets.shadows(out, args.width)
    if args.shared or not args.reuse_terrain:
        blender(
            "shared.py", *(["--reuse-terrain"] if args.reuse_terrain else []), *(["--shared"] if args.shared else [])
        )
    if args.shared:
        from place import footprint

        footprint.measure(out / "shared", "landing", 110)
    if args.web:
        from place import web as delivery

        # Retain the silhouette mip on distant crowns. Their roughness and
        # normal fields are lower frequency and can start two levels later.
        # Preserve grain in colour and normals. Use the smoother surface
        # fields one mip down to pay for the close-up meshes, and wood's two
        # mips down: its relief is in its normals.
        widths = {
            "litter_colour.ktx2": 512,
            "woodland_arm.ktx2": 256,
            "woodland_normal.ktx2": 256,
            "adze_arm.ktx2": 256,
            "rough_wood_arm_2k.ktx2": 256,
            "dry_clay_surface.ktx2": 512,
            "damp_clay_surface.ktx2": 512,
            "wet_silt_surface.ktx2": 512,
            # The bush mango and the mangroves have a bark sheet each, at full web size where the eye comes
            # close. Their occlusion and roughness start two mips down too, and so does the log's, the last
            # thing here that wears the old scan.
            "tree_bark_03_arm_2k.ktx2": 256,
            "mango_bark_arm.ktx2": 256,
            "mangrove_bark_arm.ktx2": 256,
            # The oil palms by the path stand three to five metres from the walk, where a texel of the
            # second mip is still smaller than two pixels of a 1080p picture. The far trunks and the mooring
            # stakes wear the mangroves' sheet, and the two maps they needed before pay for the palms'. The
            # hewn and the adzed wood's surface maps pay for the palms' leaf bases and for the bush mango by
            # the log, whose near sprays are modelled leaf by leaf.
            "palm_trunk_diff.ktx2": 512,
            "palm_trunk_nor_gl.ktx2": 512,
            "palm_trunk_arm.ktx2": 256,
        }
        delivery.build(out, "landing", 110, widths=widths)
        sizes = json.loads((out / "web" / "sizes.json").read_text())
        # Level 1, which a browser starts from, may be at most 5 MB above the measured terms-08 package: 1 MB as
        # before, and 4 MB more in terms 13 for the two bark sheets and the trees' joints. All four levels
        # together may be 5 % above terms 14, which measured 88,858,448: the young palms' leaflets are
        # modelled at level 0 since terms 15.
        if sizes["levels"][1]["disk"] > 61_335_397 + 5_000_000:
            raise ValueError("Landing web payload grew by more than 5 MB at level 1")
        if sizes["all_levels_disk"] > 88_858_448 * 1.05:
            raise ValueError("Landing web payload grew by more than 5 % over all levels")
        if args.bench:
            blender("web.py", "--bench", args.bench.resolve())
    if args.proof:
        blender("proof.py", args.proof.resolve())
    lock(out, args.shared, bool(args.dad), args.web, proof=bool(args.proof))


if __name__ == "__main__":
    main()
