"""Plain clay of Uyai's head on her present shoulders and wrapper, through the fitted cameras.

    PEOPLE_SOURCES=<downloads> blender -b -t 4 --factory-startup --python-exit-code 1 -P clay.py -- <work> <run> [--samples 24]

<work> is her folder outside Git, out/art/uyai-real/v2, and her sealed pack is
read from beside it. PEOPLE_SHARED is as for fit.py.

Writes cycles_<head>_<view>.png in the run's folder, one panel of the drawing
each, so a traced line can be laid straight over it. `old` is her present head.
With `--light drawing` the lamps are soft and warm from the front and her
right, as the drawing is lit, and the files end in _lit.

The lashes are for judging the clay beside the drawing, whose eyes are read
with theirs. They are not part of her head.
"""

import argparse
import os
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True

ANCHOR = np.array([0.0, 883.0, 72.0])
# Lamps: where from, in metres from the middle of the eyes, then watts, size
# and colour. The drawing is lit softly from the front and from her right.
LIGHTS = {
    "plain": (
        ((-0.55, 0.6, 1.0), 40, 2.2, (1, 1, 1)),
        ((0.95, 0.2, 0.8), 10, 1.6, (1, 1, 1)),
    ),
    "drawing": (
        ((-0.8, 0.45, 1.0), 62, 3.4, (1.0, 0.79, 0.58)),
        ((0.9, 0.15, 0.8), 15, 2.6, (1.0, 0.87, 0.74)),
    ),
}
# The clay head ends here, and the neck of her present pack carries on below.
CUT = -95.0
IRIS = 5.3
LIDS = ((1963, 609), (4163, 2850))
SKIN = 11248
# The skin and the lining of the mouth and the eye sockets, which her game face also holds.
LINED = 14062
# The lining of the two eye sockets is the last part of it. Where the lids
# reach past a small eyeball, at the outer corner, it is what shows.
SOCKETS = 13294
# Rings of her game face kept above the band, the ring where the fitted
# skin's light begins, and how far the last ring sinks under it, in mm.
RINGS, BLEND, SINK = 6, 3, 0.3


def swap(v):
    """Millimetres from the eyes, Y up and Z forward, to Blender's metres."""
    v = np.asarray(v, float)
    return np.stack((v[..., 0], -v[..., 2], v[..., 1]), -1) / 1000


def turn(v):
    """Directions only."""
    return swap(v) * 1000


def place(p):
    return swap(np.asarray(p, float) + ANCHOR)


def mesh(name, points, faces, materials):
    data = bpy.data.meshes.new(name)
    data.from_pydata([tuple(p) for p in points], [], [tuple(f) for f in faces])
    for polygon in data.polygons:
        polygon.use_smooth = True
    for m in materials:
        data.materials.append(m)
    o = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(o)
    return o


def triangles(faces):
    return [
        tuple(int(i) for i in t)
        for f in faces
        for t in ([f[0], f[1], f[2]], [f[0], f[2], f[3]])[: len(f) - 2]
    ]


def tube(points, radii, sides, verts, faces):
    """A thin tube along a row of points, added to the lists of one mesh."""
    first = len(verts)
    for i, (centre, radius) in enumerate(zip(points, radii)):
        way = points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]
        way = way / np.linalg.norm(way)
        a = np.cross(way, [0.31, 0.9, 0.3])
        a /= np.linalg.norm(a)
        b = np.cross(way, a)
        for k in range(sides):
            turn = 2 * np.pi * k / sides
            verts.append(centre + radius * (np.cos(turn) * a + np.sin(turn) * b))
    for i in range(len(points) - 1):
        for k in range(sides):
            j = (k + 1) % sides
            faces.append(
                (
                    first + sides * i + k,
                    first + sides * i + j,
                    first + sides * (i + 1) + j,
                    first + sides * (i + 1) + k,
                )
            )


