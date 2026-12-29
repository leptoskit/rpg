"""Hands that rest on something or touch it: the arm is solved to where the palm has to be."""

import numpy as np
from measure import RODS
from retarget import X, Y, Z, assemble, curl, mix, palm_of
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation
from skeleton import FINGERS, SIDES, frame, smooth, unit


def held(holds, side, times):
    """How much a hand belongs to each of its holds, 0 to 1, one row for each."""
    out = []
    for hold in holds:
        if side not in hold["hands"]:
            continue
        a, b = hold.get("start", -1e9), hold.get("end", 1e9)
        into, off = hold.get("into", 0.3), hold.get("off", 0.3)
        up = smooth((times - (a - into)) / into) * smooth((b + off - times) / off)
        out.append((hold, up))
    return out


def stoop(body, turns, hold, times):
    """Bend down further than the performer, whose arms are longer for their height.

    Turns back, neck, head and arms by `stoop` degrees in all while the hand
    is down, or from the first to the last second of `low`, and returns how much of it there is in every frame.
    """
    a, b = hold.get("low", (hold["start"], hold["end"]))
    share = smooth((times - (a - 0.9)) / 0.9) * smooth((b + 0.9 - times) / 0.9)
    level = turns["pelvis"] @ body.rot("pelvis").T
    axis = unit(level[:, :, 0] * [1, 0, 1])
    part = {"pelvis": 0.3, "spine_01": 0.55, "spine_02": 0.8, "Head": 0.75}
    for bone in turns:
        angle = np.radians(hold["stoop"]) * share * part.get(bone, 1.0)
        turns[bone] = (
            Rotation.from_rotvec(axis * angle[:, None]).as_matrix() @ turns[bone]
        )
    return share


def grips(holds, times, usual):
    """The curl of each hand's fingers, from the clip's own and its holds."""
    out = {}
    for s in SIDES:
        out[s] = np.full(len(times), float(usual))
        for hold, share in held(holds, s, times):
            first, last = np.broadcast_to(hold.get("curl", 0.2), 2)
            begin, end = hold.get("start", times[0]), hold.get("end", times[-1])
            closes = hold.get("closes", max(end - begin, 1e-6))
            t = np.clip((times - begin) / closes, 0, 1)
            goal = first + (last - first) * smooth(t)
            out[s] += (goal - out[s]) * share
            if hold.get("keeps"):
                # What it took stays in the hand.
                after = times > begin + (end - begin) / 2
                out[s][after] = np.maximum(out[s][after], goal[after])
        out[s] = gaussian_filter1d(out[s], 1.0)
    return out


def palm_point(body, side):
    """The middle of the palm's skin from the wrist, in the bind pose."""
    _, palm, _ = palm_of(body, side)
    points, bones, weights, _ = body.parts["Body"]
    lead = bones[np.arange(len(bones)), weights.argmax(1)]
    knuckle = body.at("middle_01_" + side)
    middle = body.at("hand_" + side) * 0.35 + knuckle * 0.65
    hand = points[lead == body.index["hand_" + side]]
    near = np.linalg.norm(
        (hand - middle) - ((hand - middle) @ palm)[:, None] * palm, axis=1
    )
    deep = ((hand - middle) @ palm)[near < 0.3 * np.linalg.norm(knuckle - middle)]
    return (
        middle + palm * (deep.max() if len(deep) else 0.012) - body.at("hand_" + side)
    )


