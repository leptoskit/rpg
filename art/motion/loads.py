"""A basket that is carried: where it goes, and where the hands are on it.

The basket leads and the hands follow. `keys` in `clips.toml` say when it stands
on the ground, is held in front of the chest, or sits on the head. Between two of
them it goes over smoothly, along the way the recorded hands took if there is one.
`grips` say how the hands lie on it, and when they change.
"""

from itertools import pairwise

import numpy as np
from hands import palm_point
from retarget import X, Y, Z, about_y, mean_turn, mix, palm_of, yaw
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation
from skeleton import SIDES, frame, smooth

# The side of the baskets of this village: height and radius, as shares of its own.
SHAPE = np.array([[0.0, 0.87], [0.3, 0.955], [0.63, 1.0], [1.0, 0.95]])
ROUND = np.array([0.025, -0.02])  # metres out and up that a hand keeps off an edge
WALL = 0.007  # metres from the middle of a cane to its outside
SPINE = ("pelvis", "spine_01", "spine_02", "spine_03", "neck_01", "Head")


def radius(thing, high):
    """How wide a basket is on the outside at `high`, a share of its height."""
    return np.interp(high, *SHAPE.T) * thing["wide"] / 2 + WALL


def numbers(thing, where):
    """A grip as numbers that can go over into those of another one.

    `round` is degrees from straight aside to the front. The palm is on the wall
    at `high`, a share of the height, or `deep` metres inside the edge under the
    base. `under` turns it from facing the wall, at 0, to bearing from below, at
    90. `fingers` turns the hand about its palm: on the wall from ahead to up,
    and under the base from ahead to out. `curl` bends the fingers, and `thumb`
    the thumb: below 0 it opens, to lie along the wall.
    """
    if "deep" in where:
        spot = radius(thing, 0) - where["deep"], -0.004
    else:
        spot = (
            radius(thing, where["high"]) + where["off"],
            where["high"] * thing["tall"],
        )
    turns = (where.get(k, 0.0) for k in ("round", "under", "fingers"))
    return np.array([*spot, *np.radians(list(turns)), where["curl"], where["thumb"]])


def grip(side, numbers):
    """Where the palm is and how the hand lies, in the basket's own axes, for rows of `numbers`."""
    away, up, a, u, f, *_ = numbers.T[:, :, None]
    sign = 1.0 if side == "l" else -1.0
    out = X * sign * np.cos(a) + Z * np.sin(a)
    ahead = -X * sign * np.sin(a) + Z * np.cos(a)
    palm = -out * np.cos(u) + Y * np.sin(u)
    rise = Y * np.cos(u) + out * np.sin(u)
    fingers = ahead * np.cos(f) + rise * np.sin(f)
    return out * away + Y * up, frame(fingers, palm)


def level(turn):
    """Only the part of a turn that is about the vertical."""
    return about_y(yaw(turn))


def in_front(body, chest, joint, place):
    """The basket as it is held, for the turn and the place of the chest."""
    x, y, z, tip = place
    tip = Rotation.from_rotvec(X * np.radians(tip)).as_matrix()
    return joint + chest @ np.array([x, y, z]), chest @ tip


def wrist(body, side, spot, lies, numbers):
    """Wrist and hand of one side on a basket at `spot` that lies as `lies`."""
    lead, palm, _ = palm_of(body, side)
    touch, hand = grip(side, numbers)
    hand = lies @ hand @ frame(lead, palm).T
    touch = spot + np.einsum("nij,nj->ni", lies, touch)
    return touch - hand @ palm_point(body, side), hand @ body.rot("hand_" + side)


