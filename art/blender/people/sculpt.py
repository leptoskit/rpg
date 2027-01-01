"""Sculpt in millimetres relative to the eye line, before applying expressions."""

import numpy as np


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def lids_lips(
    head, centre, landmarks, *, crease_height=8.7, crease_depth=1.85, lid_depth=1.25
):
    """Only the lid fold, lower lid and vermilion border need local relief."""
    p = (head - centre) * 1000
    u, y, z = abs(p[:, 0]), p[:, 1], p[:, 2]

    def spot(a, b, w, h):
        return np.exp(-(((u - a) / w) ** 2) - ((y - b) / h) ** 2)

    crease = crease_height - 0.024 * (u - 31) ** 2
    mask = smooth(-10, 2, z)
    mask[11248:] = 0
    p[:, 2] += mask * (
        -crease_depth * spot(32, crease, 16, 1.35)
        + lid_depth * spot(32, crease - 2.6, 14, 1.7)
        + 0.85 * spot(32, -7, 15, 3.6)
        - 0.4 * spot(31, -11, 15, 2.2)
    )
    lips = p[landmarks[60:68]]
    seam = lips[[2, 6], 1].mean()
    p[:, 1] -= mask * np.tanh((y - seam) * 1.4) * spot(0, seam, 19, 5) * 0.53
    p[:, 2] += mask * (1.4 * spot(7, seam - 5, 17, 5) + 0.8 * spot(8, seam + 3, 16, 4))
    return centre + p / 1000


def anatomy(v, eye_height):
    # Blender coordinates. Follow the clavicle to the shoulder and the
    # sternocleidomastoids up behind the ear, fading into the back of the neck.
    x, y, z = v.T.copy() * 1000
    u = abs(x)
    h = z - eye_height * 1000
    front = smooth(20, -42, y)
    clav = -202 + 0.21 * u + 4 * np.cos(u * 0.041)
    ridge = np.exp(-(((h - clav) / 9) ** 2)) - 0.65 * np.exp(
        -(((h - clav - 12) / 9) ** 2)
    )
    cord = 18 + 0.34 * (h + 186)
    muscle = (
        np.exp(-(((u - cord) / 9) ** 2)) * smooth(-208, -168, h) * smooth(-58, -97, h)
    )
    v[:, 1] -= front * (
        0.008 * ridge * smooth(5, 24, u) * smooth(172, 125, u) + 0.005 * muscle
    )
    v[:, 0] += np.sign(x) * front * 0.002 * muscle
    v[:, 1] -= 0.013 * smooth(5, 64, y) * smooth(-185, -114, h) * smooth(-76, -105, h)
    v[:, 1] += 0.006 * smooth(5, -75, y) * smooth(-185, -130, h) * smooth(-88, -115, h)
    return v
