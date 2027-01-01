"""Five proofs of Efiong's cloth, for any of his levels, in the clips he keeps.

    blender -b -t 4 --factory-startup --python-exit-code 1 \
      -P art/blender/people/efiong_proof.py -- under dressed/efiong_L1.glb efiong_clips.glb
    ... -- through dressed/efiong_L1.glb efiong_clips.glb
    ... -- covered efiong_clips.glb records dressed/efiong_L0.glb dressed/efiong_L1.glb
    ... -- shown efiong_clips.glb dressed/efiong_L0.glb dressed/efiong_L1.glb
    ... -- tail efiong_clips.glb dressed/efiong_L?.glb

`under` finds the cloth of his chest that lies under his skin, clip by clip.
`through` finds the faded length that stands through the indigo over it, past
the near level, where the two are one mesh. `covered` records what a far camera
first meets on him from every side, and sets each level against the first.
`shown` fails if the rear camera sees skin between the roll and the hem of
any level, or skin or daylight through the rear shoulder. `tail` checks the
right arm against the loose end and measures its fall at every frame.
The first three proofs print their measurements for inspection.
"""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_proof
import studio
from close_hair import read
from lap_shape import accessor
from sash_cover import primitive, skinned


def load(sc, actor, motion, names):
    # Both the shared clips and Efiong's cloth tracks use Dad's rig. The
    # jaw and eyes fit Efiong's own face. Like the eight limb twists, they
    # neither move in this library nor carry a joint that does.
    return clip_proof.load(sc, actor, motion, names, borrowed_rig=True)


KEPT = (
    "idle",
    "idle_look",
    "walk_wrapped",
    "stop",
    "turn_left_45",
    "turn_right_45",
    "turn_left_90",
    "turn_right_90",
    "sit_down",
    "sit",
    "sit_look",
    "get_up",
    "give",
    "take",
    "give_sit",
    "take_sit",
)
TRUNK = (
    "pelvis",
    "spine_01",
    "spine_02",
    "spine_03",
    "neck_01",
    "head",
    "clavicle_l",
    "clavicle_r",
)
LEG = ("thigh", "calf", "foot", "ball")
CLOTHS = ("Lap wrap", "Faded cloth")
# Counted as under his skin, or through his other cloth, past this depth in metres.
UNDER = 0.0015
THROUGH = 0.0005


def lattice(corners, pitch, ends):
    """Points all over triangles, pitch apart: the triangle of each, and its three shares.

    A coarse level has few points of its own, and a flat face between them
    cuts under what the cloth lies over. ends leaves the corners in.
    """
    which, mix = [], []
    for n, (a, b, c) in enumerate(corners):
        longest = max(
            np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b)
        )
        count = max(1, int(np.ceil(longest / pitch)))
        i, j = np.mgrid[0 : count + 1, 0 : count + 1]
        inside = i + j <= count
        if not ends:
            inside &= (
                ~((i == 0) & (j == 0))
                & ~((i == count) & (j == 0))
                & ~((i == 0) & (j == count))
            )
        i, j = i[inside] / count, j[inside] / count
        which.append(np.full(len(i), n))
        mix.append(np.column_stack((1 - i - j, i, j)))
    return np.concatenate(which), np.concatenate(mix)


