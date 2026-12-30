"""Fit Mum's dressed reductions and one shared library to the recorded motion."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_proof
import cloth
import cloth_normals
import mum
import mum_lap
import mum_neckline
import mum_walk
import studio
import wrap_clips
from boy_lap import UP, adjust, append, packed
from close_hair import read
from lap_shape import accessor
from sculpt import smooth

SEATED = {"sit", "sit_look", "give_sit", "take_sit"}
TRANSITION = {"sit_down", "get_up"}
WALK = {"walk", "walk_wrapped"}
PANELS = (
    *mum_walk.FRONT,
    cloth.SEAT_SHAPE,
    *mum_lap.FOLDS,
    mum_lap.SPREAD,
    mum_lap.PRESS,
)
SKIP = {"turn_left", "turn_right"}


def release(arm, frames, basis):
    """Straighten the four fingers at rest and turn the thumbs toward them."""
    for name, arr in frames.items():
        digit, *part = name.split("_")
        if digit in ("index", "middle", "ring", "pinky"):
            angle = {"01": -9.75, "02": -7, "03": -2}[part[0]]
            for row in arr:
                x, y, z, w = row / 32767
                rot = Quaternion((w, x, y, z)) @ Quaternion(
                    (1, 0, 0), np.radians(angle)
                )
                row[:] = np.rint(np.array([rot.x, rot.y, rot.z, rot.w]) * 32767)
    for side in "lr":
        thumb = arm.pose.bones["thumb_01_" + side]
        tip = arm.pose.bones["thumb_03_" + side]
        near = arm.pose.bones["index_02_" + side]
        axis = (tip.head - thumb.head).cross(near.head - thumb.head).normalized()
        local = (
            (thumb.matrix @ thumb.bone.matrix_local.inverted())
            .to_quaternion()
            .inverted()
        )
        for i in range(len(frames[thumb.name])):
            adjust(
                {thumb.name: Quaternion(local @ axis, np.radians(9.8))},
                frames,
                basis,
                i,
            )


def relax(arm):
    fixes = {}
    for side, sign in zip("lr", (1, -1)):
        shoulder = arm.pose.bones["upperarm_" + side]
        wrist = arm.pose.bones["hand_" + side]
        hip = arm.pose.bones["pelvis"]
        relative = hip.bone.matrix_local @ hip.matrix.inverted()
        x, y, _ = relative @ wrist.head
        inward = 3.9 * smooth(0.211, 0.25, sign * x)
        if side == "l":
            inward *= 1 - 0.51 * smooth(0.13, 0.040, abs(y + 0.037))
        for bone, angle in ((shoulder, inward), (wrist, -5.7)):
            local = (
                (bone.matrix @ bone.bone.matrix_local.inverted())
                .to_quaternion()
                .inverted()
            )
            fixes[bone.name] = Quaternion(
                local @ Vector((0, 1, 0)), np.radians(angle * sign)
            )
    return fixes


def reduce_panel(doc, data, part, reference, level):
    """Follow the same warps around the knees instead of spanning them with chords."""
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform

    src, raw = reference
    panel = next(m for m in src["meshes"] if m["name"] == "Lap wrap")["primitives"][0]
    xy = accessor(src, raw, panel["attributes"]["TEXCOORD_0"])
    uv = np.column_stack([xy, np.zeros(len(xy))])
    pos = accessor(src, raw, panel["attributes"]["POSITION"])
    triangles = accessor(src, raw, panel["indices"]).reshape(-1, 3)
    tree = BVHTree.FromPolygons(uv, triangles, all_triangles=True)
    width, height = {1: (56, 29), 2: (29, 19), 3: (17, 12)}[level]
    rows = [0.027, 0.111, 0.202, 0.31, 0.4, 0.469, 0.527, 0.592, 0.657, 0.728, 0.845, 1]
    cols = [
        0,
        0.086,
        0.178,
        0.246,
        0.302,
        0.359,
        0.414,
        0.465,
        0.531,
        0.594,
        0.649,
        0.702,
        0.759,
        0.816,
        0.876,
        0.939,
        1,
    ]
    u, v = np.meshgrid(
        np.interp(np.linspace(0, 16, width), np.arange(17), cols),
        np.interp(np.linspace(0, 11, height), np.arange(12), rows),
    )
    grid = np.column_stack([u.ravel(), 1 - v.ravel()])
    vertices = []
    for a, b in grid:
        hit, _, i, _ = tree.find_nearest((a, b, 0))
        ids = triangles[i]
        vertices.append(barycentric_transform(hit, *uv[ids], *pos[ids]))
    points = np.array(vertices)
    start = np.arange(height * width).reshape(height, width)[:-1, :-1].ravel()
    tri = np.vstack(
        [start[:, None] + q for q in ([0, 1, width], [1, width + 1, width])]
    )
    a, b, c = points[tri].transpose(1, 0, 2)
    normals = np.zeros_like(points)
    np.add.at(normals, tri, np.cross(b - a, c - a)[:, None, :])
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    for key, idx in part["attributes"].items():
        field = doc["accessors"][idx]
        if field["count"] < len(points):
            raise ValueError("Cloth vertex budget exceeded")
        field["count"] = len(points)
        if key == "POSITION":
            field["min"] = points.min(0).tolist()
            field["max"] = points.max(0).tolist()
            accessor(doc, data, idx)[:] = points
        elif key == "NORMAL":
            accessor(doc, data, idx)[:] = normals
        elif key == "TEXCOORD_0":
            accessor(doc, data, idx)[:] = grid
    index = part["indices"]
    indices = doc["accessors"][index]
    if indices["count"] < tri.size:
        raise ValueError("Cloth triangle budget exceeded")
    indices["count"] = tri.size
    accessor(doc, data, index)[:, 0] = tri.ravel()
    if "max" in indices:
        indices["max"] = [int(tri.max())]


def ease_eyes(doc, data, meshes):
    """Set the relaxed aperture without changing where a full blink closes."""
    for name in ("Face", "Whiskers"):
        if name not in meshes:
            continue
        mesh = meshes[name]
        part = mesh["primitives"][0]
        pos = accessor(doc, data, part["attributes"]["POSITION"])
        x, h, z = pos.T
        brow = (
            smooth(0.080, 0.111, z) * smooth(1.511, 1.527, h) * smooth(1.56, 1.539, h)
        )
        h += brow * (
            0.0047 * smooth(0.042, 0.013, abs(x)) - 0.003 * smooth(0.031, 0.047, abs(x))
        )
        x += np.sign(x) * 0.0026 * brow * smooth(0.042, 0.015, abs(x))
        for key, target in zip(
            mesh.get("extras", {}).get("targetNames", []),
            part.get("targets", []),
            strict=True,
        ):
            if not key.startswith("eyeBlink"):
                continue
            index = target["POSITION"]
            pos += 0.16 * cloth_normals.field(doc, data, index)
            field = doc["accessors"][index]
            sparse = field["sparse"]
            ref = sparse["values"]
            view = doc["bufferViews"][ref["bufferView"]]
            offset = ref.get("byteOffset", 0) + view.get("byteOffset", 0)
            delta = np.frombuffer(
                data, "<f4", count=sparse["count"] * 3, offset=offset
            ).reshape(-1, 3)
            delta *= 0.84
            field["min"] = delta.min(0).tolist()
            field["max"] = delta.max(0).tolist()

    for name in ("Eye l", "Eye r", "Eyes"):
        if name not in meshes:
            continue
        part = meshes[name]["primitives"][0]
        attrs = part["attributes"]
        height = accessor(doc, data, attrs["POSITION"])[:, 1]
        visibility = 1 - 0.78 * smooth(1.501, 1.509, height)
        accessor(doc, data, attrs["TEXCOORD_1"])[:, 0] = (0.5 + 31 * visibility) / 32


def roll_ends(doc, data, part, body):
    """Turn the raw underside back into the torso inside the wrapper."""
    faces = accessor(doc, data, part["indices"]).reshape(-1, 3)
    _, keys = np.unique(body.round(6), axis=0, return_inverse=True)
    keys = keys.ravel()
    edges = keys[faces[:, [0, 1, 1, 2, 2, 0]].reshape(-1, 2)]
    uniq, count = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
    boundary = np.isin(keys, uniq[count == 1])
    x, h, z = body.T
    waist = boundary & (h > 1.08) & (h < 1.13) & (abs(x) < 0.14)
    # A low camera used to see past the last row of ribs when she bent.
    # Close that loop as one fan with a common skin binding at its centre.
    tip = np.flatnonzero(waist)[0]
    body[tip] = (0, 1.124, 0.020)
    accessor(doc, data, part["attributes"]["NORMAL"])[tip] = (0, -1, 0)
    faces[waist[faces]] = tip
    kept = faces[(faces == tip).sum(axis=1) < 2]
    faces[: len(kept)] = kept
    index = doc["accessors"][part["indices"]]
    index["count"] = kept.size
    index["min"] = [int(kept.min())]
    index["max"] = [int(kept.max())]
    calves = boundary & (h > 0.325) & (h < 0.39)
    x[calves] -= 0.38 * (x[calves] - np.sign(x[calves]) * 0.145)
    z[calves] -= 0.38 * (z[calves] + 0.064)


def shape(actor, output, hip, pose, grid, anchors, reference, level):
    import game

    _, doc, payload = read(actor)
    data = bytearray(payload[8:])
    meshes = {m["name"]: m for m in doc["meshes"]}
    ease_eyes(doc, data, meshes)
    skin = meshes["Body"]["primitives"][0]["attributes"]
    body = accessor(doc, data, skin["POSITION"])
    mum_walk.tuck_calf(body[:, 1])
    x, h, front = body.T
    inside = (abs(x) < 0.151) & (h > 1.07) & (h < 1.215)
    depth = smooth(1.216, 1.149, h[inside])
    x[inside] *= 1 - 0.38 * depth
    front[inside] -= 0.35 * depth * (front[inside] - 0.020)
    roll_ends(doc, data, meshes["Body"]["primitives"][0], body)
    del body, x, h, front
    panel = meshes["Lap wrap"]
    (part,) = panel["primitives"]
    if level:
        reduce_panel(doc, data, part, reference, level)
    attrs = part["attributes"]
    rest = accessor(doc, data, attrs["POSITION"])[:, [0, 2, 1]] * [1, -1, 1]
    u, v = accessor(doc, data, attrs["TEXCOORD_0"]).astype(float).T
    faces = accessor(doc, data, part["indices"]).reshape(-1, 3)
    names = [doc["nodes"][j]["name"] for j in doc["skins"][0]["joints"]]
    joints = accessor(doc, data, attrs["JOINTS_0"])
    weights = accessor(doc, data, attrs["WEIGHTS_0"])
    mum_walk.bind(rest, u, joints, weights, names)

    # Detach the strided views before appending targets to the glTF buffer.
    weights, joints = weights.copy(), joints.copy()

    def blend(transforms):
        matrices = np.array([np.array(transforms[k])[:3] for k in names])
        return np.einsum("ij,ijab->iab", weights, matrices[joints])

    cuts = dict(mum_walk.cuts(rest, u, 1 - v, faces))
    closed = rest.copy()
    mum_walk.close_edge(closed, u, faces)
    cuts[cloth.SEAT_SHAPE] = mum_lap.seated(closed, u, blend(pose), hip, grid)
    for i, (key, (transforms, heads)) in enumerate(
        zip(mum_lap.FOLDS, anchors, strict=True)
    ):
        cuts[key] = mum_lap.bend(closed, u, blend(transforms), heads, i >= 3)
    cuts[mum_lap.SPREAD] = mum_lap.spread(rest, u)
    cuts[mum_lap.PRESS] = rest + mum_lap.compress(rest)
    del faces
    data, seam = mum_neckline.turn(doc, data, meshes, level)
    panel["extras"]["targetNames"] = list(cuts)
    panel["weights"] = [0.0] * len(cuts)
    part["targets"] = []
    for points in cuts.values():
        delta = (points - rest)[:, [0, 2, 1]] * [1, 1, -1]
        # The inner side of the fold follows the rib cage through skinning.
        delta = np.pad(delta, ((0, seam), (0, 0)))
        if not np.isfinite(delta).all():
            raise ValueError("Non-finite cloth cut")
        part["targets"].append({"POSITION": append(doc, data, delta)})
    del doc["animations"]
    for material in doc["materials"]:
        if material["name"] in mum.OCCLUSION_STRENGTH:
            material["occlusionTexture"]["strength"] = mum.OCCLUSION_STRENGTH[
                material["name"]
            ]
    cloth_normals.add_cloth_normals(doc, data)
    clip_proof.write(output, doc, data)
    game.inspect(output, expected_clips=(), profile=mum)


def blend_fold(w, name, i):
    times = {
        "pick_up": [10, 19, 29, 46, 55, 67, 74, 82],
        "put_down": [9, 17, 24, 38, 53, 66, 73, 83],
        "sit_down": [9, 20, 29, 39, 50],
        "get_up": [9, 19, 29, 37, 46],
    }[name]
    stages = (
        [None, 11, 12, 13, 7]
        if name in TRANSITION
        else [None, 8, 9, 10, 10, 9, 8, None]
    )
    if name == "get_up":
        stages.reverse()
    pos = np.interp(i, times, np.arange(len(times)))
    a = min(int(pos), len(stages) - 2)
    w[:7] *= sum(
        f
        for idx, f in ((stages[a], 1 - (pos - a)), (stages[a + 1], pos - a))
        if idx is None
    )
    for idx, f in ((stages[a], 1 - (pos - a)), (stages[a + 1], pos - a)):
        if idx is not None:
            w[idx] += f
    w[-1] = w[7] + 0.67 * w[13] + 0.3 * w[12]
    if name == "put_down":
        w[-2] = 0.91 * smooth(61, 71, i) * smooth(82, 75, i)


def author(sc, arm, stage, output):
    """Ease only the named local angles on a copy. Preserve the original clocks."""
    _, doc, raw = read(stage)
    data = bytearray(raw[8:])
    skin = doc["skins"][0]
    inverse = packed(doc, data, skin["inverseBindMatrices"], 5126, "MAT4")
    basis = {
        doc["nodes"][j]["name"]: (
            Matrix(m.reshape(4, 4).T.tolist()).to_3x3() @ UP.transposed()
        ).to_quaternion()
        for j, m in zip(skin["joints"], inverse, strict=True)
    }
    for clip in doc["animations"]:
        name = clip["name"]
        if clip.get("extras", {}).get("layer"):
            continue
        _, times = wrap_clips.timeline(clip, doc, data)
        clip_proof.select_clip(sc, arm, name)
        frames = {}
        controls = None
        for ch in clip["channels"]:
            c = ch["target"]
            sampler = clip["samplers"][ch["sampler"]]
            if c["path"] == "rotation":
                joint = doc["nodes"][c["node"]]["name"]
                frames[joint] = packed(doc, data, sampler["output"], 5122, "VEC4")
            elif c["path"] == "weights":
                controls = accessor(doc, data, sampler["output"]).reshape(
                    len(times), -1
                )
        if controls is None or controls.shape[1] != len(cloth.HEM_SHAPES) + len(PANELS):
            raise ValueError(f"Missing or incomplete cloth controls in {name}")
        if name in WALK:
            release(arm, frames, basis)

        for i, t in enumerate(times):
            f = float(t) * sc.render.fps / sc.render.fps_base
            sc.frame_set(int(f), subframe=f % 1)
            if name in WALK:
                adjust(relax(arm), frames, basis, i)
            if name in SEATED:
                controls[i, -1] = 1
            else:
                controls[i, 4:7] = mum_walk.leading_leg(arm)
            if name != "walk_wrapped" and name not in SEATED:
                w = controls[i]
                w[:2] += 0.5 * (1 - w[:4].sum())
                if name in {"walk", "set_off", "stop"} or name.startswith("turn_"):
                    w[-2] = {"stop": 0.96, "walk": 0.87, "set_off": 0.88}.get(
                        name, 0.45
                    )
                if name == "set_off":
                    w[-1] = 0.34
                    w[-2] *= (
                        1
                        - 0.44 * smooth(24, 31, i) * smooth(41, 36, i)
                        - 0.98 * smooth(45, 54, i) * smooth(63, 57, i)
                    )
                if name in {"give", "take"}:
                    w[-1] = 0.57
                if name in TRANSITION or name in {"pick_up", "put_down"}:
                    blend_fold(w, name, i)
            if name not in WALK:
                for side, sign in zip("lr", (1, -1)):
                    bone = arm.pose.bones["upperarm_" + side]
                    space = (
                        (bone.matrix @ bone.bone.matrix_local.inverted())
                        .to_quaternion()
                        .inverted()
                    )
                    axis = (
                        arm.pose.bones["pelvis"].matrix
                        @ arm.pose.bones["pelvis"].bone.matrix_local.inverted()
                    ).to_quaternion() @ Vector((0, 1, 0))
                    angle = 3.85 if name in SEATED | TRANSITION else 1.45
                    if name == "set_off":
                        angle += 1.65 * smooth(46, 53, i) * smooth(61, 55, i)
                    if name in {"pick_up", "put_down"}:
                        angle = (
                            3.85
                            if side == "l"
                            else 1.35 * smooth(4, 11, i) * smooth(20, 15, i)
                        )
                    if name in {"give", "take", "give_sit", "take_sit"} and side == "r":
                        angle *= smooth(18, 4, min(i, len(times) - 1 - i))
                    if side == "l" and name in {
                        "pick_up",
                        "put_down",
                        "sit_down",
                        "get_up",
                    }:
                        wrist = arm.pose.bones["hand_l"]
                        tip = arm.pose.bones["middle_03_l"].head
                        direction = (tip - wrist.head).cross(Vector((1, 0, 0.45)))
                        axis_local = (
                            wrist.matrix @ wrist.bone.matrix_local.inverted()
                        ).to_quaternion().inverted() @ direction
                        lift = smooth(18, 27, i) * smooth(39, 33, i)
                        adjust(
                            {
                                wrist.name: Quaternion(
                                    axis_local, np.radians(8.8 * lift)
                                )
                            },
                            frames,
                            basis,
                            i,
                        )
                    adjust(
                        {
                            bone.name: Quaternion(
                                space @ axis, np.radians(-sign * angle)
                            )
                        },
                        frames,
                        basis,
                        i,
                    )
        if name in WALK:
            hem = controls[:, 5]
            hem += np.clip(0.12 * (np.roll(hem, 1) - hem), -0.009, 0.009)
            hem[0] = hem[-1]
        if not np.isfinite(controls).all() or np.any(
            (controls < 0) | (controls > 1.00001)
        ):
            raise ValueError(f"Invalid weights in {name}")
    clip_proof.write(output, doc, data)


def build(folder, motion, output):
    if folder.resolve() == output.resolve():
        raise ValueError("Keep the original actors separate")
    output.mkdir(parents=True, exist_ok=True)
    sc = studio.new(1)
    sc.render.fps = 30
    _, lib, raw = read(motion)
    keep = {c["name"] for c in lib["animations"]} - SKIP
    pressed = {}
    for c in lib["animations"]:
        if c["name"] in SEATED:
            _, times = wrap_clips.timeline(c, lib, raw[8:])
            pressed[c["name"]] = np.zeros((len(times), len(PANELS)))
            pressed[c["name"]][:, 3] = 1
    arm = clip_proof.load(sc, folder / "mum_L0.glb", motion, {"sit", *mum_lap.SUPPORTS})
    end = clip_proof.select_clip(sc, arm, "sit")
    sc.frame_set(round(0.5 * end))
    body = next(o for o in sc.objects if o.type == "MESH" and o.data.name == "Body")
    pose = {b.name: b.matrix @ b.bone.matrix_local.inverted() for b in arm.pose.bones}
    hip = arm.pose.bones["pelvis"].head.copy()
    hand_pose = pose.copy()
    for side, sign in zip("lr", (1, -1)):
        bone = arm.pose.bones["upperarm_" + side]
        pivot = Matrix.Translation(bone.head)
        axis = pose["pelvis"].to_quaternion() @ Vector((0, 1, 0))
        turn = (
            pivot
            @ Matrix.Rotation(np.radians(-sign * 3.85), 4, axis)
            @ pivot.inverted()
        )
        for joint in [bone, *bone.children_recursive]:
            hand_pose[joint.name] = turn @ pose[joint.name]
    grid = mum_lap.settle(body, hand_pose, hip)
    anchors = list(mum_lap.supports(sc, arm))
    _, ref, payload = read(folder / "mum_L0.glb")
    for i in range(4):
        name = f"mum_L{i}.glb"
        shape(
            folder / name,
            output / name,
            hip,
            pose,
            grid,
            anchors,
            (ref, payload[8:]),
            i,
        )
    sc = studio.new(1)
    sc.render.fps = 30
    with TemporaryDirectory() as directory:
        stage = Path(directory) / "tracks.glb"
        wrap_clips.build(
            sc,
            output / "mum_L0.glb",
            motion,
            stage,
            mum_walk.SCALE,
            panels=PANELS,
            pressed=pressed,
            keep=keep,
        )
        arm = next(o for o in sc.objects if o.type == "ARMATURE")
        author(sc, arm, stage, output / "mum_clips.glb")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("motion", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    build(args.folder, args.motion, args.output)
