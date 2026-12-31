"""Down on both knees, back on the heels, and up again.

No free recording shows it, so hips, legs and feet follow a path made here. The
trunk, the head and the arms are recorded. Both knees go down together and no
foot steps back, so that a wrapper stays closed.

Everything is worked out the way down, from standing to sitting on the heels.
Getting up is the same path with its own times, run backwards.
"""

import numpy as np
from feet import Sole
from resting import LIMBS, hinge
from retarget import X, Y, about_y, mix, yaw
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter1d
from scipy.optimize import brentq
from scipy.spatial.transform import Rotation
from skeleton import SIDES, smooth, unit

LEGS = ("thigh_", "calf_", "foot_", "ball_")
SOLE_UP = 147.0  # degrees from standing to the back of the foot on the ground


def tipped(degrees):
    """The heel comes up and over the toes by so many degrees."""
    return Rotation.from_rotvec(X * np.radians(degrees)[:, None]).as_matrix()


class Foot:
    """One foot, on its sole, on its toes or on its back."""

    def __init__(self, body, stand, side):
        sole = Sole(body, side)
        points, bones, weights, _ = body.parts["Body"]
        lead = bones[np.arange(len(bones)), weights.argmax(1)]
        shin = np.where(bones == body.index["calf_" + side], weights, 0).sum(1)
        # All of its skin and not only the sole.
        sole.rows = np.flatnonzero(np.isin(lead, [sole.foot, sole.ball]) & (shin < 0.2))
        sole.points = points[sole.rows]
        share = np.where(bones[sole.rows] == sole.ball, weights[sole.rows], 0).sum(1)
        sole.toes = np.clip(share, 0, 1)[:, None]
        self.sole, self.along = sole, sole.joint - sole.ankle
        self.rest = [body.rot(b + side) for b in ("foot_", "ball_")]
        self.face = yaw(stand.turn["foot_" + side] @ self.rest[0].T)
        self.ankle = stand.at["foot_" + side] - stand.at["pelvis"] * [1, 0, 1]
        self.ball = self.ankle + about_y(self.face) @ self.along

    def high(self, heel, toes):
        """How high the ankle is when the lowest skin just lies on the ground."""
        nowhere = np.zeros((len(heel), 3))
        return -self.sole.place(nowhere, tipped(heel), tipped(toes))[:, :, 1].min(1)

    def raised(self, heel):
        """The ankle when only the heel comes up and the toes stay where they stood."""
        ankle = self.ball - tipped(heel) @ self.along @ about_y(self.face).T
        ankle[:, 1] = self.high(heel, np.zeros(len(heel)))
        return ankle


