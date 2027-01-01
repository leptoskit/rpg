"""Fit the two Kinder-Gator strides and author Uyai's wall and quest gestures."""

import argparse
import json
import sys
import tomllib
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "motion"))
import feet
import glb
import hands
from retarget import X, Y, Z, mix
from skeleton import SIDES, Body, accessor, frame, smooth, unit

CREDIT = "Kinder-Gator 2.0 by Dong, Aristidou, Shamir, Mahler and Jain, https://zenodo.org/records/4079507, CC BY 4.0, https://creativecommons.org/licenses/by/4.0/. Child walk and run cropped, cleaned and fitted to a new skeleton."


def rotate(axis, angle):
    return Rotation.from_rotvec(np.asarray(angle)[..., None] * axis).as_matrix()


def track(name, local, hips, seconds, labels=()):
    return {
        "name": name,
        "local": local,
        "hips": hips,
        "step": seconds / (len(hips) - 1),
        "labels": list(labels),
    }


def stride(body, source, name, speed):
    """Scale travel with the leg, leaving room for the wider stance of a four-year-old."""
    times, local, hips, labels = glb.read(
        source.doc, source.data, name, source, rate=60
    )
    turn, at = source.world(local, hips)
    src = source.index
    ratio = (body.at("thigh_l")[1] - body.at("foot_l")[1]) / (
        source.at("thigh_l")[1] - source.at("foot_l")[1]
    )
    middle = (at[:, src["thigh_l"]] + at[:, src["thigh_r"]]) * 0.5 * ratio
    middle[:, 1] += body.at("foot_l")[1] - ratio * source.at("foot_l")[1]
    ankles = {}
    knees = {}
    for side, sign in (("l", 1), ("r", -1)):
        foot, ball, leg = (f"{bone}_{side}" for bone in ("foot", "ball", "thigh"))
        ankle = at[:, src[foot]] * ratio
        ankle[:, 0] += 0.008 * sign
        fr = turn[:, src[foot]] @ source.rot(foot).T
        br = turn[:, src[ball]] @ source.rot(ball).T
        sole = feet.Sole(body, side)
        p = sole.place(ankle, fr, br)
        clearance = p[:, :, 1].min(1)
        contact = np.zeros(len(times))
        for event in labels:
            if not event["name"].endswith("_" + side):
                continue
            start, end = event["start"], event["end"]
            contact = np.maximum(
                contact, smooth(np.minimum(times - start, end - times) / 0.041 + 1)
            )
        ankle[:, 1] -= np.minimum(0, clearance) + np.maximum(0, clearance) * contact
        ankles[side] = {
            "ankle": ankle,
            "foot": fr @ body.rot(foot),
            "ball": br @ body.rot(ball),
        }
        knees[side] = turn[:, src[leg]] @ source.rot(leg).T @ X
    # Pad the solve by a full stride either side for a continuous hip correction.
    travel = middle[-1] - middle[0]

    def extend(a):
        return np.concatenate([a[:-1], a, a[1:]])

    path = extend(middle)
    count = len(times) - 1
    path[:count] -= travel
    path[-count:] += travel
    for side in SIDES:
        knees[side] = extend(knees[side])
        ankles[side] = {k: extend(v) for k, v in ankles[side].items()}
        ankles[side]["ankle"][:count] -= travel
        ankles[side]["ankle"][-count:] += travel
    solved, pelvis, _ = feet.legs(
        times[1], body, extend(turn[:, src["pelvis"]]), path, ankles, knees
    )
    out = turn[:, [src[n] for n in body.names]]
    for bone, world in solved.items():
        out[:, body.index[bone]] = world[count:-count]
    local = body.local(out)
    # Retain the fingers' captured curl. Give the hands room to pass the knot.
    for side, sign in (("l", 1), ("r", -1)):
        i = body.index["upperarm_" + side]
        collar = body.parents[i]
        local[:, collar] = mix(
            body.rest[body.parents[collar]].T @ body.rest[collar],
            local[:, collar],
            np.full(len(times), 0.17),
        )
        parent = out[:, body.parents[collar]] @ local[:, collar]
        local[:, i] = np.swapaxes(parent, 1, 2) @ rotate(Z, 0.172 * sign) @ out[:, i]
    duration = travel[2] / speed
    scale = duration / times[-1]
    labels = [dict(e, start=e["start"] * scale, end=e["end"] * scale) for e in labels]
    return track(name, local, pelvis[count:-count], duration, labels)


