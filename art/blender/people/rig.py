"""Match the motion study rest axes to the MHR bind pose and transfer the captured walk."""

from collections import defaultdict

import bpy
import numpy as np
from hands import FINGERS
from mathutils import Matrix, Quaternion, Vector
from model import swap

LIMBS = {"upleg": "thigh", "lowleg": "calf", "uparm": "upperarm", "lowarm": "lowerarm"}
END = {"thigh": "calf", "calf": "foot", "upperarm": "lowerarm", "lowerarm": "hand"}


def local(b):
    return (
        b.parent.matrix_local.inverted() @ b.matrix_local
        if b.parent
        else b.matrix_local.copy()
    )


def create(sc, out, joints, profile, *, retarget=True):
    import hashlib
    import shutil
    import tomllib
    from pathlib import Path

    manifest = Path(__file__).with_name("motion.toml")
    motion = tomllib.loads(manifest.read_text())
    path = out.parent / motion["path"]
    with path.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != motion["sha256"]:
            raise ValueError(
                "The motion study changed. Check its bone order, axes and take before reusing this action."
            )
    shutil.copy(manifest, out)
    with (out / "CREDITS.txt").open("a") as credits:
        credits.write(motion["credit"] + "\n")
    with bpy.data.libraries.load(str(path), link=False) as (src, dst):
        dst.objects = ["cleaned"]
    rig = dst.objects[0]
    sc.collection.objects.link(rig)
    rig.name = profile.NAME.title()
    action = rig.animation_data.action
    rig.animation_data.action = None
    hip_height = rig.data.bones["pelvis"].head_local.z
    bones = rig.data.bones
    assert len(bones) == 64
    old = {b.name: local(b) for b in bones}
    old_ankles = {s: bones["foot_" + s].head_local.z for s in "lr"}
    p = {name: Vector(swap(v[None])[0]) for name, v in joints.items()}
    at = {
        "root": Vector(),
        "pelvis": p["root"],
        "spine_01": p["c_spine1"],
        "spine_02": p["c_spine2"],
        "spine_03": p["c_spine3"],
        "neck_01": p["c_neck"],
        "Head": p["c_head"],
        "jaw": p["c_jaw"],
    }
    rot = {b.name: b.matrix_local.to_3x3().copy() for b in bones}
    for s in "lr":
        for src, bone in {
            **LIMBS,
            "wrist": "hand",
            "clavicle": "clavicle",
            "ball": "ball",
            "foot": "foot",
            "eye": "eye",
        }.items():
            at[bone + "_" + s] = p[s + "_" + src]
        for digit in FINGERS:
            for k in range(1, 4):
                at[f"{digit}_0{k}_{s}"] = p[f"{s}_{digit}{k}"]

        def loc(key, side=s):
            return at[key + "_" + side]

        def frame(x, y):
            return Matrix((x, y, x.cross(y))).transposed()

        up = (loc("lowerarm") - loc("upperarm")).normalized()
        low = (loc("hand") - loc("lowerarm")).normalized()
        hinge = up.cross(low).normalized()
        rot["upperarm_" + s] = frame(hinge, up)
        rot["lowerarm_" + s] = frame(hinge, low)
        along = (loc("middle_01") - loc("hand")).normalized()
        across = loc("index_01") - loc("pinky_01")
        hand = frame(along.cross(across).normalized(), along)
        change = hand @ rot["hand_" + s].transposed()
        rot["hand_" + s] = hand
        for digit in FINGERS:
            for k in range(1, 4):
                n = f"{digit}_0{k}_{s}"
                tip = at[f"{digit}_0{k + 1}_{s}"] if k < 3 else p[f"{s}_{digit}_null"]
                m = change @ rot[n]
                rot[n] = m.col[1].rotation_difference(tip - at[n]).to_matrix() @ m
        # Preserve the library's foot pitch. Only toe-out changes in the bind.
        old_forward = bones["ball_" + s].head_local - bones["foot_" + s].head_local
        forward = loc("ball") - loc("foot")
        old_forward.z = forward.z = 0
        yaw = old_forward.rotation_difference(forward).to_matrix()
        for name in ("foot", "ball"):
            rot[name + "_" + s] = yaw @ rot[name + "_" + s]
        for name in ["thigh", "calf"]:
            n = name + "_" + s
            v = loc(END[name]) - at[n]
            m = rot[n]
            rot[n] = m.col[1].rotation_difference(v).to_matrix() @ m
        for start, end in END.items():
            n = f"{start}_twist_01_{s}"
            at[n] = (
                loc(start)
                if start in ("thigh", "upperarm")
                else (loc(start) + loc(end)) * 0.5
            )
            rot[n] = rot[start + "_" + s]
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for b in rig.data.edit_bones:
        b.matrix = Matrix.Translation(at[b.name]) @ rot[b.name].to_4x4()
    bpy.ops.object.mode_set(mode="OBJECT")
    for b in rig.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    if not retarget:
        # A character with a shared clip needs only the skeleton from this study.
        bpy.data.actions.remove(action)
        bpy.context.view_layer.update()
        return rig, None
    # Store absolute local rotations in each character's own rest frame.
    bag = action.layers[0].strips[0].channelbag(action.slots[0])
    curves = {(c.data_path, c.array_index): c for c in bag.fcurves}
    for name, rest in old.items():
        if name == "root":
            continue
        path = f'pose.bones["{name}"].rotation_quaternion'
        channels = [curves[path, k] for k in range(4)]
        adjust = (
            local(rig.data.bones[name]).to_quaternion().inverted()
            @ rest.to_quaternion()
        )
        for points in zip(*(c.keyframe_points for c in channels)):
            value = adjust @ Quaternion([z.co.y for z in points])
            for key, y in zip(points, value):
                key.co.y = y
    for k in range(3):
        for key in curves['pose.bones["pelvis"].location', k].keyframe_points:
            key.co.y *= at["pelvis"].z / hip_height
    action["strides"] = transfer_contacts(
        curves,
        old,
        old_ankles,
        bones,
        at["pelvis"].z / hip_height,
        profile.SOLE,
        step_scale=getattr(profile, "STEP_SCALE", 1.0),
    )
    for channel in list(bag.fcurves):
        if "_twist_" in channel.data_path or any(
            f'["{n}"]' in channel.data_path for n in ("jaw", "eye_l", "eye_r")
        ):
            bag.fcurves.remove(channel)
    action.name = "Walk"
    sc.render.fps = 30
    sc.frame_start = 0
    sc.frame_end = int(action.frame_range[1])
    bpy.context.view_layer.update()
    return rig, action