def lashes(name, p, quads, refine, material):
    """Clay lashes on both eyes, for judging only.

    A dark line along each lid margin, where the lashes grow, and single
    lashes out of it: long, curled up and fanned on the upper lid, short and
    straight on the lower one.
    """
    from sculpt import smooth

    rng = np.random.default_rng(4)
    verts, faces = [], []
    ahead, up = np.array([0.0, 0.0, 1.0]), np.array([0.0, 1.0, 0.0])

    def unit(v):
        return v / np.linalg.norm(v)

    for start in LIDS:
        ring = p[refine.loop(quads[:11144], *start)]
        i, j = sorted((ring[:, 0].argmin(), ring[:, 0].argmax()))
        one, two = ring[i : j + 1], np.vstack((ring[j:], ring[: i + 1]))
        upper, lower = (one, two) if one[:, 1].mean() > two[:, 1].mean() else (two, one)
        out = np.array([np.sign(ring[:, 0].mean()), 0.0, 0.0])

        def along(arc, t):
            # From the inner corner outwards, by length.
            if abs(arc[0, 0]) > abs(arc[-1, 0]):
                arc = arc[::-1]
            s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(arc, axis=0), axis=1))]
            return np.column_stack(
                [np.interp(np.asarray(t) * s[-1], s, arc[:, k]) for k in range(3)]
            )

        t = np.linspace(0.04, 1.0, 40)
        tube(
            along(upper, t) + ahead * 0.2 + up * 0.3,
            0.28 + 0.35 * smooth(0.0, 0.5, t),
            6,
            verts,
            faces,
        )
        t = np.linspace(0.15, 1.0, 30)
        tube(
            along(lower, t) + ahead * 0.15 - up * 0.1,
            np.full(30, 0.14),
            6,
            verts,
            faces,
        )
        bend = np.linspace(0, 1, 6)[:, None]
        for t in np.linspace(0.1, 0.99, 90):
            root = along(upper, [t])[0] + ahead * 0.25 + up * 0.15
            length = 6.8 * (0.4 + 0.6 * np.exp(-(((t - 0.62) / 0.33) ** 2)))
            length *= 1 + 0.12 * rng.normal()
            fan = (t - 0.42) * 1.5 + 0.1 * rng.normal()
            knee = root + unit(ahead - 0.12 * up + 0.8 * fan * out) * 0.5 * length
            tip = (
                knee + unit(0.55 * ahead + 0.85 * up + 1.2 * fan * out) * 0.55 * length
            )
            curve = (
                (1 - bend) ** 2 * root + 2 * bend * (1 - bend) * knee + bend**2 * tip
            )
            tube(curve, np.linspace(0.16, 0.03, 6), 3, verts, faces)
        for t in np.linspace(0.25, 0.97, 26):
            root = along(lower, [t])[0] + ahead * 0.2 - up * 0.1
            length = 2.6 * (0.6 + 0.4 * np.sin(np.pi * t)) * (1 + 0.12 * rng.normal())
            way = unit(0.9 * ahead - 0.5 * up + 1.2 * (t - 0.45) * out)
            knee = root + way * 0.5 * length
            tip = knee + unit(way - 0.15 * up) * 0.5 * length
            curve = (
                (1 - bend) ** 2 * root + 2 * bend * (1 - bend) * knee + bend**2 * tip
            )
            tube(curve, np.linspace(0.08, 0.02, 6), 3, verts, faces)
    return mesh(
        name + " lashes, for judging only", place(np.array(verts)), faces, [material]
    )