def on_leg(body, turn, at, side, hold, times):
    """Where wrist and hand go for a palm on the thigh, over the knee or on the shin."""
    size = body.at("pelvis")[1]
    if hold["on"] == "shin":
        wide, narrow = 0.062 * size, 0.04 * size
        a, b = body.index["calf_" + side], body.index["foot_" + side]
    else:
        wide, narrow = (r * size for r in RODS[0][2:4])
        a, b = body.index["thigh_" + side], body.index["calf_" + side]
    along = unit(at[:, b] - at[:, a])
    share = np.full((len(at), 1), hold.get("along", 0.8))
    if "strokes" in hold:
        # Up and down the leg: seconds for each, and how much of the leg.
        period, much = hold["strokes"]
        share[:, 0] += much / 2 * np.sin(2 * np.pi * times / period)
    place = at[:, a] + (at[:, b] - at[:, a]) * share
    # The top of the thigh as it lies: up, and a little to the outer side.
    outer = (turn[:, a] @ body.rest[a].T) @ X * (1 if side == "l" else -1)
    up = (turn[:, a] @ body.rest[a].T) @ Z
    lean = np.radians(hold.get("outer", 20))
    normal = unit(up * np.cos(lean) + outer * np.sin(lean))
    normal = unit(normal - (normal * along).sum(1, keepdims=True) * along)
    skin = place + normal * (wide + (narrow - wide) * share + hold.get("over", 0.0))
    # Fingers lie along the thigh, turned a little inward, and drop over the knee.
    turned = np.radians(hold.get("inward", 20)) * (-1 if side == "l" else 1)
    drop = np.radians(hold.get("drop", 0))
    ahead = Rotation.from_rotvec(normal * turned).as_matrix() @ along[:, :, None]
    ahead = unit(ahead[:, :, 0] * np.cos(drop) - normal * np.sin(drop))
    lead, palm, _ = palm_of(body, side)
    hand = frame(ahead, -normal) @ frame(lead, palm).T
    wrist = skin - hand @ palm_point(body, side)
    return wrist, hand @ body.rot("hand_" + side)


def around(body, turns, at, side, hold):
    """Where wrist and hand go when both hands bear one thing between them.

    It stays where the two captured hands had it. `tilt` turns the palms from
    facing up, at 0, to facing each other, at 90 degrees.
    """
    sign = 1 if side == "l" else -1
    pelvis = turns["pelvis"] @ body.rot("pelvis").T
    ahead = unit(pelvis[:, :, 2] * [1, 0, 1])
    left = np.cross(Y, ahead)
    both = [at[:, body.index["hand_" + s]] for s in SIDES]
    middle = (both[0] + both[1]) / 2 + Y * hold.get("raise", 0.0)
    middle = middle + ahead * hold.get("ahead", 0.0)
    if "least" in hold:
        # Short arms would hang straight. Bear it no lower over the hips and no
        # nearer to the belly than this.
        up, out = hold["least"]
        away = middle - at[:, body.index["pelvis"]]
        more = lambda have, want: want + 0.02 * np.logaddexp(0, (have - want) / 0.02)
        front = (away * ahead).sum(1)
        middle = middle + Y * (more(away[:, 1], up) - away[:, 1])[:, None]
        middle = middle + ahead * (more(front, out) - front)[:, None]
    # Forearms that hang steeply would break the wrist: follow them part of the way.
    lower = sum(
        unit(at[:, body.index["hand_" + s]] - at[:, body.index["lowerarm_" + s]])
        for s in SIDES
    )
    slope = np.arcsin(np.clip(unit(lower)[:, 1], -1, 1)) * hold.get("slope", 0.5)
    inward = np.radians(hold.get("inward", 12))
    level = ahead * np.cos(inward) - left * sign * np.sin(inward)
    fingers = level * np.cos(slope)[:, None] + Y * np.sin(slope)[:, None]
    tilt = np.radians(hold.get("tilt", 20))
    palm = Y * np.cos(tilt) - left * sign * np.sin(tilt)
    lead, rest, _ = palm_of(body, side)
    hand = frame(unit(fingers), palm) @ frame(lead, rest).T
    wrist = middle + left * sign * hold.get("apart", 0.12) / 2
    return wrist, hand @ body.rot("hand_" + side)