class Load:
    """The path of one basket through a clip, and of the hands that bear it."""

    def __init__(self, body, world, at, times, spec, carry):
        self.thing, self.times = carry["thing"], times
        self.body, self.world, self.joints = body, world, at
        self.carry = carry
        self.keys = spec["keys"]
        hands = [at[:, body.index["hand_" + s]] for s in SIDES]
        captured = (hands[0] + hands[1]) / 2 if spec.get("follow") else None
        states = [self.state(key) for key in self.keys]
        self.at, self.turn = states[0]
        for n, (a, b) in enumerate(pairwise(self.keys)):
            t = smooth((times - a["at"]) / (b["at"] - a["at"]))
            go = t[:, None]
            place = states[n][0] * (1 - go) + states[n + 1][0] * go
            rise = 4 * t * (1 - t)
            place = place + rise[:, None] * self.aside(
                np.array(b.get("bow", [0, 0, 0.0]))
            )
            if captured is not None:
                first, last = (captured[self.frame(k["at"])] for k in (a, b))
                there = np.clip(times, a["at"], b["at"])
                path = np.stack([np.interp(there, times, c) for c in captured.T], 1)
                away = path - first * (1 - go) - last * go
                place = place + away * b.get("follow", 1.0)
            now = times > a["at"]
            self.at = np.where(now[:, None], place, self.at)
            turned = mix(states[n][1], states[n + 1][1], t)
            self.turn = np.where(now[:, None, None], turned, self.turn)
        self.numbers = {s: self.changing(spec["grips"], s) for s in SIDES}
        if spec.get("follow"):
            self.pull()

    def pull(self, reach=0.985):
        """Bring the basket nearer wherever an arm would have to stretch.

        Taut arms lift a load, and let it down. It does not wait on the ground
        while the shoulders rise.
        """
        index, still = self.body.index, np.zeros(len(self.times), bool)
        for key in self.keys:
            if key["on"] == "ground":
                first = key is self.keys[0]
                still |= self.times <= key["at"] if first else self.times >= key["at"]
        for _ in range(12):
            pulls = np.zeros_like(self.at)
            for s in SIDES:
                bones = [
                    self.body.at(b + s) for b in ("upperarm_", "lowerarm_", "hand_")
                ]
                most = sum(np.linalg.norm(b - a) for a, b in pairwise(bones)) * reach
                away = self.joints[:, index["upperarm_" + s]] - self.hand(s)[0]
                far = np.linalg.norm(away, axis=1)
                pulls += away * (np.maximum(far - most, 0) / far)[:, None] * 0.7
            pulls[still] = 0
            self.at = self.at + gaussian_filter1d(pulls, 1.5, axis=0) * ~still[:, None]

    def frame(self, t):
        return int(np.abs(self.times - t).argmin())

    def bone(self, name):
        i = self.body.index[name]
        return self.world[:, i] @ self.body.rot(name).T, self.joints[:, i]

    def aside(self, way):
        """A direction in the body's level axes: to the left, up, ahead."""
        return level(self.bone("pelvis")[0]) @ way

    def changing(self, grips, side):
        """The numbers of a hand's grip in every frame. Each is reached at `at`, after `over` seconds."""
        mine = [g for g in grips if side in g.get("hands", "lr")]
        now = np.repeat(
            numbers(self.thing, self.carry[mine[0]["grip"]])[None], len(self.times), 0
        )
        for g in mine[1:]:
            t = smooth((self.times - g["at"]) / g["over"] + 1)[:, None]
            now = now + (numbers(self.thing, self.carry[g["grip"]]) - now) * t
            # Round the edge of the basket, not through it.
            now[:, :2] += 4 * t * (1 - t) * ROUND
        return now

    def state(self, key):
        """Where the basket would be in every frame if it stayed as this key says."""
        if key["on"] == "ground":
            k, count = self.frame(key["at"]), len(self.times)
            facing = level(self.bone("pelvis")[0])[k]
            feet = sum(self.bone("foot_" + s)[1][k] for s in SIDES) / 2
            spot = feet * [1, 0, 1] + facing @ np.array([0, 0, self.carry["ground"]])
            return np.repeat(spot[None], count, 0), np.repeat(facing[None], count, 0)
        if key["on"] == "front":
            return in_front(self.body, *self.bone("spine_03"), self.carry["front"])
        if key["on"] == "head":
            turn, joint = self.bone("Head")
            # It stands level on average, and tips with the head about that.
            near = slice(key.get("from", 0), key.get("until", len(turn)))
            if "at" in key:
                k = self.frame(key["at"])
                near = slice(k, None) if key is self.keys[-1] else slice(0, k + 1)
            mean = mean_turn(turn[near])
            stands = mean.T @ about_y(np.array(yaw(mean)))
            return joint + turn @ np.array(self.carry["head"]), turn @ stands
        raise ValueError(f"A basket cannot be on {key['on']}")

    def hand(self, side):
        """Wrist and hand of one side, wherever the basket is."""
        return wrist(self.body, side, self.at, self.turn, self.numbers[side])

    def fingers(self, bends, side, share):
        """`bends` of the fingers, brought to those of the grip."""
        curl, thumb = self.numbers[side][:, 5:].T
        usual = bends[side]
        bends["thumb_" + side] = usual + (thumb - usual) * share
        bends[side] = usual + (curl - usual) * share

    def attached(self):
        """What the game hangs it on, and from when to when: a bone, and the place inside it."""
        out = []
        for n, key in enumerate(self.keys):
            if key["on"] == "ground":
                continue
            bone = {"head": "Head", "front": "spine_03"}[key["on"]]
            i, k = self.body.index[bone], self.frame(key["at"])
            inside = self.world[k, i].T
            last = n + 1 == len(self.keys)
            out.append(
                {
                    "bone": bone,
                    "start": 0.0 if n == 0 else round(key["at"], 4),
                    "end": round(float(self.times[-1]) if last else key["at"], 4),
                    "translation": (inside @ (self.at[k] - self.joints[k, i]))
                    .round(4)
                    .tolist(),
                    "rotation": Rotation.from_matrix(inside @ self.turn[k])
                    .as_quat()
                    .round(5)
                    .tolist(),
                }
            )
        return out

    def path(self):
        """Where it is in the clip's own space, 15 times a second, if it changes hands."""
        if len(self.keys) == 1:
            return {}
        turn = Rotation.from_matrix(self.turn).as_quat()
        rows = np.column_stack((self.times, self.at, turn))[::2]
        return {"path": rows.round(3).tolist()}

    def film(self):
        """Every place of the basket, for the films."""
        turn = Rotation.from_matrix(self.turn).as_quat()
        return {
            **self.thing,
            "times": self.times.round(4).tolist(),
            "at": self.at.round(4).tolist(),
            "turn": turn.round(5).tolist(),
        }


