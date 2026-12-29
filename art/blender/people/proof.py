"""Round-trip the exported meshes, rig and animation into an empty Cycles scene."""

import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import json
import math

import bpy
import numpy as np
import studio
from clip_proof import select_clip
from mathutils import Vector


def landing(sc, folder):
    """Use the Landing's sun, sky and display transform for the imported asset."""
    look = json.loads((folder / "look.json").read_text())
    sun = look["sun"]
    light = bpy.data.lights.new("Landing", "SUN")
    light.energy = sun["power_cycles"]
    light.color = sun["colour"]
    light.angle = math.radians(sun["angle_degrees"])
    item = bpy.data.objects.new(light.name, light)
    sc.collection.objects.link(item)
    x, y, z = sun["direction_to_sun"]
    item.location = (x, -z, y)
    studio.aim(item, (0, 0, 0))
    t = sc.world.node_tree
    background = t.nodes["Background"]
    env = t.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(folder / look["sky"]["file"]))
    t.links.new(env.outputs[0], background.inputs[0])
    background.inputs[1].default_value = look["sky"]["strength"]
    sc.view_settings.view_transform = look["view_transform"]
    sc.view_settings.look = look["look"]
    sc.view_settings.exposure = look["exposure_ev"]


def render(sc, arm, out, frame, width, seat, side=False, close=False):
    sc.frame_set(frame)
    bpy.context.view_layer.update()
    hip = arm.matrix_world @ arm.pose.bones["pelvis"].head
    target = hip + Vector((-0.066, -0.23, 0.19) if seat else (0, 0, 0.04))
    print(
        "world joints",
        frame,
        [
            (n, tuple(round(x, 3) for x in arm.matrix_world @ arm.pose.bones[n].head))
            for n in ("pelvis", "hand_l", "hand_r", "foot_l", "Head")
        ],
        flush=True,
    )
    cam = bpy.data.cameras.new("Reference")
    camera = bpy.data.objects.new("Camera", cam)
    sc.collection.objects.link(camera)
    if close and not seat:
        # Frame the brows from the line between the eyes, independent of gait.
        l, r = [arm.matrix_world @ arm.pose.bones["eye_" + side].head for side in "lr"]
        across = (l - r).normalized()
        front = across.cross(Vector((0, 0, 1))).normalized()
        up = front.cross(across)
        target = (l + r) * 0.5 - up * 0.010
        cam.sensor_fit = "HORIZONTAL"
        studio.area(
            sc,
            target + 1.15 * front - 0.7 * across + up * 1.2,
            42,
            2.12,
            target,
            (1, 0.97, 0.93),
        )
        fill = studio.area(
            sc, target + 1.65 * front + up * 0.39, 5, 0.62, target, (0.85, 0.92, 1.0)
        )
        fill.data.shape = "RECTANGLE"
        fill.data.size_y = 0.51
        sc.view_settings.exposure = 1.32
        camera.location = target + front * 1.32
    elif close:
        # Match the Landing portrait's camera-to-subject vector and vertical FOV.
        # Camera expressed in Dad's frame after the seat transform and the
        # 410 mm origin offset. Blender is Z up with forward along negative Y.
        target = Vector((0.0019, -0.1676, 1.1134))
        camera.location = Vector((0.0061, -1.4889, 1.0434))
    elif seat:
        camera.location = target + Vector((-0.16, -3.5, 0.34))
    else:
        bones = arm.pose.bones
        across = arm.matrix_world.to_3x3() @ (
            bones["upperarm_l"].head - bones["upperarm_r"].head
        )
        across.z = 0
        across.normalize()
        front = across.cross(Vector((0, 0, 1)))
        camera.location = (
            target
            + 3.57 * ((front * 0.44 + across * 0.9) if side else front)
            + Vector((0, 0, 0.18))
        )
    cam.lens = (
        (36 * 9 / 16) / (2 * math.tan(math.radians(14)))
        if close and seat
        else 1.32 * 36 * 2.12 * 1000 / 414
        if close
        else 73
        if seat
        else 53
    )
    studio.aim(camera, target)
    if close and not seat:
        from mathutils import Matrix

        camera.rotation_euler = Matrix((across, up, front)).transposed().to_euler()
    sc.camera = camera
    size = (
        (width, round(width * 9 / 16))
        if close and seat
        else (414, 500)
        if close
        else (width, width)
        if seat
        else (width, round(width * 1.15))
    )
    sc.render.resolution_x, sc.render.resolution_y = size
    sc.render.resolution_percentage = 100

    sc.render.filepath = str(out)
    start = time.monotonic()
    bpy.ops.render.render(write_still=True)
    print("cycles", out.name, size, round(time.monotonic() - start, 2), "s", flush=True)
    if "L0" in out.name and ((seat and close) or frame == 49):
        bpy.ops.file.pack_all()
        sc.render.filepath = "//cycles_render"
        sc.frame_start = 0
        sc.frame_end = 120 if seat else 245
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(
            filepath=str(out.parent / ("dad_seated.blend" if seat else "dad.blend")),
            compress=True,
            copy=True,
        )
    bpy.data.objects.remove(camera, do_unlink=True)