def arm(body, local, hips, side, target, aim, weight, *, pinch=False):
    """Place a wrist and direct the hand independently, keeping an elbow pole outside."""
    world, at = body.world(local, hips)
    turns = {name: world[:, i] for name, i in body.index.items()}
    hand = "hand_" + side
    forward = body.at("middle_01_" + side) - body.at(hand)
    facing = turns[hand] @ body.rot(hand).T @ forward
    current = at[:, body.index[hand]]
    goal = current + (np.asarray(target) - current) * weight[:, None]
    # A raised wrist needs a pole below the shoulder. A hanging arm's pole
    # is behind it. Rotate continuously between those two directions.
    upper, lower = ("upperarm_" + side, "lowerarm_" + side)
    base = at[:, body.index[upper]]
    sign = 1 if side == "l" else -1
    u = body.at(lower) - body.at(upper)
    v = body.at(hand) - body.at(lower)
    a, b = np.linalg.norm(u), np.linalg.norm(v)
    d = goal - base
    far = np.clip(np.linalg.norm(d, axis=1), abs(a - b) + 0.01, (a + b) * 0.995)
    axis = unit(d)
    down = smooth((axis[:, 1] + 1) / 0.82)
    pole = np.column_stack(
        (sign * (0.93 + 0.24 * down), -down, 0.12 * down - 0.68 * (1 - down))
    )
    if pinch:
        pole = np.broadcast_to([0.12, -1.0, 0.28], axis.shape)
    out = unit(pole - axis * (axis * pole).sum(1, keepdims=True))
    along = (a * a - b * b + far * far) / (2 * far)
    elbow = (
        axis * along[:, None] + np.sqrt(np.maximum(0, a * a - along**2))[:, None] * out
    )
    fore = axis * far[:, None] - elbow
    hinge = np.cross(elbow, fore)
    rest_hinge = np.cross(u, v)
    for name, direction, reference in ((upper, elbow, u), (lower, fore, v)):
        bent = frame(direction, hinge) @ frame(reference, rest_hinge).T @ body.rot(name)
        carried = hands.swung(
            turns[name], turns[name] @ body.rot(name).T @ reference, direction
        )
        turns[name] = mix(carried, bent, 0.85 * weight)
    # Keep the roll of the forearm at the wrist, even when the hand
    # points almost opposite its direction in the resting clip.
    natural = turns[lower] @ body.rot(lower).T @ body.rot(hand)
    along = natural @ body.rot(hand).T @ forward
    reach = hands.swung(natural, along, np.broadcast_to(aim, facing.shape))
    turns[hand] = mix(turns[hand], reach, weight)
    for key in ("upperarm", "lowerarm", "hand"):
        i = body.index[f"{key}_{side}"]
        local[:, i] = (
            np.swapaxes(turns[body.names[body.parents[i]]], 1, 2) @ turns[body.names[i]]
        )


def rest(body, frames):
    pose = body.local(body.rest[None])
    stand = next(c for c in body.doc["animations"] if c["name"] == "Stand")
    for channel in stand["channels"]:
        target = channel["target"]
        if target["path"] != "rotation":
            continue
        bone = body.doc["nodes"][target["node"]]["name"]
        sampler = stand["samplers"][channel["sampler"]]
        keys = accessor(body.doc, body.data, sampler["output"])
        if sampler.get("interpolation") == "CUBICSPLINE":
            keys = keys[1::3]
        if not np.allclose(keys[0], keys[-1]):
            raise ValueError("Expected a still Stand")
        pose[0, body.index[bone]] = Rotation.from_quat(keys[0]).as_matrix()
    return np.repeat(pose, frames, axis=0), np.tile(body.at("pelvis"), (frames, 1))


