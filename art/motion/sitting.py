"""Sitting down, sitting and getting up.

The takes of a chair stop when the seat takes the weight, with the person bent
forward. From there we lean back to one seated pose, which all three share.
"""

import numpy as np
from retarget import Source, X, about_y, mix, yaw
from scipy.spatial.transform import Rotation
from skeleton import smooth

TRUNK = ("Hips", "Spine", "Spine1", "Spine2", "Spine3", "Neck", "Neck1", "Head")
# How far each part of the trunk leans back from the way the person stands, in degrees.
LEAN = (14, 10, 5, 0, -5, -4, -2, 2)
LEGS = ("Leg", "Foot", "ToeBase", "Hips")


def upper(name):
    return not name.endswith(LEGS)


def swung(at, turn, names, chest, hips):
    """The upper body swung about the hips by the world turn `chest`."""
    for i, name in enumerate(names):
        if upper(name):
            at[:, i] = np.einsum("nij,nj->ni", chest, at[:, i] - hips) + hips
            if name not in TRUNK:
                turn[:, i] = chest @ turn[:, i]


def seated(piece, frame, standing):
    """One frame of a take that ends in a chair, leaned back to sit at ease."""
    at, turn = piece.at[frame : frame + 1].copy(), piece.turn[frame : frame + 1].copy()
    facing = about_y(yaw(piece.turns("Hips")[frame : frame + 1]))
    before = piece.turns("Spine3")[frame : frame + 1]
    for name, lean in zip(TRUNK, LEAN):
        back = Rotation.from_rotvec(-X * np.radians(lean)).as_matrix()
        turn[:, piece.names.index(name)] = facing @ back @ standing.turn[name]
    chest = turn[:, piece.names.index("Spine3")] @ np.swapaxes(before, 1, 2)
    swung(at, turn, piece.names, chest, piece["Hips"][frame : frame + 1])
    return Source(piece.names, at, turn, piece.step)


def leaned(piece, pose, frames, ends):
    """`piece` with `frames` more in which it runs on into `pose`, or out of it if not `ends`."""
    step = piece.step
    way = 1 if ends else -1
    at, turn = piece.at[::way], piece.turn[::way]
    clock = np.arange(1, frames + 1) * step
    # What moves at the seam slows down over a tenth of a second or so.
    fade = 0.11 * (1 - np.exp(-clock / 0.11))
    share = smooth(clock / clock[-1])
    look = 3
    speed = (at[-1] - at[-1 - look]) / (look * step)
    on = at[-1] + speed * fade[:, None, None]
    spin = Rotation.from_matrix(turn[-1] @ np.swapaxes(turn[-1 - look], -1, -2))
    spin = spin.as_rotvec() / (look * step)
    joints = len(piece.names)
    runs = Rotation.from_rotvec((spin * fade[:, None, None]).reshape(-1, 3))
    runs = runs.as_matrix().reshape(frames, joints, 3, 3) @ turn[-1]
    goal = np.broadcast_to(pose.turn[0], runs.shape)
    more_turn = mix(runs, goal, np.repeat(share[:, None], joints, 1))
    more_at = on + (pose.at[0] - on) * share[:, None, None]
    at, turn = np.concatenate([at, more_at]), np.concatenate([turn, more_turn])
    return Source(piece.names, at[::way], turn[::way], step)


def matched(piece, frame, pose):
    """Moved and turned so that the feet stand as they do in `pose`, and stay there."""
    feet = lambda s, i: (s["LeftFoot"][i] + s["RightFoot"][i]) / 2
    face = lambda s, i: yaw(s.turns("Hips")[i])
    turn = about_y(np.array(face(pose, 0) - face(piece, frame)))
    place = feet(pose, 0) - turn @ feet(piece, frame)
    count = len(piece.at)
    out = piece.moved(np.repeat(turn[None], count, 0), np.repeat(place[None], count, 0))
    for i, name in enumerate(out.names):
        if name.endswith(("Foot", "ToeBase")):
            out.at[:, i], out.turn[:, i] = pose.at[0, i], pose.turn[0, i]
    return out


def closed(piece, near):
    """Both feet of someone who does not step, `near` metres closer to the middle."""
    left = about_y(yaw(piece.turns("Hips")[0])) @ X
    at = piece.at.copy()
    for i, name in enumerate(piece.names):
        if name.endswith(("Foot", "ToeBase")):
            at[:, i] -= left * (near if name.startswith("Left") else -near)
    return Source(piece.names, at, piece.turn, piece.step)


def sat(pose, idle, share=0.8):
    """The seated pose with what the upper body of `idle`, a loop, does while it stands."""
    count = len(idle.at)
    at = np.repeat(pose.at, count, 0)
    turn = np.repeat(pose.turn, count, 0)
    heading = about_y(np.array(yaw(pose.turns("Hips")[0]) - yaw(idle.turns("Hips")[0])))
    # The seat holds the hips, so the back bends from there.
    for name, much in zip(TRUNK, (0.1, 0.3, 0.5, 0.7, 1.0, 1.0, 1.0, 1.0)):
        world = idle.turns(name)
        away = heading @ world @ world[0].T @ heading.T
        part = np.full(count, much * (share if name[:2] != "He" else 1.0))
        away = mix(np.repeat(np.eye(3)[None], count, 0), away, part)
        i = pose.names.index(name)
        turn[:, i] = away @ turn[:, i]
        if name == "Spine3":
            chest = away
    swung(at, turn, pose.names, chest, np.repeat(pose["Hips"], count, 0))
    return Source(pose.names, at, turn, idle.step)
