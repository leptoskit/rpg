"""Cut a paddle on the resting lap. Append one action to Dad's approved library."""

import argparse
import copy
import itertools
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector

sys.path.insert(0, str(Path(__file__).parent))
import clip_proof
import rig
import studio
import wrap
from close_hair import read
from hands import FINGERS
from wrap_clips import timeline

# Coordinates below are Blender metres. Only the root changes basis on export.
UP = Matrix.Rotation(math.pi / 2, 4, "X")
TOOLS = {
    "paddle": ("l", (0.176, -0.491, 0.625)),
    "knife": ("r", (-0.094, -0.467, 0.682)),
}
FIRST, LAST = 45, 225
GLANCE = (4.4, 5.6)


def quat(v):
    return Quaternion((v[3], *v[:3])).normalized()


def xyzw(q):
    return [q.x, q.y, q.z, q.w]


def curve(t, keys):
    """Smooth starts and stops, including the change from a cut to its return."""
    for (a, x), (b, y) in itertools.pairwise(keys):
        if t <= b:
            u = max(0, (t - a) / (b - a))
            return x + (y - x) * u * u * (3 - 2 * u)
    return keys[-1][1]


class Skeleton:
    """Work in the same 64 joint frames as the game, without importer bone rolls."""

    def __init__(self, doc):
        joints = doc["skins"][0]["joints"]
        names = {i: doc["nodes"][i]["name"] for i in joints}
        self.parent = {
            names[c]: name
            for i, name in names.items()
            for c in doc["nodes"][i].get("children", ())
        }
        self.offset = {
            name: Vector(doc["nodes"][i].get("translation", (0, 0, 0)))
            for i, name in names.items()
        }
        self.rest = {
            name: quat(doc["nodes"][i].get("rotation", (0, 0, 0, 1)))
            for i, name in names.items()
        }
        if len(joints) != 64 or set(self.rest) - set(self.parent) != {"root"}:
            raise ValueError("Expected the shared 64-joint skeleton")

    def world(self, pose, name):
        parent = self.world(pose, self.parent[name]) if name != "root" else UP
        position = pose["hips"] if name == "pelvis" else self.offset[name]
        return parent @ Matrix.LocRotScale(
            position, pose.get(name, self.rest[name]), None
        )

    def wrist(self, side):
        axes, middle = rig.carving_hand(side == "l")
        if side == "l":
            middle += Vector((0, 0.018, 0.021))
        return Matrix.LocRotScale(
            middle - axes @ self.offset["middle_01_" + side], axes.to_quaternion(), None
        )

    def fingers(self, side):
        grip = {}
        for finger in FINGERS:
            palm = self.wrist(side).to_quaternion()
            for k, direction in enumerate(rig.carving_finger(side == "l", finger), 1):
                name = f"{finger}_0{k}_{side}"
                base = palm @ self.rest[name]
                aim = (base @ Vector((0, 1, 0))).rotation_difference(
                    Vector(direction)
                ) @ base
                grip[name] = palm.inverted() @ aim
                if side == "l" and finger == "thumb" and k == 1:
                    # Oppose the four fingertips against the back of the rim.
                    grip[name] = (
                        Quaternion(
                            palm.inverted() @ Vector((1, 0, 0)), math.radians(9.7)
                        )
                        @ grip[name]
                    )
                if side == "l" and finger != "thumb":
                    # Flex around the lower rim, just short of the front face.
                    angle = {
                        "index": -0.067 if k == 1 else -0.141,
                        "middle": -0.154,
                        "ring": -0.14,
                        "pinky": 0.070 if k == 1 else -0.161,
                    }[finger]
                    spread = (
                        {"index": -0.144, "pinky": 0.105}.get(finger, 0)
                        if k == 1
                        else 0
                    )
                    grip[name] = (
                        Quaternion(palm.inverted() @ Vector((0, 1, 0)), spread)
                        @ Quaternion(palm.inverted() @ Vector((1, 0, 0)), angle)
                        @ grip[name]
                    )
                palm = aim
        return grip