def seat(body):
    """Fold the shins to her right, knees touching, hands resting on the lap."""
    phase = np.linspace(0, 1, 49)
    t = smooth(phase)
    local, hips = rest(body, len(t))
    world, _ = body.world(local, hips)
    for side, sign in (("l", 1), ("r", -1)):
        thigh, shin, foot, toe = [
            n + "_" + side for n in ("thigh", "calf", "foot", "ball")
        ]

        def orient(a, b, along, across):
            ref = frame(body.at(b) - body.at(a), X)
            world[:, body.index[a]] = mix(
                world[:, body.index[a]],
                frame(np.array(along), np.array(across)) @ ref.T @ body.rot(a),
                t,
            )

        orient(thigh, shin, [0.038 - sign * 0.009, -0.065, 0.196], [1, 0.52, 0])
        orient(
            shin,
            foot,
            [-0.104 + sign * 0.010, -0.002, -0.177 - sign * 0.023],
            [1, 0.18, -0.58],
        )
        roll = smooth((phase - 0.18) / 0.75)
        flat = rotate(Y, (0.77 - 0.19 * sign) * roll) @ rotate(X, 2.66 * roll)
        for key in (foot, toe):
            world[:, body.index[key]] = flat @ body.rot(key)
    pose = body.local(world)
    for side in SIDES:
        for key in ("thigh", "calf", "foot", "ball"):
            i = body.index[key + "_" + side]
            local[:, i] = pose[:, i]
    local[:, body.index["spine_01"]] = local[:, body.index["spine_01"]] @ rotate(
        X, 0.102 * t + 0.205 * np.sin(t * np.pi)
    )
    for side, sign in (("l", 1), ("r", -1)):
        # Lift the wrists over the knees on the way to her lap.
        reach = smooth(phase / 0.83)
        target = hips + [
            0.016 + 0.087 * sign,
            0.068 + 0.003 * sign,
            0.131 - 0.012 * sign,
        ]
        target[:, 1] += 0.046 * np.sin(np.pi * reach)
        target[:, 2] += 0.036 * np.sin(np.pi * reach)
        arm(
            body,
            local,
            hips,
            side,
            target,
            [-0.40 * sign, -0.21, 1],
            reach,
        )
    # Measure against the dressed mesh as the support moves from soles to toes.
    below = body.parts["Body"][0][:, 1] < 0.29
    points = body.skin("Body", *body.world(local, hips), below)
    hips[:, 1] -= points[:, :, 1].min(1)
    yield track("sit_down", local, hips, 1.6)
    yield track("sit", local[[-1, -1]], hips[[-1, -1]], 1.0)
    yield track("get_up", local[::-1], hips[::-1], 1.48)


