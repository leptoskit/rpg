"""A small thing in one hand: where it lies in the palm, for the game and for the films."""

import numpy as np
from hands import LEAD, palm_point
from retarget import palm_of
from scipy.spatial.transform import Rotation


class Fruit:
    """A small thing in one hand, from `start` to `end`. Before and after it lies still."""

    def __init__(self, body, world, at, times, spec):
        self.thing, self.times = spec["thing"], times
        self.bone = "hand_" + spec["hand"]
        i = body.index[self.bone]
        along, palm, across = palm_of(body, spec["hand"])
        half = self.thing["size"][2] / 2
        place = palm_point(body, spec["hand"]) + palm * half + along * LEAD
        lies = np.stack((np.cross(across, palm), across, palm), -1)
        rest = body.rot(self.bone).T
        self.place, self.lies = rest @ place, rest @ lies
        turn, joint = world[:, i], at[:, i]
        a, b = (
            np.abs(times - spec.get(k, t)).argmin()
            for k, t in (("start", times[0]), ("end", times[-1]))
        )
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
