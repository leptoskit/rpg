"""Fighting: every move comes out of one guard and goes back to it, on feet that hold the ground.

The guard is the last pose of the clip that takes it up. A foot that stays
turns about its ball, and a foot that steps takes up the difference in the air.
"""

import numpy as np
from retarget import about_y, mix, yaw
from scipy.spatial.transform import Rotation
from skeleton import SIDES, smooth

# How far each bone goes along with a blow to the chest, and how much later, in seconds.
CHAIN = {
    "pelvis": (0.15, 0.03),
    "spine_01": (0.4, 0.02),
    "spine_02": (0.75, 0.01),
    "spine_03": (1.0, 0.0),
    "neck_01": (0.8, 0.03),
    "Head": (0.8, 0.05),
}
LIMBS = ("clavicle_", "upperarm_", "lowerarm_", "hand_")


def near(angle):
    """An angle as the short way round."""
    return (angle + np.pi) % (2 * np.pi) - np.pi


def held(one, count):
    """One turn or place, repeated for every frame."""
    return np.repeat(one[None], count, 0)


def trodden(pose, body, feet, share, first, last, ends):
    """Feet that start and end where `pose` has them, or a whole step away from it.

    `share` is how much of the recording is left in every frame, and `ends` says
    whether the clip starts in the pose and whether it ends in it.
    """
    paths, free, count = {}, {}, len(share)
    for s in SIDES:
        foot, sole = feet[s], feet[s]["sole"]
        flat = foot["foot"] @ sole.rest[0].T
        ball = foot["ankle"] + flat @ (sole.joint - sole.ankle)
        up = ~(foot["heel_on"] | foot["ball_on"])
        up[:first] = up[last:] = False
        free[s] = up if up.sum() > 9 else up & False
        paths[s] = flat, foot["ball"] @ sole.rest[1].T, ball
    still = {s: pose.turn["foot_" + s] @ feet[s]["sole"].rest[0].T for s in SIDES}
    spot = {}
    for s in SIDES:
        sole = feet[s]["sole"]
        spot[s] = pose.at["foot_" + s] + still[s] @ (sole.joint - sole.ankle)
    # Where the pose stands in the room when the clip starts, and when it ends.
    away = [np.zeros(3), np.zeros(3)]
    if all(ends):
        # A foot that never lifts keeps the man where he is.
        if all(free[s].any() for s in SIDES):
            gone = sum(paths[s][2][last] - paths[s][2][first] for s in SIDES) / 2
            away[1] = gone * [1, 0, 1]
    else:
        s = min(SIDES, key=lambda s: free[s].sum())
        for k, i in enumerate((first, last)):
            away[k] = (paths[s][2][i] - spot[s]) * [1, 0, 1]
    for s in SIDES:
        foot, sole = feet[s], feet[s]["sole"]
        flat, toes, ball = paths[s]
        still_toes = pose.turn["ball_" + s] @ sole.rest[1].T
        # It makes up the difference while it moves, not while it waits.
        pace = np.linalg.norm(np.gradient(ball, axis=0)[:, [0, 2]], axis=1) * free[s]
        done = np.cumsum(pace) / max(pace.sum(), 1e-9)
        face = np.unwrap(yaw(flat))
        aim = yaw(still[s])
        a, b = near(aim - face[first]), near(aim - face[last])
        a, b = (a if ends[0] else 0.0), (b if ends[1] else 0.0)
        more = about_y(a + (b - a) * smooth(done))
        flat = mix(held(still[s], count), more @ flat, share)
        toes = mix(held(still_toes, count), more @ toes, share)
        if free[s].any():
            a, b = spot[s] + away[0] - ball[first], spot[s] + away[1] - ball[last]
            a, b = (a if ends[0] else a * 0), (b if ends[1] else b * 0)
            ball = ball + a + (b - a) * smooth(done)[:, None]
        else:
            ball = held(
                spot[s] if all(ends) else ball[first if ends[0] else last], count
            )
            # On the ball the heel swings round, and the toes turn with it.
            toes = about_y(yaw(flat))
            foot["ball_on"] = np.ones(count, bool)
            foot["heel_on"] = flat[:, 1, 2] > -np.sin(np.radians(3))
        swing = abs(np.gradient(np.unwrap(yaw(flat)))) > np.radians(0.04)
        foot["heel_on"] = foot["heel_on"] & ~swing
        ankle = ball - flat @ (sole.joint - sole.ankle)
        low = sole.place(ankle, flat, toes)[:, :, 1].min(1)
        ankle[:, 1] += np.maximum(-low, 0)
        foot["ankle"] = ankle
        foot["foot"], foot["ball"] = flat @ sole.rest[0], toes @ sole.rest[1]


def jolt(since, lasts):
    """How far a part has been knocked, `since` seconds after the blow: 1 at most."""
    rate = 5.0 / lasts
    swing = rate * 1.6
    t, top = np.maximum(since, 0), np.arctan2(swing, rate) / swing
    most = np.exp(-rate * top) * np.sin(swing * top)
    return np.exp(-rate * t) * np.sin(swing * t) / most


def struck(body, turns, middle, blows, clock):
    """A body that takes a blow: it starts at once, the head comes after, and it swings back.

    Each blow has `at`, degrees of `pitch` (up), `yaw` and `roll` (to his left),
    the `whip` of the head on top, how far the hips go `back`, `down` and `left`
    in metres, the degrees both shoulders `shrug`, and the seconds it `lasts`.
    """
    level = turns["pelvis"] @ body.rot("pelvis").T
    face = about_y(yaw(level))
    middle = middle.copy()
    for blow in blows:
        since = clock - blow["at"]
        way = np.radians([-blow.get("pitch", 0), blow.get("yaw", 0), 0])
        way[2] = -np.radians(blow.get("roll", 0))
        for name in turns:
            limb = name.startswith(LIMBS)
            if not limb and name not in CHAIN:
                continue
            part, late = (1.0, 0.02) if limb else CHAIN[name]
            part = part * jolt(since - late, blow["lasts"])
            if name in ("Head", "neck_01"):
                part = part + blow.get("whip", 0.0) * jolt(since, blow["lasts"])
            around = np.einsum("nij,j->ni", face, way) * part[:, None]
            turns[name] = Rotation.from_rotvec(around).as_matrix() @ turns[name]
        lift = np.radians(blow.get("shrug", 0.0)) * jolt(since, blow["lasts"])
        chest = turns["spine_03"] @ body.rot("spine_03").T
        for name, way in (("clavicle_l", 1), ("clavicle_r", -1)):
            around = chest[:, :, 2] * (way * lift)[:, None]
            turns[name] = Rotation.from_rotvec(around).as_matrix() @ turns[name]
        push = np.array([blow.get(k, 0.0) for k in ("left", "down", "back")])
        push *= [1, -1, -1]
        middle += (face @ push) * jolt(since - 0.02, blow["lasts"])[:, None]
    return middle
