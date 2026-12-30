"""Check the exported dressed levels with their actual motion and wrapper tracks."""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import closest_point_on_tri

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_proof
import studio
import uyai_wrap
import wrap_clips
from boy_lap import WRAPPER
from close_hair import read
from motion_proof import coords, mix, pose
from mum_contact import penetration, visible


def cuts(body):
    """The two hidden skin boundaries. Ignore nail edges and the join to the head."""
    p = coords(body)
    _, first, ids = np.unique(
        p.round(6), axis=0, return_index=True, return_inverse=True
    )
    faces = ids.ravel()[[f.vertices[:] for f in body.data.polygons]]
    edges = np.sort(
        np.column_stack((faces.ravel(), np.roll(faces, 1, axis=1).ravel())), 1
    )
    pairs, count = np.unique(edges, axis=0, return_counts=True)
    ids = first[np.unique(pairs[count == 1])]
    z = p[ids, 2]
    calf = ids[(0.22 < z) & (z < 0.33)]
    waist = ids[(0.57 < z) & (z < 0.67) & (abs(p[ids, 0]) < 0.12)]
    if not len(calf) or not len(waist):
        raise ValueError("Missing covered boundaries")
    return calf, waist


def overlap(wrap):
    """Find both ends of the rectangle in the bottom 25 cm of the standing wrap."""
    mesh = wrap.data
    z = coords(wrap)[:, 2]
    tri = np.asarray([p.vertices[:] for p in mesh.polygons])
    uv = np.empty((len(mesh.loops), 2), dtype="f")
    mesh.uv_layers.active.data.foreach_get("uv", uv.ravel())
    v = np.zeros_like(z)
    np.maximum.at(v, tri.ravel(), 1 - uv[:, 1])
    woven = uyai_wrap.woven_piece(z, v, tri)
    u = uv[:, 0].reshape(-1, 3).mean(1)
    low = z[tri].min(1) < 0.466
    under = tri[low & (u < 0.15) & woven[tri[:, 0]]]
    outer = tri[low & (u > 0.85) & woven[tri[:, 0]]]
    if not len(under) or not len(outer):
        raise ValueError("Missing the lower overlap")
    return under, outer


def separated(points, panels, gap=0.003):
    """Prove clearance for whole triangles, including between skew edges."""
    left, right = (points[p] for p in panels)
    lo, hi = left.min(1), left.max(1)
    low, high = right.min(1), right.max(1)
    near = (lo[:, None, 0] < high[:, 0] + gap) & (hi[:, None, 0] > low[:, 0] - gap)
    i, j = np.nonzero(near)
    for k in (1, 2):
        close = (lo[i, k] < high[j, k] + gap) & (hi[i, k] > low[j, k] - gap)
        i, j = i[close], j[close]
    if not len(i):
        return True
    a, b = left[i], right[j]

    def clear(first, other):
        x, y, z = first.transpose(1, 0, 2)
        normal = np.cross(y - x, z - x)
        margin = gap * np.linalg.norm(normal, axis=1)
        dist = np.einsum("ijk,ik->ij", other - x[:, None], normal)
        return (dist.min(1) > margin) | (dist.max(1) < -margin)

    # A long diagonal can pass another edge with neither face plane
    # separating them. Try the edge normals, then the directions from
    # a vertex to the nearest point on the opposite triangle.
    check = ~(clear(a, b) | clear(b, a))
    for left, right in zip(a[check], b[check], strict=True):
        if not apart(left, right, gap):
            return False
    return True


def apart(left, right, gap):
    a, b = (list(map(Vector, t)) for t in (left, right))

    def axes():
        for i in range(3):
            for j in range(3):
                yield (a[i] - a[i - 1]).cross(b[j] - b[j - 1])
        for src, dest in ((a, b), (b, a)):
            for p in src:
                yield p - closest_point_on_tri(p, *dest)

    for axis in axes():
        if not axis.length_squared:
            continue
        x, y = ([v.dot(axis) for v in t] for t in (a, b))
        if max(min(x) - max(y), min(y) - max(x)) >= gap * axis.length:
            return True
    return False