def tracks(doc, data, action):
    """Read the dense or constant joint tracks emitted by art/motion."""
    _, times = timeline(action, doc, data)
    channels = {}
    for c in action["channels"]:
        target = c["target"]
        if target["path"] == "weights":
            continue
        is_rot = target["path"] == "rotation"
        bone = doc["nodes"][target["node"]]["name"]
        sampler = action["samplers"][c["sampler"]]
        acc = doc["accessors"][sampler["output"]]
        view = doc["bufferViews"][acc["bufferView"]]
        if acc["count"] not in (2, len(times)) or acc["componentType"] != (
            5122 if is_rot else 5126
        ):
            raise ValueError("Expected the shared motion library sample format")
        values = np.frombuffer(
            data,
            dtype="<i2" if is_rot else "<f4",
            offset=view.get("byteOffset", 0) + acc.get("byteOffset", 0),
            count=acc["count"] * (4 if is_rot else 3),
        ).reshape(acc["count"], -1)
        if acc["count"] == 2 and not np.array_equal(values[0], values[1]):
            raise ValueError(f"Unexpected varying two-key track for {bone}")
        channels[bone if is_rot else "hips"] = [
            quat(q / 32767) if is_rot else Vector(q) for q in values
        ]
    return [
        {k: values[i if len(values) > 2 else 0] for k, values in channels.items()}
        for i in range(len(times))
    ]


def arm(skel, pose, source, side, target, amount):
    """Swing around an outward pole, leaving the seated clavicles alone."""
    upper, lower, hand = [
        name + "_" + side for name in ("upperarm", "lowerarm", "hand")
    ]
    shoulder = skel.world(pose, upper).translation
    wrist = target.translation
    axis = wrist - shoulder
    reach = axis.length
    top, bottom = skel.offset[lower].length, skel.offset[hand].length
    if reach >= top + bottom:
        raise ValueError(f"{side} wrist out of reach by {reach - top - bottom:.4f} m")
    axis.normalize()
    along = (top * top - bottom * bottom + reach * reach) / (2 * reach)
    pole = (
        skel.world(source, lower).translation.lerp(
            Vector((0.374 if side == "l" else -0.374, -0.17, 0.73)), amount
        )
        - shoulder
    )
    radial = (pole - axis * axis.dot(pole)).normalized()
    elbow = shoulder + axis * along + radial * math.sqrt(top * top - along * along)
    for n, child, end in ((upper, lower, elbow), (lower, hand, wrist)):
        parent = skel.world(pose, skel.parent[n]).to_quaternion()
        base = parent @ source[n].slerp(skel.rest[n], amount)
        direction = end - skel.world(pose, n).translation
        pose[n] = (
            parent.inverted()
            @ (base @ skel.offset[child]).rotation_difference(direction)
            @ base
        )
    turn = (
        skel.world(source, hand).to_quaternion().slerp(target.to_quaternion(), amount)
    )
    pose[hand] = skel.world(pose, lower).to_quaternion().inverted() @ turn


def work(t):
    """A pair of short cuts, a tilted inspection and a slower finishing cut."""
    run = curve(
        t,
        [
            (0, -0.015),
            (1.85, -0.015),
            (2.31, 0.018),
            (2.49, 0.018),
            (2.92, -0.010),
            (3.10, -0.010),
            (3.58, 0.017),
            (3.8, 0.017),
            (4.38, -0.028),
            (5.66, -0.028),
            (6.21, -0.014),
            (6.41, -0.014),
            (7.05, 0.018),
            (7.25, 0.018),
            (7.5, -0.015),
            (9, -0.015),
        ],
    )
    lift = curve(
        t,
        [
            (0, 0.022),
            (1.5, 0.022),
            (1.85, 0),
            (2.31, 0),
            (2.49, 0.015),
            (2.92, 0.015),
            (3.10, 0),
            (3.58, 0),
            (3.80, 0.024),
            (4.38, 0.074),
            (5.66, 0.074),
            (6.21, 0.02),
            (6.41, 0),
            (7.05, 0),
            (7.25, 0.022),
            (9, 0.022),
        ],
    )
    inspect = curve(t, [(0, 0), (3.93, 0), (4.67, 1), (5.46, 1), (6.2, 0)])
    height = curve(
        t,
        [
            (0, 0),
            (1.5, 0),
            (1.88, 0.026),
            (4.7, 0.032),
            (6.33, 0.021),
            (7.12, 0.019),
            (7.5, 0),
        ],
    )
    # Yaw the grain out from his body. The knife advances along the
    # grain, then comes off the surface before moving back.
    move = Matrix.Translation((0, -0.031, 0.053 + height)) @ Matrix.Rotation(
        -0.083, 4, "Z"
    )
    pivot = Vector(TOOLS["paddle"][1])
    board = (
        move
        @ Matrix.Translation(pivot)
        @ Matrix.Rotation(-0.16 * inspect, 4, "X")
        @ Matrix.Translation(-pivot)
    )
    blade = move @ Matrix.Translation(
        (run, 0.018 * run - 0.44 * lift, 0.225 * run + lift)
    )
    return board, blade, inspect