def under(args):
    """Where the cloth of his chest goes under his skin, in bind and in each kept clip."""
    _, doc, binary = read(args.actor)
    data = binary[8:]
    torso = primitive(doc, "Body")
    skin = accessor(doc, data, torso["attributes"]["POSITION"])
    body_faces = accessor(doc, data, torso["indices"]).reshape(-1, 3)
    # glTF is y up. Only the trunk: nothing of the legs or the head.
    near = np.flatnonzero((skin[:, 1] > 0.9) & (skin[:, 1] < 1.6))
    order = np.full(len(skin), -1)
    order[near] = np.arange(len(near))
    body_faces = order[body_faces]
    body_faces = body_faces[(body_faces >= 0).all(1)]
    # A triangle belongs to a limb when most of its weight is on bones off the
    # trunk. An arm against his cloth is counted apart from his trunk in it.
    names = [doc["nodes"][j].get("name", "") for j in doc["skins"][0]["joints"]]
    on_trunk = np.array([n in TRUNK for n in names])
    joints = accessor(doc, data, torso["attributes"]["JOINTS_0"]).astype(int)[near]
    weights = accessor(doc, data, torso["attributes"]["WEIGHTS_0"]).astype(float)[near]
    weights /= weights.sum(1, keepdims=True)
    limb = (weights * ~on_trunk[joints]).sum(1)[body_faces].mean(1) > 0.5
    body_faces = body_faces.tolist()
    skin_pose = skinned(doc, data, torso, near)
    # The shoulder end now has its own controls. Sample the evaluated
    # cloth so the backswing gets the same clearance as in the engine.
    sc = studio.new(1)
    sc.render.fps = 30
    arm = load(sc, args.actor, args.motion, list(KEPT))
    meshes = {o.data.name: o for o in arm.children_recursive if o.type == "MESH"}
    cloths = {}
    for name in CLOTHS:
        if name not in meshes:
            continue
        mesh = meshes[name].data
        place = np.array([v.co[:] for v in mesh.vertices])
        # Above the roll of his wrapper, the knot counted apart.
        keep = np.flatnonzero((place[:, 2] > 1.085) & (place[:, 2] < 1.45))
        slot = np.full(len(place), -1)
        slot[keep] = np.arange(len(keep))
        tri = slot[triangles(mesh)]
        tri = tri[(tri >= 0).all(1)]
        which, mix = lattice(place[keep][tri], args.pitch, ends=False)
        between = np.einsum("nk,nkd->nd", mix, place[keep][tri[which]])
        cloths[name] = (
            np.concatenate((place[keep], between)),
            keep,
            tri[which],
            mix,
        )
    print(
        "cloth points",
        {k: len(v[0]) for k, v in cloths.items()},
        "skin triangles",
        len(body_faces),
        f"of them {int(limb.sum())} on a limb",
        flush=True,
    )

    def test(arm):
        tree = BVHTree.FromPolygons(
            skin_pose(arm)[0].tolist(), body_faces, all_triangles=True
        )
        out = {}
        for name, (rest, keep, corners, mix) in cloths.items():
            if arm is None:
                q = rest
            else:
                q = posed(meshes[name], bpy.context.evaluated_depsgraph_get())[keep]
                q = np.concatenate((q, np.einsum("nk,nkd->nd", mix, q[corners])))
            depth = np.zeros((2, len(q)))
            for j, point in enumerate(q):
                hit, normal, face, _ = tree.find_nearest(Vector(point), 0.06)
                if hit is not None:
                    depth[int(limb[face]), j] = (Vector(point) - hit).dot(normal)
            out[name], out[name + " in a limb"] = depth
        return out

    per = {"bind": test(None)}
    for name in KEPT:
        end = clip_proof.select_clip(sc, arm, name)
        deep = None
        for t in np.arange(0, end + 0.5, args.step):
            sc.frame_set(int(t))
            now = test(arm)
            deep = (
                now if deep is None else {k: np.minimum(deep[k], now[k]) for k in now}
            )
        per[name] = deep
    for kind in per["bind"]:
        x, y, z = cloths[kind.replace(" in a limb", "")][0].T
        worst = np.min([per[c][kind] for c in KEPT], 0)
        for zone, m in (
            ("knot, above 1.42 m", z > 1.42),
            ("chest and waist", z <= 1.42),
        ):
            k = m & (worst < -UNDER)
            line = f"{kind:22s} {zone:18s} under by over {1000 * UNDER:.1f} mm in a kept clip:"
            line += f" {k.sum():4d} of {m.sum()} points (in bind {(m & (per['bind'][kind] < -UNDER)).sum()})"
            if k.any():
                i = np.flatnonzero(m)[np.argmin(worst[m])]
                line += f", deepest {-1000 * worst[i]:.1f} mm at ({x[i]:+.3f}, {y[i]:+.3f}, {z[i]:.3f})"
            print(line, flush=True)
            for c in KEPT if k.any() else ():
                depth = per[c][kind]
                if (depth[m] < -UNDER).any():
                    i = np.flatnonzero(m)[np.argmin(depth[m])]
                    print(
                        f"    {c:14s} {(depth[m] < -UNDER).sum():4d} under, deepest {-1000 * depth[i]:.1f} mm",
                        f"at ({x[i]:+.3f}, {y[i]:+.3f}, {z[i]:.3f})",
                        flush=True,
                    )


