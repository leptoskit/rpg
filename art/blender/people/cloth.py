"""Settle a rectangular cut of cloth in Blender, in metres and seconds."""

from collections.abc import Callable
from dataclasses import dataclass
from math import ceil
from time import monotonic

import bpy
import numpy as np


@dataclass(frozen=True)
class Pattern:
    """A flat cut and two callbacks in the collider's world coordinates.

    u runs across the cloth, v from top to hem. place returns the initial
    wrap. tie returns target positions and pin strengths on that same grid.
    One unit of UV always spans the original uncut length or width.
    """

    name: str
    width: float
    height: float
    place: Callable[[np.ndarray, np.ndarray], np.ndarray]
    tie: Callable[[np.ndarray, np.ndarray, np.ndarray], tuple[np.ndarray, np.ndarray]]
    spacing: float = 0.01
    gsm: float = 200
    seconds: float = 2.5
    friction: float = 4
    bending: float = 0.2

    def __post_init__(self):
        for value in (self.width, self.height, self.spacing, self.gsm, self.seconds):
            if not np.isfinite(value) or value <= 0:
                raise ValueError("Cloth dimensions, mass and duration must be positive")

    @property
    def shape(self):
        """Rows and columns, including the two cut edges."""
        return tuple(
            1 + ceil(span / self.spacing) for span in (self.height, self.width)
        )


def settle(sc, collision, material, pattern):
    """Raise the pins, let the free fabric fall and return the settled surface."""
    h, w = pattern.shape
    v, u = np.mgrid[0 : 1 : complex(h), 0 : 1 : complex(w)]
    start = pattern.place(u, v)
    tied, weights = pattern.tie(u, v, start.copy())
    if (
        start.shape != (h, w, 3)
        or tied.shape != start.shape
        or weights.shape != (h, w)
        or not np.isfinite(start).all()
        or not np.isfinite(tied).all()
        or not np.all((0 <= weights) & (weights <= 1))
        or weights.max() <= 0
    ):
        raise ValueError("Invalid cloth grid, pin targets or weights")
    i = np.arange(w * (h - 1)).reshape(-1, w)[:, :-1].ravel()
    faces = np.stack((i, i + 1, i + w + 1, i + w), 1)
    from model import mesh

    obj = mesh(pattern.name, start.reshape(-1, 3), faces.tolist(), material, 0)
    uv = np.stack((u, v), 2).reshape(-1, 2)
    obj.data.uv_layers.new().data.foreach_set("uv", uv[faces].astype("f").ravel())
    obj.shape_key_add(name="Basis")
    flat = obj.shape_key_add(name="Flat cut", from_mix=False)
    # Initialise springs on the actual flat grid, before positioning.
    for frame, amount in [(1, 1.0), (2, 0.0)]:
        flat.value = amount
        flat.keyframe_insert("value", frame=frame)
    flat.data.foreach_set(
        "co",
        np.stack(
            (
                pattern.width * (u - 0.5),
                np.full_like(u, -0.18),
                start[:, :, 2].max() - pattern.height * v,
            ),
            2,
        )
        .astype("f")
        .ravel(),
    )
    pull = obj.shape_key_add(name="Tied", from_mix=False)
    pull.data.foreach_set("co", tied.astype("f").ravel())
    # Hold the pattern while the spring lengths initialise, then draw
    # the tie as the placement weights fade.
    last = max(14, 4 + round(pattern.seconds * sc.render.fps / sc.render.fps_base))
    for frame, amount in [(4, 0.0), (4 + round(0.32 * (last - 4)), 1.0)]:
        pull.value = amount
        pull.keyframe_insert("value", frame=frame)
    pin = obj.vertex_groups.new(name="Tie")
    for point in np.flatnonzero(weights):
        pin.add([int(point)], float(weights.flat[point]), "REPLACE")

    guides = obj.vertex_groups.new(name="Placement")
    guides.add(list(range(w * h)), 1.0, "REPLACE")
    release = obj.modifiers.new("Release placement", "VERTEX_WEIGHT_MIX")
    release.vertex_group_a = pin.name
    release.vertex_group_b = guides.name
    release.mix_set = "ALL"
    release.mix_mode = "SET"
    for frame, influence in [(5, 1.0), (13, 0.0)]:
        release.mask_constant = influence
        release.keyframe_insert("mask_constant", frame=frame)
    previous = sc.frame_current
    sc.frame_set(1)
    collider = collision.modifiers.new("Cloth support", "COLLISION")
    collision.collision.thickness_outer = 0.003
    collision.collision.cloth_friction = pattern.friction
    sim = obj.modifiers.new("Settle", "CLOTH")
    cfg = sim.settings

    cfg.quality = 4
    # Solve in metre, second and gram units.
    # Blender takes a mass per point. Kilogram-sized units put a 1 cm
    # patch of cotton below the useful precision of the pin solver.
    cfg.mass = pattern.gsm * pattern.width * pattern.height / (w * h)
    cfg.vertex_group_mass = pin.name
    cfg.bending_stiffness = pattern.bending
    cfg.tension_stiffness = 28
    cfg.compression_stiffness = 22
    cfg.shear_stiffness = 14
    cfg.tension_damping = 6
    cfg.compression_damping = 6
    cfg.shear_damping = 5
    cfg.bending_damping = 0.4
    cfg.air_damping = 9
    contact = sim.collision_settings
    contact.collision_quality = 4
    contact.distance_min = 0.003
    contact.use_self_collision = True
    contact.self_distance_min = min(0.0035, 0.32 * pattern.spacing)
    sim.point_cache.frame_start = 1
    sim.point_cache.frame_end = last
    t = monotonic()
    try:
        for frame in range(1, last + 1):
            sc.frame_set(frame)
            if frame == last or frame % 25 == 0:
                print(
                    "Cloth",
                    pattern.name,
                    w,
                    h,
                    frame,
                    last,
                    round(monotonic() - t, 2),
                    "s",
                    flush=True,
                )
        deps = bpy.context.evaluated_depsgraph_get()
        result = bpy.data.meshes.new_from_object(obj.evaluated_get(deps))
        if (
            len(result.vertices) != w * h
            or len(result.polygons) != (w - 1) * (h - 1)
            or not result.uv_layers
        ):
            raise ValueError("Settling changed the pattern topology or lost its UVs")
        xyz = np.empty((h, w, 3), dtype="f")
        result.vertices.foreach_get("co", xyz.ravel())
        if not np.isfinite(xyz).all():
            raise ValueError("Non-finite cloth coordinates after settling")
        locked = weights == 1
        if np.any(np.linalg.norm(xyz[locked] - tied[locked], axis=1) > 0.001):
            raise ValueError("Cloth left a fixed pin by more than a millimetre")
        obj.modifiers.clear()
        obj.vertex_groups.clear()
        source = obj.data
        obj.data = result
        bpy.data.meshes.remove(source)
        obj.data.name = pattern.name
    finally:
        collision.modifiers.remove(collider)
        sc.frame_set(previous)
    return obj


