"""The boy's family home, and a second house from the same kit.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/home.py -- OUT_DIR [--textures DIR] [--only home hut kit] \
        [--levels 0 1 2 3] [--rays 48] [--grey]

Needs the textures from surfaces.py and painted_wall.py, unless --grey.
Writes, for each house, one GLB per level with its textures inside, for looking
at, and one with every level and no textures, which is what a game would ship
beside the shared sheets. x is east and y is north; the street door faces south
and the painted wall faces west, over the creek.
"""

import argparse
import json
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import kit
import painted_wall
import village as v
from village import COURT_EAVE, COURT_ROOF, DETAIL, STREET_EAVE, STREET_ROOF, House


class Side:
    """One wall line: where a distance along it is, and which way it faces."""

    def __init__(self, left, turn, length):
        self.left, self.turn, self.length = np.array([*left, 0.0]), turn, length
        a = math.radians(turn)
        self.across = np.array([math.cos(a), math.sin(a), 0.0])
        self.inward = np.array([-math.sin(a), math.cos(a), 0.0])

    def at(self, x, inwards=0.0):
        return self.left + self.across * x + self.inward * inwards


def street_sides(w, d):
    """South, east, north and west walls of a w by d house, seen from outside."""
    x, y = w / 2, d / 2
    return [Side((-x, -y), 0, w), Side((x, -y), 90, d), Side((x, y), 180, w), Side((-x, y), -90, d)]


def court_sides(w, d):
    """The same walls seen from inside the court, going round to the right."""
    x, y = w / 2, d / 2
    return [Side((x, -y), 180, w), Side((-x, -y), 90, d), Side((-x, y), 0, w), Side((x, y), -90, d)]


def corner_origin(w, d, k):
    return np.array([(1, -1), (1, 1), (-1, 1), (-1, -1)][k] + (0,)) * (w / 2 - v.RIDGE_IN, d / 2 - v.RIDGE_IN, 0)


def street_roof(house, w, d):
    """The outer slopes, hips and ridge of any rectangular house."""
    keep = DETAIL[house.level]
    seed = 0
    for k, side in enumerate(street_sides(w, d)):
        x = v.RIDGE_IN
        while x < side.length - v.RIDGE_IN - 0.01:
            part = v.thatch(2.0, house.level, STREET_ROOF, STREET_EAVE, keep["street"], keep["across"], seed)
            house.place(part, side.at(x), side.turn, ring="street")
            if house.level < 2:
                house.place(v.plate(2.0, house.level, STREET_EAVE), side.at(x), side.turn, ring="street")
            x, seed = x + 2.0, seed + 1
        house.place(v.thatch_corner(house.level, seed), corner_origin(w, d, k), side.turn, ring="street")
        if house.level < 2:
            # The plate cuts the corner in two short poles.
            r = v.RIDGE_IN - v.POST_IN
            a, b, c = ((*v.round_corner(r, np.array(t)), 2.20) for t in (0.0, np.pi / 4, np.pi / 2))
            for p, q in ((a, b), (b, c)):
                house.place(v.stick(p, q, 0.062, k, tip=1.0), corner_origin(w, d, k), side.turn)


def street_floor(house, w, d):
    for k, side in enumerate(street_sides(w, d)):
        for x in np.arange(v.RIDGE_IN, side.length - v.RIDGE_IN - 0.01, 2.0):
            house.place(v.platform(2.0, house.level), side.at(x), side.turn, ring="floor")
        house.place(v.platform_corner(house.level), corner_origin(w, d, k), side.turn, ring="floor")


def street_posts(house, w, d, stations):
    """Posts at `stations` metres along each side, and one or two at each corner."""
    if house.level > 2:
        return
    seed = 10
    for k, side in enumerate(street_sides(w, d)):
        for x in stations[k]:
            house.place(v.post(house.level, seed), side.at(x, v.POST_IN), side.turn)
            seed += 1
        x, y = v.round_corner(v.RIDGE_IN - v.POST_IN, np.array(np.pi / 4))
        a = math.radians(side.turn)
        turned = np.array([x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a), 0])
        house.place(v.post(house.level, seed), corner_origin(w, d, k) + turned)
        seed += 1