def posed(obj, graph):
    shape = obj.evaluated_get(graph)
    co = np.empty((len(shape.data.vertices), 3), dtype="f")
    shape.data.vertices.foreach_get("co", co.ravel())
    world = np.array(shape.matrix_world)
    return co @ world[:3, :3].T + world[:3, 3]


def triangles(mesh):
    mesh.calc_loop_triangles()
    faces = np.empty((len(mesh.loop_triangles), 3), dtype="i")
    mesh.loop_triangles.foreach_get("vertices", faces.ravel())
    return faces


def through(args):
    """Where the faded length stands through the indigo over it, clip by clip.

    Past the near level the two are one mesh. The faded length is the part
    that reads one place of the weave and is tinted blue.
    """
    sc = studio.new(1)
    sc.render.fps = 30
    arm = load(sc, args.actor, args.motion, list(KEPT))
    meshes = {o.data.name: o for o in sc.objects if o.type == "MESH"}
    cloth, skin = meshes["Lap wrap"], meshes["Body"]
    mesh = cloth.data
    tri = triangles(mesh)
    loops = np.empty((len(mesh.loop_triangles), 3), dtype="i")
    mesh.loop_triangles.foreach_get("loops", loops.ravel())
    colour = mesh.color_attributes[0]
    rgba = np.empty((len(colour.data), 4), dtype="f")
    colour.data.foreach_get("color", rgba.ravel())
    uv = np.empty((len(mesh.loops), 2), dtype="f")
    mesh.uv_layers[0].data.foreach_get("uv", uv.ravel())
    rgb = rgba[loops if colour.domain == "CORNER" else tri][:, :, :3].mean(1)
    band = (
        (np.ptp(uv[loops], axis=1).max(1) < 1e-4)
        & (rgb[:, 2] > 1.5 * rgb[:, 0])
        & (rgb[:, 2] > 0.1)
    )
    if not band.any():
        raise SystemExit(
            "No faded faces in this cloth: the near level keeps them as a mesh of their own"
        )
    rest = np.empty((len(mesh.vertices), 3), dtype="f")
    mesh.vertices.foreach_get("co", rest.ravel())
    faded = tri[band]
    which, mix = lattice(rest[faded], 0.004, ends=True)
    others = tri[~band].tolist()
    body = triangles(skin.data).tolist()
    print(
        f"faded faces {int(band.sum())} of {len(tri)}, {len(which)} points on them",
        flush=True,
    )
    worst = np.zeros(len(which))
    for name in KEPT:
        end = clip_proof.select_clip(sc, arm, name)
        most, count, where = 0.0, 0, None
        for t in np.arange(0, end + 0.5, args.step):
            sc.frame_set(int(t))
            graph = bpy.context.evaluated_depsgraph_get()
            q = posed(cloth, graph)
            panel = BVHTree.FromPolygons(q.tolist(), others, all_triangles=True)
            him = BVHTree.FromPolygons(
                posed(skin, graph).tolist(), body, all_triangles=True
            )
            points = np.einsum("nk,nkd->nd", mix, q[faded[which]])
            deep = np.zeros(len(points))
            for n, point in enumerate(points):
                # Into him from the point: the indigo there is under the faded length.
                hit = panel.ray_cast(
                    Vector(point), -him.find_nearest(Vector(point))[1], 0.025
                )
                if hit[0] is not None:
                    deep[n] = hit[3]
            worst = np.maximum(worst, deep)
            count = max(count, int((deep > THROUGH).sum()))
            if deep.max() > most:
                most, where = (
                    deep.max(),
                    (int(t), points[deep.argmax()].round(3).tolist()),
                )
        print(
            f"{name:14s} most points through at once {count:5d} ({count * 0.08:.1f} cm2),",
            f"deepest {1000 * most:5.1f} mm at frame and place {where}",
            flush=True,
        )
    print(
        f"all: {(worst > THROUGH).sum()} of {len(worst)} points ever through, deepest {1000 * worst.max():.1f} mm",
        flush=True,
    )