def bridge(co, leg, left, shin, *, scale=1.0):
    """Carry a wrapper over both calves, with a soft transition to either side.

    Pass the bind position in metres (X left, Y back, Z up) and the usual
    three fractions for lower-body, left-side and calf influence. Use the
    hem's X and Y along a whole warp when the cut preserves its columns.
    """
    from sculpt import smooth

    x, y, z = (v / scale for v in co)
    # At the overlap one end lies across the other leg. Soften the
    # influence of the nearer knee there to keep the fold together.
    front = smooth(0.04, -0.075, y)
    left = left + (0.5 - left) * 0.48 * front * smooth(0.21, 0.08, abs(x))
    leg = leg * (1 - 0.06 * front)

    # Treat the back as one panel. Spread the support of both shins all
    # the way across it. Above that, either thigh can tilt the panel,
    # but bending both knees must not pull a pocket under the seat.
    rear = smooth(0.015, 0.121, y)
    side = smooth(-0.45, 0.45, x)
    fall = np.clip((0.935 - z) / 0.665, 0, 1) ** 1.95
    tilt = 0.74 * 0.80 * (1 - fall) * smooth(1.01, 0.85, z) * (2 * side - 1)
    thigh = (1 - rear) * leg * (1 - shin)
    calf = (1 - rear) * leg * shin
    result = {
        "thigh_l": thigh * left + rear * np.maximum(tilt, 0),
        "thigh_r": thigh * (1 - left) + rear * np.maximum(-tilt, 0),
        "calf_l": calf * left + rear * 0.80 * fall * side,
        "calf_r": calf * (1 - left) + rear * 0.80 * fall * (1 - side),
    }
    result["pelvis"] = 1 - sum(result.values())
    return result


HEM_SHAPES = ("Passing left", "Passing right", "Reaching left", "Reaching right")
SEAT_SHAPE = "Resting lap"


def foot_weights(left, right, *, scale=1.0):
    """Open the overlap from the two ankle centres, with no clock or clip state.

    Use positions relative to the pelvis in its bind axes. X is left, Y back
    and Z up in metres. Scale is the wearer's leg length relative to Dad's.
    The residual weight stays on the closed, standing cut.
    """
    from sculpt import smooth

    lx, ly, lz = np.asarray(left) / scale
    rx, ry, rz = np.asarray(right) / scale
    apart = ry - ly
    high = max(lz, rz)
    # During a turn the ankles can be far apart without a long step.
    # The passing shapes have more width, the reaching pair more depth.
    spread = smooth(0.31, 0.46, lx - rx)
    clearance = max(
        spread,
        smooth(0.06, 0.18, abs(apart)),
        smooth(-0.85, -0.798, high),
        smooth(0.035, -0.065, min(ly, ry)),
    )
    # Leave space for the inside end to slide under the other end.
    # The free edge opens farther for the foot on the outside of the lap.
    side = smooth(-0.20, 0.20, apart)
    reach = smooth(0.235, 0.524 + 0.066 * side, abs(apart)) * (1 - 0.12 * side)
    lift = (1 - spread) * max(reach, smooth(-0.64, -0.54, high))
    leading = np.clip(0.5 + 0.31 * apart, 0, 1)
    weights = np.outer([1 - lift, lift], [leading, 1 - leading]).ravel() * clearance
    # Drop tiny contributions while preserving the standing share. A
    # fourth active shape needs a separate pass in the game.
    weights[weights < 0.01] = 0
    total = weights.sum()
    if total:
        weights *= clearance / total
    return weights.tolist()


