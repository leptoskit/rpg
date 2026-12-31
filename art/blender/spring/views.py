"""Build the grey Spring, draw it in our engine from every camera, and lay the pictures out as one sheet.

    blender -b --factory-startup -P art/blender/spring/views.py -- --out <folder> --art <out/art> --bench <rpg-look>

`--art` is the folder that holds the other places' output: the Square's sky, the boy and the shore pack are read
from it. Add `--build` to make the model again, `--views arrive,kneel` to draw only some, `--sheet` for the sheet.
"""

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import grey
import kit
import layout
from place.sheets import label, magick

MODEL = "spring_grey.glb"
SHADE = 16.0
# The sky as the floor of a rainforest has it. Overhead it is leaves with the sun on their far side, and
# gaps: green, with its red and its blue alike. Round the sides it is the dark of the thicket. Measured in
# the drawing, as red to green to blue: its shaded trunk is 1 : 0.97 : 0.65, its wall of leaves 1 : 1.67 : 1.05
# and its water 1 : 1.2 : 0.6. Under a yellower roof than this, every shade here had half the drawing's blue.
UNDER_LEAVES = {"zenith": [0.60, 0.80, 0.62], "horizon": [0.10, 0.20, 0.13], "cloud": [1.0, 0.97, 0.80]}
# Who stands where, for each of the game's cameras. The other views have nobody in them.
STANDS = {"arrive": "stand_arrive", "stone": "stand_stone"}
GAME = ("arrive", "kneel", "stone")
# The sun on the leaves' bank is sixteen times the shade round it, and the engine's usual local exposure holds
# bright parts back by an eighth of a stop: it was fitted to open ground. This is the Spring's own. Its bright
# half is the engine thread's: where the surroundings are a stop over middle grey and more they are held back,
# by up to a stop and a half, so he can kneel at the leaves in the sun with the place's one exposure.
# Its dark half lifts shade half as far as the usual curve does. Measured in the drawing's camera against the
# drawing, with no lift the wall of leaves is 0.74 of the drawing's, the shaded path 0.68 and the shaded trunk
# 0.40. With the usual lift they are 2.2, 1.2 and 0.93, and the place has lost its dark. With half: 1.3, 0.91
# and 0.61.
LIFT = {
    "curve": [[-2.75, 0.75], [-1, 0.22], [-0.6, 0], [1, 0], [2.5, -1.2], [4, -1.5]],
    "limits": [-1.5, 1.5],
}


def captions(stage, kneeling):
    return {
        "target": f"ENGINE  /  {stage}  /  the drawing's camera",
        "arrive": f"ENGINE  /  {stage}  /  game camera: he arrives at the end of the path",
        "kneel": f"ENGINE  /  {stage}  /  game camera: on his knees at the shy leaves ({kneeling})",
        "stone": f"ENGINE  /  {stage}  /  game camera: on the third stone",
    }


# Clear spring water over pebbles, where the engine's own water is a silty creek. A hand deep it hides
# nothing. In the pool, a stride deep, it has gone green and the pebbles are dim.
CLEAR = {
    "absorption": [0.95, 0.38, 0.75],
    "scatter": [0.010, 0.034, 0.016],
    "bed_tint": [0.9, 0.9, 0.86],
    "sky_tint": [0.9, 0.9, 0.9],
    "scum": [0.2, 0.2, 0.18],
}


def game(point):
    """Blender's axes to glTF's."""
    x, y, z = (float(v) for v in point)
    return [x, z, -y]


def table(art):
    return json.loads((art / "quest-things/shore-01/desktop/shore_things.json").read_text())["stepping_stones"][
        "stones"
    ]


def export(path):
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_tangents=False,
        export_animations=False,
        export_vertex_color="NAME",
        export_vertex_color_name="tint",
        export_all_vertex_colors=False,
        export_extras=True,
    )