POSES = (
    ("idle", 0.0),
    ("idle_look", 0.5),
    ("walk_wrapped", 0.15),
    ("walk_wrapped", 0.45),
    ("walk_wrapped", 0.75),
    ("turn_left_90", 0.5),
    ("give", 0.55),
    ("take", 0.75),
    ("sit_down", 0.4),
    ("sit_down", 0.75),
    ("sit", 0.1),
    ("sit_look", 0.5),
    ("give_sit", 0.55),
    ("get_up", 0.5),
)
VIEWS = tuple(
    (azimuth, elevation) for elevation in (-10, 10, 35) for azimuth in range(0, 360, 30)
)
HALF_WIDTH, LOW, HIGH, FAR = 0.55, 0.05, 1.55, 3.0
# What a line meets first: his cloth, skin from outside, his head, skin from inside, nothing.
CLOTH, TRUNK_SKIN, LEG_SKIN, HEAD, INSIDE_TRUNK, INSIDE_LEG, NOTHING = (
    0,
    1,
    2,
    8,
    5,
    6,
    255,
)


def skin_parts(obj, faces):
    # Trunk, leg or arm, by where most of a triangle's weight is.
    share = np.zeros((len(obj.data.vertices), 3))
    column = {
        group.index: 0
        if group.name in TRUNK
        else 1
        if group.name.startswith(LEG)
        else 2
        for group in obj.vertex_groups
    }
    for vertex in obj.data.vertices:
        for g in vertex.groups:
            share[vertex.index, column[g.group]] += g.weight
    return (share[faces].sum(1).argmax(1) + 1).astype("u1")


def record(actor, motion, pitch):
    """What level lines from a far camera first meet, and how far along, for every pose and side.

    The grid is the same for every level: around his pelvis, from 0.05 m to
    1.55 m. His skin is cut away where his cloth always hides it, so a line
    that gets past his cloth there meets the inside of his skin.
    """
    us = np.arange(-HALF_WIDTH, HALF_WIDTH + 1e-9, pitch)
    vs = np.arange(LOW, HIGH + 1e-9, pitch) - 0.8
    sc = studio.new(1)
    sc.render.fps = 30
    arm = load(sc, actor, motion, sorted({name for name, _ in POSES}))
    # His hair is cards, and hides nothing of his cloth. His head closes his neck.
    parts = [
        o
        for o in arm.children_recursive
        if o.type == "MESH" and o.data.name not in ("Coils", "Whiskers")
    ]
    topology, kinds = [], []
    for obj in parts:
        faces = triangles(obj.data)
        topology.append((obj, faces))
        if obj.data.name in CLOTHS:
            kinds.append(np.full(len(faces), CLOTH, dtype="u1"))
        elif obj.data.name != "Body":
            kinds.append(np.full(len(faces), HEAD, dtype="u1"))
        else:
            kinds.append(skin_parts(obj, faces))
    kind_of = np.concatenate(kinds)
    seen = np.full((len(POSES), len(VIEWS), len(vs), len(us)), NOTHING, dtype="u1")
    depth = np.zeros(seen.shape, dtype="f2")
    for p, (clip, part) in enumerate(POSES):
        end = clip_proof.select_clip(sc, arm, clip)
        sc.frame_set(round(part * end))
        graph = bpy.context.evaluated_depsgraph_get()
        points, faces, base = [], [], 0
        for obj, tri in topology:
            points.append(posed(obj, graph))
            faces.append(tri + base)
            base += len(points[-1])
        points = np.concatenate(points)
        tree = BVHTree.FromPolygons(
            points.tolist(), np.concatenate(faces).tolist(), all_triangles=True
        )
        centre = np.array(
            (arm.matrix_world @ arm.pose.bones["pelvis"].matrix).translation
        )
        centre[2] = 0.8
        for d, (azimuth, elevation) in enumerate(VIEWS):
            a, e = np.radians(azimuth), np.radians(elevation)
            way = np.array((-np.cos(e) * np.sin(a), np.cos(e) * np.cos(a), -np.sin(e)))
            right = np.array((np.cos(a), np.sin(a), 0.0))
            up = np.cross(right, way)
            pu, pv = (points - centre) @ right, (points - centre) @ up
            start, go = centre - FAR * way, tuple(way)
            for r in np.flatnonzero((vs > pv.min() - pitch) & (vs < pv.max() + pitch)):
                for c in np.flatnonzero(
                    (us > pu.min() - pitch) & (us < pu.max() + pitch)
                ):
                    hit, normal, face, far = tree.ray_cast(
                        tuple(start + up * vs[r] + right * us[c]), go
                    )
                    if hit is None:
                        continue
                    kind = kind_of[face]
                    if kind in (TRUNK_SKIN, LEG_SKIN, 3) and normal.dot(go) > 0:
                        kind += 4
                    seen[p, d, r, c] = kind
                    depth[p, d, r, c] = far - FAR
        print(f"{actor.name}: {clip} at {part}", flush=True)
    return seen, depth


