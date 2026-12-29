"""Carry a captured take over to one of our bodies: turns for every bone and a path for the hips.

The source rigs rest in a T-pose facing +Z with +Y up, so a joint's world turn
is how far it has left that pose. Limbs follow the captured directions, and the
trunk follows how far the performer leaves their own way of standing.
"""

import numpy as np
from scipy.ndimage import gaussian_filter1d, uniform_filter1d
from scipy.spatial.transform import Rotation
from skeleton import FINGERS, SIDES, frame, smooth, unit

X, Y, Z = np.eye(3)
LONG = {"l": "Left", "r": "Right"}
# Our bone, the joints of the source it lies between, and how far along.
TRUNK = {
    "pelvis": ("Hips", "Hips", 0.0),
    "spine_01": ("Spine", "Spine1", 0.5),
    "spine_02": ("Spine1", "Spine2", 0.5),
    "spine_03": ("Spine3", "Spine3", 0.0),
    "neck_01": ("Neck", "Neck1", 0.5),
    "Head": ("Head", "Head", 0.0),
}


def yaw(turn):
    """Which way a world turn faces, in radians about +Y."""
    ahead = turn @ Z
    return np.arctan2(ahead[..., 0], ahead[..., 2])


def about_y(angle):
    c, s, o = np.cos(angle), np.sin(angle), np.zeros_like(angle)
    return np.stack(
        [
            np.stack([c, o, s], -1),
            np.stack([o, o + 1, o], -1),
            np.stack([-s, o, c], -1),
        ],
        -2,
    )


def mix(a, b, t):
    """Part of the way from turn `a` to turn `b`."""
    away = Rotation.from_matrix(np.swapaxes(a, -1, -2) @ b).as_rotvec()
    return a @ Rotation.from_rotvec(away * np.asarray(t)[..., None]).as_matrix()


def mean_turn(turns):
    return Rotation.from_matrix(turns).mean().as_matrix()


class Source:
    """The joints of a take we use, sampled at any time and moved as one."""

    def __init__(self, names, at, turn, step):
        self.names, self.at, self.turn, self.step = list(names), at, turn, step

    @classmethod
    def of(cls, take):
        # Optical markers jitter by about a millimetre. 12 ms takes that away
        # and leaves a heel strike sharp.
        at = gaussian_filter1d(take.at, 0.012 / take.step, axis=0)
        return cls(take.names, at, take.turn, take.step)

    def __getitem__(self, name):
        return self.at[:, self.names.index(name)]

    def turns(self, name):
        return self.turn[:, self.names.index(name)]

    def cut(self, times):
        """The take at `times`, in seconds."""
        clock = np.arange(len(self.at)) * self.step
        i = np.clip((times / self.step).astype(int), 0, len(clock) - 2)
        t = (times / self.step - i)[:, None]
        at = self.at[i] * (1 - t[..., None]) + self.at[i + 1] * t[..., None]
        turn = mix(self.turn[i], self.turn[i + 1], np.repeat(t, self.at.shape[1], 1))
        return Source(self.names, at, turn, times[1] - times[0])

    def moved(self, turn, place):
        """Turned about +Y and shifted, frame by frame."""
        at = np.einsum("nij,nkj->nki", turn, self.at) + place[:, None]
        return Source(self.names, at, turn[:, None] @ self.turn, self.step)


def cycle(source, start, end, frames, settle):
    """One loop from `start` to `end` seconds along +Z, at one speed.

    The path is what is left when one whole stride is averaged away, so the
    sway stays in the body and the curve of the room goes. The last `settle`
    of the loop turns into the end of the stride before, which runs into the
    first frame without a seam.
    """
    length = end - start
    width = max(3, round(length / source.step))
    hips = source["Hips"]
    path = uniform_filter1d(hips, width, axis=0, mode="nearest")
    way = np.gradient(gaussian_filter1d(path, 0.05 / source.step, axis=0), axis=0)
    heading = np.arctan2(way[:, 0], way[:, 2])
    level = path * [1, 0, 1]
    straight = source.moved(
        about_y(-heading), -np.einsum("nij,nj->ni", about_y(-heading), level)
    )
    a, b = round(start / source.step), round(end / source.step)
    travel = np.linalg.norm(np.diff(level[a : b + 1], axis=0), axis=1).sum()
    phase = np.arange(frames) / frames
    now = straight.cut(start + phase * length)
    before = straight.cut(start + (phase - 1) * length)
    w = smooth((phase - 1 + settle) / settle)
    at = now.at + (before.at - now.at) * w[:, None, None]
    turn = mix(now.turn, before.turn, np.repeat(w[:, None], at.shape[1], 1))
    step = length / frames
    one = Source(source.names, at, turn, step)
    return one, travel


def stretch(source, start, end, frames, heading=None, origin=None):
    """A piece of a take that is not a loop, turned so that it sets off along +Z from the origin."""
    piece = source.cut(np.linspace(start, end, frames))
    first = yaw(piece.turns("Hips")[:1])[0] if heading is None else np.radians(heading)
    turn = np.repeat(about_y(np.array(-first))[None], frames, 0)
    place = piece["Hips"][0] * [1, 0, 1] if origin is None else np.asarray(origin)
    return piece.moved(turn, np.repeat(-(turn[0] @ place)[None], frames, 0))


