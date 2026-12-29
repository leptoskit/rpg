"""Keep a band of skin under each edge of a shoulder cloth in every pose."""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).parent))
import clip_proof
import studio
from close_hair import read
from lap_shape import accessor


def primitive(doc, name):
    mesh = next(m for m in doc["meshes"] if m["name"] == name)
    (p,) = mesh["primitives"]
    return p


def skinned(doc, data, p, subset):
    """Use the shipped weights and vertex indices, including split UV seams."""
    a = p["attributes"]

    def field(name):
        return accessor(doc, data, a[name])[subset]

    axes = np.array([1, -1, 1])
    pos = field("POSITION")[:, [0, 2, 1]] * axes
    normals = field("NORMAL")[:, [0, 2, 1]] * axes
    weights = field("WEIGHTS_0")
    indices = field("JOINTS_0")
    unique = np.unique(indices)
    names = [doc["nodes"][i]["name"] for i in doc["skins"][0]["joints"]]
    group = np.stack([(weights * (indices == k)).sum(1) for k in unique], axis=1)

    def evaluate(arm):
        if arm is None:
            return pos, normals
        transforms = []
        for i in unique:
            bone = arm.pose.bones[names[i]]
            transforms.append(
                np.array(bone.matrix @ bone.bone.matrix_local.inverted())[:3]
            )
        m = (group @ np.array(transforms).reshape(-1, 12)).reshape(-1, 3, 4)
        return (
            np.einsum("nij,nj->ni", m[:, :, :3], pos) + m[:, :, 3],
            np.einsum("nij,nj->ni", m[:, :, :3], normals),
        )

    return evaluate


def measure(actor, motion, result):
    _, doc, binary = read(actor)
    data = binary[8:]
    torso = primitive(doc, "Body")
    sash = primitive(doc, "Lap wrap")
    panel = accessor(doc, data, sash["attributes"]["TEXCOORD_1"]).copy()
    panel[:, 1] = 1 - panel[:, 1]
    tri = accessor(doc, data, sash["indices"]).reshape(-1, 3)
    # The lap and rolled tie occupy the lower 70 percent of UV1.
    tri = tri[np.all(panel[tri, 1] > 0.70, axis=1)]
    keep, indices = np.unique(tri, return_inverse=True)
    faces = indices.reshape(-1, 3)
    surface = skinned(doc, data, sash, keep)
    uv = (panel[keep] - [0.01, 0.71]) / [0.98, 0.28]
    skin = accessor(doc, data, torso["attributes"]["POSITION"])
    body = accessor(doc, data, torso["indices"]).reshape(-1, 3)
    select = np.flatnonzero(
        (skin[:, 1] > 0.975) & (skin[:, 1] < 1.49) & (np.abs(skin[:, 0]) < 0.215)
    )
    skin_pose = skinned(doc, data, torso, select)
    margin = np.full(len(skin), -1.0)
    margin[select] = np.inf
    protrusion = np.zeros(len(skin))
    cloth_faces = faces.tolist()

    def test(arm):
        p, n = skin_pose(arm)
        q, _ = surface(arm)
        tree = BVHTree.FromPolygons(q, cloth_faces, all_triangles=True)
        # Keep checking the seam band even after a point may no longer
        # be deleted. Insetting it also needs clearance in every pose.
        active = np.flatnonzero(margin[select] > 0.012)
        points = []
        for j in active:
            normal = Vector(n[j]).normalized()
            point = Vector(p[j])
            hit, _, f, _ = tree.ray_cast(point - normal * 0.04, normal, 0.11)
            if hit is None:
                margin[select[j]] = -1
                continue
            points.append((select[j], f, hit[:], (point - hit).dot(normal)))
        if not points:
            raise ValueError("No covered chest vertices")
        ids, f, xyz, depth = map(np.asarray, zip(*points))
        a, b, c = q[faces[f]].transpose(1, 0, 2)
        axis = np.cross(b - a, c - a)

        def area(x, y):
            return np.einsum("ij,ij->i", axis, np.cross(x - xyz, y - xyz))

        weights = np.stack((area(b, c), area(c, a), area(a, b)), 1)
        weights /= weights.sum(1)[:, None]
        coord = np.einsum("ij,ijk->ik", weights, uv[faces[f]])
        gap = (np.minimum(coord, 1 - coord) * [0.465, 1.21]).min(1)
        margin[ids] = np.minimum(margin[ids], gap)
        protrusion[ids] = np.maximum(protrusion[ids], depth)

    def report(label, count):
        inside = (margin[body] > 0.03).all(1)
        print(
            label,
            count,
            "frames",
            inside.sum(),
            "triangles covered by 30 mm",
            "deepest poke mm",
            round(1000 * protrusion[margin > 0.03].max(initial=0), 2),
            flush=True,
        )

    test(None)
    report("Bind", 1)
    for library in (None, motion):
        sc = studio.new(1)
        sc.render.fps = 30
        names = [
            a["name"]
            for a in read(library or actor)[1]["animations"]
            if not a.get("extras", {}).get("layer")
        ]
        if library:
            arm = clip_proof.load(sc, actor, library, names)
        else:
            bpy.ops.import_scene.gltf(filepath=str(actor))
            arm = next(o for o in sc.objects if o.type == "ARMATURE")
        for ob in list(sc.objects):
            if ob != arm:
                bpy.data.objects.remove(ob, do_unlink=True)
        for name in names:
            end = clip_proof.select_clip(sc, arm, name)
            frames = np.linspace(0, end, round(end) + 1)
            for t in frames:
                sc.frame_set(int(t), subframe=t % 1)
                test(arm)
            report(name, len(frames))
    np.savez(result, position=skin, margin=margin, protrusion=protrusion)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("actor", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    measure(args.actor, args.library, args.output)