def threads(sc, file):
    """Check the imported panel itself, after budgeting, joining and export."""
    from thread_length import edge_strain
    from wrap import BELT_LENGTH, BELT_WIDTH, LENGTH, SASH_LENGTH, SASH_WIDTH, WIDTH

    mesh = next(
        o.data for o in sc.objects if o.type == "MESH" and o.data.name == "Lap wrap"
    )
    mesh.calc_loop_triangles()
    loops = np.array([t.loops[:] for t in mesh.loop_triangles])
    ids = np.array([v.vertex_index for v in mesh.loops])
    uv, drape = [
        np.array([l.uv[:] for l in layer.data]) for layer in mesh.uv_layers[:2]
    ]
    # UV1 distinguishes the two lengths of cotton. Edge facings and
    # frayed fibres copy their root coordinates and have no UV area.
    a, b, c = uv[loops].transpose(1, 0, 2)
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (c[:, 0] - a[:, 0]) * (
        b[:, 1] - a[:, 1]
    )
    region = drape[loops, 1].mean(1)
    panels = [
        ("skirt", region < 0.66, [WIDTH / 14, LENGTH / 8]),
        (
            "belt",
            (region > 0.66) & (region < 0.70),
            [BELT_WIDTH / 0.35, BELT_LENGTH / 21],
        ),
        ("sash", region > 0.70, [SASH_WIDTH / 4, SASH_LENGTH / 12]),
    ]
    uv_by_id = np.empty((len(mesh.vertices), 2))
    uv_by_id[ids] = uv
    shapes = (
        [(k.name, k.data) for k in mesh.shape_keys.key_blocks]
        if mesh.shape_keys
        else [("Seated", mesh.vertices)]
    )
    report = {}
    for name, vertices in shapes:
        points = np.array([v.co[:] for v in vertices])
        for label, mask, units in panels:
            panel = ids[loops[mask & (abs(area) > 1e-7)]]
            edges = np.concatenate([panel[:, [i, (i + 1) % 3]] for i in range(3)])
            edges = np.unique(np.sort(edges, axis=1), axis=0)
            flat = uv_by_id * units
            key = label + " / " + name
            report[key] = {}
            for axis, (pairs, values) in zip(
                ("warp", "weft"), edge_strain(points, uv_by_id, flat, edges)
            ):
                if not len(pairs) or not np.isfinite(values).all():
                    raise ValueError(f"Missing or invalid {axis} threads on {name}")
                report[key][axis] = {
                    "edges": len(values),
                    "minimum": float(values.min()),
                    "maximum": float(values.max()),
                    "faults": int(np.count_nonzero(abs(values) > 0.03)),
                }
    file.with_suffix(".threads.json").write_text(json.dumps(report, indent=2))
    if any(axis["faults"] for shape in report.values() for axis in shape.values()):
        raise ValueError(f"Exported thread strain exceeds three percent in {file.name}")