def config(art, stones, ev, model=MODEL, bed="spring_ground"):
    """The Square's noon sky and sun, with the sun moved to the quest's afternoon."""
    square = json.loads((art / "square-real/shared/look.json").read_text())
    look = {key: square[key] for key in ("sky", "sun", "look", "view_transform")}
    look["sun"].update(direction_to_sun=game(layout.to_sun()), elevation_degrees=layout.SUN_HEIGHT)
    # The engine lights the ground under a roof as if it were in the open. Until it shades the sky's light, the
    # sky here stands in for the roof: it is turned down to what gets through the crowns, four stops under the
    # sun, and it has the colour of light that has come through leaves and off them.
    look["sun"]["sun_to_sky_ratio"] = SHADE
    look["sky"]["draw"].update(UNDER_LEAVES)
    # The light that comes up from the ground is the Square's sunlit red earth. Here the floor is brown
    # litter, in shade.
    look["sky"]["draw"]["ground"] = [0.22 / SHADE, 0.17 / SHADE, 0.13 / SHADE]
    look["stand_in"] = (
        "sun.sun_to_sky_ratio and sky.draw's zenith, horizon, cloud and ground are a roof of leaves, not a sky. "
        "Remove when light probes are on."
    )
    look.update(model=model, exposure_ev=ev, local_exposure=LIFT)
    look["cameras"] = {
        name: {"eye": game(view["eye"]), "target": game(view["target"]), "fov_degrees": view["fov_degrees"]}
        for name, view in layout.cameras(stones).items()
    }
    look["water"] = {
        "height": layout.WATER,
        "outline_xz": [[-8, 5], [14, 5], [14, -15], [-8, -15]],
        "draw": {
            "bed": bed,
            "centre": [0.5, -6.5],
            "span": 18,
            # It rises in the pool and runs out to the right, slowly.
            "current": [0.04, 0.03],
            "wind": [0.12, 0.05],
            "swell": 0.0,
            "optics": CLEAR,
            "seconds": 4,
        },
    }
    return look


def shoot(out, art, bench, look, views, size, things=()):
    """Draw each view. `things` are other models that stand in the place in every one of them."""
    boy = art / "people-skin/boy/boy_L0.glb"
    for name in views:
        hold = {"clip": "Stand", "seconds": 0.5}
        look["figures"] = [*things]
        if name in STANDS:
            look["figures"].append({"model": str(boy), "at": STANDS[name], "hold": hold})
        (out / "look.json").write_text(json.dumps(look, indent=2) + "\n")
        picture = out / f"engine_{name}.png"
        subprocess.run(
            [str(bench), "shot", str(out), "--camera", name, "--size", size, "--plain", "--out", str(picture)],
            check=True,
            timeout=240,
        )
        print("SHOT", picture, flush=True)