def resting_weights(left, right, *, scale=1.0):
    """Fade from the walking drape as the wearer lowers onto the block."""
    from sculpt import smooth

    # Both ankles approach the pelvis on sitting. Even a high step
    # leaves the average well below the start of the seated transition.
    height = (left[2] + right[2]) / (2 * scale)
    lap = float(smooth(-0.67, -0.505, height))
    walk = foot_weights(left, right, scale=scale)
    return [w if w >= 0.01 else 0.0 for w in [*(v * (1 - lap) for v in walk), lap]]


def settle_pose(person, pose, hands, *, points, flat, ease=None):
    """Finish one placed panel against the hands in a fixed pose.

    Supply a skinned mesh and a mapping from joint names to skin matrices
    (rest to posed, in mesh space). Hands are the names of wrist joints.
    The grid already follows the supporting surface, in metres, Z up.
    Its flat cut gives both yarn lengths. Optional ease(x, y) is the
    vertical slack to leave in a fold below the hand, also in metres.
    Return the posed grid without changing the mesh, rig or input grid.
    """
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    from thread_length import constrain, strain

    grid = np.array(points, dtype=float, copy=True)
    if (
        grid.ndim != 3
        or grid.shape[-1] != 3
        or grid.shape[:2] != flat.shape[:2]
        or min(grid.shape[:2]) < 2
    ):
        raise ValueError("Expected a rectangular posed grid and matching flat cut")
    if not np.isfinite(grid).all() or not np.isfinite(flat).all():
        raise ValueError("Non-finite cloth coordinates")
    # Close both layers and restore their lengths before introducing fingers.
    constrain(grid, flat)
    if not hands:
        return grid
    arm = person.find_armature()
    if arm is None:
        raise ValueError("The hand collider must have an armature")
    joints = {
        b.name
        for h in hands
        for b in [arm.data.bones[h], *arm.data.bones[h].children_recursive]
    }
    groups = {g.index: g.name for g in person.vertex_groups if g.name in pose}
    selected = {
        v.index
        for v in person.data.vertices
        if sum(g.weight for g in v.groups if groups.get(g.group) in joints) > 0.35
    }
    if not selected:
        raise ValueError("The cloth collider has no weighted hands")
    person.data.calc_loop_triangles()
    faces = [
        tuple(t.vertices)
        for t in person.data.loop_triangles
        if any(i in selected for i in t.vertices)
    ]
    ids, triangles = np.unique(faces, return_inverse=True)
    palm = []
    for idx in ids:
        v = person.data.vertices[int(idx)]
        weights = [(g.weight, groups[g.group]) for g in v.groups if g.group in groups]
        if abs(sum(w for w, _ in weights) - 1) > 1e-4:
            raise ValueError("Missing pose matrix for part of a hand")
        palm.append(sum((w * (pose[name] @ v.co) for w, name in weights), Vector()))
    tree = BVHTree.FromPolygons(palm, triangles.reshape(-1, 3), all_triangles=True)
    low, high = np.min(palm, 0), np.max(palm, 0)
    pitch = min(
        np.median(np.linalg.norm(np.diff(flat, axis=i), axis=2)) for i in (0, 1)
    )
    radius = min(0.008, 0.42 * pitch)
    # Sample the footprint, not just a vertex where two fingers may part.
    offsets = [(x * radius, y * radius) for x in (-1, 0, 1) for y in (-1, 0, 1)]
    up = Vector((0, 0, 1))
    for iteration in range(80):
        prev = grid.copy()
        active = np.argwhere(
            (
                (grid >= low - [radius, radius, 0.05])
                & (grid <= high + [radius, radius, 0.05])
            ).all(2)
        )
        for row, col in active:
            x, y, z = grid[row, col]
            limit = z
            for dx, dy in offsets:
                hit, _, _, _ = tree.ray_cast(
                    Vector((x + dx, y + dy, low[2] - 0.01)), up, high[2] - low[2] + 0.02
                )
                if hit is not None:
                    limit = min(limit, hit.z - 0.0035 - (ease(x, y) if ease else 0))
            grid[row, col, 2] += 0.85 * (limit - z)
        constrain(grid, flat)
        peak = np.linalg.norm(grid - prev, axis=2).max()
        if peak < 0.00008:
            break
    else:
        raise ValueError(
            f"Moving lap after {iteration + 1} projections ({peak * 1000:.3f} mm)"
        )
    print(
        "Settled grid",
        grid.shape,
        "passes",
        iteration + 1,
        "max step mm",
        round(peak * 1000, 3),
        "max strain",
        round(max(abs(s).max() for s in strain(grid, flat)), 4),
        flush=True,
    )
    return grid