def steady(body, turns, amounts):
    """Bones that sway less than the performer's, each by its share."""
    for bone, amount in amounts.items():
        about = turns[bone] @ body.rot(bone).T
        flat = about_y(np.array(yaw(mean_turn(about))))
        turns[bone] = mix(
            turns[bone], flat[None] @ body.rot(bone), np.full(len(about), amount)
        )


def crowned(body, turns, keys, times):
    """Keep the head level, and the neck nearly, for as long as a basket stands on it."""
    share = np.ones(len(times))
    for n, key in enumerate(keys):
        if key["on"] != "head" or len(keys) == 1:
            continue
        away = times - key["at"] if n else key["at"] - times
        share = smooth(away / 0.5 + 1)
    for bone, much in (("Head", 0.9), ("neck_01", 0.75)):
        facing = level(turns[bone] @ body.rot(bone).T)
        if len(keys) == 1:
            # Who walks under a load looks where they go.
            still = np.repeat(level(mean_turn(facing))[None], len(times), 0)
            facing = mix(facing, still, np.full(len(times), 0.6))
        turns[bone] = mix(turns[bone], facing @ body.rot(bone), share * much)


def raised(body, turns, middle):
    """Where every joint from the hips to the head is, for the middle of the hips."""
    mid = (body.at("thigh_l") + body.at("thigh_r")) / 2
    about = lambda name: turns[name] @ body.rot(name).T
    at = [middle + about("pelvis") @ (body.at("pelvis") - mid)]
    for a, b in pairwise(SPINE):
        at.append(at[-1] + about(a) @ (body.at(b) - body.at(a)))
    return at


def poised(body, turns, middle, spec, over):
    """Carry the head on a straight line: `still` is the share of its sway that goes.

    The trunk leans against the sway of the hips, and the hips stay at one
    height, `sink` metres lower, so that the knees take up the step. No
    free recording shows anyone walking with a load on the head, so this part is
    made. `over` is one whole loop.
    """
    middle = middle - Y * spec["sink"]
    count = np.arange(len(middle)) - over.start
    goal = None
    for _ in range(5):
        at = raised(body, turns, middle)
        head, waist = at[-1], at[1]
        line = np.linspace(0, 1, over.stop - over.start, endpoint=False)
        walked = head[over.stop] - head[over.start]
        rest = (head[over] - line[:, None] * walked).mean(0)
        path = rest + count[:, None] / len(line) * walked
        if goal is None:
            goal = (head - path) * (1 - spec["still"])
        away = head - path - goal
        middle = middle - away * Y
        tall = (head - waist)[:, 1:2]
        axis = np.cross(Y, -away / tall)
        for bone in turns:
            if bone == "pelvis" or bone in ("neck_01", "Head"):
                continue
            part = {"spine_01": 0.5, "spine_02": 0.9}.get(bone, 1.0)
            lean = Rotation.from_rotvec(axis * 1.15 * part).as_matrix()
            turns[bone] = lean @ turns[bone]
    return middle


def distance(thing, points):
    """How far points in the basket's axes are outside its skin, in metres. Inside is negative."""
    away = np.hypot(points[:, 0], points[:, 2])
    high = points[:, 1] / thing["tall"]
    wall = away - radius(thing, np.clip(high, 0, 1))
    ends = np.maximum(-points[:, 1], points[:, 1] - thing["tall"])
    inside = np.maximum(wall, ends)
    outside = np.hypot(np.maximum(wall, 0), np.maximum(ends, 0))
    return np.where(inside > 0, outside, inside)
