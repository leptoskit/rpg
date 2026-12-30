"""Measure contact on the exported Mum and her delivered animation tracks."""

import argparse
import csv
import sys
from collections import Counter
from itertools import pairwise
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_proof
import mum_neckline
import studio
import wrap_clips
from close_hair import read
from motion_proof import coords, mix, pose

# Seven samples span the player's 200 ms crossfade at 30 Hz.
ROUTES = (
    ("idle", "set_off", "walk_wrapped", "stop", "idle"),
    ("set_off", "walk", "stop", "sit_down", "sit", "get_up", "idle"),
    ("idle", "walk_wrapped", "walk", "walk_wrapped", "idle"),
    ("idle", "sit_down", "sit", "sit_look", "sit"),
    ("idle", "pick_up", "idle", "put_down", "idle"),
)
TURNS = ("turn_left_45", "turn_right_45", "turn_left_90", "turn_right_90")


def transitions():
    routes = list(ROUTES)
    for name in TURNS:
        routes.extend([("stop", name, "idle"), ("idle", name, "set_off")])
    for base, clips in [
        ("idle", ("idle_look", "give", "take")),
        ("sit", ("give_sit", "take_sit")),
    ]:
        routes.extend((base, name, base) for name in clips)
    return sorted({pair for path in routes for pair in pairwise(path)})


def boundaries(body):
    """Weld UV splits before looking for the open edges under the cloth."""
    p = coords(body)
    _, reps, keys = np.unique(
        p.round(6), axis=0, return_index=True, return_inverse=True
    )
    keys = keys.ravel()
    edges = Counter(
        tuple(sorted((keys[i], keys[j])))
        for f in body.data.polygons
        for i, j in f.edge_keys
    )
    ids = reps[np.unique([v for e, count in edges.items() if count == 1 for v in e])]
    band = ids[(np.abs(p[ids, 0]) < 0.214) & (p[ids, 2] > 0.24) & (p[ids, 2] < 1.16)]
    if not len(band) or np.any(p[band, 2] > 0.4):
        raise ValueError("Expected open edges only at the calves inside the wrap")
    return band


def crossings(body, panel, hits):
    """Reject mere contact at a sewn edge, keeping faces that cross there."""
    if not hits:
        return []
    first, second = np.asarray(hits).T
    p = coords(body)[[body.data.polygons[int(i)].vertices[:] for i in first]]
    q = coords(panel)[[panel.data.polygons[int(i)].vertices[:] for i in second]]
    # A shared vertex alone is not an intersection through either surface.
    # Keep the full test elsewhere, including the original skirt and hem.
    common = (p[:, :, None] == q[:, None]).all(3).any((1, 2))

    def straddles(a, b):
        n = np.cross(a[:, 1] - a[:, 0], a[:, 2] - a[:, 0])
        d = np.einsum("ij,ikj->ik", n, b - a[:, :1])
        eps = 1e-7 * np.linalg.norm(n, axis=1)
        return (d.min(1) < -eps) & (d.max(1) > eps)

    keep = ~common | (straddles(p, q) & straddles(q, p))
    return [hit for hit, active in zip(hits, keep, strict=True) if active]


def penetration(tree, cloth, hits):
    """Maximum inward distance on crossing faces, sampled at seven points."""
    if not hits:
        return 0.0
    faces = np.unique([j for _, j in hits])
    triangles = np.asarray([cloth.data.polygons[int(i)].vertices[:] for i in faces])
    a, b, c = coords(cloth)[triangles].transpose(1, 0, 2)
    worst = 0.0
    for p in np.vstack(
        [a, b, c, (a + b) / 2, (b + c) / 2, (c + a) / 2, (a + b + c) / 3]
    ):
        near, n, _, _ = tree.find_nearest(p)
        worst = max(worst, (near - Vector(p)).dot(n))
    return 1000 * worst


