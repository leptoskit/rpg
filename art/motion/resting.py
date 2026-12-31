"""Standing about: what a person does while they wait, from and back to one pose.

Every idle clip starts and ends in the last pose of another clip, with the feet
where that one left them. So any of them can follow it, or each other.
"""

import numpy as np
from retarget import X, Y, about_y, mean_turn, mix, yaw
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation
from skeleton import SIDES, smooth, unit

EASE = 0.8  # seconds to go over from the shared pose, and back to it
LIMBS = ("clavicle_", "upperarm_", "lowerarm_", "hand_")
ARMS = 0.6  # the same for arms alone, in a clip that is no idle


class Pose:
    """The last frame of a finished clip."""

    def __init__(self, body, clip):
        turn, at = body.world(clip["local"][-1:], clip["hips"][-1:])
        self.turn = {name: turn[0, i] for name, i in body.index.items()}
        self.at = {name: at[0, i] for name, i in body.index.items()}
        self.middle = (self.at["thigh_l"] + self.at["thigh_r"]) / 2
        self.ankles = (self.at["foot_l"] + self.at["foot_r"]) / 2
        self.side = about_y(yaw(self.turn["pelvis"] @ body.rot("pelvis").T)) @ X


def rested(
    pose,
    body,
    turns,
    middle,
    feet,
    knees,
    clock,
    seconds,
    own,
    much=1.0,
    ease=EASE,
    tread=None,
    ends=(True, True),
):
    """Trunk, arms and hips of a recording on the feet of `pose`.

    With `own` the person takes their own stance in between. Without it, only
    what moves about their average is laid over the pose. `own = "arms"` is for
    a reach: the trunk moves away from how it was at the start, or at the end
    with `own = "arms at end"`, and the arms stay as they were against the
    chest. `much` is how much of its bend a reach keeps. `knees` are the ways
    out to the left that the knees hinge about. `tread` moves the feet instead
    of leaving both where they stand, and `ends` says whether the clip starts in
    the pose and whether it ends in it.
    """
    count = len(clock)
    share = np.ones(count)
    if ends[0]:
        share *= smooth(clock / ease)
    if ends[1]:
        share *= smooth((seconds - clock) / ease)
    over = middle - (feet["l"]["ankle"] + feet["r"]["ankle"]) / 2
    # On straight legs a millimetre of noise in the hips is ten degrees in a knee.
    wide = 0.03 if tread else 0.12
    over = gaussian_filter1d(over, wide / (clock[1] - clock[0]), axis=0)
    if own in ("arms", "arms at end"):
        start = np.abs(clock - (0 if own == "arms" else seconds)).argmin()
        reached(pose, body, turns, start, share * much)
        for s in SIDES:
            knees[s] = np.repeat(hinge(pose, body, s)[None], count, 0)
        stood(pose, feet, count)
        # Recorded without their legs, they seem to sit back. Most of it is not real.
        return pose.middle + (over - over[start]) * share[:, None] * 0.35
    if own:
        rest = pose.middle - pose.ankles
        under = pose.ankles
        if tread:
            tread(feet, share)
            under = (feet["l"]["ankle"] + feet["r"]["ankle"]) / 2
        middle = under + rest + (over - rest) * share[:, None]
    else:
        middle = pose.middle + (over - over.mean(0)) * share[:, None]
    for name, turn in turns.items():
        still = np.repeat(pose.turn[name][None], count, 0)
        if own:
            turns[name] = mix(still, turn, share)
        else:
            away = turn @ mean_turn(turn).T
            turns[name] = mix(np.repeat(np.eye(3)[None], count, 0), away, share) @ still
    for s in SIDES:
        still = hinge(pose, body, s)
        part = share[:, None] if own else 0.0
        knees[s] = still + (knees[s] - still) * part
    if not tread:
        stood(pose, feet, count)
    return middle


