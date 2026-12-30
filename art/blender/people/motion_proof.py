"""Inspect the shared motion on an exported, dressed person in Blender."""

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_proof
import proof
import studio
from close_hair import read

RESTING = ("sit", "sit_look", "give_sit", "take_sit", "carve")
BLENDS = (
    ("idle", "walk_wrapped"),
    ("walk_wrapped", "stop"),
    ("stop", "turn_left"),
    ("stop", "sit_down"),
    ("sit_down", "carve"),
    ("carve", "get_up"),
    ("sit", "carve"),
    ("carve", "sit"),
)


def coords(obj):
    xyz = np.empty((len(obj.data.vertices), 3), dtype="f")
    obj.data.vertices.foreach_get("co", xyz.ravel())
    return xyz


def section(obj, lower, upper):
    """Return indices for the triangles spanning the exposed shins."""
    faces = np.empty((len(obj.data.polygons), 3), dtype="i")
    obj.data.polygons.foreach_get("vertices", faces.ravel())
    z = coords(obj)[faces, 2]
    selected = faces[(z.min(1) < upper) & (z.max(1) > lower)]
    ids, tri = np.unique(selected, return_inverse=True)
    return ids, tri.reshape(-1, 3)


def folds(sc, arm, names):
    """Report lap quads facing away from the sum of their edge neighbours."""
    panel = next(
        o for o in sc.objects if o.type == "MESH" and o.data.name == "Lap wrap"
    )
    grid, _ = proof.lap_grid(panel.data)
    graph = bpy.context.evaluated_depsgraph_get()
    counts = np.zeros(tuple(np.array(grid.shape) - 1), dtype=int)
    total = 0
    for name in names:
        end = proof.select_clip(sc, arm, name)
        peak = 0
        for t in np.linspace(0, end, round(end) + 1):
            sc.frame_set(int(t), subframe=t % 1)
            q = coords(panel.evaluated_get(graph))[grid]
            # Use the area vector of the whole quad, independent of the
            # triangle diagonal, then give each neighbour equal weight.
            normal = np.cross(q[1:, 1:] - q[:-1, :-1], q[1:, :-1] - q[:-1, 1:])
            length = np.linalg.norm(normal, axis=2, keepdims=True)
            if (length < 1e-10).any():
                raise ValueError(f"Collapsed lap cell in {name} at {t}")
            normal /= length
            around = np.zeros_like(normal)
            around[1:] += normal[:-1]
            around[:-1] += normal[1:]
            around[:, 1:] += normal[:, :-1]
            around[:, :-1] += normal[:, 1:]
            turned = (normal * around).sum(2) < 0
            counts += turned
            total += 1
            peak = max(peak, int(turned.sum()))
        print(name, "peak opposing quads", peak)
    print(
        "Lap",
        counts.size,
        "quads,",
        total,
        "samples,",
        np.count_nonzero(counts),
        "distinct opposing quads,",
        int(counts.sum()),
        "occurrences",
    )


def pose(arm, keys):
    return (
        [bone.matrix_basis.copy() for bone in arm.pose.bones],
        [key.value for key in keys.key_blocks[1:]],
    )


def mix(arm, keys, a, b):
    for bone, m, n in zip(arm.pose.bones, a[0], b[0], strict=True):
        bone.matrix_basis = m.lerp(n, 0.5)
    for key, u, v in zip(keys.key_blocks[1:], a[1], b[1], strict=True):
        key.value = (u + v) * 0.5
    bpy.context.view_layer.update()


