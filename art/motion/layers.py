"""Arms to lay over any other clip: what they carry stays put while the rest walks.

A layer holds the bones of one arm or both, or only fingers, and nothing else. The
game plays it at the phase of the clip below it, so an arm that sways with the
steps of a walk hardly moves over someone who stands.
"""

import numpy as np
from hands import in_air, lies, solve
from loads import Load
from measure import gaps
from retarget import about_y, assemble, curl, mean_turn, mix, yaw
from skeleton import FINGERS

ARM = ("clavicle_", "upperarm_", "lowerarm_", "hand_")


def bones(side, whole):
    """The bones of a layer: a whole arm, or the fingers of a hand."""
    fingers = [f"{f}_0{k}_{side}" for f in FINGERS for k in (1, 2, 3)]
    return [b + side for b in ARM] * whole + fingers


def layer(body, spec, clip):
    """The arm of `clip`, or both, brought to where it carries, with `swing` of its own swing left."""
    sides, whole = spec["hand"], "at" in spec
    turn, _ = body.world(clip["local"], clip["hips"])
    turns = {
        name: turn[:, i] for name, i in body.index.items() if "_twist_" not in name
    }
    if whole:
        rest = body.rot("spine_03").T
        chest = turns["spine_03"] @ rest
        still = {k: mean_turn(v)[None] for k, v in turns.items()}
        ahead = about_y(yaw(still["spine_03"][0] @ rest))
        hips = clip["hips"].mean(0, keepdims=True) * [0, 1, 0]
        for side in sides:
            one = ahead @ lies(body, side, spec)
            still["hand_" + side] = (one @ body.rot("hand_" + side))[None]
            world, at = body.world(body.local(assemble(body, still)), hips)
            aside = spec.get("apart", 0.0) / 2 * (1 if side == "l" else -1)
            place = ahead @ (np.array(spec["at"]) + [aside, 0, 0])
            goal = in_air(body, world, side, {"at": place, "thick": spec["thick"]})
            solve(
                body,
                still,
                at,
                side,
                goal,
                still["hand_" + side],
                np.ones(1),
                spec.get("elbow", 0.0),
            )
        count = len(chest)
        for name in (b + side for side in sides for b in ARM):
            against = chest.transpose(0, 2, 1) @ turns[name]
            sway = against @ mean_turn(against).T
            sway = mix(
                np.repeat(np.eye(3)[None], count, 0),
                sway,
                np.full(count, spec.get("swing", 0.0)),
            )
            pose = (still["spine_03"][0] @ rest).T @ still[name][0]
            turns[name] = chest @ sway @ pose
        if len(sides) == 2:
            together(body, turns, chest, still)
    new = assemble(body, {k: v for k, v in turns.items() if k[:-5] not in FINGERS})
    curl(body, new, {s: np.full(len(new), spec["curl"]) for s in "lr"})
    local = body.local(new)
    local[-1] = local[0]
    return {
        "name": spec["name"],
        "local": local,
        "hips": clip["hips"],
        "step": clip["step"],
        "labels": [],
        "only": [b for side in sides for b in bones(side, whole)],
    }


def together(body, turns, chest, still):
    """Two hands under one thing keep their distance: they sway as one, and not each with its arm."""
    rest = body.rot("spine_03").T
    hips = np.repeat(body.at("pelvis")[None], len(chest), 0)
    place = lambda pose, at: body.world(body.local(assemble(body, pose)), at)[1]
    wrists = [body.index["hand_" + s] for s in "lr"]
    left, right = place(still, hips[:1])[0, wrists]
    apart = chest @ (still["spine_03"][0] @ rest).T @ (left - right)
    at = place(turns, hips)
    middle = at[:, wrists].mean(1)
    for s, way in (("l", 0.5), ("r", -0.5)):
        hand = chest @ (still["spine_03"][0] @ rest).T @ still["hand_" + s][0]
        goal, whole = middle + way * apart, np.ones(len(chest))
        solve(body, turns, at, s, goal, hand, whole)  # the elbows are out already


def borne(body, spec, clip, carry):
    """The arms of `clip` brought to the basket they carry.

    One held in front hangs on the chest, so nothing in these arms moves. To one
    on the head they reach from under it, and follow every step.
    """
    turn, at = body.world(clip["local"], clip["hips"])
    turns = {
        name: turn[:, i] for name, i in body.index.items() if "_twist_" not in name
    }
    count, times = len(turn), np.arange(len(turn)) * clip["step"]
    still = all(key["on"] == "front" for key in spec["load"]["keys"])
    if still:
        turns, times = {k: mean_turn(v)[None] for k, v in turns.items()}, times[:1]
        hips = clip["hips"].mean(0, keepdims=True)
        turn, at = body.world(body.local(assemble(body, turns)), hips)
    load = Load(body, turn, at, times, spec["load"], carry)
    for s in spec["hand"]:
        share = np.ones(len(times))
        wide, fore = (spec.get(k, 0.0) for k in ("elbow", "fore"))
        short = solve(body, turns, at, s, *load.hand(s), share, wide, fore)
        if short.max() > 0.002:
            print(f"  hand_{s} ends {short.max() * 1000:.0f} mm short of the basket")
    new = assemble(body, {k: v for k, v in turns.items() if k[:-5] not in FINGERS})
    bend = {s: np.zeros(len(new)) for s in "lr"}
    for s in spec["hand"]:
        load.fingers(bend, s, 1.0)
    curl(body, new, bend)
    local = np.repeat(body.local(new), count if still else 1, 0)
    local[-1] = local[0]
    return {
        "name": spec["name"],
        "local": local,
        "hips": clip["hips"],
        "step": clip["step"],
        "labels": [],
        "only": [b for s in spec["hand"] for b in bones(s, True)],
        "load": load,
    }


def laid(body, below, above):
    """`below` with the bones of the layer `above`, at the same phase."""
    count, more = len(below["local"]), len(above["local"])
    near = np.round(np.linspace(0, more - 1, count)).astype(int)
    local = below["local"].copy()
    rows = [body.index[b] for b in above["only"]]
    local[:, rows] = above["local"][near][:, rows]
    return {**below, "local": local, "name": f"{below['name']}+{above['name']}"}


def tight(body, clip, side):
    """The least distance of that arm from the body over a clip, in millimetres."""
    turn, at = body.world(clip["local"], clip["hips"])
    return gaps(body, turn, at)[:, "lr".index(side)].min() * 1000