def lap_grid(mesh):
    """Return the whole warp grid in UV order, excluding facings and fringe."""
    # UV1 separates the two panels and belt. The folded hems and
    # frayed ends duplicate the root UVs and have zero area.
    mesh.calc_loop_triangles()
    columns = {}
    for tri in mesh.loop_triangles:
        loops = list(tri.loops)
        if mesh.uv_layers[1].data[loops[0]].uv.y > 0.66:
            continue
        coords = [mesh.uv_layers[0].data[i].uv for i in loops]
        a, b, c = coords
        if abs((b - a).cross(c - a)) < 1e-7:
            continue
        for loop, (s, t) in zip(loops, coords):
            columns.setdefault(round(s, 4), {})[round(t, 4)] = mesh.loops[
                loop
            ].vertex_index
    rows = sorted(columns[0])
    grid = np.array([[columns[s][t] for s in sorted(columns)] for t in rows])
    return grid, np.array(rows)


def rear_pull(points, pelvis):
    """Intersect the drape with horizontal planes in the actor's side view.

    Measure the outermost point at each height against the line from
    the seat to the trailing edge of the hem. Follow the pelvis in turns.
    """
    x = np.asarray(pelvis.col[0])
    back = np.array([-x[1], x[0]]) / np.linalg.norm(x[:2])
    depth = points[:, :, :2] @ back
    height = points[:, :, 2]
    hem = depth[-1].argmax()
    top = (pelvis @ Vector((0, 0.158, 0.905))).z
    bottom = height[-1, hem]
    dz = np.diff(height, axis=0)
    levels = np.linspace(top, bottom, 33)
    f = (levels[:, None, None] - height[:-1]) / np.where(abs(dz) > 1e-7, dz, 1e-7)
    cuts = depth[:-1] + np.diff(depth, axis=0) * f
    edge = np.where((f >= -1e-6) & (f <= 1.000001), cuts, -np.inf).max(axis=(1, 2))
    if not np.isfinite(edge).all() or top <= bottom:
        raise ValueError("No continuous rear edge between seat and hem")
    line = np.linspace(edge[0], edge[-1], len(levels))
    slope = (edge[0] - edge[-1]) / (top - bottom)
    return float(abs(edge - line).max() / np.hypot(1, slope))