def ring_sag(w, d, long_sag, short_sag):
    """How far each ridge drops between its corners. No two wings drop alike."""
    a, b = w / 2 - v.RIDGE_IN, d / 2 - v.RIDGE_IN

    def sag(x, y):
        along_x = np.clip(1 - (x / a) ** 2, 0, 1) * (long_sag * (1 + 0.18 * np.sign(y)))
        along_y = np.clip(1 - (y / max(b, 0.5)) ** 2, 0, 1) * (short_sag * (1 - 0.2 * np.sign(x)))
        share = np.clip(((w / 2 - np.abs(x)) - (d / 2 - np.abs(y))) / 1.6 + 0.5, 0, 1)
        return along_x * share + along_y * (1 - share)

    return sag


# Where feet go: in from the street, through the door, across the court, and
# along the west side to the painted wall and the creek.
HOME_PATHS = [
    [(-15.0, -17.0), (-9.0, -12.6), (-4.4, -9.6), (-3.0, -7.4), (-3.0, -2.6), (-1.2, -0.6), (3.0, 1.0)],
    [(-1.2, -0.6), (-2.8, 1.9)],
    [(-9.0, -12.6), (-10.6, -8.0), (-10.4, 0.0), (-14.0, 5.0), (-26.0, 9.0)],
    [(-10.4, 0.0), (-8.8, 0.6)],
    [(-4.4, -9.6), (4.0, -9.4), (24.0, -12.0)],
]

# --- The family home -----------------------------------------------------