class Kneeling:
    """Where knees, feet and hips go for someone who kneels down from the pose `stand`.

    The hips of that pose are over the origin.
    """

    def __init__(self, body, stand, spec):
        self.body, self.stand, self.spec = body, stand, spec
        self.thigh, self.shin = (
            np.linalg.norm(body.at(a + "_l") - body.at(b + "_l"))
            for a, b in (("calf", "thigh"), ("foot", "calf"))
        )
        self.foot = {s: Foot(body, stand, s) for s in SIDES}
        # Both knees land beside each other though one foot stands a little ahead.
        heels, high = np.array([float(spec["heels"])]), spec["high"]
        ankles = {s: self.foot[s].raised(heels)[0] for s in SIDES}
        ahead = np.mean(
            [a[2] + np.sqrt(self.shin**2 - (a[1] - high) ** 2) for a in ankles.values()]
        )
        self.knee, self.heel = {}, {}
        for s, out in zip(SIDES, (1, -1)):
            aside = out * spec["knees"] / 2
            self.knee[s] = np.array([aside, high, ahead - out * spec["uneven"] / 2])
            self.heel[s] = brentq(self.miss, 5, 100, args=(s,))

    def miss(self, heel, side):
        """How much too far a knee is from the ankle with the heel up by `heel` degrees."""
        ankle = self.foot[side].raised(np.array([heel]))[0]
        return np.linalg.norm(ankle - self.knee[side]) - self.shin

    def feet(self, clock, plan):
        """Both feet: up on the toes until the knees are down, then over onto their backs."""
        out = {}
        for s, wide in zip(SIDES, (1, -1)):
            foot, knee = self.foot[s], self.knee[s]
            down = plan["lands"][s]
            begin, end = plan["toes"]
            share = smooth((clock - plan["heels"]) / (down - plan["heels"]))
            over = smooth((clock - begin) / (end - begin))
            heel = self.heel[s] * share + (SOLE_UP - self.heel[s]) * over
            # The toes stay bent until the foot has gone over most of them.
            after = smooth(
                (clock - begin - 0.3 * (end - begin)) / (0.7 * (end - begin))
            )
            toes = (SOLE_UP + 6) * after
            ankle = foot.raised(heel)
            lying = foot.high(heel, toes)
            eased = gaussian_filter1d(lying, 0.02 / abs(clock[1] - clock[0]))
            lying = np.maximum(lying, eased)
            # From here on the shin turns about the knee.
            back = foot.raised(np.array([self.heel[s]]))[0] - knee
            aside = (
                back[0] + (wide * self.spec["ankles"] / 2 - knee[0] - back[0]) * over
            )
            rise = lying - knee[1]
            along = np.sqrt(self.shin**2 - rise**2 - aside**2)
            turned = knee + np.stack((aside, rise, -along), -1)
            ankle = np.where((clock < begin)[:, None], ankle, turned)
            # A foot on its back lies in line with the shin.
            flat = (tipped(np.array([SOLE_UP])) @ foot.along)[0]
            line = np.arctan2(knee[0] - wide * self.spec["ankles"] / 2, self.shin)
            face = line - np.arctan2(-flat[0], -flat[2])
            way = about_y(foot.face + (face - foot.face) * over)
            stand = [
                about_y(-foot.face) @ self.stand.turn[b + s] @ r.T
                for b, r in zip(("foot_", "ball_"), foot.rest)
            ]
            still = np.repeat(np.eye(3)[None], len(clock), 0)
            level = [mix(still @ one, still, share) for one in stand]
            out[s] = {
                "ankle": ankle,
                "foot": way @ tipped(heel) @ level[0] @ foot.rest[0],
                "ball": way @ tipped(toes) @ level[1] @ foot.rest[1],
                "heel_on": clock < plan["heels"] + 0.02,
                "ball_on": clock < begin,
            }
        return out

    def joints(self, pelvis):
        """From between the hips to each hip."""
        mid = (self.body.at("thigh_l") + self.body.at("thigh_r")) / 2
        turned = pelvis @ self.body.rot("pelvis").T
        return {s: turned @ (self.body.at("thigh_" + s) - mid) for s in SIDES}

    def upon(self, pelvis, middle):
        """Pelvis and hips at the height of `middle`, on knees that stay where they are.

        Two thighs on two knees leave the hips only a little freedom: they give way
        forward or back, and turn until both thighs just reach.
        """
        middle = middle.copy()
        middle[:, 2] = self.knee["l"][2] - 0.9 * self.thigh
        for _ in range(12):
            hip = self.joints(pelvis)
            away = {s: middle + hip[s] - self.knee[s] for s in SIDES}
            left, right = (np.linalg.norm(away[s], axis=1) for s in SIDES)
            level = -(away["l"] + away["r"])[:, 2] / (left + right)
            wide = hip["l"][:, 0] - hip["r"][:, 0]
            pelvis = about_y((right - left) / (wide * level)) @ pelvis
            middle[:, 2] += ((left + right) / 2 - self.thigh) / level
        return pelvis, middle

    def hips(self, clock, pelvis, plan):
        """Pelvis and path of the hips: free in the air, then about the knees."""
        first, last = sorted(plan["lands"].values())
        stand = self.stand.middle - self.stand.at["pelvis"] * [1, 0, 1]
        toes = (self.foot["l"].ball + self.foot["r"].ball)[2] / 2
        # Down onto the heels, soft at the end.
        span = plan["sits"] - last
        t = np.clip((clock - last) / span, 0, 1)
        height = self.spec["seat"] + (plan["land"] - self.spec["seat"]) * (
            (1 - t) ** 3 * (1 + 3 * t)
        )
        height -= plan["speed"] * span * t * (1 - t) ** 3
        square, seated = self.upon(pelvis, height[:, None] * Y)
        near = np.abs(clock - last).argmin()
        ready = smooth((clock - last + 0.4) / 0.4)
        turned = square[near] @ pelvis[near].T
        air = mix(np.repeat(np.eye(3)[None], len(clock), 0), turned, ready) @ pelvis
        pelvis = np.where((clock < last)[:, None, None], air, square)

        times, spots = [plan["begins"]], [stand]
        for when, up, ahead in plan["by"]:
            aside = stand[0] * (1 - when / last)
            times.append(when)
            spots.append(np.array([aside, up, toes + ahead]))
        times.append(last)
        spots.append(seated[near])
        falls = np.array([0.0, -plan["speed"], plan.get("drift", 0.0)])
        path = CubicSpline(times, spots, bc_type=((1, np.zeros(3)), (1, falls)))
        free = path(np.clip(clock, times[0], last))
        # The first knee is down a moment before the other: hold the hips to it.
        lead = min(SIDES, key=plan["lands"].get)
        hip = self.joints(pelvis)[lead]
        away = free + hip - self.knee[lead]
        held = unit(away) * self.thigh - away
        into = held[np.abs(clock - first).argmin()]
        early = smooth((clock - (first - 0.2)) / 0.2)[:, None]
        free = free + np.where((clock < first)[:, None], into * early, held)
        return pelvis, np.where((clock < last)[:, None], free, seated)

    def hinges(self, middle, pelvis, feet, clock, plan):
        """The axis each knee turns about: that of the standing leg, then that of the bent one."""
        hip, out = self.joints(pelvis), {}
        for s in SIDES:
            thigh = middle + hip[s] - self.knee[s]
            bent = unit(np.cross(thigh, feet[s]["ankle"] - self.knee[s]))
            bent = bent * np.sign(bent[:, :1])
            down = plan["lands"][s]
            still = hinge(self.stand, self.body, s)
            near = bent[np.abs(clock - down).argmin()]
            share = smooth(clock / down)[:, None]
            out[s] = np.where(
                (clock < down)[:, None], unit(still + (near - still) * share), bent
            )
        return out

    def down(self, clock, pelvis, plan):
        """Hips, feet, the axes of the knees and when each lands, on the way down."""
        late = plan.get("late", {})
        plan = {**plan, "lands": {s: plan["lands"] + late.get(s, 0.0) for s in SIDES}}
        feet = self.feet(clock, plan)
        pelvis, middle = self.hips(clock, pelvis, plan)
        knees = self.hinges(middle, pelvis, feet, clock, plan)
        return pelvis, middle, feet, knees, plan["lands"]

    def stay(self, pelvis, middle, pose):
        """The same for someone who is down already, with the shins of `pose`."""
        pelvis, middle = self.upon(pelvis, middle)
        count = len(middle)
        feet, knees, hip = {}, {}, self.joints(pelvis)
        for s in SIDES:
            ankle = pose.at["foot_" + s]
            feet[s] = {
                "ankle": np.repeat(ankle[None], count, 0),
                "foot": np.repeat(pose.turn["foot_" + s][None], count, 0),
                "ball": np.repeat(pose.turn["ball_" + s][None], count, 0),
                "heel_on": np.zeros(count, bool),
                "ball_on": np.zeros(count, bool),
            }
            thigh = middle + hip[s] - self.knee[s]
            bent = unit(np.cross(thigh, ankle - self.knee[s]))
            knees[s] = bent * np.sign(bent[:, :1])
        return pelvis, middle, feet, knees


