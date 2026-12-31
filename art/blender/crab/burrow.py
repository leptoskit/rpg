"""The crab's hole: a low heap of dug mud with a dark mouth in it, to stand on ground that is not cut.

There are four of them, each at two levels. The mud is the Landing's own silt, cut from its scan at the size it has
on the ground, so a heap lies on that ground as more of the same. What was dug is drier and paler, and it is thrown
to one side in a fan with the balls of sand the crab carried out. The mouth is a shallow dish that is painted
black and takes no light from the sky: the floor of it is 2 mm above the ground, and the crab goes down through it.
"""

import argparse
import json
import sys
from dataclasses import dataclass
from math import radians
from pathlib import Path
from types import SimpleNamespace

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "quest_things"), str(HERE.parents[1])]
import gpu_textures
import kit
from place.geometry import Batch
from place.sheets import label, magick

LANDING = "landing-real/terms-11"
# The scan covers two metres. The heap wears this much of it, in metres, from this corner of it in pixels.
TILE, WINDOW, CORNER = 2.0, 0.25, (1408, 2176)
# The middle of what it wears is this far towards the fan.
AHEAD = 0.03
FLOOR, SKIRT = 0.002, 0.0045
# Dug mud is as dull as the Landing's dry clay, which `ground.json` gives. Nothing shines in the mouth.
SPECULAR = 0.034
LIP = 0.004
# The scan's relief is this strong on the ground. The heap's maps are made to the same strength.
RELIEF = 0.45
# In the maps, the mouth is black as far out as the first, and is as the rest of the heap from the second.
BLACK = (0.022, 0.0255)
# How many times the heap is cut round and where it is cut outwards, and the most triangles each level may have.
NEAR = (48, (0.08, 0.17, 0.27, 0.38, 0.49, 0.60, 0.72, 0.84, 1.0), 3000)
FAR = (12, (0.30, 0.65, 1.0), 150)


@dataclass(frozen=True)
class Burrow:
    """One hole: half its mouth, which way its fan lies in degrees, how far the fan goes and how wide it spreads in
    degrees, how high the heap and the rim are, and how many balls of sand lie about it."""

    name: str
    mouth: float
    turn: float
    reach: float
    spread: float
    heap: float
    rim: float
    balls: int
    seed: int


BURROWS = (
    Burrow("crab_burrow_a", 0.0275, 0, 0.085, 38, 0.0065, 0.0060, 70, 1),
    Burrow("crab_burrow_b", 0.0290, -30, 0.075, 50, 0.0055, 0.0065, 84, 2),
    Burrow("crab_burrow_c", 0.0260, 25, 0.055, 34, 0.0050, 0.0055, 44, 3),
    Burrow("crab_burrow_d", 0.0280, 10, 0.090, 60, 0.0070, 0.0070, 80, 4),
)


def over(grain, x, y, *how):
    """A noise of the kit's, over places of any shape."""
    at = np.stack(np.broadcast_arrays(x, y, 0.0), -1).astype(float)
    return grain(at.reshape(-1, 3), *how).reshape(at.shape[:-1])


def _off(spec, theta):
    """How far round from the middle of the fan, in radians."""
    return (theta - radians(spec.turn) + np.pi) % (2 * np.pi) - np.pi


def edge(spec, theta):
    """Where the heap ends and goes under the ground."""
    ragged = over(kit.noise, np.cos(theta), np.sin(theta), 2.2, spec.seed)
    fan = np.exp(-((_off(spec, theta) / radians(1.25 * spec.spread)) ** 2))
    return spec.mouth + 0.034 + spec.reach * fan + 0.007 * ragged


def crest(spec, theta):
    """How high the rim stands: highest where the fan begins."""
    return spec.rim * (0.56 + 0.62 * np.exp(-((_off(spec, theta) / radians(75)) ** 2)))


def dug(spec, r, theta):
    """How much dug mud lies at a place outside the mouth, in metres, before the heap's edge thins it."""
    x, y = r * np.sin(theta), r * np.cos(theta)
    lumps = 1 + 0.9 * over(kit.fbm, x, y, 60, 3, spec.seed + 10) + 0.5 * over(kit.fbm, x, y, 170, 2, spec.seed + 11)
    wide = 0.011 + 0.008 * np.exp(-((_off(spec, theta) / radians(75)) ** 2))
    collar = crest(spec, theta) * np.exp(-(((r - spec.mouth - LIP) / wide) ** 2))
    middle = spec.mouth + 0.022 + 0.45 * spec.reach
    fan = spec.heap * np.exp(-(((r - middle) / (0.30 * spec.reach + 0.014)) ** 2))
    fan = fan * np.exp(-((_off(spec, theta) / radians(spec.spread)) ** 2))
    # It was thrown out in a few throws, which lie as rays.
    rays = 0.75 + 0.25 * np.cos(5 * _off(spec, theta) + spec.seed) * kit.smoothstep(spec.mouth, middle, r)
    # Rough at the size of a clod, so that where it meets the ground its edge is ragged.
    rough = (
        0.0013 * over(kit.fbm, x, y, 210, 2, spec.seed + 12) * kit.smoothstep(spec.mouth + LIP, spec.mouth + 0.012, r)
    )
    return collar * np.clip(0.8 + 0.3 * lumps, 0.5, 1.3) + fan * rays * np.clip(lumps, 0.3, 1.5) + rough


