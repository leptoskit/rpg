"""Plain clay of Uyai's head on her present shoulders and wrapper, through the fitted cameras.

    PEOPLE_SOURCES=<downloads> blender -b -t 4 --factory-startup --python-exit-code 1 -P clay.py -- <work> <run> [--samples 24]

<work> is her folder outside Git, out/art/uyai-real/v2, and her sealed pack is
read from beside it. PEOPLE_SHARED is as for fit.py.

Writes cycles_<head>_<view>.png in the run's folder, one panel of the drawing
each, so a traced line can be laid straight over it. `old` is her present head.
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
# The drawing is lit softly from the front and a little from her right, above.
KEY = (-0.55, 0.6, 1.0)
FILL = (0.95, 0.2, 0.8)
# The clay head ends here, and the neck of her present pack carries on below.
CUT = -95.0
IRIS = 5.6
SKIN = 11248
# The skin and the lining of the mouth and the eye sockets, which her game face also holds.
LINED = 14062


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


def carried(points, old, new, faces, links):
    """Where each point of her game face goes when the fitted skin moves.

    A point on the fitted skin keeps its place in its triangle, so the skin
    can slide under it. A point on the lining of the mouth or an eye socket
    is marked, because clay has no use for it. Any other point is in the band
    that joins the neck to the body: it takes the move of the nearest fitted
    points, evened out along the mesh so the band cannot crease, and the seam
    with the body does not move at all.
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
        if gap > 0.6:
            inner[row] = lining.find_nearest(tuple(q))[3] < 1.0
            continue
        rides[row] = True
        a, b, c = old[tris[index]]
        u, v = np.linalg.lstsq(
            np.array([b - a, c - a]).T, np.array(at) - a, rcond=None
        )[0]
        a2, b2, c2 = new[tris[index]]
        out[row] = a2 + u * (b2 - a2) + v * (c2 - a2) - np.array(at)
    band = ~rides & ~inner
    move = (new - old)[:SKIN]
    far = np.flatnonzero(band)
    for start in range(0, len(far), 400):
        part = far[start : start + 400]
        d = np.linalg.norm(points[part][:, None] - old[None, :SKIN], axis=2)
        near = np.argsort(d, axis=1)[:, :8]
        gap = np.take_along_axis(d, near, 1)
        w = 1 / np.maximum(gap, 1e-4) ** 2
        out[part] = (move[near] * w[:, :, None]).sum(1) / w.sum(1, keepdims=True)
    out[points[:, 1] <= -97] = 0
    loose = band & (points[:, 1] > -97)
    a, b = links
    counts = np.maximum(1, np.bincount(a, minlength=len(points)))
    for _ in range(300):
        mean = np.column_stack(
            [np.bincount(a, c[b], minlength=len(points)) / counts for c in out.T]
        )
        out[loose] = mean[loose]
    # The band, and two rings of the skin beside it so the two meet.
    kept = band.copy()
    for _ in range(2):
        kept[a[kept[b]]] = True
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
    return out, kept


def head(name, source, body, old, p, clay, greys, refine, faces):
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
    move, kept = carried(ict, old[:LINED], p[:LINED], faces, links)
    print(
        name,
        "moves her game face by up to",
        np.linalg.norm(move, axis=1).max().round(1),
        "mm",
        flush=True,
    )
    # The fitted skin shows wherever her game face lay on it.
    game = BVHTree.FromPolygons(
        [tuple(v) for v in ict],
        [tuple(f.vertices) for f in data.polygons],
        all_triangles=True,
    )
    true = np.array([game.find_nearest(tuple(q))[3] < 0.6 for q in old[:SKIN]])
    new = swap(ict + move + ANCHOR)
    back = np.linalg.inv(world)
    for v, q in zip(data.vertices, new @ back[:3, :3].T + back[:3, 3]):
        v.co = q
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
    parts = [skin, shown]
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
        studio.simple(n, (g,) * 3, 0.61)
        for n, g in (("Eye", 0.3), ("Iris", 0.012), ("Pupil", 0.004))
    ]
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
            key, source, body, old, fit[key].astype(float), clay, greys, refine, quads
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
                sc, Vector(centre + ahead @ np.array(KEY)), 40, 2.2, Vector(centre)
            ),
            studio.area(
                sc, Vector(centre + ahead @ np.array(FILL)), 10, 1.6, Vector(centre)
            ),
        ]
        for key, parts in heads.items():
            for other in heads.values():
                for o in other:
                    o.hide_render = other is not parts
            sc.render.filepath = str(out / f"cycles_{key}_{view}.png")
            bpy.ops.render.render(write_still=True)
            print("Rendered", sc.render.filepath, flush=True)
        for lamp in lamps:
            bpy.data.objects.remove(lamp, do_unlink=True)


main()