def covered(args):
    """Record each level, then set every level after the first against the first.

    Areas are square centimetres of the picture plane. A place counts where
    the first level shows cloth there and for two grid cells around it, so
    that the outline of a coarser cloth moving by a centimetre is not counted
    as him showing.
    """
    args.records.mkdir(parents=True, exist_ok=True)
    cell = args.pitch**2 * 1e4
    pictures = len(POSES) * len(VIEWS)

    def worst(mask):
        per = mask.sum((-2, -1)) * cell
        p, d = np.unravel_index(per.argmax(), per.shape)
        return (
            f"{per.sum() / pictures:6.2f} cm2 a picture, over 1 cm2 in {(per > 1).sum():3d} of {pictures},"
            f" most {per.max():6.1f} in {POSES[p][0]} at {POSES[p][1]} from {VIEWS[d][0]} deg, {VIEWS[d][1]} up"
        )

    first = None
    for actor in args.actors:
        saved = args.records / f"covered_{actor.stem}.npz"
        if args.keep and saved.exists():
            data = np.load(saved)
            seen, depth = data["seen"], data["depth"]
        else:
            seen, depth = record(actor, args.motion, args.pitch)
            np.savez(saved, seen=seen, depth=depth, pitch=args.pitch)
        depth = depth.astype("f4")
        print(
            f"{actor.name}: {(seen != NOTHING).sum() * cell / pictures:.0f} cm2 of him in the average picture,",
            f"{(seen == CLOTH).sum() * cell / pictures:.0f} of it cloth",
        )
        print(
            f"  the inside of his skin met first, trunk: {worst(seen == INSIDE_TRUNK)}"
        )
        print(f"  the inside of his skin met first, leg:   {worst(seen == INSIDE_LEG)}")
        if first is None:
            first = (seen == CLOTH, depth)
            cloth = first[0].copy()
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    cloth &= np.roll(np.roll(first[0], dr, -2), dc, -1)
            continue
        print(
            f"  where {args.actors[0].name} shows cloth ({cloth.sum() * cell / pictures:.0f} cm2 a picture):"
        )
        for code, name in (
            (TRUNK_SKIN, "trunk skin"),
            (LEG_SKIN, "leg skin"),
            (INSIDE_TRUNK, "inside of trunk"),
            (INSIDE_LEG, "inside of leg"),
            (NOTHING, "nothing (a hole)"),
        ):
            print(f"    {name:18s} {worst(cloth & (seen == code))}")
        print(
            f"    {'cloth 4 cm deeper':18s} {worst(cloth & (seen == CLOTH) & (depth - first[1] > 0.04))}",
            flush=True,
        )


def shoulder_rays(pitch):
    """Look straight at the back of the deltoid, just below the knot, in bind axes."""
    x, z = np.mgrid[-0.204:-0.122:pitch, 1.315:1.403:pitch]
    return np.stack((x, np.full_like(x, 0.27), z), axis=-1).reshape(-1, 3)


