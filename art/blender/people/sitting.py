"""Lower a dressed figure onto the Landing's chopping block in Blender."""

import hashlib
import inspect
import math
from time import monotonic

import bpy
import numpy as np
from mathutils import Matrix, Vector
from model import mesh


def block():
    """Collision hull of the hewn trunk in landing_real/workshop.py, at dad_carve."""
    rings = [(-0.04, 0.227), (0.21, 0.195), (0.395, 0.186), (0.41, 0.173)]
    n = 24
    points = [
        (r * math.cos(a), r * math.sin(a), z)
        for z, r in rings
        for a in np.arange(n) * (math.tau / n)
    ]
    faces = []
    for j in range(len(rings) - 1):
        for i in range(n):
            a, b = j * n + i, j * n + (i + 1) % n
            faces.append((a, b, b + n, a + n))
    faces.append(tuple(range(len(points) - n, len(points))))
    obj = mesh("Carving block", points, faces, None, 0)
    obj.modifiers.new("Wood", "COLLISION")
    obj.collision.thickness_outer = 0.003
    obj.collision.cloth_friction = 8
    return obj


def descent(arm, frames):
    """Ease the thighs forwards as the pelvis moves back over the stump."""
    hip = arm.pose.bones["pelvis"]
    rest = hip.bone.matrix_local
    seat = hip.matrix.copy()
    origin = rest.translation + Vector((0, -0.455, 0))
    for bone in arm.pose.bones:
        if abs(bone.rotation_quaternion.w) > 0.999999:
            continue
        end = bone.rotation_quaternion.copy()
        if end.w < 0:
            end.negate()
        for frame, t in ((1, 0), (frames + 1, 1)):
            bone.rotation_quaternion = end.slerp(
                Matrix.Identity(3).to_quaternion(), 1 - t
            )
            bone.keyframe_insert("rotation_quaternion", frame=frame)
    for i in range(frames + 1):
        t = i / frames
        angle = math.pi / 2 * (t * t * (3 - 2 * t))
        # Travel back with the flexing knees, keeping the ankles near
        # the ground as the shins rotate under the knees.
        p = origin.lerp(seat.translation, math.sin(angle))
        p.z = seat.translation.z + (origin.z - seat.translation.z) * math.cos(angle)
        hip.location = rest.inverted() @ p
        hip.keyframe_insert("location", frame=1 + i)