def audit(actor, library, selected=None, step=1, *, plant=False):
    sc = studio.new(1)
    sc.render.fps = 30
    _, doc, raw = read(library)
    timings = {
        a["name"]: wrap_clips.timeline(a, doc, raw[8:])[1]
        for a in doc["animations"]
        if not selected or a["name"] in selected
    }
    arm = clip_proof.load(sc, actor, library, set(timings))
    meshes = {o.data.name: o for o in sc.objects if o.type == "MESH"}
    body, wrap = meshes["Body"], meshes[WRAPPER]
    calf, waist = cuts(body)
    deps = bpy.context.evaluated_depsgraph_get()
    views = [
        Vector((1.9 * np.sin(a), -1.9 * np.cos(a), z))
        for z in (0.06, 0.4, 1.17)
        for a in np.arange(0, 2 * np.pi, np.pi / 4)
    ]
    # Convert one pixel at the level change to a conservative depth
    # bound. Lower levels still have to hide every point on both cuts.
    level = int(actor.stem.removeprefix("uyai_L"))
    panels = overlap(wrap)
    pixel = 2 * (0, 0, 6000, 20000)[level] * np.tan(0.85 / 2) / 1080
    limit = 5 if level < 2 else pixel
    failed = []
    keys = wrap.data.shape_keys
    rest = coords(body)

    def frames(name, times):
        clip_proof.select_clip(sc, arm, name)
        # Subdivide each source interval to at most 1/60 second. Include
        # original keys, even for the retimed strides and shorter rise.
        count = np.maximum(1, np.ceil(60 * np.diff(times) - 1e-5).astype(int))
        clock = np.concatenate(
            [
                np.linspace(a, b, n, endpoint=False)
                for a, b, n in zip(times[:-1], times[1:], count, strict=True)
            ]
            + [times[-1:]]
        )
        for frame in clock[::step].astype(float) * sc.render.fps:
            sc.frame_set(int(frame), subframe=frame % 1)
            yield frame

    def record(name, source):
        rows = []
        worst_at = []
        for frame in source:
            skin = BVHTree.FromObject(body, deps)
            cloth = BVHTree.FromObject(wrap, deps)
            hit = skin.overlap(cloth)
            panel = wrap.evaluated_get(deps)
            depth = penetration(skin, panel, hit)
            p = coords(body.evaluated_get(deps))
            if hit:
                touched = np.array([body.data.polygons[i].vertices[0] for i, _ in hit])
                worst_at.append(
                    (
                        depth,
                        frame,
                        rest[touched].min(0),
                        rest[touched].max(0),
                    )
                )
            q = coords(panel)
            if level < 3 and not separated(q, panels):
                raise ValueError(f"Hem clearance below 3 mm in {name} at {frame:.3f}")
            hip = arm.pose.bones["pelvis"].head
            eyes = [v + Vector((hip.x, hip.y, 0)) for v in views]
            face = BVHTree.FromObject(meshes["Face"], deps)
            signals = [
                visible(eyes, [Vector(u) for u in p[idx]], cloth, skin, face)
                for idx in (calf, waist)
            ]
            rows.append(
                (depth, *signals, 1000 * q[:, 2].min(), 1000 * p[:, 2].min(), frame)
            )
        values = np.asarray(rows)
        worst = values[values[:, 0].argmax()]
        print(
            "CHECK",
            actor.stem,
            name,
            len(rows),
            "cross mm/frame",
            round(worst[0], 2),
            round(worst[-1], 2),
            "rays to cut",
            values[:, 1:3].sum(0).astype(int),
            "cloth/skin min mm",
            values[:, 3:5].min(0).round(3),
            flush=True,
        )
        if worst_at:
            q = max(worst_at, key=lambda pair: pair[0])
            print("Rest bounds of contacts", q[2].round(3), q[3].round(3), flush=True)
        if (
            worst[0] > limit
            or values[:, 1:3].any()
            or values[:, 3].min() < -5
            or values[:, 4].min() < -5
        ):
            failed.append(name)

    for name, clock in timings.items():
        record(name, frames(name, clock))

    # Sample the outgoing tail and incoming head over the player's
    # 200 ms transition, including both end points at 60 Hz.
    routes = [
        ("idle", "walk"),
        ("walk", "run"),
        ("idle", "sit_down"),
        ("get_up", "idle"),
    ]
    head, tail = {}, {}
    for name in timings.keys() & {key for route in routes for key in route}:
        clip_proof.select_clip(sc, arm, name)
        # A walk hands off at a cycle boundary. Start the run at its
        # matching phase, then advance both clocks for 200 milliseconds.
        outgoing = 0 if name == "walk" else float(timings[name][-1]) - 0.2
        for offset, window in [(0, head), (outgoing, tail)]:
            window[name] = []
            for t in (offset + np.linspace(0, 0.2, 13)) * sc.render.fps:
                sc.frame_set(int(t), subframe=t % 1)
                window[name].append(pose(arm, keys))
    arm.animation_data_clear()
    keys.animation_data_clear()

    def halfway(left, right):
        lifts = []
        for i, (a, b) in enumerate(zip(tail[left], head[right], strict=True)):
            mix(arm, keys, a, b)
            # Interpolating the joints straightens a bent leg. Test a
            # grounded player separately from raw skeleton interpolation.
            # Never move the authored keys or either mesh independently.
            if plant:
                low = coords(body.evaluated_get(deps))[:, 2].min()
                lifts.append(max(0, -float(low)))
                pelvis = arm.pose.bones["pelvis"]
                matrix = pelvis.matrix.copy()
                matrix.translation.z += lifts[-1]
                pelvis.matrix = matrix
                bpy.context.view_layer.update()
            yield i
        if lifts:
            print(
                "Halfway root lift mm",
                left,
                right,
                round(max(lifts) * 1000, 2),
                flush=True,
            )

    for left, right in routes:
        if left in tail and right in head:
            record(f"{left}+{right}", halfway(left, right))
    if failed:
        raise ValueError(f"Contact check failed in {failed}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("actor", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument(
        "--plant",
        action="store_true",
        help="Ground the halfway blends and report the required root offsets",
    )
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    audit(args.actor, args.library, plant=args.plant)