def home(level):
    """Four wings round an open court, 16 by 12 m of wall and 18.5 by 14.5 m of roof."""
    w, d, cw, cd = 16.0, 12.0, 9.0, 5.0
    house = House(level, seed=3, sag=ring_sag(w, d, 0.34, 0.22), lean=(0.05, -0.04))
    south, east, north, west = street_sides(w, d)
    keep = DETAIL[level]

    # Walls. The run starts and ends at the painted wall, two metres from each corner.
    ring = "wall"
    house.place(v.wall(1.0, level), west.at(10.0), west.turn, ring)
    house.place(v.street_corner(level), corner_origin(w, d, 3), 270, ring)
    house.place(v.wall(1.0, level), south.at(1), 0, ring)
    house.place(v.wall(2.0, level), south.at(2), 0, ring)
    house.place(v.doorway(level, half=0.58, height=1.86, depth=0.40, frame=0.12), south.at(4), 0, ring)
    for x in (6, 8, 10, 12):
        house.place(v.wall(2.0, level), south.at(x), 0, ring)
    house.place(v.wall(1.0, level), south.at(14), 0, ring)
    for k, side in ((0, east), (1, north)):
        house.place(v.street_corner(level), corner_origin(w, d, k), side.turn - 90, ring)
        for x in np.arange(1, side.length - 1.01, 2.0):
            house.place(v.wall(2.0, level), side.at(x), side.turn, ring)
    house.place(v.street_corner(level), corner_origin(w, d, 2), 180, ring)
    house.place(v.wall(1.0, level), west.at(1.0), west.turn, ring)
    house.place(painted_wall.panel(level), west.at(2.0), west.turn, name="painted_wall")
    house.place(painted_wall.collar(level), west.at(2.0), west.turn)

    # The way in: from the street door straight through to the light.
    x0, x1, y0, y1, top = -3.85, -2.15, -5.7, -2.7, v.FLOOR + 2.15
    f = v.FLOOR
    if level < 3:
        house.place(v.sill(level, 0.58), south.at(4), 0)
        house.place(v.step(level), south.at(5.0, -1.24), 0)
        leaf = v.door_leaf(level, 0.60, 1.88)
        house.place(leaf, south.at(4.40, 0.42), 62, name="door", bent=False)
        for corners, strip, tint in (
            ([(x0, y0, f), (x1, y0, f), (x1, y1, f), (x0, y1, f)], "ground", 0.9),
            ([(x0, y0, f), (x0, y1, f), (x0, y1, top), (x0, y0, top)], "wall", 0.95),
            ([(x1, y1, f), (x1, y0, f), (x1, y0, top), (x1, y1, top)], "wall", 0.95),
            ([(x1, y0, top), (x0, y0, top), (x0, y1, top), (x1, y1, top)], "timber", 1.0),
        ):
            across = 1.7 if strip in ("ground", "timber") else 3.0
            # The ceiling is lit by the court and the street, not from above.
            bend = ((0, -0.8, 0.6), 0.85) if strip == "timber" else None
            house.place(v.slab(corners, strip, across, [0, 0.92], smooth=f"way{strip}{tint}", bend=bend))

    # The court.
    court = court_sides(cw, cd)
    ways = {0: {2: "cloth", 6: None}, 1: {1.5: "mat"}, 2: {2: "mat", 6: "cloth"}, 3: {1.5: "cloth"}}
    for k, side in enumerate(court):
        x = 0.5
        while x < side.length - 0.51:
            here = min((w for w in ways[k] if w >= x - 0.01), default=99)
            if abs(here - x) < 0.01 or (x < here < x + 2.0 and k in (1, 3) and here == x):
                hanging = ways[k][here]
                part = v.doorway(level, hanging=hanging, frame=0.08, half=0.46 + 0.03 * k, height=1.74 + 0.03 * k)
                long = 2.0
            else:
                long = min(2.0, side.length - 0.5 - x, max(here - x, 0.5))
                part = v.wall(long, level)
            house.place(part, side.at(x), side.turn, "court")
            x += long
        house.place(v.court_corner(level), side.at(side.length), side.turn, "court")
        middle, half = side.at(side.length / 2), side.length / 2
        for start in np.arange(-half - 1.5, half + 1.49, 2.0):
            long = min(2.0, half + 1.5 - start)
            part = v.thatch(
                long, level, COURT_ROOF, COURT_EAVE, keep["court"], keep["court_across"], 40 + k * 9 + int(start)
            )
            house.place(part, middle, side.turn, "court", mitre=(half, start))
        if level < 2:
            house.place(v.plate(side.length - 1.5, level, COURT_EAVE), side.at(0.75), side.turn)
        for start in np.arange(-half, half - 0.01, side.length / round(side.length / 2.2)):
            part = v.platform(side.length / round(side.length / 2.2), level, reach=0.62, depth=0.02)
            house.place(part, middle, side.turn, "court", mitre=(half, start))
        if level < 3:
            for n, x in enumerate(np.linspace(0.80, side.length - 0.80, 4 if side.length > 6 else 3)[:-1]):
                house.place(v.post(level, 60 + k * 7 + n, height=2.14), side.at(x, -0.52), side.turn)
    # The court's floor, swept in strips a metre wide.
    if level < 3:
        part, columns = v.Part(), np.linspace(-3.85, 3.85, (9, 3, 2)[level])
        for y in np.linspace(-1.85, 0.925, 4):
            points = np.stack(
                [np.stack([columns, np.full(len(columns), q), np.full(len(columns), 0.02)], 1) for q in (y, y + 0.925)]
            )
            part.grid(points, columns, v.STRIPS["ground"].v([0, 1]), "ground", smooth="court", track="floor")
        house.place(part, ring="open court")
    else:
        house.place(
            v.slab([(-4, -2, 0.02), (4, -2, 0.02), (4, 2, 0.02), (-4, 2, 0.02)], "ground", 8.0, [0, 1], smooth="court")
        )

    house.paths = HOME_PATHS
    house.smoke = [(4.2, 2.1, 2.7, 0.92)]
    if level < 2:
        belongings(house, south, west, court)

    street_roof(house, w, d)
    ridges(house, w, d)
    street_floor(house, w, d)
    street_posts(
        house,
        w,
        d,
        [(2.2, 3.75, 6.3, 8.6, 11.0, 13.6), (2.3, 4.8, 7.1, 9.7), (2.4, 4.9, 7.6, 10.2, 13.5), (2.0, 3.6, 7.75, 9.9)],
    )
    if level < 3:
        house.place(v.bench(4.0, level), south.at(6.7), 0)
        house.place(v.bench(2.0, level), south.at(1.55), 0)
        house.place(v.bench(2.2, level), court[2].at(3.9), 0)
    return house


def belongings(house, south, west, court):
    """What a family has left about. A mesh of its own, so the game can move it."""
    level, floor = house.level, v.FLOOR

    def put(part, at, turn, height=floor, tint=1.0):
        house.place(part, at + (0, 0, height), turn, name="things", tint=tint)

    # Mum's place at the wall: a mat, and a bowl each of white and black.
    put(v.floor_mat(level), west.at(4.3, -0.62), west.turn + 6)
    put(v.bowl(level, "cloth", 1.0), west.at(5.55, -0.22), 0)
    put(v.bowl(level, "timber", 0.5), west.at(5.78, -0.30), 40)
    # By the street door.
    put(v.broom(level), south.at(3.92, -0.42), 0)
    put(v.jar(level, 0.50), south.at(6.28, -0.30), 20)
    # The cooking side of the court.
    put(v.hearth(level), court[2].at(7.75, -1.05), 0, 0.02)
    put(v.jar(level, 0.56, 0.75), court[2].at(8.35, -0.33), 0)
    put(v.jar(level, 0.40, 0.95), court[3].at(1.02, -0.30), 70)
    put(v.firewood(level), court[3].at(3.74, 0.02), court[3].turn)


