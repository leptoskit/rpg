"""One arm to lay over any other clip: what it carries stays put while the rest walks.

A layer holds the bones of one arm, or only its fingers, and nothing else. The
game plays it at the phase of the clip below it, so an arm that sways with the
steps of a walk hardly moves over someone who stands.
"""

import numpy as np
from hands import in_air, solve
from measure import gaps
from retarget import Y, about_y, assemble, curl, mean_turn, mix, palm_of, yaw
from skeleton import FINGERS, frame, unit

ARM = ("clavicle_", "upperarm_", "lowerarm_", "hand_")


def bones(side, whole):
    """The bones of a layer: a whole arm, or the fingers of a hand."""
    fingers = [f"{f}_0{k}_{side}" for f in FINGERS for k in (1, 2, 3)]
    return [b + side for b in ARM] * whole + fingers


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


def layer(body, spec, clip):
    """The arm of `clip` brought to where it carries, with `swing` of its own swing left."""
    side, whole = spec["hand"], "at" in spec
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
        one = ahead @ lies(body, side, spec)
        still["hand_" + side] = (one @ body.rot("hand_" + side))[None]
        world, at = body.world(body.local(assemble(body, still)), hips)
        goal = in_air(body, world, side, {**spec, "at": ahead @ spec["at"]})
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
        for name in (b + side for b in ARM):
            against = chest.transpose(0, 2, 1) @ turns[name]
            sway = against @ mean_turn(against).T
            sway = mix(
                np.repeat(np.eye(3)[None], count, 0),
                sway,
                np.full(count, spec.get("swing", 0.0)),
            )
            pose = (still["spine_03"][0] @ rest).T @ still[name][0]
            turns[name] = chest @ sway @ pose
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
        "only": bones(side, whole),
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