def lock_feet(frames, bones, sole):
    """Contact intervals on the 30 Hz cleaned take. Allow the heel to turn around the ball."""
    for side, first, last, mid in [
        ("l", 88, 108, 94),
        ("r", 77, 145, 83),
        ("r", 199, 245, 206),
    ]:
        name = "foot_" + side
        # Centre of the twelve lowest vertices under each metatarsal pad in bind space.
        centre = Vector(sole[side])
        local_point = bones[name].matrix_local.inverted() @ centre
        path = [
            target[side][2] + orientation[name] @ local_point
            for orientation, target in frames
        ]
        for i in range(max(0, first - 5), min(len(frames), last + 6)):
            j = min(last, max(first, i))
            offset = path[mid] - path[j]
            offset.z = 0
            t = 1 - abs(j - i) / 6
            ankle = frames[i][1][side][2]
            ankle += offset * (t * t * (3 - 2 * t))


def short_step(frames, motion, pelvis, bones, factor):
    """Shorten travel and swing together while keeping the toe pad on the ground."""
    origin = pelvis @ Vector([k[0].co.y for k in motion])
    for i, (world, targets) in enumerate(frames):
        centre = pelvis @ Vector([k[i].co.y for k in motion])
        shift = (centre - origin) * (factor - 1)
        shift.z = 0
        for k, value in zip(motion, pelvis.to_3x3().inverted() @ shift):
            k[i].co.y += value
        for side in "lr":
            chain, hip, ankle, _ = targets[side]
            # Preserve the spacing of the hips. Reduce the heel angle
            # around the lower contact point, keeping the foot heading.
            foot = chain[2]
            basis = bones[foot].matrix_local
            rot = world[foot] @ basis.to_quaternion().inverted()
            toe = rot @ Vector((0, -1, 0))
            heading = Matrix.Rotation(np.arctan2(toe.x, -toe.y), 3, "Z").to_quaternion()
            tilted = heading.slerp(rot, factor)
            pads = [Vector((0, y, -basis.translation.z)) for y in (-0.12, 0.06)]
            # A single horizontal anchor avoids a jump of one sole length
            # when the heel and toe swap which one is lowest.
            centre_pad = Vector((0, 0, -basis.translation.z))
            ground = ankle.z + min((rot @ p).z for p in pads)
            offset = heading @ Vector((0.105 if side == "l" else -0.105, 0, 0))
            fixed = origin + offset
            ankle[:] = (
                fixed
                + factor * (ankle + rot @ centre_pad - fixed)
                - tilted @ centre_pad
            )
            ankle.z = (
                min(0, ground)
                + factor * max(0, ground)
                - min((tilted @ p).z for p in pads)
            )
            hip += shift
            world[foot] = tilted @ basis.to_quaternion()