def contacts(sc, arm, file, cycle=False):
    """Measure actual sole vertices during flat-foot holds in the imported take."""
    body = next(
        o for o in sc.objects if o.type == "MESH" and o.data.name in ("dad", "Body")
    )
    base = np.array([v.co for v in body.data.vertices])
    feet = {}
    for s, sign in [("l", 1), ("r", -1)]:
        for name, y in [("heel", 0.071), ("ball", -0.058)]:
            mask = (
                (sign * base[:, 0] > 0)
                & (base[:, 2] < 0.012)
                & (np.abs(base[:, 1] - y) < 0.031)
            )
            ids = np.where(mask)[0]
            feet[s, name] = ids[np.argsort(base[ids, 2])[:12]]
            assert len(feet[s, name]) >= 3
    world = {k: [] for k in feet}
    heights = []
    # The true hem is a folded surface. Count triangle collisions with
    # either calf after both the rig and the stride correctives run.
    from mathutils.bvhtree import BVHTree

    skirt = next(
        o for o in sc.objects if o.type == "MESH" and o.data.name == "Lap wrap"
    )
    calf_faces = [
        list(p.vertices)
        for p in body.data.polygons
        if all(0.16 < base[i, 2] < 0.605 for i in p.vertices)
    ]
    cloth_faces = [
        list(p.vertices)
        for p in skirt.data.polygons
        if any(skirt.data.vertices[i].co.z < 0.66 for i in p.vertices)
    ]
    intersections = {}
    panel, _ = lap_grid(skirt.data)
    deviation = []

    def tree(obj, faces):
        points = np.empty((len(obj.data.vertices), 3), dtype="f")
        obj.data.vertices.foreach_get("co", points.ravel())
        return BVHTree.FromPolygons(points, faces)

    end = select_clip(sc, arm, "Walk" if cycle else "Walk take")
    pelvis = arm.pose.bones["pelvis"]
    start = arm.matrix_world @ pelvis.head
    sc.frame_set(int(end), subframe=end % 1)
    stride = arm.matrix_world @ pelvis.head - start
    if cycle:
        assert stride.y < -0.5 and max(abs(stride.x), abs(stride.z)) < 0.0001
    # Include the midpoints between keys to test interpolation through contact.
    intervals = 72 if cycle else round(end)
    graph = bpy.context.evaluated_depsgraph_get()
    for frame in range(intervals + 1):
        t = end * frame / intervals
        sc.frame_set(int(t), subframe=t % 1)
        obj = body.evaluated_get(graph)
        verts = obj.data.vertices
        cloth = skirt.evaluated_get(graph)
        points = np.empty((len(cloth.data.vertices), 3), dtype="f")
        cloth.data.vertices.foreach_get("co", points.ravel())
        pelvis_bind = (
            cloth.matrix_world.inverted()
            @ arm.matrix_world
            @ pelvis.matrix
            @ pelvis.bone.matrix_local.inverted()
        )
        deviation.append(1000 * rear_pull(points[panel], pelvis_bind))
        overlaps = tree(obj, calf_faces).overlap(tree(cloth, cloth_faces))
        if overlaps:
            intersections[frame] = len(overlaps)
        for key, ids in feet.items():
            p = np.array([obj.matrix_world @ verts[i].co for i in ids])
            world[key].append(p.mean(0))
            heights.append(p[:, 2].min())
    spells = []
    marked = []
    for s in "lr":
        heel, ball = (np.asarray(world[s, k]) for k in ("heel", "ball"))
        if cycle:

            def repeat(p):
                assert np.linalg.norm(p[-1] - p[0] - stride) < 0.0001
                return np.vstack(
                    [p[:-1] + i * np.array(stride) for i in range(3)]
                    + [p[-1] + 2 * np.array(stride)]
                )

            heel, ball = repeat(heel), repeat(ball)
        for side, a, b in (
            [] if cycle else [("l", 88, 108), ("r", 77, 145), ("r", 199, 245)]
        ):
            if side != s:
                continue

            def travel(p, a=a, b=b):
                q = p[a : b + 1, :2]
                return round(float(1000 * np.linalg.norm(q - q[0], axis=1).max()), 2)

            marked.append(
                {
                    "side": side,
                    "frames": [a, b],
                    "heel_mm": travel(heel),
                    "ball_mm": travel(ball),
                }
            )
        low = np.maximum(heel[:, 2], ball[:, 2]) < 0.013
        changes = np.diff(np.r_[False, low, False].astype(int))
        for a, b in zip(np.flatnonzero(changes == 1), np.flatnonzero(changes == -1)):
            if b - a < 6:
                continue
            # In the take the trailing heel pivots around a planted ball.
            # In the cycle measure every sample of the flat stance, even
            # when it starts and ends in different repetitions.
            stance = slice(a, b) if cycle else slice(a + 1, b - 1)
            q = (heel[stance, :2] + ball[stance, :2]) * 0.5
            slip = 1000 * np.linalg.norm(q[:, None] - q, axis=2).max()
            spells.append([s, int(a), int(b - 1), round(float(slip), 2)])
    report = {
        "checks": marked,
        "calf_intersections": intersections,
        "rear_pull_mm": max(deviation),
        "rear_pull_sample": int(np.argmax(deviation)),
        "flat_plants": spells,
        "lowest_mm": round(float(min(heights) * 1000), 2),
    }

    if cycle:
        report.update(
            stride_m=-stride.y,
            seconds=end / sc.render.fps,
            repeats=3,
            samples_per_stride=intervals,
        )
    print("Contacts", report, flush=True)
    file.with_suffix(".cycle.json" if cycle else ".contacts.json").write_text(
        json.dumps(report, indent=2)
    )
    if cycle:
        for foot in "lr":
            plants = [slip for side, _, _, slip in spells if foot == side]
            if len(plants) < 3 or max(plants) >= 5:
                raise ValueError(
                    f"Unstable {foot} foot across three strides: {plants} mm"
                )
    if max(deviation) > 25:
        raise ValueError(
            f"Back edge bends by {max(deviation):.1f} mm at {np.argmax(deviation)}"
        )
    if intersections:
        raise ValueError(f"Lap wrap crosses a calf at samples {sorted(intersections)}")


