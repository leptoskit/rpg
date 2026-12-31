"""How much of a walker's picture one thing takes.

A leaf that hangs across a path fills the picture of whoever walks it. People cut such leaves, so a
plant by a path is asked how much of the picture each of its leaves takes, from every place an eye
passes, and loses the ones that take too much.
"""

import math

import numpy as np

FOV = math.radians(40.16735)  # The game's camera, top to bottom. Its picture is sixteen wide and nine high.
ASPECT = 16 / 9
NEAR = 0.12  # Nothing nearer than this is drawn.
ACROSS, DOWN = 32, 18
QUARTER = 0.25  # One thing may take this much of the picture, and no more.
REACH = 4.6  # A leaf five metres long, further off than this, cannot take a quarter of the picture.
CLEAR = 1.5  # Nearer the eye than this, a leaf is in the walker's way, whatever it covers.

CELLS = np.stack(
    np.meshgrid((np.arange(ACROSS) + 0.5) / ACROSS * 2 - 1, (np.arange(DOWN) + 0.5) / DOWN * 2 - 1), -1
).reshape(-1, 2)


def directions(turns):
    angle = np.arange(turns) * math.tau / turns
    forward = np.stack([np.cos(angle), np.sin(angle), np.zeros(turns)], -1)
    right = np.stack([np.sin(angle), -np.cos(angle), np.zeros(turns)], -1)
    return forward, right


def share(triangles, eye, forward, right, up):
    """The share of one picture that `triangles` take. A triangle with a corner behind the eye is left out,
    so cut long ones short before asking."""
    off = np.asarray(triangles, float) - eye
    depth = off @ forward
    off = off[(depth > NEAR).all(1)]
    if not len(off):
        return 0.0
    depth = off @ forward
    tan = math.tan(FOV / 2)
    at = np.stack([off @ right / (depth * tan * ASPECT), off @ up / (depth * tan)], -1)
    inside = (at.min(1) < 1).all(1) & (at.max(1) > -1).all(1)
    at = at[inside]
    if not len(at):
        return 0.0
    edge = np.roll(at, -1, axis=1) - at
    to = CELLS[None, None] - at[:, :, None]
    cross = edge[:, :, None, 0] * to[..., 1] - edge[:, :, None, 1] * to[..., 0]
    return float(((cross >= 0).all(1) | (cross <= 0).all(1)).any(0).mean())


def fill(triangles, eyes, turns=24):
    """The largest share of a level picture that `triangles` take, for an eye that stands at any of `eyes`
    and turns on the spot. One is as much as there is: it also means that the thing is in the walker's face."""
    triangles = np.asarray(triangles, float)
    points = triangles.reshape(-1, 3)
    eyes = np.asarray(eyes, float).reshape(-1, 3)
    if not len(eyes) or not len(points):
        return 0.0
    gap = np.linalg.norm(eyes[:, None] - points[None], axis=-1).min(1)
    if gap.min() < CLEAR:
        return 1.0
    up = np.array([0.0, 0.0, 1.0])
    worst = 0.0
    for eye in eyes[gap < REACH]:
        middle = points.mean(0) - eye
        for forward, right in zip(*directions(turns)):
            if middle @ forward > 0:
                worst = max(worst, share(triangles, eye, forward, right, up))
    return worst


def view(triangles, eye, target):
    """The share of the picture that `triangles` take for a camera at `eye` that looks at `target`."""
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    forward = (target - eye) / np.linalg.norm(target - eye)
    right = np.cross(forward, [0, 0, 1.0])
    right /= np.linalg.norm(right)
    return share(triangles, eye, forward, right, np.cross(right, forward))