def height(spec, r, theta):
    """The top of the heap, and the dish of the mouth in the middle of it."""
    throat = spec.mouth - 0.004
    top = crest(spec, theta)
    wall = FLOOR + (0.85 * top - FLOOR) * kit.smoothstep(throat, spec.mouth, r) ** 0.6
    lip = top * (0.85 + 0.15 * np.sin(0.5 * np.pi * np.clip((r - spec.mouth) / LIP, 0, 1)))
    out = edge(spec, theta)
    # It thins outwards until it is under the ground, so that it ends where the ground meets it and not at an edge.
    sunk = SKIRT * np.clip((r - spec.mouth - LIP) / (out - spec.mouth - LIP), 0, 1) ** 1.5
    return np.where(r < spec.mouth, wall, np.where(r < spec.mouth + LIP, lip, dug(spec, r, theta) - sunk))


def tint(spec, r, theta, wet):
    """Wet as the ground at its edge, paler where more was dug, and dark down the mouth."""
    much = kit.smoothstep(0.0008, 0.0050, dug(spec, r, theta))
    dry = (1 + 0.4 * much) * (0.94 + 0.12 * over(kit.fbm, r * np.sin(theta), r * np.cos(theta), 35, 3, spec.seed + 20))
    steps = [0, spec.mouth - 0.004, spec.mouth - 0.0016, spec.mouth, spec.mouth + LIP]
    dark = np.interp(r, steps, [0.012, 0.03, 0.22, 0.7, 1])
    return np.clip(np.asarray(wet) * (dry * dark)[..., None], 0, 1)


def place(x, y):
    """Where a place on the ground is in the piece of the scan that the heap wears."""
    return np.stack([x / WINDOW + 0.5, (y - AHEAD) / WINDOW + 0.5], -1)


def ball():
    """A ball of twenty faces."""
    g = (1 + 5**0.5) / 2
    points = np.array(
        [(-1, g, 0), (1, g, 0), (-1, -g, 0), (1, -g, 0), (0, -1, g), (0, 1, g)]
        + [(0, -1, -g), (0, 1, -g), (g, 0, -1), (g, 0, 1), (-g, 0, -1), (-g, 0, 1)],
        float,
    )
    faces = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2)]
    faces += [(10, 7, 6), (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5)]
    faces += [(2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)]
    return points / np.linalg.norm(points[0]), faces


def balls(spec, sheet, wet):
    """The sand it carried out in its claws and dropped: most of it in the fan, the biggest nearest the mouth."""
    rng = np.random.default_rng(spec.seed)
    points, faces = ball()
    made = 0
    while made < spec.balls:
        if rng.uniform() < 0.62:
            theta = radians(spec.turn) + rng.normal(0, radians(0.8 * spec.spread))
            r = spec.mouth + 0.012 + abs(rng.normal(0.35, 0.3)) * spec.reach
        else:
            # Some have rolled off the heap, and lie on the ground about it.
            theta, r = rng.uniform(0, 2 * np.pi), spec.mouth + rng.uniform(0.010, 0.034)
        if r > float(edge(spec, np.array(theta))) - 0.012:
            continue
        near = 1 - min(1.0, (r - spec.mouth) / (0.03 + spec.reach))
        size = rng.uniform(0.0011, 0.0022) + 0.0016 * near * rng.uniform(0, 1) ** 2
        spun = any_turn(rng)
        centre = np.array([r * np.sin(theta), r * np.cos(theta), 0.0])
        centre[2] = max(0.0, float(height(spec, np.array(r), np.array(theta)))) + 0.42 * size
        p = (points * rng.uniform(0.8, 1.15, 3)) @ spun.T * size * [1, 1, 0.86] + centre
        shade = np.asarray(wet) * 1.6 * rng.uniform(0.85, 1.05)
        start = len(sheet.v)
        sheet.v.extend(p)
        sheet.uv.extend(place(p[:, 0], p[:, 1]))
        sheet.c.extend(np.broadcast_to(np.clip(shade, 0, 1), p.shape))
        sheet.f.extend((start + a, start + b, start + c) for a, b, c in faces)
        made += 1


