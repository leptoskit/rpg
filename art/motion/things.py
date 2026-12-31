"""A thing in the hand or in both, a fruit or a spear: how it lies there, for the game and the films."""

import numpy as np
from hands import LEAD, palm_point
from retarget import X, Y, Z, palm_of
from scipy.ndimage import gaussian_filter1d
from scipy.spatial.transform import Rotation
from skeleton import smooth, unit


class Fruit:
    """A small thing in one hand, or on both palms, from `start` to `end`. Before and after it lies still."""

    def __init__(self, body, world, at, times, spec):
        self.thing, self.times = spec["thing"], times
        self.bone = "hand_" + spec["hand"][-1]
        i = body.index[self.bone]
        along, palm, across = palm_of(body, self.bone[-1])
        half = self.thing["size"][2] / 2
        place = palm_point(body, self.bone[-1]) + palm * half + along * LEAD
        lies = np.stack((np.cross(across, palm), across, palm), -1)
        rest = body.rot(self.bone).T
        self.place, self.lies = rest @ place, rest @ lies
        turn, joint = world[:, i], at[:, i]
        a, b = (
            np.abs(times - spec.get(k, t)).argmin()
            for k, t in (("start", times[0]), ("end", times[-1]))
        )
        if len(spec["hand"]) > 1:
            # It lies on both palms and goes with one of them.
            both = [body.index["hand_" + s] for s in spec["hand"]]
            skin = [
                at[a, k] + world[a, k] @ body.rest[k].T @ palm_point(body, s)
                for k, s in zip(both, spec["hand"])
            ]
            middle = np.mean(skin, 0) + Y * self.thing["size"][2] / 2
            self.place, self.lies = turn[a].T @ (middle - joint[a]), turn[a].T
        when = np.clip(np.arange(len(times)), a, b)
        self.at = (joint + turn @ self.place)[when]
        self.turn = (turn @ self.lies)[when]
        self.span = float(times[a]), float(times[b])

    def attached(self):
        return [
            {
                "bone": self.bone,
                "start": round(self.span[0], 4),
                "end": round(self.span[1], 4),
                "translation": self.place.round(4).tolist(),
                "rotation": Rotation.from_matrix(self.lies).as_quat().round(5).tolist(),
            }
        ]

    def path(self):
        return {}

    def film(self):
        """Every place of the thing, for the films."""
        turn = Rotation.from_matrix(self.turn).as_quat()
        return {
            **self.thing,
            "times": self.times.round(4).tolist(),
            "at": self.at.round(4).tolist(),
            "turn": turn.round(5).tolist(),
        }


# How far a forearm rolls and a wrist bends to keep a shaft on its way.
ROLL, WRIST = np.radians(100), np.radians(65)


def pointed(spec, times):
    """The way of the point: ahead, and raised by `up`, pairs of second and degrees."""
    up = np.radians(gaussian_filter1d(np.interp(times, *np.transpose(spec["up"])), 2))
    return np.sin(up)[:, None] * Y + np.cos(up)[:, None] * Z


def aimed(body, turns, spec, times):
    """A fist round a shaft, turned so that the point looks where it will fly.

    The shaft runs across the palm, with the point past the little finger. From
    the second `whips` on, the hand does what was recorded and the shaft turns
    in its fingers: no wrist could hold it straight through a throw.
    """
    name = "hand_" + spec["hand"]
    _, _, across = palm_of(body, spec["hand"])
    way = pointed(spec, times)
    share = smooth((spec["whips"] + 0.2 - times) / 0.2)
    lower = "lowerarm_" + spec["hand"]
    arm = body.at(name) - body.at(lower)
    arm = unit(turns[lower] @ body.rot(lower).T @ arm)
    shaft = lambda: turns[name] @ body.rot(name).T @ -across

    def turn(axis, angle, bones):
        by = gaussian_filter1d(axis * (angle * share)[:, None], 1.0, axis=0)
        for bone, part in bones.items():
            turns[bone] = Rotation.from_rotvec(by * part).as_matrix() @ turns[bone]

    # The forearm rolls as far as that helps, and the wrist does the rest.
    flat = lambda v: v - (v * arm).sum(1, keepdims=True) * arm
    now, there = flat(shaft()), flat(way)
    roll = np.arctan2((np.cross(now, there) * arm).sum(1), (now * there).sum(1))
    # Where the shaft lies along the arm a roll does nothing, so do not chase it.
    roll *= smooth(np.linalg.norm(there, axis=1) / 0.5)
    roll = np.clip(np.unwrap(roll), -ROLL, ROLL)
    turn(arm, roll, {lower: 0.6, name: 1.0})
    now = shaft()
    far = np.arccos(np.clip((now * way).sum(1), -1, 1))
    turn(unit(np.cross(now, way)), np.minimum(far, WRIST), {name: 1.0})
    return turns


class Spear(Fruit):
    """A shaft in a fist until the second `end`, when it flies on along its point."""

    def __init__(self, body, world, at, times, spec):
        side = spec["hand"]
        self.thing, self.times = spec["thing"], times
        self.bone = "hand_" + side
        i = body.index[self.bone]
        along, palm, across = palm_of(body, side)
        rest = body.rot(self.bone).T
        # Its own +Z runs to the point. It is held at its middle.
        place = palm_point(body, side) + palm * self.thing["thick"] / 2 + along * LEAD
        self.place = rest @ place
        self.lies = rest @ np.stack((np.cross(palm, -across), palm, -across), -1)
        turn, joint = world[:, i], at[:, i]
        last = np.abs(times - spec["end"]).argmin()
        way = pointed(spec, times)
        left = np.broadcast_to(X, way.shape)
        self.at = joint + turn @ self.place
        self.turn = np.stack((left, np.cross(way, left), way), -1)
        self.span = float(times[0]), float(times[last])
        # Only the films show the flight. The game has its own.
        after = (times[last + 1 :] - times[last])[:, None]
        speed = self.turn[last, :, 2] * spec["speed"]
        self.at[last + 1 :] = self.at[last] + speed * after - 4.9 * Y * after**2
        self.turn[last + 1 :] = self.turn[last]

    def path(self):
        """Its place and turn until it is let go, 30 times a second."""
        turn = Rotation.from_matrix(self.turn).as_quat()
        rows = np.column_stack((self.times, self.at, turn))
        return {"path": rows[self.times <= self.span[1] + 1e-6].round(3).tolist()}
