"""Hands that rest on something or touch it: the arm is solved to where the palm has to be."""

import numpy as np
from measure import RODS
from retarget import X, Y, Z, assemble, curl, mix, palm_of
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation
from skeleton import FINGERS, SIDES, frame, smooth, unit

LEAD = 0.022  # metres from the middle of the palm toward the fingers, for a small thing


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
    a, b = hold["low"] if "low" in hold else (hold["start"], hold["end"])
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


def loosened(body, turns, bend, plan, times):
    """Let a hand hang at rest, and now and then close a little and open again.

    `plan` has the stirs of each hand. `much` is how far the fingers close, as a
    share of how they hang, the little finger first. `turn` is the degrees the
    hand rolls inward meanwhile.
    """
    for s, stirs in plan.items():
        shape, roll = np.ones((len(times), len(FINGERS))), np.zeros(len(times))
        for stir in stirs:
            long = stir["end"] - stir["start"]
            for n in range(len(FINGERS)):
                late = stir["start"] + 0.08 * (len(FINGERS) - 1 - n)
                part = np.clip((times - late) / long, 0, 1)
                shape[:, n] += stir["much"] * np.sin(np.pi * part) ** 2
            part = np.clip((times - stir["start"]) / long, 0, 1)
            roll += np.radians(stir.get("turn", 0.0)) * np.sin(np.pi * part) ** 2
        bend["loose_" + s] = shape
        name, inward = "hand_" + s, 1 if s == "l" else -1
        along = turns[name] @ body.rot(name).T @ palm_of(body, s)[0]
        about = Rotation.from_rotvec(along * (inward * roll)[:, None])
        turns[name] = about.as_matrix() @ turns[name]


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


def stroked(hold, times):
    """How far along a limb the hand is. `strokes` are seconds for each, and how much of the limb."""
    share = np.full((len(times), 1), hold.get("along", 0.8))
    if "strokes" in hold:
        period, much = hold["strokes"]
        share[:, 0] += much / 2 * np.sin(2 * np.pi * times / period)
    return share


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
    share = stroked(hold, times)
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


def on_arm(body, turn, at, side, hold, times):
    """Where wrist and hand go for fingers on the outer side of the other upper arm."""
    other = "r" if side == "l" else "l"
    size = body.at("pelvis")[1]
    a, b = body.index["upperarm_" + other], body.index["lowerarm_" + other]
    chest = turn[:, body.index["spine_03"]] @ body.rot("spine_03").T
    along = unit(at[:, b] - at[:, a])
    out = chest @ X * (1 if other == "l" else -1)
    out = unit(out - (out * along).sum(1, keepdims=True) * along)
    front = unit(np.cross(along, out))
    front = front * np.sign((front * (chest @ Z)).sum(1, keepdims=True))
    place = at[:, a] + (at[:, b] - at[:, a]) * stroked(hold, times)
    # The palm lies on the front of the arm and the fingers reach round it.
    lean = np.radians(hold.get("outer", 25))
    normal = front * np.cos(lean) + out * np.sin(lean)
    skin = place + normal * (0.058 * size + hold.get("over", 0.0))
    down = np.radians(hold.get("drop", 15))
    round_ = out * np.cos(lean) - front * np.sin(lean)
    fingers = unit(round_ * np.cos(down) + along * np.sin(down))
    lead, palm, _ = palm_of(body, side)
    hand = frame(fingers, -normal) @ frame(lead, palm).T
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


def in_air(body, turn, side, hold):
    """Where the wrist goes to have what it holds at a point in the air.

    `at` is metres to the left, up and ahead of where the person stands, for the
    middle of a thing `thick` metres thick. Two people can then hand it over.
    """
    lead, palm, _ = palm_of(body, side)
    away = palm_point(body, side) + palm * hold["thick"] / 2 + lead * LEAD
    hand = turn[:, body.index["hand_" + side]] @ body.rot("hand_" + side).T
    if "tilt" in hold:
        hand = lies(body, side, hold)[None]
    aside = hold.get("apart", 0.0) / 2 * (1 if side == "l" else -1)
    return np.array(hold["at"]) + [aside, 0, 0] - hand @ away