def bowed(clock, times):
    """How far he is down, from 0 to 1: from the first to the second of four times, and back."""
    a, b, c, d = times
    return smooth((clock - a) / (b - a)) * smooth((d - clock) / (d - c))


def tip_over(turns, degrees):
    """Bow forward from the hips, with a straight back."""
    for name in turns:
        if not name.startswith(LEGS):
            turns[name] = tipped(degrees) @ turns[name]


def lingering(take, spec):
    """The take with `more` seconds added between `start` and `end`, which it goes through slower."""
    a, b, more = spec["start"], spec["end"], spec["more"]
    total = len(take.at) * take.step + more
    times = np.arange(0, total, take.step)
    then = np.interp(times, [0, a, b + more, total], [0, a, b, total - more])
    then = gaussian_filter1d(then, 0.08 / take.step, mode="nearest")
    slow = take.cut(then)
    return type(take)(slow.names, slow.at, slow.turn, take.step)


def over(body, turns, clock, seconds, spec, start, end):
    """Trunk and arms from the pose `start` into the recording and out to the pose `end`.

    `much` is how much of the recorded bend stays. Arms are taken against the
    chest, so that they do not cut through it.
    """
    into = smooth(clock / spec["into"])
    out = smooth((clock - spec["off"]) / (seconds - spec["off"]))
    rest = body.rot("spine_03").T
    chest = turns["spine_03"] @ rest
    count = len(clock)
    still = lambda pose, name: np.repeat(pose.turn[name][None], count, 0)
    for name in turns:
        if not name.startswith(LIMBS + LEGS):
            much = into * spec.get("much", 1.0)
            turns[name] = mix(still(start, name), turns[name], much)
            turns[name] = mix(turns[name], still(end, name), out)
    new = turns["spine_03"] @ rest
    for name in turns:
        if name.startswith(LIMBS):
            own = chest.transpose(0, 2, 1) @ turns[name]
            a, b = (
                (p.turn["spine_03"] @ rest).T @ still(p, name) for p in (start, end)
            )
            turns[name] = new @ mix(mix(a, own, into), b, out)
