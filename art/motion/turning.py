"""Small turns on the spot, out of a pose and back into it.

Every recording of a turn from a stand goes all the way round. So the way the
person looks first, and what back and arms do, come from there and shrink with
the angle. The steps are ours: they start in the feet of the pose and end in
the same feet, turned.
"""

import numpy as np
from retarget import X, Y, about_y, mean_turn, mix, yaw
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation
from skeleton import SIDES, smooth, unit


def heading(body, turns, first, last, step):
    """How far round the hips are, from 0 at the first frame to 1 at the last."""
    way = np.unwrap(yaw(turns["pelvis"] @ body.rot("pelvis").T))
    way = gaussian_filter1d(way, 0.05 / step)
    return way, np.clip((way - way[first]) / (way[last] - way[first]), 0, 1)


def followed(pose, body, turns, way, round_, angle, share, clock, seconds):
    """Trunk, head and arms of the recording on `pose`, turned by `angle` radians in all."""
    back = about_y(-way)
    go = smooth(clock / seconds)
    ease = smooth(clock / 0.2) * smooth((seconds - clock) / 0.25)
    frame = lambda t: int(np.abs(clock - t).argmin())
    face = about_y(angle * round_)
    for name, turn in turns.items():
        own = back @ turn
        ends = [mean_turn(own[frame(t) : frame(t) + 1]) for t in (0, seconds)]
        rest = mix(*(np.repeat(e[None], len(own), 0) for e in ends), go)
        away = own @ np.swapaxes(rest, 1, 2)
        none = np.repeat(np.eye(3)[None], len(own), 0)
        turns[name] = face @ mix(none, away, share * ease) @ pose.turn[name]


def stepped(pose, body, feet, knees, steps, angle, hips_way, clock):
    """The feet, step by step, and the hips between them.

    A step has its `foot`, when it leaves and lands, `to` which share of the
    whole turn it goes, how far `wide` of its place it lands, how high the heel peels in degrees and how high it lifts.
    """
    count = len(clock)
    pivot = pose.ankles * [1, 0, 1]
    weight = np.zeros(count)  # 1 with all of it on the left
    for s in SIDES:
        sign = 1.0 if s == "l" else -1.0
        round_, peel, lift = np.zeros(count), np.zeros(count), np.zeros(count)
        on = np.ones(count, bool)
        heel_on = np.ones(count, bool)
        before, was, wide = 0.0, 0.0, np.zeros(count)
        for one in (x for x in steps if x["foot"] == s):
            t = np.clip((clock - one["leaves"]) / (one["lands"] - one["leaves"]), 0, 1)
            round_ += (one["to"] - before) * smooth((t - 0.2) / 0.7)
            before = one["to"]
            wide += (one.get("wide", 0.0) - was) * smooth((t - 0.2) / 0.7)
            was = one.get("wide", 0.0)
            peel += one.get("peel", 20) * smooth(t / 0.45) * smooth((1 - t) / 0.55)
            lift += (
                one.get("lift", 0.016)
                * smooth((t - 0.15) / 0.35)
                * smooth((0.97 - t) / 0.4)
            )
            heel_on &= (t <= 0) | (t >= 1)
            on &= (t <= 0.15) | (t >= 0.97)
            # The other foot takes the weight a little before this one leaves.
            early = 0.14
            up = smooth((clock - one["leaves"] + early) / (early + 0.06))
            down = smooth((one["lands"] + early - clock) / (early + 0.06))
            weight -= sign * np.minimum(up, down)
        turn = about_y(angle * round_)
        ankle, ball = pose.at["foot_" + s], pose.at["ball_" + s]
        along = unit((ball - ankle) * [1, 0, 1])
        axis = np.cross(Y, along)
        tip = Rotation.from_rotvec(axis * np.radians(peel)[:, None]).as_matrix()
        # The heel comes up about the ball, and the toes stay level.
        low = ball * [1, 0, 1] + Y * pose.at["ball_" + s][1] - pivot
        path = low + np.einsum("nij,j->ni", tip, ankle - ball)
        path = path + wide[:, None] * pose.side * sign
        path = np.einsum("nij,nj->ni", turn, path) + pivot + lift[:, None] * Y
        feet[s] = {
            **feet[s],
            "ankle": path,
            "foot": turn @ tip @ pose.turn["foot_" + s],
            "ball": turn @ pose.turn["ball_" + s],
            "heel_on": heel_on,
            "ball_on": on,
        }
        out = pose.turn["thigh_" + s] @ body.rot("thigh_" + s).T
        # A knee points between where the hips and the foot look.
        knees[s] = about_y((angle * round_ + hips_way) / 2) @ out @ X
    return np.clip(weight, -1, 1)


def carried_over(pose, feet, weight, face, much):
    """The hips: between the feet, over the one that bears, and as high as in the pose."""
    middle = (feet["l"]["ankle"] + feet["r"]["ankle"]) / 2 * [1, 0, 1]
    from_feet = pose.middle - pose.ankles * [1, 0, 1]
    apart = (feet["l"]["ankle"] - feet["r"]["ankle"]) * [1, 0, 1]
    return middle + face @ from_feet + apart * (weight * much / 2)[:, None]