def transfer_contacts(curves, old, ankles, bones, scale, sole, *, step_scale=1.0):
    """Match the cleaned ankle paths with Dad's leg lengths and the captured knee poles."""

    def keys(name, prop, n):
        path = f'pose.bones["{name}"].{prop}'
        return [curves[path, k].keyframe_points for k in range(n)]

    motion = keys("pelvis", "location", 3)
    names = ["pelvis"] + [b + "_" + s for s in "lr" for b in ("thigh", "calf", "foot")]
    rotation = {n: keys(n, "rotation_quaternion", 4) for n in names}
    bind = {n: local(bones[n]) for n in names}
    pelvis = bones["pelvis"].matrix_local
    strides = []
    previous = {}
    frames = []
    for frame in range(len(motion[0])):
        # Absolute orientations are shared. Only segment lengths and the
        # pelvis offset change. Solve both legs before writing any keys back.
        world = {
            "pelvis": pelvis.to_quaternion()
            @ Quaternion([k[frame].co.y for k in rotation["pelvis"]])
        }
        centre = pelvis @ Vector([k[frame].co.y for k in motion])
        targets = {}
        for side in "lr":
            chain = [b + "_" + side for b in ("thigh", "calf", "foot")]
            parent = "pelvis"
            ankle = centre.copy()
            hip = centre + world[parent] @ bind[chain[0]].translation
            for n in chain:
                ankle += world[parent] @ old[n].translation * scale
                world[n] = (
                    world[parent]
                    @ bind[n].to_quaternion()
                    @ Quaternion([k[frame].co.y for k in rotation[n]])
                )
                parent = n
            ankle.z += bones[chain[2]].head_local.z - ankles[side] * scale
            lengths = [bind[k].translation.length for k in chain[1:]]
            targets[side] = chain, hip, ankle, lengths
        frames.append((world, targets))
    if step_scale != 1.0:
        short_step(frames, motion, pelvis, bones, step_scale)
    if sole is not None:
        lock_feet(frames, bones, sole)
    for frame, (world, targets) in enumerate(frames):
        drop = 0.0
        for _, hip, ankle, lengths in targets.values():
            d = hip - ankle
            reach = np.sqrt(
                max(0.0, (sum(lengths) - 0.0002) ** 2 - d.x * d.x - d.y * d.y)
            )
            drop = max(drop, d.z - reach)
        across = (world["pelvis"] @ pelvis.to_quaternion().inverted()) @ Vector(
            (1, 0, 0)
        )
        forward = across.cross(Vector((0, 0, 1))).normalized()
        strides.append(
            float(
                np.clip(
                    (targets["l"][2] - targets["r"][2]).dot(forward) / 0.54, -1.0, 1.0
                )
            )
        )
        dz = Vector((0, 0, float(drop)))
        offset = pelvis.to_3x3().inverted() @ dz
        for k, change in zip(motion, offset):
            k[frame].co.y -= change
        for chain, hip, ankle, (a, b) in targets.values():
            hip -= dz
            u, l, end = chain
            axis = (ankle - hip).normalized()
            distance = (ankle - hip).length
            along = (a * a - b * b + distance * distance) / (2 * distance)
            pole = world[u] @ bind[l].translation
            away = (pole - axis * pole.dot(axis)).normalized()
            knee = (
                hip
                + axis * along
                + away * float(np.sqrt(max(0.0, a * a - along * along)))
            )
            for name, child, v in [(u, l, knee - hip), (l, end, ankle - knee)]:
                original = world[name] @ bind[child].translation
                world[name] = original.rotation_difference(v) @ world[name]
            parent = "pelvis"
            for name in chain:
                q = (world[parent] @ bind[name].to_quaternion()).inverted() @ world[
                    name
                ]
                if name in previous and q.dot(previous[name]) < 0:
                    q.negate()
                previous[name] = q
                for channel, value in zip(rotation[name], q):
                    channel[frame].co.y = value
                parent = name

    return strides