def any_turn(rng):
    """A turn, any turn."""
    q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    return q * np.sign(np.linalg.det(q))


def clods(n, cell, seed, share):
    """Lumps as high as they are round, one to a square of `cell` pixels, in the `share` of the squares that the
    map gives for each place."""
    y, x = np.indices((n, n)).astype(float)
    squares = int(n / cell) + 3
    here = np.random.default_rng(seed).uniform(size=(4, squares, squares))
    high = np.zeros((n, n))
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            ix, iy = np.floor(x / cell).astype(int) + dx, np.floor(y / cell).astype(int) + dy
            left, low, size, there = here[:, iy + 1, ix + 1]
            centre_x, centre_y = (ix + 0.15 + 0.7 * left) * cell, (iy + 0.15 + 0.7 * low) * cell
            wanted = share[np.clip(centre_y, 0, n - 1).astype(int), np.clip(centre_x, 0, n - 1).astype(int)]
            wide = cell * (0.30 + 0.28 * size) * (there < wanted)
            high = np.maximum(
                high, 0.75 * np.sqrt(np.clip(wide**2 - np.hypot(x - centre_x, y - centre_y) ** 2, 0, None))
            )
    return high


def _pixels(image):
    n = image.size[0]
    found = np.empty(n * n * 4, np.float32)
    image.pixels.foreach_get(found)
    return found.reshape(n, n, 4)


def images(landing, out, far):
    """The piece of the scan that the heaps wear, broken into the clods and grains of dug mud, with a black mouth.

    From four metres a quarter of it is enough."""
    name = "burrow_far" if far else "burrow"
    if not (out / f"{name}_orm.png").exists():
        n = round(4096 * WINDOW / TILE)
        cut = ["-crop", "{0}x{0}+{1}+{2}".format(n, *CORNER), "+repage"]
        maps = {}
        for key, file in (("color", "silt_diff.png"), ("normal", "silt_nor_gl.png"), ("orm", "silt_arm.png")):
            magick(landing / file, *cut, out / f"scan_{key}.png")
            maps[key] = _pixels(bpy.data.images.load(str(out / f"scan_{key}.png")))[..., :3].astype(float)
            (out / f"scan_{key}.png").unlink()
        each = WINDOW / n
        y, x = (np.indices((n, n)) + 0.5) * each - WINDOW / 2
        off = np.hypot(x, y + AHEAD)
        open_ = kit.smoothstep(*BLACK, off)
        # Clods a few millimetres across with grains between them, thick at the mouth and few a hand away from it.
        thick = 0.04 + 0.71 * kit.smoothstep(0.062, 0.034, off)
        high = (clods(n, 0.0036 / each, 31, thick) + 0.6 * clods(n, 0.0017 / each, 37, thick)) * each * open_
        slope_y, slope_x = np.gradient(high, each)
        scan = maps["normal"] * 2 - 1
        normal = np.stack([RELIEF * scan[..., 0] - slope_x, RELIEF * scan[..., 1] - slope_y, scan[..., 2]], -1)
        normal /= np.linalg.norm(normal, axis=2, keepdims=True)
        # Dark between the clods where they lie thick, since no light gets in there.
        between = (1 - np.clip(high / 0.0012, 0, 1)) * thick / 0.75
        maps["color"] *= ((1.04 - 0.30 * between) * open_)[..., None]
        maps["normal"] = normal / 2 + 0.5
        maps["orm"][..., 0] *= (1 - 0.45 * between) * open_
        maps["orm"][..., 1] = 1 - (1 - np.clip(maps["orm"][..., 1] + 0.06, 0, 1)) * open_
        for key, rgb in maps.items():
            image = bpy.data.images.new(key, n, n, is_data=key != "color")
            image.pixels.foreach_set(np.dstack([rgb, np.ones((n, n))]).astype(np.float32).ravel())
            image.filepath_raw, image.file_format = str(out / f"{name}_{key}.png"), "PNG"
            image.save()
            if far:
                # Without the date ImageMagick writes into a PNG, so that the same scan gives the same file.
                dateless = ("-define", "png:exclude-chunks=date,time")
                magick(out / f"{name}_{key}.png", "-resize", "25%", *dateless, out / f"{name}_{key}.png")
    return kit.load_maps(name, str(out))