def settle(sc, arm, body, wrap, pattern, out):
    """Carry the tied edge with the hips, leaving the rest to contact and gravity."""
    import rig

    fps = round(sc.render.fps / sc.render.fps_base)
    end = 1 + 3 * fps
    width = pattern.shape[1]
    source = np.array([v.co[:] for v in wrap.data.vertices], dtype="f")
    # Only simulation inputs and code determine the raw positions.
    # Permit inspection and retuning of the reduction without a new descent.
    stamp = hashlib.sha256()
    for function in (block, descent, settle):
        stamp.update(inspect.getsource(function).encode())
    stamp.update(source.tobytes())
    # The cache includes the actual seated collider, so a change in
    # proportions or knee spacing invalidates the result.
    deps = bpy.context.evaluated_depsgraph_get()
    support = body.evaluated_get(deps)
    stamp.update(
        np.array([v.co[:] for v in support.data.vertices], dtype="f").tobytes()
    )
    stamp.update(np.array([*bpy.app.version, fps]).tobytes())
    cache = out / f"seated_raw_{stamp.hexdigest()[:16]}.npy"
    if cache.exists():
        points = np.load(cache, allow_pickle=False)
    else:
        start = monotonic()
        seat = block()
        # Only the collision copy and the tie move with these keys.
        descent(arm, fps)
        body.modifiers.new("Thighs and knees", "COLLISION")
        body.collision.thickness_outer = 0.004
        body.collision.cloth_friction = 12
        rig.attach(wrap, arm, "pelvis")
        tie = wrap.vertex_groups.new(name="Folded waist")
        for row in range(1 + int(0.11 / pattern.spacing)):
            strength = min(1, max(0, (0.112 - row * pattern.spacing) / 0.04))
            tie.add(list(range(row * width, (row + 1) * width)), strength, "REPLACE")
        sc.frame_set(1)
        sim = wrap.modifiers.new("Sit down", "CLOTH")
        cfg = sim.settings
        cfg.vertex_group_mass = tie.name
        cfg.quality = 8
        cfg.mass = pattern.gsm * pattern.width * pattern.height / len(source)
        cfg.tension_stiffness = 64
        cfg.tension_damping = 8
        cfg.compression_damping = 6
        cfg.shear_damping = 5
        cfg.compression_stiffness = 22
        cfg.shear_stiffness = 14
        cfg.bending_stiffness = pattern.bending
        cfg.bending_damping = 0.4
        cfg.air_damping = 9
        contact = sim.collision_settings
        contact.collision_quality = 4
        contact.distance_min = 0.003
        contact.use_self_collision = True
        contact.self_distance_min = 0.0032
        sim.point_cache.frame_start = 1
        sim.point_cache.frame_end = end
        for frame in range(1, end + 1):
            sc.frame_set(frame)
            if (frame - 1) % 15 == 0 or frame == end:
                elapsed = round(monotonic() - start, 1)
                print("Sit down", frame, end, elapsed, "s", flush=True)
        result = wrap.evaluated_get(bpy.context.evaluated_depsgraph_get())
        points = np.array([v.co[:] for v in result.data.vertices], dtype="f")
        wrap.modifiers.clear()
        wrap.vertex_groups.clear()
        wrap.parent = None
        body.modifiers.remove(body.modifiers["Thighs and knees"])
        bpy.data.objects.remove(seat, do_unlink=True)
        action = arm.animation_data.action
        arm.animation_data_clear()
        bpy.data.actions.remove(action)
        sc.frame_set(0)
        rig.sit(arm)
    if points.shape != source.shape or not np.isfinite(points).all():
        raise ValueError("Seated simulation lost part of the cotton grid")
    if not cache.exists():
        np.save(cache, points)
    resolve(body, wrap, pattern, points)


def resolve(body, wrap, pattern, points):
    import thread_length
    from mathutils.bvhtree import BVHTree

    height, width = pattern.shape
    # The seat, the underside of the thighs and the folded tie all
    # compete for the same few centimetres. Resolve contact and the
    # original yarn lengths together before sampling this cut.
    support = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    grid = points.reshape(height, width, 3).astype(float)
    v, u = np.mgrid[0 : 1 : complex(height), 0 : 1 : complex(width)]
    flat = np.stack((u * pattern.width, v * pattern.height), 2)
    for axis, strain in enumerate(thread_length.strain(grid, flat)):
        quantiles = np.percentile(strain, [1, 50, 99])
        print(
            "Raw seated strain",
            axis,
            quantiles,
            "pitch mm",
            (1 + quantiles) * 1000 * pattern.spacing,
            flush=True,
        )
    for _ in range(4):
        thread_length.constrain(grid, flat)
        for p in grid.reshape(-1, 3):
            hit, n, _, _ = support.find_nearest(Vector(p), 0.025)
            if hit is not None and (Vector(p) - hit).dot(n) < 0.005:
                p[:] = hit + 0.006 * n
            if p[0] ** 2 + p[1] ** 2 < 0.173**2 and p[2] < 0.413:
                p[2] = 0.413
    thread_length.constrain(grid, flat)
    for axis, strain in enumerate(thread_length.strain(grid, flat)):
        peak = np.max(abs(strain))
        print("Seated strain", axis, peak, flush=True)
        if peak > 0.03:
            raise ValueError("Seated thread strain exceeds 3%")
    wrap.data.vertices.foreach_set("co", grid.astype("f").ravel())
    wrap.data.update()