def carving(skel, frames):
    if len(frames) != 271:
        raise ValueError("Expected Dad's nine-second sit")
    fingers = {s: skel.fingers(s) for s in "lr"}
    forward = skel.world(
        {"hips": skel.offset["pelvis"]}, "Head"
    ).to_quaternion().inverted() @ Vector((0, -1, 0))
    for i, source in enumerate(frames):
        if i == 0 or i == 270:
            yield source
            continue
        t = i / 30
        # Allow a held carve to repeat without dropping the tools. Ease the
        # slight sway in sit back to the same sample at both hand-offs.
        settle = curve(abs(i - LAST), [(0, 1), (20, 0)])
        if settle:
            source = {
                n: q.slerp(frames[FIRST][n], settle)
                if n != "hips" and q != frames[FIRST][n]
                else q
                for n, q in source.items()
            }
        pose = source.copy()
        board, blade, inspect = work(t)
        weight = curve(t, [(0, 0), (1.45, 1), (7.55, 1), (9, 0)])
        # Swing the knee around the line from hip to ankle, preserving
        # both position and orientation of the planted foot.
        for side, sign in (("l", -1), ("r", 1)):
            thigh, foot = "thigh_" + side, "foot_" + side
            hip = skel.world(pose, thigh)
            ankle = skel.world(pose, foot)
            axis = (ankle.translation - hip.translation).normalized()
            rotation = Quaternion(axis, math.radians(2.2) * sign * weight)
            pose[thigh] = (
                skel.world(pose, "pelvis").to_quaternion().inverted()
                @ rotation
                @ hip.to_quaternion()
            )
            pose[foot] = (
                skel.world(pose, "calf_" + side).to_quaternion().inverted()
                @ ankle.to_quaternion()
            )
        look = curve(t, [(0, 0), (1.01, 1), (7.88, 1), (9, 0)])
        for name, angle in [
            ("spine_01", 0.282),
            ("spine_02", 0.018),
            ("neck_01", 0.21),
        ]:
            pose[name] = pose[name] @ Quaternion((1, 0, 0), angle * weight)
        # Aim from the eyes instead of the base of the skull. The eyes
        # remain unkeyed helpers, available to the game's gaze control.
        head = skel.world(pose, "Head")
        aim = board @ Vector((0.016 + 0.105 * inspect, -0.485, 0.638))
        facing = head.to_quaternion()
        q = facing
        eyes = (skel.offset["eye_l"] + skel.offset["eye_r"]) * 0.5
        for _ in range(3):
            q = (q @ forward).rotation_difference(aim - head.translation - q @ eyes) @ q
        # Leave eleven degrees of the downward look to the eyes. On the
        # lifted return he can pause without assuming anyone is beside him.
        right = Vector((0, 0, 1)).cross(q @ forward).normalized()
        q = Quaternion(right, -math.radians(11 + 6 * inspect)) @ q
        pose["Head"] = source["Head"].slerp(
            skel.world(pose, "neck_01").to_quaternion().inverted() @ q, look
        )
        for side, transform in zip("lr", (board, blade), strict=True):
            target = transform @ skel.wrist(side)
            target.translation = skel.world(source, "hand_" + side).translation.lerp(
                target.translation, weight
            )
            target.translation.z += 0.105 * math.sin(weight * math.pi)
            arm(skel, pose, source, side, target, weight)
            for name, q in fingers[side].items():
                if name == "thumb_02_l":
                    rub = curve(t, [(0, 0), (4.36, 0), (4.93, 1), (5.64, 0)])
                    thumb = skel.wrist("l").to_quaternion() @ fingers["l"]["thumb_01_l"]
                    q = (
                        Quaternion(
                            thumb.inverted() @ Vector((0, 1, 0)), math.radians(-9) * rub
                        )
                        @ q
                    )
                pose[name] = source[name].slerp(q, weight)
        yield pose