def shown(args):
    """Measure skin directly through the back of the wrapper, including cut edges.

    The waist itself has no skin left. A line through a gap can reach the
    inside of a knee. Count either face of the first skin the camera meets.
    Follow the pelvis with the close rear camera, looking down from the same
    angle as the seated picture. Measure on the plane of the cloth, in cm².
    """
    if args.step < 1 or not 0 < args.pitch <= 0.01:
        raise ValueError("Use a positive frame step and a camera pitch up to 1 cm")
    failed = False
    # Metres relative to the pelvis. Stay inside the sides of the wrapper.
    eye = np.array([0, 2.6, 0.73])
    aim = np.array([0, 0.12, -0.02])
    forward = aim - eye
    distance = np.linalg.norm(forward)
    forward /= distance
    up = np.array([0, forward[2], -forward[1]])
    across = np.arange(-0.12, 0.12, args.pitch)
    # Test the whole library, even takes outside the usual selection.
    clips = [track["name"] for track in read(args.motion)[1]["animations"]]
    if not clips:
        raise ValueError("The motion library contains no clips")
    origin = Vector(eye)
    shoulder = shoulder_rays(args.pitch)
    for actor in args.actors:
        sc = studio.new(1)
        sc.render.fps = 30
        arm = load(sc, actor, args.motion, clips)
        meshes = {o.data.name: o for o in arm.children_recursive if o.type == "MESH"}
        body, cloth = meshes["Body"], meshes["Lap wrap"]
        skin = triangles(body.data)
        # His hands swing in front of the cloth. They occlude it legitimately.
        hidden = np.isin(skin_parts(body, skin), (TRUNK_SKIN, LEG_SKIN))
        faces = np.vstack((skin, triangles(cloth.data) + len(body.data.vertices)))
        # The wrapper occupies the bottom rectangle of Drape. Its last row
        # gives the hem, which moves up the legs as he sits.
        mesh = cloth.data
        uv = mesh.uv_layers[1].data
        hem = np.unique(
            [
                loop.vertex_index
                for loop in mesh.loops
                if 0.64 < uv[loop.index].uv.y < 0.66
            ]
        )
        hip = arm.pose.bones["pelvis"]
        clavicle = arm.pose.bones["clavicle_r"]
        for clip in clips:
            end = round(clip_proof.select_clip(sc, arm, clip))
            most = 0
            worst = 0
            exposed = (0, 0, 0, 0)
            # The fold changes quickly as he sits or rises. Include the
            # held camera frame at one second as well as the last key.
            step = 1 if clip in ("sit_down", "get_up") else args.step
            for frame in sorted({*range(0, end, step), min(30, end), end}):
                sc.frame_set(frame)
                graph = bpy.context.evaluated_depsgraph_get()
                # Follow turns, keeping the camera upright.
                matrix = (
                    arm.matrix_world @ hip.matrix @ hip.bone.matrix_local.inverted()
                )
                back = matrix.to_3x3() @ Vector((0, 1, 0))
                back.z = 0
                back.normalize()
                axes = np.array([(back.y, -back.x, 0), back, (0, 0, 1)])
                centre = np.array(arm.matrix_world @ hip.head)
                points = np.vstack((posed(body, graph), posed(cloth, graph)))
                points = (points - centre) @ axes.T
                tree = BVHTree.FromPolygons(
                    points.tolist(), faces.tolist(), all_triangles=True
                )
                # Stop at the shoulder centre so the front wrap cannot hide a hole.
                joint = np.array(
                    arm.matrix_world
                    @ clavicle.matrix
                    @ clavicle.bone.matrix_local.inverted()
                )
                rotation = axes @ joint[:3, :3]
                starts = shoulder @ rotation.T + axes @ (joint[:3, 3] - centre)
                direction = Vector(-rotation[:, 1])
                bare = holes = 0
                for ray in starts.tolist():
                    face = tree.ray_cast(ray, direction, 0.27)[2]
                    if face is None:
                        holes += 1
                    elif face < len(skin):
                        bare += 1
                exposed = max(exposed, (bare + holes, bare, holes, frame))
                edge = points[hem + len(body.data.vertices)] - eye
                low = (distance * (edge @ up) / (edge @ forward)).max()
                if low >= 0.12:
                    raise ValueError(
                        f"No wrapper between hem and roll in {clip} at {frame}"
                    )
                hits = 0
                for height in np.arange(low + args.pitch, 0.12, args.pitch):
                    line = Vector(aim - eye + height * up)
                    for x in across:
                        line.x = x
                        face = tree.ray_cast(origin, line)[2]
                        if face is not None and face < len(skin) and hidden[face]:
                            hits += 1
                if clip == "sit" and frame == 30:
                    print(
                        f"{actor.name} rear at 1 s: {hits * args.pitch**2 * 1e4:.3f} cm2",
                        flush=True,
                    )
                if hits > most:
                    most, worst = hits, frame
            print(
                f"{actor.name} {clip:16s} {most * args.pitch**2 * 1e4:.3f} cm2 at frame {worst} "
                f"shoulder skin {exposed[1] * args.pitch**2 * 1e4:.3f} cm2 "
                f"open {exposed[2] * args.pitch**2 * 1e4:.3f} cm2 at frame {exposed[3]}",
                flush=True,
            )
            failed |= most > 0 or exposed[0] > 0
    if failed:
        raise SystemExit("Exposed skin or open cloth at the wrapper or rear shoulder")


