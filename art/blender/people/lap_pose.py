"""Settle one seated pose on the fitted body, for a single reusable lap shape."""

import argparse
import os
import sys
from pathlib import Path
from time import monotonic

import bpy
import numpy as np
from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).parent))
import clip_proof
import resting_lap
import studio

WIDTH = 1.54
LENGTH = 0.85
BONES = ["pelvis", "thigh_l", "thigh_r", "calf_l", "calf_r"]


def pattern(columns):
    """Unroll a 28 cm overlap at the hem, with the free edge on his left."""
    from sculpt import smooth

    rows = round(columns * LENGTH / WIDTH)
    v, u = np.mgrid[0 : 1 : complex(rows + 1), 0 : 1 : complex(columns + 1)]
    taper = smooth(0, 0.23, v)
    spread = smooth(0.22, 0.83, v)
    rx = 0.157 + 0.040 * taper + 0.020 * spread
    ry = 0.119 + 0.050 * taper + 0.012 * spread
    # Equal distance along each ellipse, with a gap between the two layers.
    theta = np.linspace(-4, 10, 801)
    start = np.empty((*u.shape, 3))
    for i in range(len(v)):
        x, y = rx[i, 0] * np.sin(theta), -ry[i, 0] * np.cos(theta)
        arc = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
        a = np.interp(
            (u[i] - 0.5) * WIDTH + np.interp(np.pi + 0.08, theta, arc), arc, theta
        )
        offset = 0.018 * (u[i] - 0.5)
        start[i, :, 0] = (rx[i] + offset) * np.sin(a)
        start[i, :, 1] = -0.017 + 0.032 * taper[i] - (ry[i] + offset) * np.cos(a)
        start[i, :, 2] = 1.012 - 0.013 * np.cos(a) - LENGTH * v[i]
    return start, u, v


def collider(arm, profile):
    """Use the complete fitted body, before the game mesh loses hidden thighs."""
    import bake
    import bmesh
    import model
    import rig
    import work

    body, head, landmarks, _, _, joints, ids, weights, _, _ = model.build(
        profile, studio.simple("Collision", (0.3, 0.3, 0.3), 0.8)
    )
    if hasattr(profile, "reach"):
        original = profile.reach(body, joints)
    else:
        original = joints.copy()
        work.reach(body, joints)
        work.sculpt(body, joints, landmarks)
    work.fit_rig(joints, original, getattr(profile, "FRAME", profile.BODY))
    body.modifiers.clear()
    bm = bmesh.new()
    try:
        bm.from_mesh(body.data)
        bmesh.ops.delete(
            bm, geom=[v for v in bm.verts if v.co.z > 1.53], context="VERTS"
        )
        bm.to_mesh(body.data)
    finally:
        bm.free()
    rig.attach(
        body,
        arm,
        rig.skin_weights(
            body,
            bake.source_indices(body.data),
            len(head),
            joints,
            ids,
            weights,
            profile,
        ),
    )
    body.hide_render = True
    print("Complete body collider", len(body.data.vertices), "points", flush=True)
    return body


def average(sc, arm, name):
    """Mean local translation and hemisphere-aligned quaternion for each joint."""
    end = clip_proof.select_clip(sc, arm, name)
    bones = list(arm.pose.bones)
    keys = []
    for t in np.linspace(0, end, round(end) + 1):
        sc.frame_set(int(t), subframe=t % 1)
        keys.append([[*b.location, *b.rotation_quaternion] for b in bones])
    keys = np.array(keys)
    rot = keys[:, :, 3:]
    rot *= np.where((rot * rot[0]).sum(-1) < 0, -1, 1)[:, :, None]
    arm.animation_data_clear()
    result = {}
    for b, values in zip(bones, keys.mean(axis=0), strict=True):
        b.location = values[:3]
        b.rotation_mode = "QUATERNION"
        b.rotation_quaternion = Quaternion(values[3:]).normalized()
        result[b.name] = b.matrix_basis.copy()
    bpy.context.view_layer.update()
    return result


