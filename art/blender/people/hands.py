"""Surface-fitted nail plates and hand masks in the neutral hand frame."""

import bpy
import numpy as np
from materials import N
from mathutils.bvhtree import BVHTree
from model import mesh, swap
from sculpt import smooth
from strands import norm

FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def material():
    g = N("Keratin")
    edge = g.at("edge")
    c = g.mix(edge, (0.217, 0.105, 0.073), (0.385, 0.274, 0.157))
    c = g.mix(g.at("cuticle"), c, (0.114, 0.044, 0.026))
    n = g.noise(g.n("NewGeometry", 0), 0.00064, 3)
    return g.done(
        g.n(
            "BsdfPrincipled",
            Base_Color=c,
            Roughness=g.add(0.33, g.mul(n, 0.22)),
            Subsurface_Weight=0.24,
            Subsurface_Scale=0.00047,
            Normal=g.bump(g.mul(n, 0.055)),
        )
    )


def build(sc, skin, joints, scale=1.0, *, omit_nails=()):
    bpy.context.view_layer.update()
    tree = BVHTree.FromObject(skin, bpy.context.evaluated_depsgraph_get())
    p = np.array([v.co for v in skin.data.vertices])
    normals = np.array([v.normal for v in skin.data.vertices])
    plane = np.zeros_like(p)
    palm = np.zeros(len(p))
    knuckles = palm.copy()
    nails = []
    keratin = material()
    for side, sign in (("l", 1), ("r", -1)):

        def joint(name, side=side):
            return swap(joints[side + "_" + name][None])[0]

        wrist = joint("wrist")
        along = norm(joint("middle1") - wrist)
        across = norm(joint("index1") - joint("pinky1"))
        dorsal = sign * norm(np.cross(across, along))
        if side == "l":
            sc["hand_axis"] = dorsal.tolist()
            sc["hand_centre"] = (wrist + along * 0.089 * scale).tolist()
        mask = p[:, 0] * sign > 0.4 * scale
        plane[mask] = (
            (p[mask] - wrist) @ np.stack((along, across, dorsal), axis=1) / scale
        )
        palm += (
            smooth(-0.018, 0.026, (p - wrist) @ along / scale)
            * smooth(0.35, -0.47, normals @ dorsal)
            * smooth(0.23, 0.14, np.linalg.norm(p - wrist, axis=1) / scale)
        )
        for finger, width in zip(FINGERS, (0.0064, 0.0051, 0.00535, 0.0048, 0.0042)):
            short = (side, finger) in omit_nails
            for i in (1,) if short else (1, 2, 3):
                centre = joint(finger + str(i))
                knuckles = np.maximum(
                    knuckles,
                    smooth(0.019, 0.005, np.linalg.norm(p - centre, axis=1) / scale),
                )
            if short:
                continue
            width *= scale
            base = joint(finger + "3")
            tip = joint(finger + "_null")
            tangent = norm(tip - base)
            outward = dorsal if finger != "thumb" else norm(-along + 1.2 * dorsal)
            across_nail = norm(np.cross(tangent, outward))
            direct = np.cross(across_nail, tangent)
            points = []
            faces = []
            edge = []
            root = []
            for i, t in enumerate(np.linspace(0, 1, 9)):
                for j, u in enumerate(np.linspace(-1, 1, 11)):
                    # Crescent at the base and free edge, narrower along both sides.
                    q = 0.32 + 0.588 * t + 0.089 * u * u * (1 - 1.82 * t)
                    start = (
                        base
                        + q * (tip - base)
                        + across_nail * width * u * (1 - 0.15 * (2 * t - 1) ** 4)
                    )
                    hit = tree.ray_cast(
                        start + direct * 0.017 * scale, -direct, 0.026 * scale
                    )[0]
                    if hit is None:
                        hit = tree.find_nearest(start + direct * 0.006 * scale)[0]
                    height = 0.00021 + 0.00054 * (1 - u * u) * np.sin(t * np.pi)
                    points.append(np.array(hit) + direct * height * scale)
                    edge.append(smooth(0.75, 0.93, t))
                    root.append(smooth(0.19, 0, t))
                    if i and j:
                        k = i * 11 + j
                        faces.append((k - 12, k - 11, k, k - 1))
            o = mesh("Nail " + finger + " " + side, points, faces, keratin)
            o["bone"] = finger + "_03_" + side
            for name, data in [("edge", edge), ("cuticle", root)]:
                o.data.attributes.new(name, "FLOAT", "POINT").data.foreach_set(
                    "value", np.array(data, "f")
                )
            o.modifiers.new("Free edge", "SOLIDIFY").thickness = 0.00048 * scale
            nails.append(o)
    for name, values in [("palm", palm), ("knuckle", knuckles)]:
        skin.data.attributes.new(name, "FLOAT", "POINT").data.foreach_set(
            "value", values.astype("f")
        )
    skin.data.attributes.new("hand", "FLOAT_VECTOR", "POINT").data.foreach_set(
        "vector", plane.astype("f").ravel()
    )
    return nails