def tail_meshes(actor, mesh):
    """Find the disjoint loose end and the skin of his right arm in the export."""
    import efiong_wrap

    _, doc, binary = read(actor)
    data = binary[8:]
    body = primitive(doc, "Body")

    def field(part, name):
        return accessor(doc, data, part["attributes"][name])

    def faces(part):
        return accessor(doc, data, part["indices"]).reshape(-1, 3)

    # Use Blender's vertex order for the evaluated cloth, including shape keys.
    loops = np.array([loop.vertex_index for loop in mesh.loops])
    uv = np.zeros((len(mesh.vertices), 2))
    uv[loops] = [loop.uv[:] for loop in mesh.uv_layers[1].data]
    u, v = efiong_wrap.LIT
    lit = np.all(abs(uv - (u, v)) < 1e-5, axis=1)
    cloth = triangles(mesh)
    cloth = cloth[lit[cloth].all(1)]
    # Follow the lit island in from beyond the shoulder, including the turned rim.
    keep = lit & np.array([vertex.co.x < -0.225 for vertex in mesh.vertices])
    if not keep[cloth].any():
        raise ValueError("Missing right shoulder tail")
    while True:
        reached = cloth[keep[cloth].any(1)]
        if keep[reached].all():
            break
        keep[reached] = True
    ids, tri = np.unique(reached, return_inverse=True)
    tri = tri.reshape(-1, 3)
    # Include the transition at the shoulder and the bent forearm.
    joints = [doc["nodes"][j]["name"] for j in doc["skins"][0]["joints"]]
    right = np.array(
        [
            name.startswith(("upperarm", "lowerarm")) and name.endswith("_r")
            for name in joints
        ]
    )
    share = (right[field(body, "JOINTS_0")] * field(body, "WEIGHTS_0")).sum(1)
    skin = faces(body)
    indices, arm_faces = np.unique(
        skin[(share[skin] > 0.1).any(1)], return_inverse=True
    )
    if not len(indices):
        raise ValueError("Missing right arm")
    arm_faces = arm_faces.reshape(-1, 3).tolist()
    follow = skinned(doc, data, body, indices)
    along = np.empty(len(mesh.vertices))
    along[loops] = [loop.uv.y for loop in mesh.uv_layers[0].data]
    down = along[ids]
    return (
        follow,
        arm_faces,
        ids,
        tri,
        np.isclose(down, down.min()),
        np.isclose(down, down.max()),
    )