def position(arm, pose, hands):
    """Lower the hips first. Ease the forearms down from just above the thighs."""
    elbow = {}
    for name in hands:
        forearm = arm.pose.bones[name].parent
        direction = arm.pose.bones[name].tail - forearm.head
        axis = direction.cross(Vector((0, 0, 1))).normalized()
        basis = forearm.matrix.to_quaternion()
        elbow[forearm.name] = basis.inverted() @ Quaternion(axis, 0.34) @ basis
    for frame in (1, 9, 18, 27, 36, 49, 57, 65, 73):
        t = min(1, (frame - 1) / 35)
        t = t * t * (3 - 2 * t)
        reach = max(0, min(1, (73 - frame) / 24))
        reach = reach * reach * (3 - 2 * reach)
        for name, matrix in pose.items():
            bone = arm.pose.bones[name]
            target = matrix.to_quaternion()
            if name in elbow:
                target = target @ Quaternion().slerp(elbow[name], reach)
            bone.rotation_quaternion = Quaternion().slerp(target, t)
            bone.keyframe_insert(data_path="rotation_quaternion", frame=frame)
            if name == "pelvis":
                axes = bone.bone.matrix_local.to_3x3()
                end = axes @ matrix.translation
                start = Vector((0, -0.43, 0))
                part = start.lerp(end, np.sin(t * np.pi / 2))
                part.z = end.z * (1 - np.cos(t * np.pi / 2))
                bone.location = axes.inverted() @ part
                bone.keyframe_insert(data_path="location", frame=frame)