def visible(eyes, points, wrap, skin, face=None):
    count = 0
    for eye in eyes:
        for point in points:
            ray = point - eye
            if (
                wrap.ray_cast(eye, ray, ray.length)[0] is None
                and skin.ray_cast(eye, ray, ray.length - 0.0001)[0] is None
                and (face is None or face.ray_cast(eye, ray, ray.length)[0] is None)
            ):
                count += 1
    return count


def chest_samples(body, panel):
    """Bind the probes once in the standing pose, before any bending."""
    rest = coords(body)
    points = rest[:, [0, 2, 1]] * (1, 1, -1)
    triangles = np.array([f.vertices[:] for f in body.data.polygons])

    def protected(p):
        x, h, z = p.T
        return (abs(x) < 0.15) & (z > -0.02) & (h > 1.10) & (h < mum_neckline.height(p))

    ids = np.flatnonzero(protected(points))
    faces = triangles[protected(points[triangles].mean(axis=1))]
    # Exact positions identify the shared seam even if the importer has
    # split vertices at atlas boundaries or reordered the two primitives.
    rib = {tuple(p): i for i, p in enumerate(rest)}
    pairs = [(rib[tuple(p)], j) for j, p in enumerate(coords(panel)) if tuple(p) in rib]
    if not len(ids) or not len(faces) or len(pairs) < 3:
        raise ValueError("Missing protected chest samples or neckline seam")
    return ids, faces, np.array(pairs).T


def cameras(arm):
    """Stay 40 cm from the moving sternum, with the horizon level."""
    spine = arm.pose.bones["spine_03"]
    pivot = (
        spine.matrix @ spine.bone.matrix_local.inverted() @ Vector((0, -0.130, 1.193))
    )
    hips = arm.pose.bones["pelvis"]
    side = (hips.matrix @ hips.bone.matrix_local.inverted()).to_3x3() @ Vector(
        (1, 0, 0)
    )
    side.z = 0
    side.normalize()
    front = Vector((side.y, -side.x, 0))
    head = arm.pose.bones["Head"].head
    eyes = {}
    for name, direction in [
        ("front", front),
        ("low", (front - Vector((0, 0, 0.5))).normalized()),
    ]:
        eye = pivot + 0.4 * direction
        # In a deep bend the front camera can end up in her head. Keep
        # the radius and test both sides of it when she bows into the lens.
        if (eye - head).length < 0.24:
            for sign in (-1, 1):
                eyes[f"{name}{sign:+}"] = pivot + 0.4 * (
                    direction * 0.75**0.5 + 0.5 * sign * side
                )
        else:
            eyes[name] = eye
    eyes["left"] = pivot + 0.4 * side
    eyes["right"] = pivot - 0.4 * side
    return pivot, eyes


def coverage(arm, posed, panel, samples, cloth, skin, face, deps):
    """Cast from 40 cm in front, low in front and on each side of the sternum."""
    ids, faces, (rib, edge) = samples
    seam = np.linalg.norm(posed[rib] - coords(panel)[edge], axis=1)
    _, eyes = cameras(arm)
    points = [Vector(p) for p in np.vstack([posed[ids], posed[faces].mean(1)])]
    count = visible(eyes.values(), points, cloth, skin)
    if count:
        # The neck opens into the separately drawn head. Rays through
        # that join must also clear its actual surface.
        head = BVHTree.FromObject(face, deps)
        count = visible(eyes.values(), points, cloth, skin, head)
    return count, 1000 * seam.max(), len(eyes) * len(points)