def grip(sc):
    """Measure the held edge in world space after skinning, including nails."""
    from mathutils.bvhtree import BVHTree

    deps = bpy.context.evaluated_depsgraph_get()

    def geometry(name):
        obj = next(o for o in sc.objects if o.type == "MESH" and o.data.name == name)
        obj = obj.evaluated_get(deps)
        vertices = [obj.matrix_world @ v.co for v in obj.data.vertices]
        faces = [list(f.vertices) for f in obj.data.polygons]
        return obj, vertices, BVHTree.FromPolygons(vertices, faces)

    body, positions, skin = geometry("Body")
    paddle, board, wood = geometry("Paddle")
    # The shavings now share the wood material and draw. Retain only
    # the connected component of the shaft for the blade measurement.
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(paddle.data)
    stack = [min(bm.verts, key=lambda v: v.co.x)]
    shaft = set(stack)
    while stack:
        vertex = stack.pop()
        for edge in vertex.link_edges:
            neighbour = edge.other_vert(vertex)
            if neighbour not in shaft:
                shaft.add(neighbour)
                stack.append(neighbour)
    faces = [[v.index for v in f.verts] for f in bm.faces if f.verts[0] in shaft]
    bm.free()
    surface = BVHTree.FromPolygons(board, faces)
    # A fixed wrist alone cannot tell whether the last finger is buried.
    last = body.vertex_groups["pinky_03_l"].index
    tip = [
        positions[v.index]
        for v in body.data.vertices
        if any(g.group == last and g.weight > 0.285 for g in v.groups)
    ]
    if not tip:
        raise ValueError("No vertices on the last phalanx")
    gaps = []
    for vertex in tip:
        hit, normal, _, _ = wood.find_nearest(vertex)
        gaps.append((vertex - hit).dot(normal))
    blade = next(o for o in sc.objects if o.type == "MESH" and o.data.name == "Knife")

    def cutting_gap():
        knife = blade.evaluated_get(bpy.context.evaluated_depsgraph_get())
        gaps = []
        for v in knife.data.vertices:
            point = knife.matrix_world @ v.co
            hit, _, _, _ = surface.ray_cast((point.x, -0.6, point.z), (0, 1, 0), 0.25)
            if hit is not None:
                gaps.append(hit.y - point.y)
        return min(gaps) * 1000

    return cutting_gap, {
        "paddle_skin_intersections": len(skin.overlap(wood)),
        "little_finger_clearance_mm": round(min(gaps) * 1000, 2),
    }