def gesture(body, name):
    t = np.linspace(0, 1, 49)
    local, hips = rest(body, len(t))
    peek = smooth(t / 0.32)
    hold = peek * smooth((1 - t) / 0.26)
    if name == "lean":
        # Hips stay near the feet, the upper back takes the weight.
        bend = -0.15 * peek
        i = body.index["spine_01"]
        local[:, i] = local[:, i] @ rotate(X, bend)
        return track(name, local, hips, 1.6)
    shoulder = body.at("upperarm_r")
    release = smooth((0.49 - t) / 0.07) if name == "pinch" else smooth((0.79 - t) / 0.08)
    close = smooth((t - 0.32) / 0.09) * release
    if name == "point":
        hold = peek
        target = shoulder + [-0.15, 0.060, 0.220]
        aim = [-0.59, 0.21, 0.85]
        # Hold the arm still through the look back to her brother.
        turn = -0.48 * peek - 0.59 * smooth((t - 0.51) / 0.35)
        nod = -0.165 * peek
    elif name == "look_hand":
        target = [-0.077, 0.804, 0.206]
        aim = [0.21, 0.94, 0.23]
        turn = -0.112 * hold
        nod = 0.307 * hold
    elif name == "eat":
        # Bring the hand forward before drawing it in to the mouth.
        target = np.tile([-0.052, 0.801, 0.123], (len(t), 1))
        target[:, 2] += 0.018 * np.sin(hold * np.pi)
        aim = [0.51, 0.795, -0.34]
        turn = 0.083 * hold
        nod = 0.106 * hold
    elif name == "take":
        target = [-0.135, 0.696, 0.245]
        aim = [-0.16, 0.42, 0.91]
        turn = -0.15 * hold
        nod = 0.236 * hold
    else:
        turn = -0.66 * hold
        nod = -0.14 * hold
        # Keep watching him while the wrist arcs around his forearm and back.
        hold = peek * smooth((0.60 - t) / 0.175)
        target = np.tile([-0.259, 0.6411, 0.091], (len(t), 1))
        target[:, 0] += 0.019 * smooth((0.41 - t) / 0.09)
        target[:, 2] += 0.10 * np.sin(np.pi * hold) + 0.016 * (1 - close)
        aim = [-0.95, 0.159, -0.92]
    arm(body, local, hips, "r", target, aim, hold, pinch=name == "pinch")
    if name in ("look_hand", "pinch"):
        i = body.index["hand_r"]
        roll = 1.76 if name == "look_hand" else -1.16
        local[:, i] = local[:, i] @ rotate(Y, roll * hold)
    i = body.index["Head"]
    local[:, i] = local[:, i] @ rotate(Y, turn) @ rotate(X, nod)
    for finger in ("index", "middle", "ring", "pinky"):
        for j in range(1, 4):
            bone = body.index[f"{finger}_0{j}_r"]
            if name == "point" and finger == "index":
                rest_turn = body.rest[body.parents[bone]].T @ body.rest[bone]
                local[:, bone] = mix(local[:, bone], rest_turn, hold)
            elif name in ("pinch", "point", "take", "eat"):
                curl = hold if name == "point" else close
                bend = (
                    (0.60 if finger == "index" else 0.628) if name == "pinch" else 0.47
                )
                if name == "point":
                    bend = (0.79, 1.31, 0.87)[j - 1]
                local[:, bone] = local[:, bone] @ rotate(X, bend * curl)
    if name == "point":
        # Rest the pad across the second knuckle, leaving the index free.
        turns, at = body.world(local, hips)
        i = body.index["thumb_01_r"]
        thumb = at[:, body.index["thumb_03_r"]] - at[:, i]
        across = at[:, body.index["middle_02_r"]] - at[:, i]
        aim = hands.swung(turns[:, i], thumb, across)
        local[:, i] = mix(
            local[:, i], turns[:, body.parents[i]].transpose(0, 2, 1) @ aim, 0.71 * hold
        )
    if name == "pinch":
        # Bring the thumb pad to the fold just as the index closes.
        turns, at = body.world(local, hips)
        i = body.index["thumb_01_r"]
        end = body.index["thumb_03_r"]
        direction = at[:, end] - at[:, i]
        grasp = hands.swung(
            turns[:, i], direction, direction + [-0.014, -0.009, -0.0114]
        )
        local[:, i] = mix(
            local[:, i], turns[:, body.parents[i]].transpose(0, 2, 1) @ grasp, close
        )
    return track(name, local, hips, 1.6)


def credits(folder, out):
    """Pin the two moving takes and the reference poses used to retarget them."""
    motion = Path(__file__).resolve().parents[2] / "motion"
    clips = tomllib.loads((motion / "clips.toml").read_text())
    catalogue = tomllib.loads((motion / "sources.toml").read_text())
    source = next(s for s in catalogue["source"] if s["name"] == "Kinder-Gator 2.0")
    needed = set()
    for clip in clips["clip"]:
        if clip["set"] == "child" and clip["name"] in {"walk", "run"}:
            who = clips["who"][clip["who"]]
            needed.update((clip["take"], who["stand"], who["hang"]))
    by_path = {entry["path"]: entry for entry in source["file"]}
    records = (folder / "sources.toml").read_text()
    for path in sorted(needed):
        item = {k: source[k] for k in ("author", "url", "licence")}
        item.update(
            id=Path(path).stem, path=path, sha256=by_path[path]["sha256"], credit=CREDIT
        )
        records += "\n[[asset]]\n" + "".join(
            f"{k} = {json.dumps(v)}\n" for k, v in item.items()
        )
    (out / "sources.toml").write_text(records)
    (out / "CREDITS.txt").write_text(
        (folder / "CREDITS.txt").read_text().rstrip() + "\n" + CREDIT + "\n"
    )


def make(actor, library, out):
    out.mkdir(exist_ok=True, parents=True)
    credits(actor.parent, out)
    body = Body(actor)
    src = Body(library)
    stand, hips = rest(body, 2)
    clips = [track("idle", stand, hips, 1)]
    clips.extend(
        stride(body, src, name, speed) for name, speed in (("walk", 1.1), ("run", 2.6))
    )
    clips.extend(seat(body))
    clips.extend(
        gesture(body, k) for k in ("lean", "look_hand", "eat", "take", "pinch", "point")
    )
    glb.write(out / "uyai_clips.glb", body, clips, CREDIT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("actor", type=Path)
    parser.add_argument("library", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    make(args.actor, args.library, args.out)
