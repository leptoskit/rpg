"""Compare the four relief maps on the same patch at 60 cm in the last light."""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from place.sheets import magick

STATES = ("wet", "pressed", "printed", "two_prints")
EYE = (66.4, 117.95, 0.85)
AT = (67, 117.95, 0.85)
FOV = 26
WIDTH = 836


def bake(args):
    import build
    import imprint
    from release import pack_states
    from survey import placement

    layout = json.loads((args.home / "placement.json").read_text())
    layout["anchors"]["wall_beside_him"] = placement()["anchors"]["wall_beside_him"]
    (args.patch / "placement.json").write_text(json.dumps(layout, indent=2) + "\n")
    for key in build.mural.MAPS:
        shutil.copyfile(args.home / f"dry_{key}.png", args.work / f"dry_{key}.png")
    imprint.bake(args.work, args.boy)
    pack_states(args.work, args.patch, layout)


def seal(args):
    """Run the same transfer checks as a full release, without writing into it."""
    from finish import report
    from place import sources

    maps = json.loads((args.home / "placement.json").read_text())["wall_materials"]
    files = sorted(args.patch / uri for state in STATES for uri in maps[state].values())
    placement = args.patch / "placement.json"
    if set(args.patch.iterdir()) != {*files, placement} or len(files) != 12:
        raise ValueError("Expected placement and twelve replacement maps")
    for file in files:
        subprocess.run(["ktx", "validate", file], check=True, timeout=15)
    with tempfile.TemporaryDirectory(dir=args.work) as tmp:
        for name, level, limit in (("shared", 0, 95_000_000), ("web", 1, 35_000_000)):
            base, target = args.home / name, Path(tmp) / name
            target.mkdir()
            shutil.copyfile(placement, target / placement.name)
            for uri in ["sizes.json", *maps["dry"].values()]:
                shutil.copyfile(base / uri, target / uri)
            for file in files:
                shutil.copyfile(file, target / file.name)
            report(target, level, limit)
    sources.seal(args.patch, [placement, *files], False, False)


def engine(args):
    from survey import gltf

    out, base = args.work, args.home / "shared"
    look = json.loads((base / "look.json").read_text())
    look["cameras"] = {"prints": {"eye": gltf(EYE), "target": gltf(AT), "fov_degrees": FOV}}
    look["figures"] = json.loads((args.review / "look.json").read_text())["figures"]
    (out / "look.json").write_text(json.dumps(look, indent=2) + "\n")
    maps = json.loads((base / "placement.json").read_text())["wall_materials"]
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        scene = Path(tmp)
        shutil.copytree(args.review / "approach", scene / "approach")
        for src in base.iterdir():
            if src.is_file() and src.name != "look.json":
                shutil.copyfile(src, scene / src.name)
        shutil.copyfile(args.patch / "placement.json", scene / "placement.json")
        shutil.copyfile(out / "look.json", scene / "look.json")
        for state in args.states:
            for role, file in maps[state].items():
                shutil.copyfile(args.patch / file, scene / maps["dry"][role])
            subprocess.run(
                [
                    args.engine,
                    "shot",
                    scene,
                    "--camera",
                    "prints",
                    "--size",
                    "836x470",
                    "--out",
                    out / f"engine_{state}.png",
                ],
                check=True,
                timeout=90,
            )


def cycles(args):
    import os
    from types import SimpleNamespace

    import bpy
    import build
    import frame
    import mural
    import sunset
    from mathutils import Vector
    from place import camera, local_exposure
    from survey import ORIGIN, local

    bpy.ops.wm.read_factory_settings(use_empty=True)
    build.dressed(args.home, SimpleNamespace(level=0, state="dry"), args.review / "approach/track.glb")
    to_landing = sunset.TO_HOME.inverted()
    for obj in list(bpy.context.scene.objects):
        obj.location -= Vector(ORIGIN)
    bpy.context.view_layer.update()
    for obj in list(bpy.context.scene.objects):
        if not obj.parent:
            obj.matrix_world = to_landing @ obj.matrix_world
    wall = bpy.data.objects["wall_clay"]
    bpy.ops.import_scene.gltf(filepath=str(args.review / "approach/track.glb"), import_pack_images=False)
    scene = frame.setup(True)
    scene.cycles.transparent_max_bounces = 48
    os.environ["RPG_SAVE_EXR"] = "1"
    for state in args.states:
        wall.data.materials[0] = mural.material(args.work, state)
        raw = args.work / f"cycles_{state}_plain.png"
        camera.shoot(
            scene,
            raw,
            WIDTH,
            16,
            to_landing @ Vector(local(EYE)),
            to_landing.to_3x3() @ (Vector(AT) - Vector(EYE)),
            FOV,
        )
        local_exposure.compare(raw.with_suffix(".exr"), args.work / "look.json", args.work)


def sheet(out):
    rows = []
    for i, state in enumerate(STATES):
        target = out / f"target_{state}.png"
        magick(out / "target_prints.png", "-crop", f"836x470+{836 * (i % 2)}+{471 * (i // 2)}", "+repage", target)
        files = [target, out / f"cycles_{state}_plain_after.png", out / f"engine_{state}.png"]
        panels = []
        for key, file in zip(("target", "cycles", "engine"), files, strict=True):
            image = out / f"{key}_{state}_label.png"
            magick(
                file,
                "-font",
                "DejaVu-Sans",
                "-pointsize",
                "17",
                "-fill",
                "#fff6dc",
                "-undercolor",
                "#121712",
                "-gravity",
                "NorthWest",
                "-annotate",
                "+0+0",
                f"  {key.upper()}   /   {state.upper().replace('_', ' '):<12}  ",
                image,
            )
            panels.append(image)
        row = out / f"engine_{state}_row.png"
        magick(*panels, "+append", row)
        rows.append(row)
    magick(*rows, "-append", "-strip", out / "engine_prints.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("bake", "engine", "cycles", "sheet", "seal"))
    for name in ("home", "review", "patch", "work"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--engine", type=Path)
    parser.add_argument("--boy", type=Path)
    parser.add_argument("--states", nargs="+", default=STATES, choices=STATES)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else None)
    paths = [path.resolve() for path in (args.home, args.review, args.patch, args.work)]
    if len(set(paths)) != 4 or (args.work / "locked.sha256").exists():
        parser.error("Use separate source, patch and scratch folders")
    if args.action == "seal":
        seal(args)
    elif args.action == "bake":
        if not args.boy:
            parser.error("bake requires --boy")
        args.work.mkdir(exist_ok=True)
        args.patch.mkdir(exist_ok=True)
        if (args.patch / "locked.sha256").exists():
            parser.error("Use a fresh patch folder")
        bake(args)
    elif args.action == "engine":
        if not args.engine:
            parser.error("engine requires --engine")
        engine(args)
    elif args.action == "cycles":
        cycles(args)
    else:
        sheet(args.work)