def lies(body, side, spec):
    """How a hand that bears something is turned: `inward`, `rise` and `tilt` in degrees.

    At `tilt` 0 the palm faces up, and at 90 to the middle of the body.
    """
    inner = np.array([-1.0 if side == "l" else 1.0, 0, 0])
    a, b, c = (np.radians(spec.get(k, 0.0)) for k in ("inward", "rise", "tilt"))
    level = np.array([0, 0, 1.0]) * np.cos(a) + inner * np.sin(a)
    fingers = level * np.cos(b) + Y * np.sin(b)
    palm = Y * np.cos(c) + inner * np.sin(c)
    lead, rest, _ = palm_of(body, side)
    return frame(unit(fingers), palm) @ frame(lead, rest).T


def cupped(body, side, hold, times):
    """Where wrist and hand go when two hands come under a thing and bear it together.

    Each of `keys` is a time, where the thing is as in `in_air`, how far `apart`
    the palms are, and how they are turned as in `lies`.
    """
    keys = hold["keys"]
    when = [key["at"] for key in keys]
    names = ("apart", "inward", "rise", "tilt")
    rows = np.array([[*key["place"], *(key[k] for k in names)] for key in keys], float)
    rows = PchipInterpolator(when, rows)(np.clip(times, when[0], when[-1]))
    hand = np.array([lies(body, side, dict(zip(names[1:], r[4:]))) for r in rows])
    lead, _, _ = palm_of(body, side)
    aside = X * (1 if side == "l" else -1) * rows[:, 3:4] / 2
    wrist = rows[:, :3] + aside - hand @ (palm_point(body, side) + lead * LEAD)
    return wrist, hand @ body.rot("hand_" + side)


def offered(body, turns, side, degrees):
    """Bring a whole arm forward, for the other hand to reach."""
    chest = turns["spine_03"] @ body.rot("spine_03").T
    swing = Rotation.from_rotvec(-(chest @ X) * np.radians(degrees)[:, None])
    for bone in ("upperarm", "lowerarm", "hand"):
        turns[f"{bone}_{side}"] = swing.as_matrix() @ turns[f"{bone}_{side}"]


def on_ground(body, world, at, side, hold, times):
    """A flat hand that carries weight on one spot, from the first to the last second of `loaded`.

    Before that it draws in over the ground as recorded.
    """
    i = body.index["hand_" + side]
    lead, palm, _ = palm_of(body, side)
    first, last = (np.abs(times - t).argmin() for t in hold["loaded"])
    fingers = world[first : last + 1, i] @ body.rot("hand_" + side).T @ lead
    ahead = unit(fingers.mean(0) * [1, 0, 1])
    turn = frame(ahead, -Y) @ frame(lead, palm).T @ body.rot("hand_" + side)
    points, bones, weights, _ = body.parts["Body"]
    hand = [f"{f}_0{k}_{side}" for f in FINGERS if f != "thumb" for k in (1, 2, 3)]
    hand = [body.index[n] for n in ["hand_" + side, *hand]]
    flat = np.isin(bones[np.arange(len(bones)), weights.argmax(1)], hand)
    deep = ((points[flat] - body.at("hand_" + side)) @ palm).max()
    path = gaussian_filter1d(at[:, i], 2, axis=0) * [1, 0, 1]
    spot = path[first : last + 1].mean(0)
    near = smooth(times / max(times[first], 1e-6))[:, None]
    path = path + (spot - path[first]) * near
    path[first:] = spot
    return path + (deep + 0.001) * Y, np.repeat(turn[None], len(times), 0)


def swung(turn, old, new):
    """`turn` after the shortest way from direction `old` to direction `new`."""
    old, new = unit(old), unit(new)
    axis = np.cross(old, new)
    size = np.linalg.norm(axis, axis=1, keepdims=True)
    angle = np.arctan2(size, (old * new).sum(1, keepdims=True))
    turned = Rotation.from_rotvec(axis / np.maximum(size, 1e-9) * angle)
    return turned.as_matrix() @ turn