def audit(actor, library, writer):
    sc = studio.new(1)
    sc.render.fps = 30
    _, doc, data = read(library)
    names = {
        c["name"]: wrap_clips.timeline(c, doc, data[8:])[1]
        for c in doc["animations"]
        if not c.get("extras", {}).get("layer")
    }
    arm = clip_proof.load(sc, actor, library, names)
    meshes = {o.data.name: o for o in sc.objects if o.type == "MESH"}
    body, panel = meshes["Body"], meshes["Lap wrap"]
    if not np.allclose(panel.matrix_world, body.matrix_world):
        raise ValueError("Cloth and skin are not in the same space")
    keys = panel.data.shape_keys
    cuts = boundaries(body)
    probes = chest_samples(body, panel)
    print(
        actor.stem,
        "chest points",
        len(probes[0]) + len(probes[1]),
        "seam",
        len(probes[2][0]),
        flush=True,
    )
    deps = bpy.context.evaluated_depsgraph_get()
    angles = np.arange(0, 2 * np.pi, np.pi / 6)
    offsets = [Vector((2.6 * np.sin(a), -2.6 * np.cos(a), 0.4)) for a in angles]

    def measure():
        skin = BVHTree.FromObject(body, deps)
        cloth = BVHTree.FromObject(panel, deps)
        hit = crossings(
            body.evaluated_get(deps), panel.evaluated_get(deps), skin.overlap(cloth)
        )
        depth = penetration(skin, panel.evaluated_get(deps), hit)
        hip = arm.pose.bones["pelvis"].head
        eyes = [Vector((hip.x, hip.y, 0)) + d for d in offsets]
        posed = coords(body.evaluated_get(deps))
        points = [Vector(p) for p in posed[cuts]]
        chest, gap, rays = coverage(
            arm,
            posed,
            panel.evaluated_get(deps),
            probes,
            cloth,
            skin,
            meshes["Face"],
            deps,
        )
        return depth, visible(eyes, points, cloth, skin), chest, gap, rays

    head, tail = {}, {}

    def record(label, samples):
        rows = []
        for k in samples:
            depth, vis, chest, gap, rays = measure()
            writer.writerow(
                [actor.stem, label, k, round(depth, 5), vis, chest, round(gap, 5), rays]
            )
            rows.append((depth, vis, chest, gap))
        worst, seen, exposed, opening = np.max(rows, axis=0)
        print(
            actor.stem,
            label,
            len(rows),
            round(worst, 4),
            int(seen),
            int(exposed),
            round(opening, 5),
            flush=True,
        )
        return worst <= 5 and seen == exposed == 0 and opening < 0.01

    def frames(name, times):
        clip_proof.select_clip(sc, arm, name)
        head[name] = []
        tail[name] = []
        for i in range(len(times) * 2 - 1):
            frame = (
                float(times[i // 2] + times[(i + 1) // 2])
                * 0.5
                * sc.render.fps
                / sc.render.fps_base
            )
            sc.frame_set(int(frame), subframe=frame % 1)
            if i % 2 == 0:
                if i // 2 < 7:
                    head[name].append(pose(arm, keys))
                if i // 2 >= len(times) - 7:
                    tail[name].append(pose(arm, keys))
            yield i / 2

    def gait(name):
        # The two walks also blend at equal phase anywhere in the loop.
        clip_proof.select_clip(sc, arm, name)
        samples = []
        for frame in np.linspace(
            0, float(names[name][-1]) * sc.render.fps / sc.render.fps_base, 73
        ):
            sc.frame_set(int(frame), subframe=frame % 1)
            samples.append(pose(arm, keys))
        return samples

    def blend(left, right):
        for i, (a, b) in enumerate(zip(left, right, strict=True)):
            mix(arm, keys, a, b)
            yield i

    results = [record(name, frames(name, times)) for name, times in names.items()]
    ordinary, wrapped = gait("walk"), gait("walk_wrapped")
    arm.animation_data_clear()
    keys.animation_data_clear()
    results.append(record("walk+walk_wrapped_phase", blend(ordinary, wrapped)))
    results.extend(
        record(f"{left}+{right}", blend(tail[left], head[right]))
        for left, right in transitions()
    )
    return all(results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("library", type=Path)
    parser.add_argument("csv", type=Path)
    parser.add_argument("actors", type=Path, nargs="+")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    with args.csv.open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "actor",
                "clip",
                "sample",
                "depth_mm",
                "visible_cut_rays",
                "visible_chest_rays",
                "seam_gap_mm",
                "chest_rays",
            ]
        )
        ok = [audit(actor, args.library, writer) for actor in args.actors]
    if not all(ok):
        raise ValueError(
            "Open seam, exposed skin or cloth penetration over 5 mm. Inspect the CSV."
        )
