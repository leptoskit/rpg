"""Standing about: what a person does while they wait, from and back to one pose.

Every idle clip starts and ends in the last pose of another clip, with the feet
where that one left them. So any of them can follow it, or each other.
"""

import numpy as np
from retarget import X, Y, about_y, mean_turn, mix, yaw
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation
from skeleton import SIDES, smooth

EASE = 0.8  # seconds to go over from the shared pose, and back to it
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


def rested(pose, body, turns, middle, feet, knees, clock, seconds, own):
    """Trunk, arms and hips of a recording on the feet of `pose`.

    With `own` the person takes their own stance in between. Without it, only
    what moves about their average is laid over the pose. `knees` are the ways
    out to the left that the knees hinge about.
    """
    count = len(clock)
    share = smooth(clock / EASE) * smooth((seconds - clock) / EASE)
    over = middle - (feet["l"]["ankle"] + feet["r"]["ankle"]) / 2
    # On straight legs a millimetre of noise in the hips is ten degrees in a knee.
    over = gaussian_filter1d(over, 0.12 / (clock[1] - clock[0]), axis=0)
    if own:
        rest = pose.middle - pose.ankles
        middle = pose.ankles + rest + (over - rest) * share[:, None]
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
        still = pose.turn["thigh_" + s] @ body.rot("thigh_" + s).T @ X
        part = share[:, None] if own else 0.0
        knees[s] = still + (knees[s] - still) * part
        for key, name in (("ankle", None), ("foot", "foot_"), ("ball", "ball_")):
            one = pose.turn[name + s] if name else pose.at["foot_" + s]
            feet[s][key] = np.repeat(one[None], count, 0)
        feet[s]["heel_on"] = feet[s]["ball_on"] = np.ones(count, bool)
    return middle


def armed(pose, body, turns, times, leaves, joins):
    """Arms that come out of `pose`, go back to it, or both.

    Two people hold their arms in two ways, and a blend between their clips
    would show it as a shrug. Everything is taken against the chest.
    """
    share = np.ones(len(times))
    if leaves:
        share *= smooth(times / ARMS)
    if joins:
        share *= smooth((times[-1] - times) / ARMS)
    rest = body.rot("spine_03").T
    chest, still = turns["spine_03"] @ rest, pose.turn["spine_03"] @ rest
    for s in SIDES:
        for bone in ("clavicle_", "upperarm_", "lowerarm_", "hand_"):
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