def solve(body, turns, at, side, wrist, hand, share, wide=0.0, fore=0.0):
    """Bend the arm so that it ends at `wrist`, with the elbow on the side it was.

    `wide` points the elbow away from the body as well, and `fore` to the front, from 0 to 1.
    The roll of the arm goes over to that of a hinge as `share` grows.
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
    out = out + chest @ Z * fore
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
        bent = frame(way, hinge) @ frame(rest, still).T @ body.rot(name)
        was = turns[name] @ body.rot(name).T @ rest
        turns[name] = mix(swung(turns[name], was, way), bent, share)
    turns[names[2]] = hand
    return np.linalg.norm(d, axis=1) - far


def tips(body, side):
    """The rows of skin on the ends of the fingers."""
    _, bones, weights, _ = body.parts["Body"]
    lead = bones[np.arange(len(bones)), weights.argmax(1)]
    ends = [body.index[f"{f}_03_{side}"] for f in FINGERS]
    return np.flatnonzero(np.isin(lead, ends))


def touch(body, turns, hips, holds, times, bends, load=None):
    """Bring every hand to what it holds. `hips` is the path of the pelvis."""
    turn = assemble(body, turns)
    _, before = body.world(body.local(turn), hips)
    captured = dict(turns)
    for s in SIDES:
        for hold, share in held(holds, s, times):
            if not share.any() or hold["on"] == "grip":
                continue  # a hand that holds something small only closes
            if hold["on"] == "arm":
                offered(body, turns, "r" if s == "l" else "l", share * hold["meets"])
            if hold["on"] == "ground":
                # The thumb lies beside a flat hand.
                thumb = bends.get("thumb_" + s, bends[s])
                bends["thumb_" + s] = thumb + (-0.5 - thumb) * share
            turn = assemble(body, turns)
            curl(body, turn, bends)
            world, at = body.world(body.local(turn), hips)
            wrist, hand = at[:, body.index["hand_" + s]], turns["hand_" + s]
            if hold["on"] in ("leg", "shin"):
                goal, way = on_leg(body, world, at, s, hold, times)
            elif hold["on"] == "arm":
                goal, way = on_arm(body, world, at, s, hold, times)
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
            elif hold["on"] == "ground":
                goal, way = on_ground(body, world, at, s, hold, times)
            elif hold["on"] == "thing":
                goal, way = around(body, captured, before, s, hold)
            elif hold["on"] == "air":
                goal, way = in_air(body, world, s, hold) + hips[0] * [1, 0, 1], hand
                if "tilt" in hold:
                    way = lies(body, s, hold)[None] @ body.rot("hand_" + s)
                    way = np.repeat(way, len(hand), 0)
            elif hold["on"] == "cup":
                goal, way = cupped(body, s, hold, times)
                goal = goal + hips[0] * [1, 0, 1]
            elif hold["on"] == "load":
                goal, way = load.hand(s)
            else:
                raise ValueError(f"A hand cannot rest on {hold['on']}")
            wide, fore = (share[:, None] * hold.get(k, 0.0) for k in ("elbow", "fore"))
            to = wrist + (goal - wrist) * share[:, None]
            # A hand swings round what is in its way, on a bow.
            front = world[:, body.index["spine_03"]] @ body.rot("spine_03").T @ Z
            out = world[:, body.index["pelvis"]] @ body.rot("pelvis").T @ X
            out = out * (1 if s == "l" else -1)
            bow = front * hold.get("bow", 0.0) + out * hold.get("round", 0.0)
            bow = bow + Y * hold.get("arch", 0.0)
            to += bow * (4 * share * (1 - share))[:, None]
            if hold["on"] == "floor":
                # On its way it stays over the floor as well.
                under = hold.get("height", 0.004) - low - (to - wrist)[:, 1]
                to = to + np.maximum(under, 0)[:, None] * Y * (share > 0)[:, None]
            to_hand = mix(hand, way, share)
            short = solve(body, turns, at, s, to, to_hand, share, wide, fore)
            missed = short * (share > 0.95)
            if missed.max() > 0.01:
                far, when = missed.max() * 1000, times[missed.argmax()]
                print(
                    f"  hand_{s} is {far:.0f} mm short of the {hold['on']} at {when:.2f} s"
                )
    return turns