def plan(out, stones, scale=44):
    """The layout from above, drawn from the same numbers the model is built from. North is where the map has it."""
    low, high = np.array([-16.0, -9.0]), np.array([9.0, 18.0])
    wide, tall = ((high - low) * scale).astype(int)
    gx, gy = np.meshgrid(np.linspace(low[0], high[0], wide), np.linspace(high[1], low[1], tall))
    xy = np.column_stack([gx.ravel(), gy.ravel()])
    pool, shallows = layout.wet(xy[:, 0], xy[:, 1])
    under = np.maximum(pool, shallows)
    shade = np.where(grey.outside(xy) > 0, 0.16, 0.36)
    shade = np.where(layout.to_line(xy, layout.PATH) < 0.55, 0.52, shade)
    shade = np.where(under > 0, 0.62 + 0.2 * (pool > 0) * kit.smoothstep(0, 2.3, pool), shade)
    blue = np.where(under > 0, shade + 0.14, shade)
    pixels = (np.column_stack([shade, shade, blue]).clip(0, 1) * 255).astype(np.uint8)
    raw = out / "plan.ppm"
    raw.write_bytes(b"P6 %d %d 255\n" % (wide, tall) + pixels.tobytes())

    def at(point):
        x, y = (np.asarray(point, float)[:2] - [low[0], high[1]]) * [scale, -scale]
        return f"{x:.0f},{y:.0f}"

    def ring(point, radius, colour, name=None, fill="none", shift=(0, 0)):
        x, y = (float(v) for v in at(point).split(","))
        draw.extend(["-fill", fill, "-stroke", colour, "-draw", f"circle {x},{y} {x + radius * scale},{y}"])
        if name:
            where = f"{x + radius * scale + 5 + shift[0]},{y + 5 + shift[1]}"
            draw.extend(["-fill", colour, "-stroke", "none", "-draw", f"text {where} '{name}'"])

    draw = ["-font", "DejaVu-Sans", "-pointsize", "17", "-strokewidth", "2"]
    spots = layout.MAP.spots
    ring(layout.POOL, layout.MAP.too_deep, "#9fd0ff", "too deep to wade (circle from the map)")
    ring(layout.SILK_COTTON, layout.SILK_COTTON_RADIUS, "#ffd9a0", "silk-cotton", "#5a4630")
    for heading, reach in layout.ROOTS:
        a = math.radians(heading)
        tip = np.array(layout.SILK_COTTON) + np.array([math.sin(a), math.cos(a)]) * (layout.SILK_COTTON_RADIUS + reach)
        draw.extend(["-stroke", "#ffd9a0", "-draw", f"line {at(layout.SILK_COTTON)} {at(tip)}"])
    for x, y, *_ in layout.PALMS:
        ring((x, y), 0.25, "#c8f0a0", "palm")
    for x, y, radius, *_ in layout.TRUNKS:
        ring((x, y), radius, "#ffd9a0", fill="#5a4630")
    for x, y, _ in layout.SAPLINGS:
        ring((x, y), 0.06, "#c8f0a0")
    for i in range(len(stones)):
        ring(layout.stone(i, stones), 0.27, "#ffffff", "stepping stones" if i == 0 else None, "#d8d8d8")
    for i, leaf in enumerate(layout.MAP.leaves):
        ring(leaf, 0.12, "#f4ff7a", "shy leaves" if i == 3 else None, "#f4ff7a", (-112, -6))
    for i, ((spot, half), (hole, _)) in enumerate(zip(layout.flecks(), layout.gaps(), strict=True)):
        ring(spot, max(half), "#ffe066", None if i else "sun on the ground", shift=(-60, -108))
        ring(hole, max(half), "#ffb000", None if i else "gap in the crowns", shift=(-178, 0))
    for key in ("spring_edge", "fern_bank", "through_the_leaves", "far_bank", "pool_edge"):
        shift = {"through_the_leaves": (0, -22), "fern_bank": (112, 52)}.get(key, (0, 0))
        ring(spots[key], max(layout.MAP.reach[key], 0.1), "#ff8fb0", key, shift=shift)
    ring(layout.MAP.things["fallen_leaf"], 0.08, "#ffffff", "fallen leaf")
    voyage = " ".join(at(p) for p in layout.MAP.voyage)
    draw.extend(["-fill", "none", "-stroke", "#ffffff", "-draw", f"polyline {voyage}"])
    views = layout.cameras(stones)
    for name in ("target", "arrive", "kneel", "stone", "turn_000"):
        eye, aim = views[name]["eye"], views[name]["target"]
        way = (aim - eye)[:2] / np.linalg.norm((aim - eye)[:2])
        half = math.atan(math.tan(math.radians(views[name]["fov_degrees"]) / 2) * 16 / 9)
        for turn in (-half, half) if name != "turn_000" else ():
            c, s = math.cos(turn), math.sin(turn)
            far = eye[:2] + np.array([way[0] * c - way[1] * s, way[0] * s + way[1] * c]) * 3.0
            draw.extend(["-stroke", "#7ee0ff", "-draw", f"line {at(eye)} {at(far)}"])
        shift = (4, -34) if name == "turn_000" else (0, 0)
        ring(eye, 0.1, "#7ee0ff", "camera: " + name.replace("turn_000", "the full turn"), "#7ee0ff", shift)
    north = np.array([-4.0, -7.6])
    tip = north + layout.MAP.local(layout.MAP.origin + [0, 2.5])
    draw.extend(["-stroke", "#ffffff", "-draw", f"line {at(north)} {at(tip)}"])
    draw.extend(["-fill", "#ffffff", "-stroke", "none", "-draw", f"text {at(tip + [0.15, 0.1])} 'north'"])
    rule = np.array([-15.0, -8.2])
    draw.extend(["-stroke", "#ffffff", "-draw", f"line {at(rule)} {at(rule + [5, 0])}"])
    draw.extend(["-fill", "#ffffff", "-stroke", "none", "-draw", f"text {at(rule + [0, 0.5])} '5 m'"])
    magick(raw, *draw, out / "plan.png")
    raw.unlink()
    return out / "plan.png"