def ridges(house, w, d):
    if house.level > 2:
        return
    keep = 0
    for k, side in enumerate(street_sides(w, d)):
        if d - 2 * v.RIDGE_IN < 0.1 and k != 0:
            continue
        for x in np.arange(v.RIDGE_IN, side.length - v.RIDGE_IN - 0.01, 2.0):
            house.place(v.ridge(2.0, house.level, keep), side.at(x), side.turn, ring="street")
            keep += 1
    corners = {tuple(np.round(corner_origin(w, d, k), 3)) for k in range(4)}
    for corner in sorted(corners):
        house.place(v.ridge_end(house.level), corner)


# --- The second house ----------------------------------------------------


def hut(level):
    """One room for one person: 8 by 4 m of wall, no court, the same parts."""
    w, d = 8.0, 4.0
    house = House(level, seed=11, sag=ring_sag(w, d, 0.16, 0.0), lean=(0.10, 0.03))
    south, east, north, west = street_sides(w, d)
    ring = "wall"
    house.place(v.wall(1.0, level), south.at(1), 0, ring)
    house.place(v.doorway(level, half=0.50, height=1.80, hanging="cloth", frame=0.10), south.at(2), 0, ring)
    house.place(v.wall(2.0, level), south.at(4), 0, ring)
    house.place(v.wall(1.0, level), south.at(6), 0, ring)
    for k, side in enumerate((east, north, west)):
        house.place(v.street_corner(level), corner_origin(w, d, k), side.turn - 90, ring)
        for x in np.arange(1, side.length - 1.01, 2.0):
            house.place(v.wall(2.0, level), side.at(x), side.turn, ring)
    house.place(v.street_corner(level), corner_origin(w, d, 3), 270, ring)
    street_roof(house, w, d)
    ridges(house, w, d)
    street_floor(house, w, d)
    street_posts(house, w, d, [(1.9, 4.2, 6.3), (2.0,), (2.4, 5.4), (2.0,)])
    if level < 3:
        house.place(v.sill(level), south.at(2), 0)
        house.place(v.step(level, 1.1), south.at(3.0, -1.24), 0)
        house.place(v.bench(2.0, level), south.at(4.6), 0)
    return house


# --- The kit, laid out ---------------------------------------------------


def parts():
    """Every part at full detail, by name, with the space it needs."""
    frame = {"half": 0.58, "height": 1.86, "depth": 0.40, "frame": 0.12}
    return {
        "wall_2m": v.wall(2.0, 0),
        "wall_1m": v.wall(1.0, 0),
        "wall_corner_street": v.street_corner(0),
        "wall_corner_court": v.court_corner(0),
        "doorway_street": v.doorway(0, **frame),
        "doorway_cloth": v.doorway(0, hanging="cloth"),
        "doorway_mat": v.doorway(0, hanging="mat"),
        "door_leaf": v.door_leaf(0),
        "bench_2m": v.bench(2.0, 0),
        "step": v.step(0),
        "threshold": v.sill(0),
        "post_a": v.post(0, 1),
        "post_b": v.post(0, 2),
        "post_c": v.post(0, 3),
        "floor_2m": v.platform(2.0, 0),
        "floor_corner": v.platform_corner(0),
        "roof_street_2m": v.thatch(2.0, 0, STREET_ROOF, STREET_EAVE, 5, 3),
        "roof_street_corner": v.thatch_corner(0),
        "roof_court_2m": v.thatch(2.0, 0, COURT_ROOF, COURT_EAVE, 4, 3),
        "ridge_2m": v.ridge(2.0, 0),
        "ridge_knot": v.ridge_end(0),
        "eave_plate_2m": v.plate(2.0, 0, STREET_EAVE),
        "jar": v.jar(0),
        "bowl": v.bowl(0, "cloth", 1.0),
        "broom": v.broom(0),
        "firewood": v.firewood(0),
        "hearth": v.hearth(0),
        "floor_mat": v.floor_mat(0),
    }


