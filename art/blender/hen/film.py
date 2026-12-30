"""Sample the game renderer at two distances and encode one silent contact reel."""

import argparse
import json
import subprocess
import sys
from math import cos, radians, sin
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from place.sheets import label, magick
from steps import FRAMES, approach, travel

# Show more than one repeat to make the stride boundary visible.
REPEATS = {"walk": 2, "run": 3}
STILLS = {"look": 0, "peck": 12, "walk": 6, "run": 4, "flap_up": 24, "settle": 18}


def frame(look, placement, perches, clip, tick):
    phase = tick % FRAMES[clip]
    figures = []
    on_roof = clip in ("flap_up", "settle")
    origin_x, origin_y = placement["origin_xy"]
    for index, coat in enumerate(("brown", "grey")):
        if on_roof:
            x, h, south = placement["anchors"]["roof_edge"]
            dx, dy, dz = perches[index]
            east, rise, turn = approach(tick) if clip == "flap_up" else (0, 0, 90)
            x, h, south = x + dx + east, h + dz + rise, south - dy
        else:
            turn = -10
            advance = 0.71 * (index - 0.5) + travel(clip, tick) / 1000
            x = -10.8 + cos(radians(turn)) * advance
            south = 3.7 - sin(radians(turn)) * advance
            h = look["figures"][0]["offset"][1]
        figures.append(
            {
                "at": "walls",
                "model": f"../{coat}_hen.bc7.glb",
                "turn_degrees": turn,
                "offset": [origin_x + x, h, south - origin_y],
                "hold": {"clip": clip, "seconds": phase / 30},
            }
        )
    target = [sum(pair) / 2 for pair in zip(*(f["offset"] for f in figures), strict=True)]
    target[0] -= origin_x
    target[1] += 0.23
    target[2] += origin_y
    cameras = {}
    for name, distance in (("near", 1.5), ("yard", 6)):
        tilt = radians(2 if on_roof else 7)
        angle = radians(108 if on_roof else -10)
        eye = [
            target[0] + distance * cos(tilt) * sin(angle),
            target[1] + distance * sin(tilt),
            target[2] + distance * cos(tilt) * cos(angle),
        ]
        cameras[name] = {"eye": eye, "target": target, "fov_degrees": 40.167}
    return {**look, "figures": figures, "cameras": cameras}


def draw(engine, folder, scene, clip, index):
    (folder / "look.json").write_text(json.dumps(scene, indent=2) + "\n")
    with (folder / "engine.log").open("w") as log:
        subprocess.run(
            [engine, "sheet", folder, "--local-exposure", "on", "--size", "1000x640", "--out", folder],
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=120,
            check=True,
        )
    # Trim the stock captions and retain native pixels at both distances.
    path = folder / f"engine_{index:03d}.png"
    title = clip.upper().replace("_", " ")
    magick(
        "(",
        folder / "engine_near.png",
        "-gravity",
        "center",
        "-crop",
        "1000x576+0+0",
        "+repage",
        ")",
        "(",
        folder / "engine_yard.png",
        "-gravity",
        "center",
        "-crop",
        "600x576+0+0",
        "+repage",
        ")",
        "+append",
        "+repage",
        "-gravity",
        "NorthWest",
        "-font",
        "DejaVu-Sans",
        "-pointsize",
        "16",
        "-fill",
        "#fff6dc",
        "-undercolor",
        "#121712de",
        "-annotate",
        "+10+10",
        f"  ENGINE   /   {title}   /   1.5 m  ",
        "-annotate",
        "+1010+10",
        f"  ENGINE   /   {title}   /   6 m  ",
        path,
    )
    return path


def main(engine, folder, stills):
    look = json.loads((folder / "look/look.json").read_text())
    dest = folder / ("stills" if stills else "film")
    dest.mkdir(exist_ok=True)
    placement = json.loads((dest / look["placement"]).read_text())
    perches = json.loads((folder / "perches.json").read_text())
    still = folder / "portrait"
    still.mkdir(exist_ok=True)
    pair = frame(look, placement, perches, "look", 0)
    (still / "look.json").write_text(json.dumps(pair, indent=2) + "\n")
    close = folder / "engine_pair.png"
    with (still / "engine.log").open("w") as log:
        subprocess.run(
            [
                engine,
                "shot",
                still,
                "--camera",
                "near",
                "--local-exposure",
                "on",
                "--size",
                "1600x1080",
                "--out",
                close,
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            timeout=120,
            check=True,
        )
    magick(close, "-gravity", "center", "-crop", "1600x780+0+0", "+repage", close)
    label(close, close, "ENGINE   /   HOME   /   1.5 m   /   BROWN AND GREY", 1600)
    sheet = []
    index = 0
    for clip, count in FRAMES.items():
        print(clip, index, flush=True)
        ticks = [STILLS[clip]] if stills else range(0, count * REPEATS.get(clip, 1), 2)
        for tick in ticks:
            scene = frame(look, placement, perches, clip, tick)
            path = draw(engine, dest, scene, clip, index)
            if tick == STILLS[clip]:
                sheet.append(path)
            index += 1
    magick(*sheet, "-append", "+repage", folder / "engine_contacts.png")
    if not stills:
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-y",
                "-threads",
                "2",
                "-framerate",
                "15",
                "-i",
                dest / "engine_%03d.png",
                "-frames:v",
                str(index),
                "-an",
                "-c:v",
                "libx264",
                "-threads",
                "4",
                "-crf",
                "15",
                "-pix_fmt",
                "yuv420p",
                "-movflags",
                "+faststart",
                folder / "engine_hens.mp4",
            ],
            timeout=150,
            check=True,
        )
        print(f"ENGINE | {index} frames at 15 fps | {index / 15:.1f} s | 1600x576")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("engine", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--stills", action="store_true")
    main(**vars(parser.parse_args()))
