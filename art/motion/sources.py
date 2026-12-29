"""Open a take of any source as the same named joints, turned as they would be from a T-pose."""

from pathlib import Path

import numpy as np
from bvh import Take
from handover import Handover
from markers import Markers, axes, floor
from retarget import LONG, Source, Y, mean_turn
from skeleton import SIDES, unit

# Joints the smaller rigs lack, and the one that stands in for each.
STAND_IN = {
    "Spine3": "Spine1",
    "Spine2": "Spine1",
    "Neck1": "Neck",
}


def opened(who, path, raw):
    """A take of one person, who is an entry of `[who]` in `clips.toml`."""
    if path.endswith(".c3d"):
        room = Path(raw / who["markers"]).parent
        level = floor([room / name for name in who["floor"]])
        return Source.of(Markers(raw / path, raw / who["markers"], level))
    if path.endswith(".csv"):
        return Source.of(Handover(raw / path, who["name"], who["size"]))
    source = Source.of(Take(raw / path))
    if "squared" in who:
        still = Source.of(Take(raw / who["stand"]))
        source = squared(source, still, *who["squared"])
    return source


def squared(source, still, start, end):
    """A rig whose joints rest at any angle, brought to the axes of a T-pose.

    `start` to `end` is a stretch of `still` where the person stands straight.
    How each bone lies there says how far its joint is from where it should be.
    """
    a, b = round(start / still.step), round(end / still.step)
    left = unit((still["LeftUpLeg"] - still["RightUpLeg"]) * [1, 0, 1])
    up = np.broadcast_to(Y, left.shape)
    body = axes(y=up, x=left)
    want = {n: body for n in still.names if n.startswith(("Hips", "ToS", "Sp", "Ne"))}
    want["Head"] = body
    for s in SIDES:
        long, sign = LONG[s], 1 if s == "l" else -1
        at = {k: still[long + k] for k in ("Shoulder", "Arm", "ForeArm", "Hand")}
        at |= {k: still[long + k] for k in ("UpLeg", "Leg", "Foot", "ToeBase")}
        want[long + "UpLeg"] = axes(y=at["UpLeg"] - at["Leg"], x=left)
        want[long + "Leg"] = axes(y=at["Leg"] - at["Foot"], x=left)
        ahead = (at["ToeBase"] - at["Foot"]) * [1, 0, 1]
        want[long + "Foot"] = want[long + "ToeBase"] = axes(y=up, z=ahead)
        want[long + "Shoulder"] = axes(x=(at["Arm"] - at["Shoulder"]) * sign, y=up)
        upper, lower = at["ForeArm"] - at["Arm"], at["Hand"] - at["ForeArm"]
        hinge = elbow(source, s, still)
        want[long + "Arm"] = axes(x=upper * sign, y=hinge)
        want[long + "ForeArm"] = want[long + "Hand"] = axes(x=lower * sign, y=hinge)
    turn = source.turn.copy()
    for i, name in enumerate(source.names):
        if name in want:
            away = np.swapaxes(still.turns(name), 1, 2) @ want[name]
            turn[:, i] = turn[:, i] @ mean_turn(away[a:b])
    names, at = list(source.names), source.at
    for name, other in STAND_IN.items():
        if name not in names:
            i = names.index(other)
            names.append(name)
            at = np.concatenate([at, at[:, i : i + 1]], 1)
            turn = np.concatenate([turn, turn[:, i : i + 1]], 1)
    return Source(names, at, turn, source.step)


def elbow(source, side, still):
    """The outer way of the elbow's hinge while the person stands still.

    It is fixed in the upper arm, and shows where the elbow is bent most.
    """
    long = LONG[side]
    upper = unit(source[long + "ForeArm"] - source[long + "Arm"])
    lower = unit(source[long + "Hand"] - source[long + "ForeArm"])
    across = np.cross(upper, lower)
    bent = np.linalg.norm(across, axis=1)
    use = bent >= np.quantile(bent, 0.9)
    inside = np.einsum("nji,nj->ni", source.turns(long + "Arm")[use], across[use])
    axis = unit(inside.mean(0)) * (-1 if side == "l" else 1)
    return still.turns(long + "Arm") @ axis