def sheet(out, art, stones, stage="GREY MODEL", kneeling="a grey stand-in, 0.8 m", file="engine_spring_grey_sheet.jpg"):
    """The drawing beside its camera, then the game's three cameras, the full turn, and the plan."""
    width = 1280
    parts = out / "sheet"
    parts.mkdir(exist_ok=True)
    label(
        art / "targets/target_06-spring.png",
        parts / "target.png",
        "TARGET  /  06 SPRING  (a drawing, not the game)",
        width * 3 // 2,
    )
    names = captions(stage, kneeling)
    label(out / "engine_target.png", parts / "a.png", names["target"], width * 3 // 2)
    magick(parts / "target.png", parts / "a.png", "+append", parts / "row_1.png")
    for name in GAME:
        label(out / f"engine_{name}.png", parts / f"{name}.png", names[name], width)
    magick(*(parts / f"{name}.png" for name in GAME), "+append", parts / "row_2.png")
    turns = [name for name in layout.cameras(stones) if name.startswith("turn_")]
    for name in turns:
        degrees = int(name[-3:])
        caption = f"ENGINE  /  {stage}  /  full turn at the leaves: {degrees} degrees right of the way he came"
        label(out / f"engine_{name}.png", parts / f"{name}.png", caption, width)
    magick(*(parts / f"{name}.png" for name in turns[:3]), "+append", parts / "row_3.png")
    magick(*(parts / f"{name}.png" for name in turns[3:]), "+append", parts / "row_4.png")
    label(plan(out, stones), parts / "plan.png", "PLAN  /  drawn from the map's own points", 1100)
    magick(
        *(parts / f"row_{i}.png" for i in range(1, 5)),
        parts / "plan.png",
        "-background",
        "#121712",
        "-gravity",
        "Center",
        "-append",
        "-quality",
        "90",
        out / file,
    )
    shutil.rmtree(parts)
    print("SHEET", out / file, flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--art", type=Path, required=True)
    parser.add_argument("--bench", type=Path)
    parser.add_argument("--build", action="store_true")
    parser.add_argument("--views", default="")
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--ev", type=float, default=-0.5)
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--sheet", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.out.mkdir(parents=True, exist_ok=True)
    stones = table(args.art)
    if args.build:
        kit.reset()
        grey.build(stones)
        export(args.out / MODEL)
        shutil.copyfile(args.art / "square-real/shared/cycles_sky.exr", args.out / "cycles_sky.exr")
        print("TRIANGLES", grey.triangles(), sum(grey.triangles().values()), flush=True)
    views = [name for name in args.views.split(",") if name]
    if views:
        every = list(layout.cameras(stones))
        shoot(
            args.out,
            args.art,
            args.bench,
            config(args.art, stones, args.ev),
            every if views == ["all"] else views,
            args.size,
        )
    if args.plan:
        print("PLAN", plan(args.out, stones), flush=True)
    if args.sheet:
        sheet(args.out, args.art, stones)


if __name__ == "__main__":
    main()