def solve(body, turns, at, side, wrist, hand, wide=0.0):
    """Bend the arm so that it ends at `wrist`, with the elbow on the side it was.

    `wide` points the elbow away from the body as well, from 0 to 1.
    """
    index = body.index
    names = [f"{b}_{side}" for b in ("upperarm", "lowerarm", "hand")]
    shoulder, elbow, was = (at[:, index[n]] for n in names)
    upper, lower = (
        body.at(names[1]) - body.at(names[0]),
        body.at(names[2]) - body.at(names[1]),
    )
    a, b = np.linalg.norm(upper), np.linalg.norm(lower)
    d = wrist - shoulder
    far = np.clip(np.linalg.norm(d, axis=1), abs(a - b) + 0.01, (a + b) * 0.995)
    axis = unit(d)
    # The elbow's way out, carried over from the captured arm.
    before = unit(was - shoulder)
    out = (elbow - shoulder) - ((elbow - shoulder) * before).sum(
        1, keepdims=True
    ) * before
    out = out - (out * axis).sum(1, keepdims=True) * axis
    chest = turns["spine_03"] @ body.rot("spine_03").T
    aside = chest @ X * (1 if side == "l" else -1)
    out = unit(gaussian_filter1d(unit(out), 1.0, axis=0)) + aside * wide
    out = unit(out - (out * axis).sum(1, keepdims=True) * axis)
    along = (a * a - b * b + far * far) / (2 * far)
    joint = shoulder + axis * along[:, None]
    joint = joint + out * np.sqrt(np.maximum(a * a - along**2, 0))[:, None]
    hinge = np.cross(joint - shoulder, shoulder + axis * far[:, None] - joint)
    still = unit(np.cross(upper, lower))
    for name, way, rest in (
        (names[0], joint - shoulder, upper),
        (names[1], shoulder + axis * far[:, None] - joint, lower),
    ):
        turns[name] = frame(way, hinge) @ frame(rest, still).T @ body.rot(name)
    turns[names[2]] = hand
    return np.linalg.norm(d, axis=1) - far


def tips(body, side):
    """The rows of skin on the ends of the fingers."""
    _, bones, weights, _ = body.parts["Body"]
    lead = bones[np.arange(len(bones)), weights.argmax(1)]
    ends = [body.index[f"{f}_03_{side}"] for f in FINGERS]
    return np.flatnonzero(np.isin(lead, ends))


def touch(body, turns, hips, holds, times, bends):
    """Bring every hand to what it holds. `hips` is the path of the pelvis."""
    turn = assemble(body, turns)
    _, before = body.world(body.local(turn), hips)
    captured = dict(turns)
    for s in SIDES:
        for hold, share in held(holds, s, times):
            if not share.any() or hold["on"] == "grip":
                continue  # a hand that holds something small only closes
            turn = assemble(body, turns)
            curl(body, turn, bends)
            world, at = body.world(body.local(turn), hips)
            wrist, hand = at[:, body.index["hand_" + s]], turns["hand_" + s]
            if hold["on"] in ("leg", "shin"):
                goal, way = on_leg(body, world, at, s, hold, times)
            elif hold["on"] == "floor":
                low = body.skin("Body", world, at, tips(body, s))[:, :, 1].min(1)
                goal = wrist + (hold.get("height", 0.004) - low)[:, None] * Y
                # Our feet are long for the arms: keep the hand off them.
                hip = world[:, body.index["pelvis"]] @ body.rot("pelvis").T
                ahead = unit(hip[:, :, 2] * [1, 0, 1])
                goal = goal + ahead * hold.get("ahead", 0.0)
                goal = goal + np.cross(ahead, Y) * hold.get("aside", 0.0) * (
                    -1 if s == "l" else 1
                )
                way = hand
            elif hold["on"] == "thing":
                goal, way = around(body, captured, before, s, hold)
            else:
                raise ValueError(f"A hand cannot rest on {hold['on']}")
            wide = share[:, None] * hold.get("elbow", 0.0)
            to = wrist + (goal - wrist) * share[:, None]
            if hold["on"] == "floor":
                # On its way it stays over the floor as well.
                under = hold.get("height", 0.004) - low - (to - wrist)[:, 1]
                to = to + np.maximum(under, 0)[:, None] * Y * (share > 0)[:, None]
            short = solve(body, turns, at, s, to, mix(hand, way, share), wide)
            worst = (short * share).max()
            if worst > 0.01:
                print(
                    f"  hand_{s} ends {worst * 1000:.0f} mm short of the {hold['on']}"
                )
    return turns
