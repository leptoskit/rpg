"""The light a head is judged in, the same in Cycles and in the engine.

There are three. The sun under a clear sky, and open shade, show a head as
the game will. In open shade a roof hides the sky but for one side. Light
comes in there, lands on the ground and on the wall of the closed side, and
comes back warm and dim. The third is the light of the turnaround drawings,
for judging a likeness and nothing else.

Directions are in the axes of an exported head: +Y is up, +Z is where the
face looks, and -X is to the left of a picture of the face from the front.
The opening is to that left, and a little in front.

A renderer that cannot run this file copies `sky` and says so beside the
copy. Draw a plain grey ball in both before you trust a picture of a head.
"""

import numpy as np

HORIZON = np.array([0.80, 0.86, 0.95])
ZENITH = np.array([0.22, 0.38, 0.70])
GROUND = np.array([0.26, 0.20, 0.14])
LUMA = np.array([0.2126, 0.7152, 0.0722])
SUN_GAIN, SHADE_GAIN = 0.55, 1.3
# Towards the opening. Its length sets how fast the sky closes.
OPENING = np.array([-0.9, 0.0, 0.45])
# How much of the sky still shows on the closed side.
CLOSED = 0.06
# What the ground and the closed wall send back in open shade, as a share of
# the brightness of the open horizon. At 0 a grey ball is 7.3 times darker
# from the closed side than from the open one, and hair on that side of a
# head is black. This keeps it under 3.
BOUNCE = 0.12

# The drawings have one large warm light in front of the head, a little to
# its left and above, and a pale warm wall all round. It turns with the head.
# This was matched to thirteen patches of skin on the front view of Nkoyo.
WALL = np.array([0.250, 0.235, 0.225])
KEY = np.array([3.20, 2.88, 2.56])
KEY_FROM = np.array([0.40, 0.50, 1.0])
# Degrees from the middle of the light to its edge, and how soft that edge is.
KEY_WIDE, KEY_SOFT = 34, 8


def drawn(direction):
    """Radiance in a turnaround drawing, as linear Rec. 709 RGB."""
    d = np.asarray(direction, float)
    toward = KEY_FROM / np.linalg.norm(KEY_FROM)
    away = np.degrees(np.arccos(np.clip(d @ toward, -1, 1)))[..., None]
    t = np.clip((KEY_WIDE + KEY_SOFT - away) / (2 * KEY_SOFT), 0, 1)
    return WALL + KEY * t * t * (3 - 2 * t)


def sky(direction, sun=False, bounce=BOUNCE):
    """Radiance from each unit direction, as linear Rec. 709 RGB."""
    d = np.asarray(direction, float)
    up = np.clip(d[..., 1:2], -1, 1)
    climb = np.maximum(up, 0) ** 0.5
    above = HORIZON * (1 - climb) + ZENITH * climb
    blend = np.clip((up + 0.05) / 0.1, 0, 1)
    colour = GROUND * (1 - blend) + above * blend
    if sun:
        return colour * SUN_GAIN
    open_ = np.clip((d @ OPENING)[..., None] * 0.5 + 0.5, 0, 1)
    # The bounce has the colour of earth, and comes from where the sky is
    # shut out. A surface that faces the opening gains 0.5% from it, so
    # pictures made before the bounce still compare on that side.
    warm = GROUND / (GROUND @ LUMA) * (HORIZON @ LUMA)
    back = bounce * (1 - open_) ** 4 * warm
    return (colour * (CLOSED + (1 - CLOSED) * open_**3) + back) * SHADE_GAIN


def ball(normal, sun=False, bounce=BOUNCE, count=20000):
    """What a matt white ball sends back where its surface faces `normal`."""
    k = np.arange(count) + 0.5
    height = 1 - 2 * k / count
    turn = k * np.pi * (3 - np.sqrt(5))
    ring = np.sqrt(1 - height**2)
    d = np.stack((ring * np.cos(turn), height, ring * np.sin(turn)), axis=-1)
    facing = np.maximum(d @ np.asarray(normal, float), 0)[:, None]
    return 4 * (sky(d, sun, bounce) * facing).mean(axis=0)


def panorama(width=256, height=128, sun=False, bounce=BOUNCE):
    """The whole sky as a picture, in the layout the engine reads.

    Rows run from straight up to straight down. Along a row the direction
    turns once about +Y, from -X through -Z, +X and +Z.
    """
    theta = (np.arange(height) + 0.5) / height * np.pi
    phi = ((np.arange(width) + 0.5) / width - 0.5) * 2 * np.pi
    theta, phi = theta[:, None], phi[None]
    d = np.stack(
        (
            np.sin(theta) * np.cos(phi),
            np.cos(theta) * np.ones_like(phi),
            np.sin(theta) * np.sin(phi),
        ),
        axis=-1,
    )
    return sky(d, sun, bounce)
