"""The old line injury. Keep the closed skin, its UV islands and both knuckles."""

import numpy as np
from model import swap
from sculpt import smooth
from strands import norm

SHORT = ("ring", "pinky")
OMIT = {("l", finger) for finger in SHORT}
UNUSED = {f"{finger}_0{k}_l" for finger in SHORT for k in (2, 3)}


def shape(o, offset, joints, indices, weights):
    """Reprofile the last two finger sections into the rounded ends at the PIP.

    Use the original bone membership to follow the fork between the fingers.
    The last rows of the old fingertips already close, leaving no open loops.
    """
    import bake

    names = list(joints)
    source = bake.source_indices(o.data)
    body = source >= offset
    rows = source[body] - offset
    vertices = o.data.vertices
    p = np.array([v.co for v in vertices])
    normal = np.array([v.normal for v in vertices])
    for side, sign in (("l", 1), ("r", -1)):
        wrist, index, middle, ring, pinky = swap(
            np.array(
                [
                    joints[side + "_" + name]
                    for name in ("wrist", "index1", "middle1", "ring1", "pinky1")
                ]
            )
        )
        along = norm(middle - wrist)
        dorsal = sign * norm(np.cross(index - pinky, along))
        back = smooth(0.03, 0.79, normal @ dorsal)
        relief = np.zeros(len(p))
        for joint in (index, middle, ring, pinky):
            span = joint - wrist
            t = ((p - wrist) @ span) / (span @ span)
            d = p - wrist - t[:, None] * span
            width = np.linalg.norm(d - (d @ dorsal)[:, None] * dorsal, axis=1)
            relief += (
                0.00093
                * np.exp(-((width / 0.0057) ** 2))
                * smooth(0.0, 0.6, t)
                * smooth(1.23, 0.90, t)
            )
            radial = np.hypot(width, (t - 1.0) * np.linalg.norm(span))
            relief += 0.0034 * smooth(0.015, 0.003, radial)
            relief -= 0.0012 * np.exp(-(((radial - 0.014) / 0.004) ** 2))
        p += normal * (relief * back)[:, None]
        # Break the straight outline at each working interphalangeal joint.
        # Stop before the fingertip so the new nail plate follows its bed.
        for finger in ("index", "middle", "ring", "pinky"):
            if (side, finger) in OMIT:
                continue
            roots = [names.index(f"{side}_{finger}{k}") for k in (1, 2, 3)]
            ids = np.flatnonzero(body)[
                (weights * np.isin(indices, roots)).sum(1)[rows] > 0.6
            ]
            a, b, c = swap(np.array([joints[names[k]] for k in roots]))
            axis = norm(c - a)
            d = (p[ids] - b) @ axis
            span = (c - b) @ axis
            bulge = 0.00079 * np.exp(-((d / 0.008) ** 2)) + 0.00040 * np.exp(
                -(((d - span) / 0.007) ** 2)
            )
            notch = 0.00042 * np.exp(-(((d - span * 0.54) / 0.008) ** 2))
            p[ids] += (bulge - notch)[:, None] * normal[ids]
    for finger in SHORT:
        bones = [names.index("l_" + finger + key) for key in ("1", "2", "3", "_null")]
        a, b, c, tip = swap(np.array([joints[names[i]] for i in bones]))
        axis = norm(b - a)
        radius = 0.0083 if finger == "ring" else 0.0068
        weight = (weights * np.isin(indices, bones)).sum(1)
        ids = np.flatnonzero(body)[weight[rows] > 0.48]
        along = (p[ids] - b) @ axis
        ids = ids[along > -1.6 * radius]
        q = p[ids]
        distance = (q - b) @ axis
        t = np.clip((distance + radius) / (distance.max() + radius), 0, 1)
        spine = b + distance[:, None] * axis
        # Follow the small bend of the old fingertip back to the long axis.
        for first, last in ((b, c), (c, tip)):
            d = last - first
            s = np.clip((q - first) @ axis / (d @ axis), 0, 1)
            spine += s[:, None] * (d - (d @ axis) * axis)
        spoke = q - spine
        length = np.linalg.norm(spoke, axis=1)
        # Keep the original pad cross section where it meets the knuckle.
        theta = t * np.pi * 0.5
        height = radius * (np.sin(theta) - 1)
        blend = smooth(-1.6 * radius, -radius, distance)
        cap = (
            b
            + height[:, None] * axis
            + spoke * (radius * np.cos(theta) / np.maximum(length, 0.004))[:, None]
        )
        p[ids] += blend[:, None] * (cap - q)
        # Leave the library's joint order intact, including the unused tips.
        indices[np.isin(indices, bones[1:])] = bones[0]
        ends = source[ids[distance > -radius]] - offset
        indices[ends] = bones[0]
        weights[ends] = 0
        weights[ends, 0] = 1
        print(finger, "proximal length mm", round(np.linalg.norm(b - a) * 1000, 1))
    vertices.foreach_set("co", p.astype("f").ravel())
    o.data.attributes["rest"].data.foreach_set("vector", p.astype("f").ravel())
    o.data.update()
