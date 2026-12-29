"""Rebuilds the Meeting Shed and the Landing, with every picture of them, from nothing.

    python3 art/village_places.py OUT_DIR [--draft] [--quiet] [--only shed landing] \
        [--skip textures models pictures engine] [--blender PATH] [--render-model PATH] [--font PATH]

OUT_DIR is the folder that also holds `home` (village_home.py) and `forest` (blender/forest.py). The
pictures stand both places in the finished village, so those two must be built first.

Steps, each of which you can run alone from art/blender/:
  textures  surfaces.py, craft.py and board.py: the three shared sheets, the board and its seeds
  models    shed.py and landing.py, four levels each
  pictures  places.py: the story pictures and the ones we judge by
  engine    LeptosKit's render_model, if you give its path. Needs `ktx` and `npx`.
and then shed/shed-sheet.png and landing/landing-sheet.png, which need ImageMagick.
"""

import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
BACKDROP = ("home/home_lod0.glb", "home/hut_lod0.glb", "forest")

# For each place: its pictures, those in solid black, the one that compares levels, and the engine's views.
SHOTS = {
    "shed": "opening square board shed_boy shed_inside drum shed_scale shed_noon shed_gold".split(),
    "landing": "landing log shelter net canoes trap bank landing_scale landing_noon".split(),
}
BLACK = {"shed": ["square", "shed_scale"], "landing": ["landing", "landing_scale"]}
LEVELS = {"shed": "shed_noon", "landing": "landing_noon"}
ENGINE = {
    "shed": {
        "hall": ("shed_lod0", "--distance 21 --aim-y 2.9 --pitch 2 --fov 34 --yaw 48"),
        "inside": ("shed_lod0", "--distance 9 --aim-y 0.5 --pitch 14 --fov 46 --yaw 100"),
        "board": ("board", "--distance 0.72 --aim-y 0.04 --pitch 34 --fov 40 --yaw 24"),
    },
    "landing": {
        "beach": ("landing_lod0", "--distance 21 --aim-y 0.3 --pitch 12 --fov 36 --yaw 220"),
        "creek": ("landing_lod0", "--distance 20 --aim-y 0.3 --pitch 12 --fov 36 --yaw 40"),
        "shelter": ("landing_lod0", "--distance 9 --aim-y 0.3 --pitch 14 --fov 46 --yaw 215"),
    },
}

# What the contact sheets show, row by row: (picture, caption).
SHEETS = {
    "shed": [
        [("opening", "The first picture of the game"), ("square", "From the Square, under the great tree")],
        [("board", "The board, from 40 cm"), ("engine_board", "LeptosKit: the board")],
        [("shed_boy", "From the boy's eye height"), ("shed_inside", "Inside, looking out over the west step")],
        [("drum", "The drum"), ("shed_scale", "With two adults and the boy, for scale")],
        [("shed_noon", "Noon, from the south"), ("shed_gold", "Golden hour")],
        [("black_square", "Solid black, from the Square"), ("black_shed_scale", "Solid black, from nearer")],
        [("lod0_shed_noon", "LOD0"), ("lod1_shed_noon", "LOD1")],
        [("lod2_shed_noon", "LOD2"), ("lod3_shed_noon", "LOD3")],
        [("engine_hall", "LeptosKit: the hall"), ("engine_inside", "LeptosKit: the bench and the drum")],
    ],
    "landing": [
        [("landing", "From the path: the first sight of Dad's shelter"), ("log", "From the log, looking out")],
        [("shelter", "The shelter, from the boy's eye height"), ("net", "The net, and what is under it")],
        [("canoes", "Five canoes"), ("trap", "The trap that the tide works")],
        [
            ("bank", "The bank by afternoon: prints, drag marks, tide line"),
            ("landing_scale", "With an adult and the boy"),
        ],
        [("landing_noon", "Noon, from above"), ("engine_beach", "LeptosKit: the beach")],
        [("black_landing", "Solid black, from the path"), ("black_landing_scale", "Solid black, from the bank")],
        [("lod0_landing_noon", "LOD0"), ("lod1_landing_noon", "LOD1")],
        [("lod2_landing_noon", "LOD2"), ("lod3_landing_noon", "LOD3")],
        [("engine_creek", "LeptosKit: from the creek"), ("engine_shelter", "LeptosKit: the shelter")],
    ],
}


def run(command, quiet=False):
    print("$", " ".join(os.path.basename(str(part)) for part in command), flush=True)
    pipes = {"stdout": subprocess.PIPE, "stderr": subprocess.STDOUT, "text": True} if quiet else {}
    done = subprocess.run(command, timeout=1800, stdin=subprocess.DEVNULL, **pipes)
    if done.returncode:
        sys.exit((done.stdout or "")[-3000:] + f"\nFailed: {os.path.basename(str(command[0]))}")