def place(person, pose, hands, *, start, uv, width, length):
    """Return a single posed grid. Use a disposable skinned collider and rig."""
    import rig
    from sculpt import smooth
    from wrap import panel

    arm = person.parent
    sc = bpy.context.scene
    sc.frame_start = 1
    sc.frame_end = 168
    position(arm, pose, hands)
    sc.frame_set(1)
    digits = {
        b.name
        for h in hands
        for b in [arm.data.bones[h], *arm.data.bones[h].children_recursive]
    }
    indices = {g.index for g in person.vertex_groups if g.name in digits}
    margin = person.vertex_groups.new(name="Fingers and palms")
    ids = [
        v.index
        for v in person.data.vertices
        if sum(g.weight for g in v.groups if g.group in indices) > 0.2
    ]
    if not ids:
        raise ValueError("Missing hand weights on the collision mesh")
    margin.add(ids, 1.0, "REPLACE")
    puff = person.modifiers.new("Finger clearance", "DISPLACE")
    puff.direction = "NORMAL"
    puff.vertex_group = margin.name
    puff.strength = 0.0035
    puff.mid_level = 0
    person.modifiers.new("Body", "COLLISION")
    person.collision.thickness_outer = 0.003
    person.collision.cloth_friction = 2
    lap = panel("Lap wrap", start, uv, None)
    rig.attach(lap, arm, "pelvis")
    tie = lap.vertex_groups.new(name="Hidden tie")
    cols = start.shape[1]
    for row, d in enumerate(uv[:, 0, 1] * length):
        if d >= 0.086:
            break
        tie.add(
            list(range(row * cols, (row + 1) * cols)),
            float(smooth(0.086, 0.026, d)),
            "REPLACE",
        )
    sim = lap.modifiers.new("Drape", "CLOTH")
    cfg = sim.settings
    cfg.vertex_group_mass = tie.name
    cfg.quality = 12
    cfg.mass = 270 * width * length / np.prod(start.shape[:2])
    cfg.tension_stiffness = 72
    cfg.compression_stiffness = 24
    cfg.shear_stiffness = 16
    cfg.tension_damping = 12
    cfg.compression_damping = 12
    cfg.shear_damping = 10
    cfg.bending_stiffness = 0.046
    cfg.bending_damping = 1.4
    cfg.air_damping = 16
    contact = sim.collision_settings
    contact.collision_quality = 7
    contact.distance_min = 0.0025
    contact.use_self_collision = True
    contact.self_distance_min = 0.003
    sim.point_cache.frame_start = 1
    sim.point_cache.frame_end = sc.frame_end
    graph = bpy.context.evaluated_depsgraph_get()
    prev = start
    steady = 0
    then = monotonic()
    print("Drape", start.shape, "hand collider", len(ids), "vertices", flush=True)
    for frame in range(1, sc.frame_end + 1):
        sc.frame_set(frame)
        sheet = lap.evaluated_get(graph)
        points = np.empty_like(start, dtype="f")
        sheet.data.vertices.foreach_get("co", points.ravel())
        if not np.isfinite(points).all() or np.ptp(points, axis=(0, 1)).max() > 2:
            raise ValueError(f"Unstable seated cloth at {frame}")
        speed = np.percentile(np.linalg.norm(points - prev, axis=2), 99) * 1000
        if frame % 10 == 0 or frame == sc.frame_end:
            print(
                "Pose",
                frame,
                "s",
                round(monotonic() - then, 1),
                "p99 mm/frame",
                round(speed, 3),
                "hem z",
                np.round(np.percentile(points[-1, :, 2], [0, 50, 100]), 3),
                flush=True,
            )
        steady = steady + 1 if frame >= 85 and speed < 0.5 else 0
        if steady >= 6:
            break
        prev = points
    print("End pose", frame, "p99 mm/frame", round(speed, 3), flush=True)
    return points


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("actor", type=Path)
    parser.add_argument("motion", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--placed", type=Path, help="Reuse a saved initial drape for this exact pose"
    )
    parser.add_argument(
        "--save-placed", type=Path, help="Keep the first physics pass for fitting"
    )
    parser.add_argument("--profile", default="dad", help="Whose body the cloth is on")
    parser.add_argument(
        "--fitted",
        action="store_true",
        help="Lay the slack beside the thighs in broad folds on this wearer's body",
    )
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    os.environ["PEOPLE_SOURCES"] = str(
        args.actor.resolve().parent.parent / "people-study/downloads"
    )
    sc = studio.new(1)
    sc.render.fps = 30
    arm = clip_proof.load(
        sc, args.actor, args.motion, ["sit"], borrowed_rig=args.profile == "efiong"
    )
    skin = next(o for o in sc.objects if o.type == "MESH" and o.data.name == "Body")
    for obj in list(sc.objects):
        if obj not in (arm, skin):
            bpy.data.objects.remove(obj, do_unlink=True)
    skin.hide_render = True
    pose = average(sc, arm, "sit")
    expected = np.stack(
        [
            np.array(
                arm.pose.bones[b].matrix @ arm.data.bones[b].matrix_local.inverted()
            )[:3]
            for b in BONES
        ]
    )
    person = seat = None
    if args.fitted or not args.placed:
        import importlib

        # bases reads PEOPLE_SOURCES when sitting first imports the model.
        import sitting

        person = collider(arm, importlib.import_module(args.profile))
        seat = sitting.block()
    if args.placed:
        with np.load(args.placed) as old:
            if (
                not np.allclose(old["matrices"][0], expected, atol=2e-5)
                or old["bones"].tolist() != BONES
            ):
                raise ValueError("Initial drape belongs to another pose")
            placed = old["positions"][0]
    else:
        start, u, v = pattern(68)
        # Put more of the original cut over the fronts of both thighs.
        # Catch the two layers inside the same fold beneath the belt.
        from sculpt import smooth

        y0 = -0.017 + 0.032 * smooth(0, 0.23, v)
        start[:, :, 0] *= 1 - 0.042 * smooth(0.65, 0.15, v)
        start[:, :, 1] = y0 + (start[:, :, 1] - y0) * (1 - 0.065 * smooth(0.8, 0.2, v))
        placed = place(
            person,
            pose,
            ["hand_l", "hand_r"],
            start=start,
            uv=np.stack((u, v), 2),
            width=WIDTH,
            length=LENGTH,
        )
    actual = np.stack(
        [
            np.array(
                arm.pose.bones[b].matrix @ arm.data.bones[b].matrix_local.inverted()
            )[:3]
            for b in BONES
        ]
    )
    print("Pose error", np.abs(actual - expected).max(), flush=True)
    if not np.allclose(expected, actual, atol=2e-5):
        raise ValueError("Settled pose moved")
    if args.save_placed:
        np.savez(
            args.save_placed, positions=placed[None], matrices=actual[None], bones=BONES
        )
    skin_pose = {
        b.name: b.matrix @ b.bone.matrix_local.inverted() for b in arm.pose.bones
    }
    result = resting_lap.drape(
        skin,
        skin_pose,
        placed,
        (44, 75),
        fitted=(person, seat) if args.fitted else None,
    )
    np.savez(args.output, positions=result[None], matrices=actual[None], bones=BONES)


if __name__ == "__main__":
    main()