def make(spec, far, maps, wet):
    """One hole at one level, with its middle on the ground at the origin and its fan towards +Y."""
    round_, outward, most = FAR if far else NEAR
    # Round the other way from the way the fan is measured, so that the faces look up.
    theta = np.linspace(2 * np.pi, 0, round_ + 1)[:, None]
    out = edge(spec, theta)
    start = spec.mouth + LIP
    rings = [0 * theta, spec.mouth - 0.004 + 0 * theta, spec.mouth - 0.0016 + 0 * theta, spec.mouth + 0 * theta]
    rings += [start + 0 * theta] + [start + (out - start) * t for t in outward]
    r = np.concatenate(rings[:1] + rings[(2 if far else 1) :], axis=1)
    angle = np.broadcast_to(theta, r.shape)
    x, y = r * np.sin(angle), r * np.cos(angle)
    sheet = Batch(weld=True)
    sheet.grid(np.stack([x, y, height(spec, r, angle)], -1), tint(spec, r, angle, wet), place(x, y))
    if not far:
        balls(spec, sheet, wet)
    mat = kit.pbr_material("crab_burrow_far" if far else "crab_burrow", maps)
    for node in mat.node_tree.nodes:
        if node.type == "VERTEX_COLOR":
            node.layer_name = "tint"
        if node.type == "BSDF_PRINCIPLED":
            node.inputs["Specular IOR Level"].default_value = 0.5 * SPECULAR
    obj = sheet.make(spec.name + ("_far" if far else ""), mat)
    count = kit.triangles(obj)
    if count > most:
        raise ValueError(f"{obj.name} has {count} triangles, and may have {most}")
    return obj, count


def export(obj, path):
    for other in bpy.data.objects:
        other.select_set(other == obj)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        use_selection=True,
        export_tangents=True,
        export_animations=False,
        export_vertex_color="NAME",
        export_vertex_color_name="tint",
        export_all_vertex_colors=False,
    )
    doc, _ = gpu_textures.read(path)
    draws = sum(len(mesh["primitives"]) for mesh in doc["meshes"])
    if draws != 1:
        raise ValueError(f"{path.name} is drawn {draws} times")


def build(landing, out):
    """Every hole at both levels, and what the game has to know about each."""
    wet = json.loads((landing / "ground.json").read_text())["wet_colour"]
    found = {}
    for spec in BURROWS:
        levels = {}
        for far in (False, True):
            bpy.ops.wm.read_factory_settings(use_empty=True)
            obj, count = make(spec, far, images(landing, out, far), wet)
            export(obj, out / f"{obj.name}.glb")
            levels[obj.name] = {"triangles": count, "draws": 1, "bytes": (out / f"{obj.name}.glb").stat().st_size}
            print("BURROW", obj.name, json.dumps(levels[obj.name]), flush=True)
        theta = np.linspace(0, 2 * np.pi, 73)
        found[spec.name] = {
            "levels": levels,
            "mouth_wide_m": round(2 * spec.mouth, 4),
            "fan_degrees_from_minus_z_towards_plus_x": spec.turn,
            "reaches_m": round(float(edge(spec, theta).max()), 3),
            "rim_m": [round(float(crest(spec, theta).min()), 4), round(float(crest(spec, theta).max()), 4)],
            "floor_m": FLOOR,
        }
    (out / "burrows.json").write_text(json.dumps(found, indent=2) + "\n")


def sheet(art, out, args):
    """Each hole in Cycles and in the engine, on the Landing's silt, from a crouch."""
    import body
    import look

    landing = art / LANDING
    wet = json.loads((landing / "ground.json").read_text())["wet_colour"]
    rows = []
    for spec in BURROWS:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.world = bpy.data.worlds.new("World")
        make(spec, False, images(landing, out, False), wet)
        # The crab beside it, where `emerge_left` leaves it, for the size of the thing.
        crab, _ = body.build(*body.worn(out))
        crab.location = (0.075, 0, 0)
        look.VIEWS[spec.name] = (28, 27, (2.5, -1.0, 0.0), 30.0)
        options = SimpleNamespace(clay=False, quick=args.quick, width=1344, samples=args.samples, bench=args.bench)
        # On the Landing's own mud, which is paler than the mud of the crab's drawing.
        look.shoot(out, landing, spec.name, options, mud=(1, 1, 1))
        panels = []
        for kind in ("engine",) if args.quick else ("cycles", "engine"):
            panels.append(out / spec.name / f"{kind}_label.png")
            label(out / spec.name / f"{kind}_detail.png", panels[-1], f"{kind.upper()}   /   {spec.name}", 1344)
        rows.append(out / spec.name / "engine_row.png")
        magick(*panels, "+append", rows[-1])
    magick(*rows, "-append", "-quality", "93", out / "engine_burrows.jpg")
    print("BURROW", "engine_burrows.jpg", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--bench", type=Path)
    p.add_argument("--sheet", action="store_true", help="draw each hole in Cycles and in the engine, and stop")
    p.add_argument("--quick", action="store_true", help="skip Cycles")
    p.add_argument("--samples", type=int, default=16)
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art, out = args.art.resolve(), args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.sheet:
        return sheet(art, out, args)
    build(art / LANDING, out)


if __name__ == "__main__":
    main()