def hinge(pose, body, side):
    """The way out to the left that a knee hinges about in `pose`."""
    turned = pose.turn["thigh_" + side] @ body.rot("thigh_" + side).T
    hip, knee, ankle = (pose.at[b + side] for b in ("thigh_", "calf_", "foot_"))
    thigh, axis = unit(knee - hip), unit(ankle - hip)
    ahead = (knee - hip) - ((knee - hip) @ axis) * axis
    if np.linalg.norm(ahead) < 0.3 * np.linalg.norm(knee - hip):
        return turned @ X
    # From a knee that is well bent, `legs` has to find just this knee again.
    down = unit(body.at("calf_" + side) - body.at("thigh_" + side))
    left = turned @ unit(X - (X @ down) * down)
    return unit(left - thigh * (left @ ahead) / (thigh @ ahead))


def stood(pose, feet, count):
    """Both feet flat where `pose` has them."""
    for s in SIDES:
        for key, name in (("ankle", None), ("foot", "foot_"), ("ball", "ball_")):
            one = pose.turn[name + s] if name else pose.at["foot_" + s]
            feet[s][key] = np.repeat(one[None], count, 0)
        feet[s]["heel_on"] = feet[s]["ball_on"] = np.ones(count, bool)


def reached(pose, body, turns, start, share):
    """The trunk of `pose`, moved as the recorded one moves away from frame `start`.

    The arms stay as they were against the chest.
    """
    chest = turns["spine_03"] @ body.rot("spine_03").T
    for name, turn in turns.items():
        if not name.startswith(LIMBS):
            still = np.repeat(np.eye(3)[None], len(turn), 0)
            turns[name] = mix(still, turn @ turn[start].T, share) @ pose.turn[name]
    carried = turns["spine_03"] @ body.rot("spine_03").T @ chest.transpose(0, 2, 1)
    for name in turns:
        if name.startswith(LIMBS):
            turns[name] = carried @ turns[name]


def armed(pose, body, turns, times, leaves, joins, home=None):
    """Arms that come out of `pose`, go back to it, or both.

    Two people hold their arms in two ways, and a blend between their clips
    would show it as a shrug. Everything is taken against the chest. They hang
    until the second `home`, or from then on, where a hand has a load to go to.
    """
    first, last = (0, times[-1]) if home is None else (home, home)
    share = np.ones(len(times))
    if leaves:
        share *= smooth((times - first) / ARMS)
    if joins:
        share *= smooth((last - times) / ARMS)
    rest = body.rot("spine_03").T
    chest, still = turns["spine_03"] @ rest, pose.turn["spine_03"] @ rest
    for s in SIDES:
        for bone in LIMBS:
            name = bone + s
            turns[name] = mix(chest @ still.T @ pose.turn[name], turns[name], share)
    return turns


def fidget(feet, moves, clock):
    """Small movements of a foot that carries nothing, made by hand.

    `ahead`, `aside` and `lift` are metres, `toes` the degrees the toes hang
    down and `times` how often it goes there and back.
    """
    for move in moves:
        foot = feet[move["foot"]]
        t = np.clip((clock - move["start"]) / (move["end"] - move["start"]), 0, 1)
        edge = move.get("edge", 0.3)
        up = smooth(t / edge) * smooth((1 - t) / edge)
        there = np.sin(2 * np.pi * move.get("times", 1) * t) * up
        side = np.array([1.0 if move["foot"] == "l" else -1.0, 0, 0])
        path = np.array([0, 0, 1.0]) * move.get("ahead", 0.0) + side * move.get(
            "aside", 0.0
        )
        foot["ankle"] = (
            foot["ankle"] + there[:, None] * path + up[:, None] * Y * move["lift"]
        )
        # The shin swings about the knee, so the ankle also rises at each end.
        foot["ankle"][:, 1] += there**2 * move.get("ahead", 0.0) * 0.12
        down = np.radians(move.get("toes", 0.0)) * up - there * move.get("ahead", 0.0)
        tip = Rotation.from_rotvec(X * down[:, None]).as_matrix()
        out = about_y(np.radians(move.get("turn", 0.0)) * up * side[0])
        for part in ("foot", "ball"):
            foot[part] = out @ tip @ foot[part]
        free = up > 0
        foot["heel_on"] = foot["heel_on"] & ~free
        foot["ball_on"] = foot["ball_on"] & ~free