def contact_sheet(name, folder, font):
    sheet = ["magick", "-font", font, "-pointsize", "26", "-background", "#1d1a18", "-fill", "#e4d8be"]
    for row in SHEETS[name]:
        sheet.append("(")
        for picture, caption in row:
            path = os.path.join(folder, "pictures", picture + ".png")
            if not os.path.exists(path):
                sys.exit(f"No picture {path}: run without --skip, and give --render-model for the engine views.")
            sheet += ["(", path, "-resize", "1200x675^", "-gravity", "center", "-extent", "1200x675"]
            sheet += ["-gravity", "north", "-splice", "0x46", "-annotate", "+0+9", caption]
            sheet += ["-bordercolor", "#1d1a18", "-border", "4", ")"]
        sheet += ["+append", ")"]
    print(f"$ magick ... {name}-sheet.png", flush=True)
    subprocess.run([*sheet, "-append", os.path.join(folder, f"{name}-sheet.png")], check=True, timeout=300)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out")
    parser.add_argument("--draft", action="store_true", help="fewer samples, smaller pictures")
    parser.add_argument("--only", nargs="+", default=["shed", "landing"], choices=("shed", "landing"))
    parser.add_argument("--skip", nargs="+", default=[], choices=("textures", "models", "pictures", "engine"))
    parser.add_argument("--blender", default="/Applications/Blender.app/Contents/MacOS/Blender")
    parser.add_argument("--render-model", help="LeptosKit's built render_model example")
    parser.add_argument("--quiet", action="store_true", help="hide Blender's warnings")
    parser.add_argument("--font", default="/System/Library/Fonts/Helvetica.ttc")
    options = parser.parse_args()
    out = os.path.abspath(options.out)
    # Both places wear the same three sheets, which live with the Shed.
    shed, textures = os.path.join(out, "shed"), os.path.join(out, "shed", "textures")
    for name in options.only:
        os.makedirs(os.path.join(out, name, "pictures"), exist_ok=True)

    def blend(script, *arguments):
        flags = ["--background", "--factory-startup", "--threads", "4", "--python-exit-code", "1", "--python"]
        run([options.blender, *flags, os.path.join(HERE, "blender", script), "--", *arguments], options.quiet)

    if "textures" not in options.skip:
        blend("surfaces.py", textures, "--samples", "16" if options.draft else "48")
        blend("craft.py", textures)
        blend("board.py", shed)
    if "models" not in options.skip:
        for name in options.only:
            blend(
                f"{name}.py", os.path.join(out, name), "--textures", textures, "--rays", "24" if options.draft else "48"
            )
    if "pictures" not in options.skip:
        missing = [path for path in BACKDROP if not os.path.exists(os.path.join(out, path))]
        if missing:
            sys.exit(
                f"The pictures need {', '.join(missing)} in {out}: run village_home.py and blender/forest.py first."
            )
        quality = ["--scale", "0.5", "--samples", "16"] if options.draft else ["--samples", "48"]
        jobs = []
        for name in options.only:
            to = os.path.join(out, name, "pictures")
            jobs += [[out, to, *quality, "--shots", shot] for shot in SHOTS[name]]
            jobs += [[out, to, *quality, "--shots", *BLACK[name], "--black", "--bare", "--empty", "--prefix", "black_"]]
            for level in range(4):
                more = ["--level", str(level), "--empty", "--prefix", f"lod{level}_"]
                jobs.append([out, to, *quality, "--shots", LEVELS[name], *more])
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda job: blend("places.py", *job), jobs))
    if "engine" not in options.skip and options.render_model:
        for name in options.only:
            folder = os.path.join(out, name)
            for model in sorted({model for model, _ in ENGINE[name].values()}):
                source, blocks, packed = (
                    os.path.join(folder, model + end) for end in (".glb", ".bc7.glb", ".pack.glb")
                )
                run([sys.executable, os.path.join(HERE, "gpu_textures.py"), source, blocks])
                # -kv keeps the ground's second vertex colour, which no material uses yet.
                run(["npx", "--yes", "gltfpack@1.3.0", "-i", blocks, "-o", packed, "-c", "-kn", "-km", "-kv", "-vtf"])
            for view, (model, camera) in ENGINE[name].items():
                picture = os.path.join(folder, "pictures", f"engine_{view}.png")
                run(
                    [options.render_model, os.path.join(folder, model + ".pack.glb"), picture]
                    + ["--size", "1600x900", *camera.split()]
                )
    for name in options.only:
        contact_sheet(name, os.path.join(out, name), options.font)


if __name__ == "__main__":
    main()
