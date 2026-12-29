"""Rebuilds the family home and everything beside it from nothing.

    python3 art/village_home.py OUT_DIR [--draft] [--quiet] [--skip textures models pictures engine] \
        [--blender PATH] [--render-model PATH] [--font PATH]

Steps, each of which you can run alone from art/blender/:
  textures  surfaces.py and painted_wall.py: two shared sheets and the painted wall
  models    home.py: the home, a second house, and the kit laid out
  pictures  scene.py: sunlit pictures, from the heights people see from
  engine    LeptosKit's render_model, if you give its path. Needs `ktx` and `npx`.
and then the contact sheet, home-sheet.png, which needs ImageMagick.
"""

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STREET = ["--distance", "21", "--aim-y", "2.45", "--pitch", "2", "--fov", "40", "--yaw", "46"]
ENGINE = {
    "street": STREET,
    "wall": ["--distance", "12.8", "--aim-y", "1.3", "--pitch", "0", "--fov", "48", "--yaw", "90"],
    "door": ["--distance", "10", "--aim-y", "1.5", "--pitch", "-6", "--fov", "50", "--yaw", "25"],
}
SHOTS = (
    "street_gold street_noon door_boy court wall_boy wall_close wall_scale hut_gold hut_noon kit above eave"
).split()

# What the contact sheet shows, row by row: (picture, caption).
SHEET = [
    [("street_gold", "The street, golden hour"), ("street_noon", "The street, noon")],
    [("door_boy", "The street door, from the boy's eye height"), ("court", "Inside the court, noon")],
    [
        ("wall_boy", "The painted wall, half finished, from 5 m"),
        ("handprints_wall_boy", "The painted wall, with handprints"),
    ],
    [("wall_close", "Wet clay, waiting"), ("handprints_wall_close", "Two handprints")],
    [("kit", "The kit, laid out"), ("above", "From above, golden hour")],
    [("hut_gold", "Second house, same kit and textures"), ("hut_noon", "Second house, noon")],
    [("black_street_gold", "Solid black: the home"), ("black_hut_gold", "Solid black: the second house")],
    [("lod0_street_noon", "LOD0"), ("lod1_street_noon", "LOD1")],
    [("lod2_street_noon", "LOD2"), ("lod3_street_noon", "LOD3")],
    [("wet_street_noon", "Wet: the same textures, tinted and smoother"), ("engine_street", "LeptosKit: the street")],
    [("engine_wall", "LeptosKit: the painted wall"), ("engine_door", "LeptosKit: the street door")],
]


def run(command, **options):
    print("$", " ".join(os.path.basename(str(part)) for part in command), flush=True)
    subprocess.run(command, check=True, timeout=900, **options)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("out")
    parser.add_argument("--draft", action="store_true", help="fewer samples, smaller pictures")
    parser.add_argument("--skip", nargs="+", default=[], choices=("textures", "models", "pictures", "engine"))
    parser.add_argument("--blender", default="/Applications/Blender.app/Contents/MacOS/Blender")
    parser.add_argument("--render-model", help="LeptosKit's built render_model example")
    parser.add_argument("--quiet", action="store_true", help="hide Blender's warnings")
    parser.add_argument("--font", default="/System/Library/Fonts/Helvetica.ttc")
    options = parser.parse_args()
    out = os.path.abspath(options.out)
    textures, pictures = os.path.join(out, "textures"), os.path.join(out, "pictures")
    os.makedirs(pictures, exist_ok=True)

    def blend(script, *arguments):
        flags = ["--background", "--factory-startup", "--python-exit-code", "1", "--python"]
        run(
            [options.blender, *flags, os.path.join(HERE, "blender", script), "--", *arguments],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL if options.quiet else None,
        )

    if "textures" not in options.skip:
        blend("surfaces.py", textures, "--samples", "16" if options.draft else "48")
        blend("painted_wall.py", textures)
    if "models" not in options.skip:
        blend("home.py", out, "--rays", "24" if options.draft else "48")
    if "pictures" not in options.skip:
        quality = ["--scale", "0.5", "--samples", "16"] if options.draft else ["--samples", "48"]

        def shoot(shots, *more):
            blend("scene.py", out, pictures, *quality, "--shots", *shots, *more)

        shoot(SHOTS)
        shoot(["wall_boy", "wall_close"], "--state", "handprints", "--prefix", "handprints_")
        shoot(["street_gold", "hut_gold"], "--black", "--empty", "--prefix", "black_")
        shoot(["street_noon"], "--wet", "--empty", "--prefix", "wet_")
        for level in range(4):
            shoot(["street_noon"], "--level", f"home_lod{level}", "--empty", "--prefix", f"lod{level}_")
    if "engine" not in options.skip and options.render_model:
        blocks, packed = os.path.join(out, "home_lod0.bc7.glb"), os.path.join(out, "home_lod0.pack.glb")
        run([sys.executable, os.path.join(HERE, "gpu_textures.py"), os.path.join(out, "home_lod0.glb"), blocks])
        # -vtf: the strips repeat along a whole house, too far for 12-bit texture coordinates.
        run(["npx", "--yes", "gltfpack@1.3.0", "-i", blocks, "-o", packed, "-c", "-kn", "-km", "-vtf"])
        for name, view in ENGINE.items():
            run(
                [
                    options.render_model,
                    packed,
                    os.path.join(pictures, f"engine_{name}.png"),
                    "--size",
                    "1600x900",
                    *view,
                ]
            )

    sheet = ["magick", "-font", options.font, "-pointsize", "26", "-background", "#1d1a18", "-fill", "#e4d8be"]
    for row in SHEET:
        sheet.append("(")
        for picture, caption in row:
            path = os.path.join(pictures, picture + ".png")
            if not os.path.exists(path):
                sys.exit(f"No picture {path}: run without --skip, and give --render-model for the engine views.")
            sheet += ["(", path, "-resize", "1200x675^", "-gravity", "center", "-extent", "1200x675"]
            sheet += ["-gravity", "north", "-splice", "0x46", "-annotate", "+0+9", caption]
            sheet += ["-bordercolor", "#1d1a18", "-border", "4", ")"]
        sheet += ["+append", ")"]
    print("$ magick ... home-sheet.png")
    subprocess.run([*sheet, "-append", os.path.join(out, "home-sheet.png")], check=True, timeout=300)


if __name__ == "__main__":
    main()