def hair_edge(name, line, material):
    """The drawn hairline as a thin dark cord lying on the clay."""
    curve = bpy.data.curves.new(name + " hairline", "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = 0.00045
    curve.bevel_resolution = 2
    spline = curve.splines.new("POLY")
    spline.points.add(len(line) - 1)
    for point, co in zip(spline.points, place(line)):
        point.co = (*co, 1)
    curve.materials.append(material)
    o = bpy.data.objects.new(curve.name, curve)
    bpy.context.scene.collection.objects.link(o)
    return o


def carried(points, old, new, faces, links):
    """Where each point of her game face goes when the fitted skin moves.

    Every point keeps its place over the nearest triangle of the fitted skin,
    so the skin can slide under it. A point on the skin itself rides it. A
    point that stands off it is in the band that joins the neck to the body,
    and goes with the skin of the neck under it, which does not move at the
    seam. A point on the lining of the mouth or an eye socket is marked,
    because clay has no use for it. The last thing returned is how many rings
    each kept point of the skin lies from the band.
    """
    from mathutils.bvhtree import BVHTree

    tris = np.array(triangles(faces[:11144]))
    skin = BVHTree.FromPolygons(
        [tuple(v) for v in old], [tuple(t) for t in tris], all_triangles=True
    )
    lining = BVHTree.FromPolygons(
        [tuple(v) for v in old], triangles(faces[11144:]), all_triangles=True
    )
    out = np.zeros_like(points)
    rides = np.zeros(len(points), bool)
    inner = np.zeros(len(points), bool)
    for row, q in enumerate(points):
        at, _, index, gap = skin.find_nearest(tuple(q))
        if gap > 0.6 and lining.find_nearest(tuple(q))[3] < 1.0:
            inner[row] = True
            continue
        rides[row] = gap <= 0.6
        a, b, c = old[tris[index]]
        u, v = np.linalg.lstsq(
            np.array([b - a, c - a]).T, np.array(at) - a, rcond=None
        )[0]
        a2, b2, c2 = new[tris[index]]
        out[row] = a2 + u * (b2 - a2) + v * (c2 - a2) - np.array(at)
    band = ~rides & ~inner
    out[points[:, 1] <= -97] = 0
    a, b = links
    # The band, and the rings of the skin beside it so the two meet.
    kept = band.copy()
    depth = np.zeros(len(points), int)
    for ring in range(1, RINGS + 1):
        grown = kept.copy()
        grown[a[kept[b]]] = True
        depth[grown & ~kept] = ring
        kept = grown
    kept &= ~inner
    print(
        int(rides.sum()),
        "points of her game face ride on the fitted skin,",
        int(band.sum()),
        "are in the band,",
        int(inner.sum()),
        "are lining",
        flush=True,
    )
    return out, kept, rides, depth


def head(name, source, body, old, p, clay, greys, refine, faces, extras):
    """The fitted skin, on the neck band of her game face, with two painted balls for eyes.

    Where her game face lies on the fitted skin the clay is the fitted skin
    itself: her game face is cut from it later, and at this stage would only
    add its own triangles. Below, the band of her present pack carries on to
    the body, so the shoulders are hers as they are.
    """
    import bmesh
    from mathutils.bvhtree import BVHTree

    data = source.data.copy()
    skin = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(skin)
    skin.matrix_world = source.matrix_world
    world = np.array(source.matrix_world)
    b = bmesh.new()
    b.from_mesh(data)
    bmesh.ops.remove_doubles(b, verts=b.verts[:], dist=1e-6)
    bmesh.ops.triangulate(b, faces=b.faces[:])
    b.to_mesh(data)
    b.free()
    pairs = np.array([e.vertices[:] for e in data.edges])
    links = (
        np.concatenate((pairs[:, 0], pairs[:, 1])),
        np.concatenate((pairs[:, 1], pairs[:, 0])),
    )
    local = np.array([v.co for v in data.vertices])
    at = (local @ world[:3, :3].T + world[:3, 3]) * 1000
    ict = np.stack((at[:, 0], at[:, 2], -at[:, 1]), 1) - ANCHOR
    move, kept, rides, depth = carried(ict, old[:LINED], p[:LINED], faces, links)
    print(
        name,
        "moves her game face by up to",
        np.linalg.norm(move, axis=1).max().round(1),
        "mm",
        flush=True,
    )
    # The fitted skin shows wherever her game face lay on it, and stops short
    # of the band. The band of her present pack has its own slope, so the rings
    # next to it keep their own light, and only the rings the fitted skin lies
    # over take its light: the join is then a slope and not an edge.
    covered = rides & ((depth > BLEND) | ~kept)
    game = BVHTree.FromPolygons(
        [tuple(v) for v in ict],
        [
            tuple(f.vertices)
            for f in data.polygons
            if all(covered[i] for i in f.vertices)
        ],
        all_triangles=True,
    )
    true = np.array([game.find_nearest(tuple(q))[3] < 0.6 for q in old[:SKIN]])
    new = swap(ict + move + ANCHOR)
    back = np.linalg.inv(world)
    for v, q in zip(data.vertices, new @ back[:3, :3].T + back[:3, 3]):
        v.co = q
    # The last ring sinks a hair under the fitted skin, so the edge of her game
    # face does not show through it as a line.
    under = (depth == RINGS) * SINK * (kept & rides)
    data.update()
    for i in np.flatnonzero(under):
        v = data.vertices[int(i)]
        out = world[:3, :3] @ np.array(v.normal)
        v.co = Vector(
            np.array(v.co)
            - back[:3, :3] @ (out / np.linalg.norm(out) * under[i] / 1000)
        )
    seam = skin.vertex_groups.new(name="Seam")
    for i in np.flatnonzero(kept & rides & (depth >= BLEND)):
        seam.add([int(i)], 1.0 if depth[i] > BLEND else 0.5, "REPLACE")
    b = bmesh.new()
    b.from_mesh(data)
    b.verts.ensure_lookup_table()
    bmesh.ops.delete(
        b, geom=[b.verts[int(i)] for i in np.flatnonzero(~kept)], context="VERTS"
    )
    b.to_mesh(data)
    b.free()
    # One surface with her present body, so the seam at the neck stays shut.
    rest = bpy.data.objects.new(name + " body", body.data.copy())
    bpy.context.scene.collection.objects.link(rest)
    rest.matrix_world = body.matrix_world
    with bpy.context.temp_override(
        object=skin,
        active_object=skin,
        selected_objects=[skin, rest],
        selected_editable_objects=[skin, rest],
    ):
        bpy.ops.object.join()
    data = skin.data
    b = bmesh.new()
    b.from_mesh(data)
    bmesh.ops.remove_doubles(b, verts=b.verts[:], dist=1e-5)
    b.to_mesh(data)
    b.free()
    if data.has_custom_normals:
        with bpy.context.temp_override(
            object=skin, active_object=skin, selected_objects=[skin]
        ):
            bpy.ops.mesh.customdata_custom_splitnormals_clear()
    for polygon in data.polygons:
        polygon.use_smooth = True
    data.materials.clear()
    data.materials.append(clay)
    for m in list(skin.modifiers):
        skin.modifiers.remove(m)
    shown = mesh(
        name + " fitted",
        place(p[:SKIN]),
        [f for f in faces[:11144] if all(true[i] for i in f)],
        [clay],
    )
    fine = shown.modifiers.new("Fine", "SUBSURF")
    fine.levels = fine.render_levels = 2
    same = skin.modifiers.new("Seam", "DATA_TRANSFER")
    same.object = shown
    same.use_loop_data = True
    same.data_types_loops = {"CUSTOM_NORMAL"}
    same.loop_mapping = "POLYINTERP_NEAREST"
    same.vertex_group = "Seam"
    parts = [skin, shown]
    lash, cord, line, white = extras
    inside = np.arange(SOCKETS, LINED)
    parts.append(
        mesh(
            name + " sockets",
            place(p[inside]),
            [[i - SOCKETS for i in f] for f in faces[11144:] if min(f) >= SOCKETS],
            [white],
        )
    )
    if lash:
        parts.append(lashes(name, p, faces, refine, lash))
    if line is not None:
        parts.append(hair_edge(name, line, cord))
    for a, b in refine.GLOBES:
        centre, radius = refine.ball(p[a:b])
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=96,
            ring_count=48,
            radius=radius / 1000,
            location=tuple(place(centre)),
            rotation=(np.pi / 2, 0, 0),
        )
        eye = bpy.context.object
        eye.name = name + " eye"
        for m in greys:
            eye.data.materials.append(m)
        middle = np.array(eye.location)
        world = eye.matrix_world
        for polygon in eye.data.polygons:
            polygon.use_smooth = True
            x, y, z = np.array(world @ polygon.center) - middle
            off = np.hypot(x, z) * 1000 if y < 0 else np.inf
            polygon.material_index = 2 if off < 1.9 else int(off < IRIS)
        parts.append(eye)
    return parts