def mapped(name):
    if name in ("body_world", "root", "c_spine0"):
        return "pelvis"
    if name.startswith("c_spine"):
        return "spine_0" + name[-1]
    if name.startswith("c_neck"):
        return "neck_01"
    if name.startswith("c_"):
        return "Head"
    side, key = name.split("_", 1)
    for digit in FINGERS:
        if key.startswith(digit):
            if key.endswith("0"):
                return "hand_" + side
            return digit + "_0" + (key[-1] if key[-1].isdigit() else "3") + "_" + side
    for source, limb in LIMBS.items():
        if key.startswith(source):
            if "_twist" in key:
                section = int(key.split("_twist")[1][0])
                upper = limb in ("thigh", "upperarm")
                if (upper and section <= 2) or (not upper and section >= 2):
                    return limb + "_twist_01_" + side
            return limb + "_" + side
    if key.startswith("wrist"):
        return "hand_" + side
    if key == "clavicle":
        return "clavicle_" + side
    if key == "ball":
        return "ball_" + side
    if key.startswith("eye"):
        return "Head"
    return "foot_" + side


def attach(o, rig, influences):
    o.parent = rig
    groups = {b.name: o.vertex_groups.new(name=b.name) for b in rig.data.bones}
    if isinstance(influences, str):
        groups[influences].add(list(range(len(o.data.vertices))), 1.0, "REPLACE")
    else:
        for index, weights in enumerate(influences):
            mix = sorted(
                ((v, k) for k, v in weights.items() if v > 0.0001), reverse=True
            )[:4]
            total = sum(v for v, k in mix)
            if not total:
                raise ValueError((o.name, index))
            for value, key in mix:
                groups[key].add([index], value / total, "REPLACE")
    o.modifiers.new("Skeleton", "ARMATURE").object = rig


def skin_weights(o, ids, nhead, joints, indices, weights, profile):
    neck_base, neck_span, head_base, head_span = profile.NECK
    influences = []
    names = [mapped(key) for key in joints]
    for vertex, source in zip(o.data.vertices, ids):
        if source < nhead:
            h = float(np.clip((vertex.co.z - head_base) / head_span, 0, 1))
            neck = float(np.clip((vertex.co.z - neck_base) / neck_span, 0, 1))
            influences.append({"Head": h, "neck_01": neck - h, "spine_03": 1 - neck})
        else:
            result = defaultdict(float)
            for k, w in zip(indices[source - nhead], weights[source - nhead]):
                if w > 0:
                    result[names[int(k)]] += float(w)
            influences.append(result)
    fair_join(o.data, ids < nhead, influences, profile.JOIN_BAND)
    return influences


def fair_join(mesh, head, influences, band):
    """Smooth the joined geometry and bone weights together within 45 mm of either rim."""
    from mathutils.kdtree import KDTree
    from sculpt import smooth

    edges = np.empty((len(mesh.edges), 2), dtype=np.int32)
    mesh.edges.foreach_get("vertices", edges.ravel())
    boundary = np.unique(edges[head[edges[:, 0]] != head[edges[:, 1]]])
    tree = KDTree(len(boundary))
    for i in boundary:
        tree.insert(mesh.vertices[int(i)].co, int(i))
    tree.balance()
    xyz = np.array([v.co for v in mesh.vertices])
    distance = np.array(
        [tree.find(p)[2] if band[0] < p[2] < band[1] else 1.0 for p in xyz]
    )
    region = distance < 0.045
    edges = edges[region[edges].any(1)]
    ids, local_edges = np.unique(edges.ravel(), return_inverse=True)
    i, j = local_edges.reshape(-1, 2).T
    src, dst = np.r_[i, j], np.r_[j, i]
    keys = sorted({k for i in ids for k in influences[i]})
    w = np.array([[influences[i].get(k, 0.0) for k in keys] for i in ids])
    rows = np.column_stack((xyz[ids], w))
    fall = 0.56 * smooth(0.045, 0.008, distance[ids, None])
    degree = np.bincount(dst)[:, None]
    for _ in range(14):
        neighbours = np.zeros_like(rows)
        np.add.at(neighbours, dst, rows[src])
        rows += fall * (neighbours / degree - rows)
    for i, p in zip(ids, rows):
        mesh.vertices[int(i)].co = p[:3]
        influences[i] = dict(zip(keys, p[3:]))
    mesh.update()


def carving_hand(left):
    """Resting grip frame and middle knuckle in the tool modeller's coordinates."""
    d = Vector((0.05, -0.968, -0.20) if left else (0.36, -0.84, -0.38)).normalized()
    thumb = Vector((-1, 0, 0.01) if left else (1, 0, 0.05))
    x = d.cross(thumb).normalized()
    basis = Matrix((x, d, x.cross(d))).transposed()
    knuckle = Vector((0.176, -0.531, 0.563) if left else (-0.088, -0.500, 0.704))
    return basis, knuckle