class Standing:
    """How a performer stands when they stand: what their trunk calls upright."""

    def __init__(self, source, start, end):
        a, b = round(start / source.step), round(end / source.step)
        self.turn = {}
        heading = about_y(-yaw(source.turns("Hips")[a:b]))
        for joint in source.names:
            if joint.endswith("_end"):
                continue
            self.turn[joint] = mean_turn(heading @ source.turns(joint)[a:b])
        self.collar = {}
        for s in SIDES:
            along = source[LONG[s] + "Arm"] - source[LONG[s] + "Shoulder"]
            self.collar[s] = unit(along[a:b])[:, 1].mean()
        hip = (source["LeftUpLeg"] + source["RightUpLeg"])[a:b, 1].mean() / 2
        self.hip = hip
        self.ankle = (source["LeftFoot"] + source["RightFoot"])[a:b, 1].mean() / 2


def trunk(source, body, standing, keep):
    """The world turns of the hips, back, neck and head, and of the collarbones.

    `keep` is how much of the performer's own way of standing to take off.
    """
    out = {}

    def away(joint):
        rest = standing.turn[joint]
        rest = mix(np.eye(3)[None], rest[None], np.array([keep]))[0]
        return source.turns(joint) @ rest.T

    for bone, (a, b, t) in TRUNK.items():
        frames = len(source.at)
        turn = mix(away(a), away(b), np.full(frames, t)) if t else away(a)
        out[bone] = turn @ body.rot(bone)
    chest = out["spine_03"] @ body.rot("spine_03").T
    for s in SIDES:
        name = "clavicle_" + s
        # A bind pose holds the arms half up and shrugs with them. Lower each
        # collarbone to the height the performer's has while their arms hang.
        still = unit(body.at("upperarm_" + s) - body.at(name))
        angle = np.arcsin(still[1]) - np.arcsin(standing.collar[s])
        drop = Rotation.from_rotvec(Z * (-angle if s == "l" else angle)).as_matrix()
        lowered = chest @ drop @ np.swapaxes(chest, 1, 2)
        out[name] = lowered @ away(LONG[s] + "Shoulder") @ body.rot(name)
    return out


def arms(source, body):
    """Upper arm, forearm and hand along the captured directions, hinged at the captured elbow."""
    out = {}
    for s in SIDES:
        p = {k: source[LONG[s] + k] for k in ("Arm", "ForeArm", "Hand")}
        rest = {k: body.at(k + "_" + s) for k in ("upperarm", "lowerarm", "hand")}
        upper, lower = (
            rest["lowerarm"] - rest["upperarm"],
            rest["hand"] - rest["lowerarm"],
        )
        hinge = unit(np.cross(upper, lower))
        # In the T-pose, palms down, the elbow bends about the vertical.
        turned = -Y if s == "l" else Y
        for bone, joint, along, still in (
            ("upperarm", "Arm", p["ForeArm"] - p["Arm"], upper),
            ("lowerarm", "ForeArm", p["Hand"] - p["ForeArm"], lower),
        ):
            side = source.turns(LONG[s] + joint) @ turned
            name = f"{bone}_{s}"
            out[name] = frame(along, side) @ frame(still, hinge).T @ body.rot(name)
        name = "hand_" + s
        along = body.at("middle_01_" + s) - body.at(name)
        across = body.at("index_01_" + s) - body.at("pinky_01_" + s)
        flat = frame(X if s == "l" else -X, Z) @ frame(along, across).T
        out[name] = source.turns(LONG[s] + "Hand") @ flat @ body.rot(name)
    return out


def curl(body, turn, amount):
    """Fingers bent toward the palm. `amount` is 0 for the bind pose and 1 for a fist, per frame."""
    amount = np.broadcast_to(np.asarray(amount, float), (len(turn),))
    most = np.radians([74, 88, 52])
    for s in SIDES:
        hand = body.index["hand_" + s]
        along = unit(body.at("middle_01_" + s) - body.at("hand_" + s))
        across = unit(body.at("index_01_" + s) - body.at("pinky_01_" + s))
        palm = np.cross(along, across) * (1 if s == "l" else -1)
        axis = np.cross(along, palm)
        for n, finger in enumerate(FINGERS):
            above = hand
            for k in range(1, 4):
                i = body.index[f"{finger}_0{k}_{s}"]
                # The little finger closes most, as in any relaxed hand.
                angle = most[k - 1] * amount * (0.82 + 0.09 * n)
                about = axis
                if finger == "thumb":
                    angle = np.radians([52, 48, 60])[k - 1] * amount
                    about = unit(
                        np.cross(
                            body.at("thumb_03_" + s) - body.at("thumb_01_" + s),
                            palm - 0.8 * across,
                        )
                    )
                rest = (
                    body.rest[above].T
                    @ Rotation.from_rotvec(about * angle[:, None]).as_matrix()
                    @ body.rest[i]
                )
                turn[:, i] = turn[:, above] @ rest
                above = i


def assemble(body, turns):
    """Every bone's world turn, with those no one names at rest inside their parents."""
    frames = len(next(iter(turns.values())))
    turn = np.empty((frames, len(body.names), 3, 3))
    for i, (name, p) in enumerate(zip(body.names, body.parents)):
        if name in turns:
            turn[:, i] = turns[name]
        elif p < 0:
            turn[:, i] = body.rest[i]
        else:
            turn[:, i] = turn[:, p] @ (body.rest[p].T @ body.rest[i])
    return turn
