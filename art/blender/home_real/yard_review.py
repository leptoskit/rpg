"""Six views at each stop, the goat cameras and the broom marks at game size."""

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "landing_real")]
import track
from place.sheets import label, magick
from survey import gltf

STOPS = [
    ("path", 60.4, 109.8),
    ("fire", 64.6, 108.3),
    ("yard", 63.7, 112.6),
    ("door", 66.07, 112.54),
    ("paint", 65.12, 117.3),
    ("tree", 64.7, 121),
]
UP = [(60.2, 113.95, 1.15), (63.18, 116.6, 1.15), (65.05, 119.3, 1.15)]
FOV = 40.167


def camera(eye, target):
    return {"eye": gltf(eye), "target": gltf(target), "fov_degrees": FOV}


def walk():
    cameras = {}
    for row, (name, x, y) in enumerate(STOPS):
        z = 1.30 if name == "door" else 1.15
        for i in range(6):
            a = math.radians(60 * i)
            cameras[f"{6 * row + i + 1:02}_{name}_{60 * i}"] = camera(
                [x, y, z], [x + math.cos(a), y + math.sin(a), z - 0.07]
            )
    for i, eye in enumerate(UP):
        cameras[f"{37 + i}_up"] = camera(eye, [69, 117.6, 5.9])
    cameras["40_ridge"] = camera([69, 117.6, 6.36], [69, 121, 5.94])
    return cameras


def game():
    # Landing-local east, up, south to village metres.
    def village(x, y, z):
        return [*(track.ROTATION @ [x, -z] + track.ORIGIN), y - 1.30]

    eye = [2.750656, 2.471036, 21.163486]
    forward = [0.350859, -0.069943, 0.933812]
    return {"sweep": camera(village(*eye), village(*(a + b for a, b in zip(eye, forward, strict=True))))}


def draw(args):
    name = args.action
    folder = args.work / name
    folder.mkdir(exist_ok=True)
    home = args.home / "shared"
    look = json.loads((home / "look.json").read_text())

    def path(file):
        return os.path.relpath(file, folder)

    look["model"] = path(home / "home_lod0.glb")
    look["terrain"] = path(home / "ground.json")
    look["placement"] = path(home / "placement.json")
    look["sky"]["file"] = path(home / look["sky"]["file"])
    if name == "goat":
        goat = json.loads((args.goat / "roof/look.json").read_text())
        doe = goat["figures"][0]
        doe["model"] = path((args.goat / "roof" / doe["model"]).resolve())
        look["cameras"] = goat["cameras"]
        look["figures"] = [doe]
        size = "790x516"
    else:
        approach = json.loads((args.review / "look.json").read_text())["figures"][0]
        approach["model"] = path(args.review / approach["model"])
        look["figures"] = [approach]
        if name == "walk":
            look["cameras"] = walk()
            size = "512x288"
        else:
            look["cameras"] = game()
            size = "1920x1080"
    (folder / "look.json").write_text(json.dumps(look, indent=2) + "\n")
    subprocess.run(
        [
            args.engine,
            "sheet",
            folder,
            "--size",
            size,
            "--local-exposure",
            "off" if name == "goat" else "on",
            "--out",
            folder,
        ],
        timeout=850,
        check=True,
    )


# Observations from the Home 02 walk. Keep the frame numbers with the views.
FAULTS = [
    "32–33   The camera cuts through the leaves beside the tree.",
    "01, 19   The open door shows an empty room and a bright floor.",
    "03, 21, 28   The same few saplings repeat across the bare bank.",
    "07, 18   The pot and stones lack shadows where they touch.",
    "37–40   The palm rows still look too even near the ridge.",
]


def sheet(args, faults):
    """The contact sheet keeps each original pixel, including camera labels."""
    folder = args.work / "walk"
    frames = [folder / f"engine_{name}.png" for name in walk()]
    rows = []
    for start in range(0, 40, 6):
        row = folder / f"engine_row_{start + 1:02}.png"
        tiles = frames[start : start + 6]
        if start == 36:
            key = folder / "engine_notes.png"
            magick(
                "-size",
                "1024x288",
                "xc:#151918",
                "-fill",
                "#f8f5e9",
                "-font",
                "DejaVu-Sans",
                "-pointsize",
                "23",
                "-gravity",
                "NorthWest",
                "-interline-spacing",
                "10",
                "-annotate",
                "+26+20",
                "ENGINE    /    HOME    •    faults in order of severity\\n"
                + "\\n".join(f"{i}.   {note}" for i, note in enumerate(faults, 1)),
                key,
            )
            tiles.append(key)
        magick(*tiles, "+append", row)
        rows.append(row)
    magick(*rows, "-append", args.work / "engine_around.png")

    if args.action == "around":
        return

    panels = []
    for source, title in [(args.goat / "roof", "BEFORE"), (args.work / "goat", "HOME 02")]:
        row = args.work / f"engine_{title.lower().replace(' ', '_')}.png"
        magick(
            source / "engine_yard.png",
            source / "engine_roof.png",
            "+append",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "20",
            "-fill",
            "#fff6dc",
            "-undercolor",
            "#121712de",
            "-gravity",
            "NorthEast",
            "-annotate",
            "+10+10",
            f"  {title}  ",
            row,
        )
        panels.append(row)
    detail = args.work / "target_roof.png"
    magick(args.work / "target_hens.png", "-crop", "1672x451+0+490", "+repage", detail)
    label(detail, detail, "TARGET", 1672)
    magick(
        detail,
        *panels,
        "-background",
        "#151918",
        "-gravity",
        "Center",
        "-append",
        args.work / "engine_roof_comparison.png",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["walk", "goat", "game", "sheet", "around"])
    for name in ("home", "review", "goat", "work", "engine"):
        p.add_argument(name, type=Path)
    p.add_argument("--fault", action="append", help="A note for the last two spaces in the walk sheet")
    args = p.parse_args()
    if args.action == "sheet":
        sheet(args, FAULTS)
    elif args.action == "around":
        if not args.fault or len(args.fault) > 5:
            p.error("Supply one to five --fault notes for the walk")
        sheet(args, args.fault)
    else:
        draw(args)