def tail(args):
    """Check triangle crossings and measure clearance on every frame of every clip."""
    clips = [track["name"] for track in read(args.motion)[1]["animations"]]
    if not clips:
        raise ValueError("The motion library contains no clips")
    failed = False
    for actor in args.actors:
        sc = studio.new(1)
        sc.render.fps = 30
        arm = load(sc, actor, args.motion, clips)
        cloth = next(
            o
            for o in arm.children_recursive
            if o.type == "MESH" and o.data.name == "Lap wrap"
        )
        follow, arm_faces, ids, tri, top, bottom = tail_meshes(actor, cloth.data)
        rest = np.array([v.co[:] for v in cloth.data.vertices])[ids]
        which, mix = lattice(rest[tri], 0.008, ends=False)
        polygons = tri.tolist()
        for clip in clips:
            end = round(clip_proof.select_clip(sc, arm, clip))
            worst = gap = angle = contact = (0.0, 0)
            crossings = 0
            for frame in range(end + 1):
                sc.frame_set(frame)
                skin = BVHTree.FromPolygons(
                    follow(arm)[0].tolist(), arm_faces, all_triangles=True
                )
                points = posed(cloth, bpy.context.evaluated_depsgraph_get())[ids]
                axis = points[bottom].mean(0) - points[top].mean(0)
                angle = max(
                    angle,
                    (np.degrees(np.arctan2(np.linalg.norm(axis[:2]), -axis[2])), frame),
                )
                nearest = float("inf")
                sheet = BVHTree.FromPolygons(
                    points.tolist(), polygons, all_triangles=True
                )
                hits = skin.overlap(sheet)
                crossings += bool(hits)
                inside = outside = 0.0
                between = np.einsum("ij,ijk->ik", mix, points[tri[which]])
                for point in np.vstack((points, between)).tolist():
                    hit, normal, _, distance = skin.find_nearest(point)
                    nearest = min(nearest, distance)
                    if hits and normal.dot(Vector(point) - hit) < 0:
                        inside = max(inside, distance)
                    else:
                        outside = max(outside, distance)
                worst = max(worst, (inside, frame))
                gap = max(gap, (outside, frame))
                contact = max(contact, (nearest, frame))
            print(
                f"{actor.name} {clip} frames {end + 1} crossing {crossings} "
                f"penetration {1000 * worst[0]:.2f} mm at {worst[1]} "
                f"gap {1000 * gap[0]:.2f} mm at {gap[1]} "
                f"nearest {1000 * contact[0]:.2f} mm at {contact[1]} "
                f"angle {angle[0]:.2f} deg at {angle[1]}",
                flush=True,
            )
            # A reach must open space at the tip. Check that the shoulder
            # stays close and the tail never follows the arm to horizontal.
            limit = 20 if clip in ("sit", "sit_look", "give_sit", "take_sit") else 60
            failed |= bool(crossings) or contact[0] > 0.030 or angle[0] > limit
    if failed:
        raise SystemExit("Shoulder tail crosses, detaches or lifts too far")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    checks = parser.add_subparsers(dest="check", required=True)
    one = checks.add_parser("under", help="cloth of his chest under his skin")
    one.add_argument("actor", type=Path, help="a dressed level")
    one.add_argument("motion", type=Path, help="his own clips with cloth controls")
    one.add_argument("--step", type=int, default=6, help="frames between samples")
    one.add_argument(
        "--pitch", type=float, default=0.006, help="metres between points on a face"
    )
    one.set_defaults(run=under)
    two = checks.add_parser("through", help="the faded length through the indigo")
    two.add_argument("actor", type=Path, help="a dressed level past the near one")
    two.add_argument(
        "motion", type=Path, help="his own clips, written beside the dressed levels"
    )
    two.add_argument("--step", type=int, default=6, help="frames between samples")
    two.set_defaults(run=through)
    three = checks.add_parser(
        "covered", help="what a far camera meets first, level against level"
    )
    three.add_argument(
        "motion", type=Path, help="his own clips, written beside the dressed levels"
    )
    three.add_argument("records", type=Path, help="a folder for each level's record")
    three.add_argument(
        "actors", type=Path, nargs="+", help="dressed levels, the nearest first"
    )
    three.add_argument(
        "--pitch", type=float, default=0.006, help="metres between lines"
    )
    three.add_argument(
        "--keep", action="store_true", help="read a record that is already there"
    )
    three.set_defaults(run=covered)
    four = checks.add_parser("shown", help="exposure at the rear shoulder and wrapper")
    four.add_argument(
        "motion", type=Path, help="his own clips, written beside the dressed levels"
    )
    four.add_argument("actors", type=Path, nargs="+", help="dressed levels")
    four.add_argument(
        "--pitch", type=float, default=0.001, help="metres between camera rays"
    )
    four.add_argument("--step", type=int, default=6, help="frames between samples")
    four.set_defaults(run=shown)
    five = checks.add_parser("tail", help="right shoulder tail against the moving arm")
    five.add_argument("motion", type=Path)
    five.add_argument("actors", type=Path, nargs="+")
    five.set_defaults(run=tail)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.run(args)


if __name__ == "__main__":
    main()