def carving_finger(left, finger):
    """Three phalanx directions around the paddle rim or the knife handle."""
    directions = (
        [(0.02, -0.50, 0.92), (-0.17, 0.26, 1), (-0.24, 0.52, 0.7)]
        if left
        else [(-0.22, -0.10, -0.95), (-0.18, 0.9, -0.31), (0.01, 0.78, 0.68)]
    )
    if finger == "thumb":
        directions = (
            [(0.75, 0.33, 0.62), (0.64, 0.16, 0.73), (0.44, -0.20, 0.65)]
            if left
            else [
                (0.62, -0.83, -0.15),
                (-0.21, -0.8, -0.48),
                (-0.74, -0.05, -0.31),
            ]
        )
    return directions


def sit(rig, cut=(0, 0, 0)):
    bones = rig.pose.bones
    for bone in bones:
        bone.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()

    def aim(name, end, target):
        b = bones[name]
        v = bones[end].head - b.head
        b.matrix = (
            Matrix.Translation(b.head)
            @ v.rotation_difference(Vector(target) - b.head).to_matrix().to_4x4()
            @ b.matrix.to_3x3().to_4x4()
        )
        bpy.context.view_layer.update()

    def rotate(name, x):
        bones[name].rotation_quaternion = Quaternion((1, 0, 0), x)

    b = bones["pelvis"]
    m = b.matrix.copy()
    m = Matrix.Rotation(0.112, 4, "Z") @ m
    # Leave 13 mm between the clothed seat and the stump during
    # descent. Lean into the work to keep the left elbow off its limit.
    m.translation = Vector((0, 0, 0.527))
    b.matrix = m
    rotate("spine_02", 0.36)
    rotate("spine_03", 0.136)
    bones["spine_03"].rotation_quaternion @= Quaternion((0, 0, 1), 0.145)
    bones["spine_03"].rotation_quaternion @= Quaternion((0, 1, 0), -0.09)
    rotate("neck_01", 0.08)
    rotate("Head", 0.056)
    bones["Head"].rotation_quaternion @= Quaternion((0, 0, 1), -0.22)
    bones["Head"].rotation_quaternion @= Quaternion((0, 1, 0), -0.12)
    bpy.context.view_layer.update()
    for s, sign in [("l", 1), ("r", -1)]:
        aim(
            "thigh_" + s,
            "calf_" + s,
            (sign * 0.194, -0.402, 0.485 if s == "l" else 0.487),
        )
        aim(
            "calf_" + s,
            "foot_" + s,
            (0.275, -0.38, 0.074) if s == "l" else (-0.154, -0.502, 0.075),
        )
        aim(
            "foot_" + s,
            "ball_" + s,
            (0.365, -0.491, 0.026) if s == "l" else (-0.147, -0.64, 0.026),
        )
        # Solve the elbow on its two-bone circle. Orient the hand from its
        # middle knuckle and the thumb side, then close each joint in turn.
        left = s == "l"
        hand = bones["hand_" + s]
        shoulder = bones["upperarm_" + s].head.copy()
        elbow = bones["lowerarm_" + s].head.copy()
        l1, l2 = (elbow - shoulder).length, (hand.head - elbow).length
        basis, knuckle = carving_hand(left)
        if not left:
            knuckle += Vector(cut)
        wrist = knuckle - basis @ (
            hand.matrix.to_3x3().inverted() @ (bones["middle_01_" + s].head - hand.head)
        )
        line = wrist - shoulder
        radius = line.length
        axis = line.normalized()
        along = (l1 * l1 - l2 * l2 + radius * radius) / (2 * radius)
        pole = Vector((sign * 0.374, -0.17, 0.69)) - shoulder
        edge = (pole - axis * pole.dot(axis)).normalized()
        pivot = (
            shoulder + axis * along + edge * np.sqrt(max(l1 * l1 - along * along, 0))
        )
        aim("upperarm_" + s, "lowerarm_" + s, pivot)
        aim("lowerarm_" + s, "hand_" + s, wrist)
        hand.matrix = Matrix.Translation(hand.head) @ basis.to_4x4()
        bpy.context.view_layer.update()
        for finger in FINGERS:
            directions = carving_finger(left, finger)
            for k, forward in enumerate(directions, 1):
                b = bones[f"{finger}_0{k}_{s}"]
                r = b.matrix.to_3x3()
                b.matrix = (
                    Matrix.Translation(b.head)
                    @ (
                        r.col[1].rotation_difference(Vector(forward)).to_matrix() @ r
                    ).to_4x4()
                )
                bpy.context.view_layer.update()
        print("knuckle", s, bones["middle_01_" + s].head)
    bpy.context.view_layer.update()
    for n in ["hand_l", "hand_r", "calf_l", "foot_l", "Head"]:
        print("sit", n, bones[n].head)