def append(doc, data):
    if any(a["name"] == "carve" for a in doc["animations"]):
        raise ValueError("Start with the approved library without carve")
    action = copy.deepcopy(next(a for a in doc["animations"] if a["name"] == "sit"))
    samples = tracks(doc, data, action)
    skeleton = Skeleton(doc)
    new = list(carving(skeleton, samples))
    # Reuse the solved frame so quantization cannot introduce a seam.
    new[LAST] = new[FIRST]
    time = timeline(action, doc, data)[0]
    action["name"] = "carve"
    action["extras"]["glance"] = list(GLANCE)
    labels = action["extras"]["labels"]
    for label in labels:
        if label["name"].startswith("hand_"):
            label.update(start=FIRST / 30, end=LAST / 30)
    for c in action["channels"]:
        target = c["target"]
        if target["path"] != "rotation":
            continue
        name = doc["nodes"][target["node"]]["name"]
        if all(a[name] is b[name] for a, b in zip(samples, new, strict=True)):
            continue
        values = np.array([xyzw(p[name]) for p in new])
        signs = np.sign((values[1:] * values[:-1]).sum(1))
        if np.any(signs == 0):
            raise ValueError(f"Half turn on {name}")
        values[1:] *= np.cumprod(signs)[:, None]
        packed = np.rint(values * 32767).astype("<i2")
        view = len(doc["bufferViews"])
        doc["bufferViews"].append(
            {"buffer": 0, "byteOffset": len(data), "byteLength": packed.nbytes}
        )
        data.extend(packed.tobytes())
        track = action["samplers"][c["sampler"]]
        track.update(input=time, output=len(doc["accessors"]))
        doc["accessors"].append(
            {
                "bufferView": view,
                "componentType": 5122,
                "normalized": True,
                "count": len(values),
                "type": "VEC4",
            }
        )
    doc["animations"].append(action)
    return skeleton


def tools(out, skeleton):
    """Put each tool's grip at its origin, in the parent wrist's numerical axes."""
    import game

    studio.new(1)
    board = wrap.paddle(out, rounded=True)
    handle, blade = wrap.knife(fitted=True)
    game.join_parts(blade, [handle])
    sockets = {}
    for name, obj in (("paddle", board), ("knife", blade)):
        side, centre = TOOLS[name]
        wrist = skeleton.wrist(side)
        offset = wrist.inverted() @ Vector(centre)
        # Blender's exporter applies the Y-up change at the object level.
        # A child of a wrist is already past that change of axes.
        frame = wrist @ Matrix.Translation(offset)
        obj.data.transform(UP @ frame.inverted())
        point = bpy.data.objects.new("grip_" + side, None)
        bpy.context.collection.objects.link(point)
        point.parent = obj
        point["wrist_offset"] = list(offset)
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        point.select_set(True)
        path = out / (name + ".glb")
        bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            export_vertex_color="ACTIVE",
            use_selection=True,
            export_animations=False,
            export_extras=True,
            export_yup=True,
        )
        _, doc, _ = read(path)
        grip = next(n for n in doc["nodes"] if n["name"] == point.name)
        if doc.get("skins") or doc.get("animations") or "translation" in grip:
            raise ValueError("Expected a loose tool with its grip at the origin")
        sockets[name] = {
            "hand": "hand_" + side,
            "grip": point.name,
            "offset": list(offset),
        }
    return sockets


def build(source, out):
    out.mkdir(exist_ok=True, parents=True)
    dest = out / "dad_clips.glb"
    if source.resolve() == dest.resolve():
        raise ValueError("Keep the approved source library intact")
    _, doc, payload = read(source)
    original = copy.deepcopy(doc["animations"])
    data = bytearray(payload[8:])
    skeleton = append(doc, data)
    sockets = tools(out, skeleton)
    clip_proof.write(dest, doc, data)
    _, doc, payload2 = read(dest)
    if doc["animations"][:-1] != original or payload2[8 : len(payload)] != payload[8:]:
        raise ValueError("The base actions or their samples changed")
    samples = tracks(doc, payload2[8:], doc["animations"][-1])
    for socket in sockets.values():
        for key, i in (("take", FIRST), ("release", LAST)):
            frame = (
                UP.inverted()
                @ skeleton.world(samples[i], socket["hand"])
                @ Matrix.Translation(socket["offset"])
            )
            socket[key] = {
                "seconds": i / 30,
                "translation": list(frame.translation),
                "rotation": xyzw(frame.to_quaternion()),
            }
    (out / "grips.json").write_text(json.dumps(sockets, indent=2) + "\n")
    print(
        dest.name,
        len(doc["animations"]),
        "clips",
        dest.stat().st_size,
        "bytes",
        sockets,
        flush=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    build(args.source, args.output)