def carving(sc, arm, file):
    """Check the grip and the return of the blade in the imported four-second action."""
    end = select_clip(sc, arm, "Carve")
    gap, measured = grip(sc) if file.stem.endswith("_L0") else (None, {})
    clearance = []
    positions = []
    for frame in range(round(end) + 1):
        sc.frame_set(frame)
        if gap is not None:
            clearance.append(gap())
        positions.append(
            [arm.matrix_world @ arm.pose.bones["hand_" + side].head for side in "lr"]
        )
    if clearance:
        measured["deepest_cut_mm"] = round(-min(clearance), 2)
        measured["blade_lift_mm"] = round(max(clearance), 2)
    p = np.asarray(positions, dtype=float)
    travel = np.ptp(p, axis=0) * 1000
    report = {
        **measured,
        "left_wrist_mm": travel[0].round(2).tolist(),
        "right_wrist_mm": travel[1].round(2).tolist(),
        "seam_mm": round(float(np.linalg.norm(p[0] - p[-1]) * 1000), 3),
    }
    print("Carve", report, flush=True)
    file.with_suffix(".carve.json").write_text(json.dumps(report, indent=2))
    if measured and (
        measured["paddle_skin_intersections"]
        or measured["little_finger_clearance_mm"] < 0
    ):
        raise ValueError(f"Paddle crosses skin: {measured}")
    assert np.max(travel[0]) < 0.1 and travel[1, 0] > 25 and report["seam_mm"] < 0.1


def main():
    path, width, samples = sys.argv[sys.argv.index("--") + 1 :]
    file = Path(path)
    out = file.parent
    seat = "seated" in path
    sc = studio.new(int(samples))
    sc.render.fps = 30
    sc.cycles.transparent_max_bounces = 36
    bpy.ops.import_scene.gltf(filepath=path)
    arm = next(o for o in sc.objects if o.type == "ARMATURE")
    print("Imported bones", len(arm.pose.bones), flush=True)
    threads(sc, file)
    portrait_world = sc.world.copy()
    landing(sc, out.parent / "landing-real")
    if seat:
        carving(sc, arm, file)
    else:
        contacts(sc, arm, file, cycle=True)
        contacts(sc, arm, file)
        bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, 0))
        bpy.context.object.data.materials.append(
            studio.simple("Ground", (0.245, 0.158, 0.089), 0.85)
        )
    frames = [0] if seat else [33, 49, 74, 111]
    panels = [
        "(",
        str(out.parent / "targets/target_01-landing.png"),
        "-crop",
        "405x405+229+285",
        "+repage",
        "-resize",
        width + "x",
        "-annotate",
        "+5+5",
        "target",
        ")",
    ]
    for idx, frame in enumerate(frames):
        image = out / f"cycles_{file.stem}_{frame}.png"
        render(sc, arm, image, frame, int(width), seat, idx % 2 == 1)
        panels += [
            "(",
            str(image),
            "-annotate",
            "+5+5",
            f"cycles / GLB / {file.stem} / {frame}",
            ")",
        ]
    if not seat and "L0" in file.stem:
        # Use the turnaround's sky and broad key for the brow comparison.
        sc.world = portrait_world
        for obj in sc.objects:
            if obj.type == "LIGHT" or obj.name == "Plane":
                obj.hide_render = True
        image = out / f"cycles_{file.stem}_brows.png"
        render(sc, arm, image, 33, 414, False, close=True)
        panels += [
            "(",
            str(out.parent / "targets/target_05-dad-turnaround.png"),
            "-crop",
            "414x500+0+153",
            "+repage",
            "-annotate",
            "+5+5",
            "target / front",
            ")",
            "(",
            str(image),
            "-annotate",
            "+5+5",
            "cycles / GLB / portrait light",
            ")",
        ]
    if seat:
        image = out / f"cycles_{file.stem}_close.png"
        render(sc, arm, image, 24, int(width) * 2, True, close=True)
        panels += [
            "(",
            str(image),
            "-annotate",
            "+5+5",
            "cycles / Landing light / close",
            ")",
        ]
    subprocess.run(
        [
            "magick",
            "-font",
            "DejaVu-Sans",
            "-pointsize",
            "14",
            "-gravity",
            "NorthWest",
            "-fill",
            "white",
            "-undercolor",
            "#151719ee",
            *panels,
            "+append",
            str(out / f"cycles_{file.stem}.png"),
        ],
        check=True,
        timeout=60,
    )


if __name__ == "__main__":
    main()