def main():
    a = argparse.ArgumentParser()
    a.add_argument("work", type=Path)
    a.add_argument("run")
    a.add_argument(
        "--pack",
        type=Path,
        help="her present level 0, sealed. Default: sunny03/final/uyai_L0.glb beside <work>",
    )
    a.add_argument("--samples", type=int, default=24)
    a.add_argument("--heads", nargs="+", default=["new", "old"])
    a.add_argument("--views", nargs="*", default=["front", "three", "side", "boy"])
    a.add_argument("--scale", type=float, default=1.0)
    a.add_argument("--light", choices=sorted(LIGHTS), default="plain")
    a.add_argument("--bare", action="store_true", help="no lashes")
    a.add_argument(
        "--crop",
        nargs=6,
        action="append",
        default=[],
        metavar=("NAME", "VIEW", "X", "Y", "W", "H"),
        help="a part of one view, in pixels of the drawing",
    )
    args = a.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sys.path.insert(0, os.environ.get("PEOPLE_SHARED") or str(HERE.parent))
    sys.path.append(str(HERE.parent))
    import tomllib

    import bases
    import face
    import refine
    import studio

    work = args.work.resolve()
    out = work / args.run
    fit = np.load(out / "fit.npz")
    config = tomllib.loads((HERE / "fit.toml").read_text())
    quads = [list(f) for f in bases.topology()][:14034]
    sc = studio.new(args.samples)
    sc.cycles.device = "CPU"
    bpy.ops.import_scene.gltf(
        filepath=str(args.pack or work.parent / "sunny03/final/uyai_L0.glb")
    )
    clay = studio.simple("Clay", (0.15,) * 3, 0.56)
    greys = [
        studio.simple(n, (g,) * 3, r)
        for n, g, r in (
            ("Eye", 0.45, 0.35),
            ("Iris", 0.012, 0.6),
            ("Pupil", 0.004, 0.6),
        )
    ]
    white = studio.simple("Socket", (0.45,) * 3, 0.35)
    dark = studio.simple("Lash", (0.008,) * 3, 0.6)
    cord = studio.simple("Hairline", (0.02,) * 3, 0.6)
    kept = []
    for o in list(bpy.data.objects):
        if o.type != "MESH":
            continue
        label = (o.name + " " + o.data.name).lower()
        # As modelled, with no pose, so the neck meets the head.
        for m in list(o.modifiers):
            o.modifiers.remove(m)
        if "body" in label:
            body = o
            kept.append(o.name)
        elif "wrapper" in label:
            kept.append(o.name)
        elif "face" in label:
            if o.data.shape_keys:
                o.shape_key_clear()
            source = o
        else:
            bpy.data.objects.remove(o, do_unlink=True)
    print("Kept from her present pack:", kept, flush=True)
    old = fit["old"].astype(float)
    heads = {
        key: head(
            key,
            source,
            body,
            old,
            fit[key].astype(float),
            clay,
            greys,
            refine,
            quads,
            (
                None if args.bare else dark,
                cord,
                fit["hairline"] if key == "new" and "hairline" in fit else None,
                white,
            ),
        )
        for key in args.heads
    }
    source.hide_render = body.hide_render = True
    cameras = fit["cameras"]
    centre = place(np.zeros(3))
    cam = bpy.data.cameras.new("Measured lens")
    co = bpy.data.objects.new("Measured lens", cam)
    sc.collection.objects.link(co)
    sc.camera = co
    cam.sensor_fit = "HORIZONTAL"
    ahead = turn(face.rotation(*cameras[0][:3])).T
    shots = {
        name: (cameras[i], config["views"][name])
        for i, name in enumerate(("front", "three", "side"))
    }
    # Her brother's eyes are about a third of a metre above hers.
    shots["boy"] = (
        np.array([18.0, -22.0, 0.0, config["views"]["scale"], 345, 330]),
        [0, 0, 690, 793],
    )
    for name, view, *box in args.crop:
        shots[name] = (shots[view][0], [float(v) for v in box])
        args.views.append(name)
    sc.view_settings.exposure = 0.54
    for view in args.views:
        camera, (left, top, width, height) = shots[view]
        sc.render.resolution_x, sc.render.resolution_y = (
            round(width * args.scale),
            round(height * args.scale),
        )
        sc.render.resolution_percentage = 100
        axes = turn(face.rotation(*camera[:3])).T
        co.rotation_euler = Matrix(axes.tolist()).to_euler()
        co.location = Vector(centre + axes[:, 2] * face.DISTANCE / 1000)
        cam.lens = face.DISTANCE * 36 * camera[3] / width
        cam.shift_x = (left + width / 2 - camera[4]) / width
        cam.shift_y = (camera[5] - top - height / 2) / width
        lamps = [
            studio.area(
                sc,
                Vector(centre + ahead @ np.array(at)),
                power,
                size,
                Vector(centre),
                tint,
            )
            for at, power, size, tint in LIGHTS[args.light]
        ]
        for key, parts in heads.items():
            for other in heads.values():
                for o in other:
                    o.hide_render = other is not parts
            lit = "" if args.light == "plain" else "_lit"
            sc.render.filepath = str(out / f"cycles_{key}_{view}{lit}.png")
            bpy.ops.render.render(write_still=True)
            print("Rendered", sc.render.filepath, flush=True)
        for lamp in lamps:
            bpy.data.objects.remove(lamp, do_unlink=True)


main()