LAYOUT = [
    [
        "wall_2m",
        "wall_1m",
        "wall_corner_street",
        "wall_corner_court",
        "roof_street_2m",
        "roof_street_corner",
        "roof_court_2m",
    ],
    [
        "doorway_street",
        "doorway_cloth",
        "doorway_mat",
        "door_leaf",
        "post_a",
        "post_b",
        "post_c",
        "floor_2m",
        "floor_corner",
    ],
    ["ridge_2m", "ridge_knot", "eave_plate_2m", "bench_2m", "threshold", "step"],
    ["jar", "bowl", "broom", "firewood", "hearth", "floor_mat"],
]


def kit_layout(house):
    """Sets the parts out in rows, back to front, each standing on the ground."""
    ready = parts()
    lift = {"ridge_2m": -5.45, "ridge_knot": -5.35, "eave_plate_2m": -1.95}
    for row, names in enumerate(LAYOUT):
        x, widths = 0.0, []
        for name in names:
            points = np.concatenate([p["points"] for p in ready[name].pieces])
            widths.append((points[:, 0].min(), points[:, 0].max(), points[:, 1].min()))
        total = sum(b - a for a, b, _ in widths) + 0.8 * (len(names) - 1)
        x = -total / 2
        for name, (a, b, front) in zip(names, widths):
            drop = lift.get(name, 0 if row == 3 or name in ("door_leaf", "step") or "floor" in name else -v.FLOOR)
            if name.startswith("roof"):
                drop = -1.5
            house.place(ready[name], (x - a, (6.2, -0.8, -5.0, -8.2)[row] - front, drop), name=name, bent=False)
            x += b - a + 0.8
    return house


# --- Output --------------------------------------------------------------


def materials(folder, state="half", grey=False, names=("earth", "palm", "painted")):
    """The shared materials a building asks for, and the painted wall's own."""
    for name in names:
        if grey:
            material = bpy.data.materials.new(name)
            material.use_nodes = True
            shader = material.node_tree.nodes["Principled BSDF"]
            shader.inputs["Base Color"].default_value = (0.35, 0.35, 0.35, 1)
            shader.inputs["Roughness"].default_value = 0.9
            continue
        file = f"painted_{state}" if name == "painted" else name
        kit.pbr_material(name, kit.load_maps(file, folder), cutout=name in ("palm", "craft"))


def export(objects, path, images=True):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_tangents=True,
        export_vertex_color="MATERIAL",
        export_animations=False,
        export_yup=True,
        export_image_format="AUTO" if images else "NONE",
    )
    return os.path.getsize(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    parser.add_argument("--textures")
    parser.add_argument("--only", nargs="+", default=["home", "hut", "kit"], choices=("home", "hut", "kit"))
    parser.add_argument("--levels", nargs="+", type=int, default=[0, 1, 2, 3])
    parser.add_argument("--state", choices=("half", "handprints"), default="half")
    parser.add_argument("--rays", type=int, default=48)
    parser.add_argument("--grey", action="store_true", help="plain grey, no textures: for judging shape")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    os.makedirs(out, exist_ok=True)
    kit.reset()
    materials(os.path.abspath(options.textures or os.path.join(out, "textures")), options.state, options.grey)
    report = {}
    for name in options.only:
        every = []
        for level in [0] if name == "kit" else options.levels:
            start = time.perf_counter()
            if name == "kit":
                house = kit_layout(House(0, seed=5))
            else:
                house = {"home": home, "hut": hut}[name](level)
            objects = list(house.build(options.rays).values())
            for obj in objects:
                obj.name = obj.data.name = f"{obj.name.split('.')[0]}_lod{level}" if name != "kit" else obj.name
            path = os.path.join(out, f"{name}_lod{level}.glb" if name != "kit" else "kit.glb")
            size = export(objects, path)
            report[os.path.basename(path)] = {
                "triangles": {o.name: kit.triangles(o) for o in objects},
                "total": sum(kit.triangles(o) for o in objects),
                "draws": sum(len(o.data.materials) for o in objects),
                "bytes": size,
                "seconds": round(time.perf_counter() - start, 1),
            }
            every += objects
        if not options.grey:
            path = os.path.join(out, f"{name}.shape.glb")
            report[os.path.basename(path)] = {"bytes": export(every, path, images=False)}
        for obj in every:
            bpy.data.objects.remove(obj)
    path = os.path.join(out, "home.json")
    if os.path.exists(path):
        with open(path) as file:
            report = {**json.load(file), **report}
    with open(path, "w") as file:
        json.dump(report, file, indent=2)
    print(json.dumps({k: {q: r for q, r in x.items() if q != "triangles"} for k, x in report.items()}))


if __name__ == "__main__":
    main()