def audit(sc, arm, names):
    meshes = {o.data.name: o for o in sc.objects if o.type == "MESH"}
    skin, panel = meshes["Body"], meshes["Lap wrap"]
    keys = panel.data.shape_keys
    warp, _ = proof.lap_grid(panel.data)
    shin, legs = section(skin, 0.16, 0.605)
    lower, faces = section(panel, -1, 0.66)
    # Cast from the actual knee surface toward the seated front camera.
    # The inner thigh above the trimmed band has no visible skin vertices.
    height = arm.data.bones["calf_l"].head_local.z
    z = coords(skin)[:, 2]
    knees = np.flatnonzero((z > height - 0.037) & (z < 0.59))
    if not len(knees):
        raise ValueError("No knee samples in the skin")
    # Use real grid triangles, excluding the sash and rolled selvedge.
    a = warp[:-1, :-1].ravel()
    b = warp[:-1, 1:].ravel()
    c = warp[1:, 1:].ravel()
    d = warp[1:, :-1].ravel()
    lap = np.concatenate((np.stack((a, c, b), 1), np.stack((a, d, c), 1))).tolist()
    palms = []
    for side in "lr":
        group = skin.vertex_groups["hand_" + side].index
        palms.append(
            [
                v.index
                for v in skin.data.vertices
                if any(g.group == group and g.weight > 0.45 for g in v.groups)
            ]
        )
    # A short palm distance also occurs when a finger goes through the
    # cloth. Test digit triangles separately, on the same skinned poses.
    from hands import FINGERS

    groups = {
        g.index for g in skin.vertex_groups if g.name.partition("_")[0] in FINGERS
    }
    digit = np.array(
        [
            any(g.group in groups and g.weight > 0.35 for g in v.groups)
            for v in skin.data.vertices
        ]
    )
    triangles = np.empty((len(skin.data.polygons), 3), dtype="i")
    skin.data.polygons.foreach_get("vertices", triangles.ravel())
    ids, digit_faces = np.unique(
        triangles[digit[triangles].any(1)], return_inverse=True
    )
    digit_faces = digit_faces.reshape(-1, 3)
    for obj in meshes.values():
        if obj not in (skin, panel):
            obj.hide_set(True)
    pelvis = arm.pose.bones["pelvis"]
    graph = bpy.context.evaluated_depsgraph_get()

    def measure(seated, resting=False):
        body, cloth = skin.evaluated_get(graph), panel.evaluated_get(graph)
        p = coords(body)
        q = coords(cloth)
        if not np.allclose(body.matrix_world, cloth.matrix_world):
            raise ValueError("Skin and wrapper need the same coordinate frame")
        support = BVHTree.FromPolygons(p[shin], legs, all_triangles=True)
        cotton = BVHTree.FromPolygons(q[lower], faces, all_triangles=True)
        hits = support.overlap(cotton)
        # Measure the part of a crossing cloth triangle inside the calf.
        # Count contacts separately, including shallow edge-only crossings.
        depth = 0.0
        if hits:
            for i in np.unique(faces[[j for _, j in hits]]):
                point = Vector(q[lower[i]])
                hit, normal, _, _ = support.find_nearest(point)
                depth = max(depth, (hit - point).dot(normal))
        matrix = (
            cloth.matrix_world.inverted()
            @ arm.matrix_world
            @ pelvis.matrix
            @ pelvis.bone.matrix_local.inverted()
        )
        if seated:
            tree = BVHTree.FromPolygons(q, lap, all_triangles=True)
            gaps = [
                min(tree.find_nearest(Vector(x))[3] for x in p[ids]) for ids in palms
            ]
            fingers = exposed = 0
            press = 0.0
            if resting:
                if not len(ids):
                    raise ValueError("Missing finger weights in resting pose")
                hand = BVHTree.FromPolygons(p[ids], digit_faces, all_triangles=True)
                contacts = tree.overlap(hand)
                fingers = len(contacts)
                # Sample the edges as well as the corners. A coarse panel
                # triangle can bisect a finger with all three corners outside.
                if contacts:
                    points = q[np.asarray([lap[i] for i in {t for t, _ in contacts}])]
                    a, b, c = points.transpose(1, 0, 2)
                    for pt in np.vstack(
                        (
                            a,
                            b,
                            c,
                            (a + b) / 2,
                            (b + c) / 2,
                            (a + c) / 2,
                            (a + b + c) / 3,
                        )
                    ):
                        hit, normal, _, _ = hand.find_nearest(Vector(pt))
                        press = max(press, (hit - Vector(pt)).dot(normal))
                exposed = sum(
                    tree.ray_cast(Vector(point), Vector((0, -1, 0)))[0] is None
                    for point in p[knees]
                )
            return (
                len(hits),
                depth * 1000,
                0.0,
                [g * 1000 for g in gaps],
                None,
                fingers,
                press * 1000,
                exposed,
            )
        # Compare the garment below the knee with vertical lines through
        # the two outermost points of the skinned shins. A negative value
        # means the leg projects past the hem in the side view.
        x = np.asarray(matrix.col[0])
        back = np.array([-x[1], x[0]]) / np.linalg.norm(x[:2])
        knee = (matrix @ Vector((0, 0, 0.585))).z
        grid = q[warp]
        cloth_depth = grid[:, :, :2] @ back
        low = cloth_depth[grid[:, :, 2] < knee]
        leg = p[shin, :2] @ back
        feet = [arm.pose.bones["foot_" + s].head for s in "lr"]
        stride = abs((np.array(feet[0]) - np.array(feet[1]))[:2] @ back)
        span = np.array(
            (
                leg.min() - low.min(),
                low.max() - leg.max(),
                np.ptp(cloth_depth[-1]),
                stride,
            )
        )
        return (
            len(hits),
            depth * 1000,
            1000 * proof.rear_pull(grid, matrix),
            [],
            np.round(span * 1000, 1).tolist(),
            0,
            0,
            0,
        )

    def report(label, values):
        counts, depths, bends, gaps, spans, fingers, presses, exposed = zip(*values)
        result = {
            "samples": len(values),
            "crossings": {i: n for i, n in enumerate(counts) if n},
            "contact_depth_mm": round(max(depths), 2),
            "rear_deviation_mm": round(max(bends), 2),
            "deepest_sample": int(np.argmax(depths)),
            "worst_sample": int(np.argmax(bends)),
        }
        if spans[0] is not None:
            front, rear, width, stride = np.asarray(spans).T
            result.update(
                front_gap_mm=max(front),
                rear_gap_mm=max(rear),
                widest_hem_sample=int(width.argmax()),
                longest_step_sample=int(stride.argmax()),
                front_rear_width_step_mm=spans,
            )
            print(
                label,
                "front/back gaps, mm",
                max(front),
                max(rear),
                "width peak",
                width.argmax(),
                "stride peak",
                stride.argmax(),
                flush=True,
            )
        if label in RESTING or "carve" in label.split(" + "):
            result["digit_contacts"] = {i: n for i, n in enumerate(fingers) if n}
            result["digit_depth_mm"] = round(max(presses), 3)
            result["visible_knees"] = {i: n for i, n in enumerate(exposed) if n}
            print(
                label,
                "finger crossings",
                len(result["digit_contacts"]),
                "depth mm",
                result["digit_depth_mm"],
                "uncovered samples",
                len(result["visible_knees"]),
                "worst vertex count",
                max(exposed),
                "of",
                len(knees),
                flush=True,
            )
        if gaps[0]:
            result["nearest_palm_mm"] = np.round(
                [np.min(gaps, axis=0), np.max(gaps, axis=0)], 1
            ).tolist()
        print(
            label,
            len(values),
            "crossing samples",
            len(result["crossings"]),
            "first",
            list(result["crossings"])[:6],
            "depth",
            result["contact_depth_mm"],
            "bend",
            result["rear_deviation_mm"],
            "palm",
            result.get("nearest_palm_mm"),
            flush=True,
        )
        return result

    results, head, tail = {}, {}, {}
    for name in names:
        end = proof.select_clip(sc, arm, name)
        intervals = round(end)
        head[name] = []
        tail[name] = []
        values = []
        for i, t in enumerate(np.linspace(0, end, intervals + 1)):
            sc.frame_set(int(t), subframe=t % 1)
            values.append(
                measure(
                    name in (*RESTING, "sit_down", "get_up"),
                    name in RESTING,
                )
            )
            if i <= 6:
                head[name].append(pose(arm, keys))
            if i >= intervals - 6:
                tail[name].append(pose(arm, keys))
        results[name] = report(name, values)

    # Sample both endpoints and all five intervening keys of a 0.2 s
    # transition at equal weights. Blend local bone transforms and all
    # cloth controls as the player does, without resampling the feet.
    arm.animation_data_clear()
    keys.animation_data_clear()
    for left, right in BLENDS:
        if left not in names or right not in names:
            continue
        values = []
        carving = "carve" in (left, right)
        for a, b in zip(tail[left], head[right], strict=True):
            mix(arm, keys, a, b)
            values.append(measure(carving, carving))
        results[left + " + " + right] = report(left + " + " + right, values)
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("actor", type=Path)
    parser.add_argument(
        "clips", type=Path, nargs="?", help="Omit when the motion is embedded"
    )
    parser.add_argument("--only", nargs="+")
    parser.add_argument(
        "--folds", action="store_true", help="Measure lap orientation across all clips"
    )
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sc = studio.new(1)
    sc.render.fps = 30
    names = args.only or [
        a["name"]
        for a in read(args.clips or args.actor)[1]["animations"]
        if args.folds or not a.get("extras", {}).get("layer")
    ]
    if args.clips:
        arm = clip_proof.load(sc, args.actor, args.clips, names)
    else:
        bpy.ops.import_scene.gltf(filepath=str(args.actor))
        arm = next(o for o in sc.objects if o.type == "ARMATURE")
    if args.folds:
        folds(sc, arm, names)
        sys.exit(0)
    report = audit(sc, arm, names)
    args.actor.with_suffix(".motion.json").write_text(json.dumps(report, indent=2))
    failed = [
        k
        for k, r in report.items()
        if r.get("visible_knees")
        or r.get("digit_depth_mm", 0) > 5
        or r["contact_depth_mm"] > (3 if " + " in k else 5)
    ]
    if failed:
        raise ValueError(f"Inspect cloth contacts in {failed}")
