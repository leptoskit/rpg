"""Join the portrait to exposed MHR limbs and shoulders in metres. No torso under the wrap."""

import bases
import bmesh
import bpy
import numpy as np
from model import swap
from sculpt import smooth


def proportions(source):
    """Move joints and skin with the same field, keeping hands and feet in their local frames."""
    p = swap(source)
    x, y, z = p.T
    legs = smooth(0.93, 0.17, z)
    width = 0.695 + 0.023 * smooth(0.3, 0.5, abs(x))
    shoulders = smooth(0.08, 0.22, abs(x)) * smooth(0.95, 1.31, z)
    x = x * width - np.sign(x) * (legs * 0.037 + shoulders * 0.003)
    foot = smooth(0.18, 0.078, z)
    x += 0.30 * (x - np.sign(x) * 0.085) * foot
    y = y * (1 + 0.235 * foot)
    y = 0.695 * y - 0.008 * smooth(1.1, 1.45, z)
    return np.stack((x, y, 0.704 * z + 0.00042), axis=1)


def dress_line(x):
    return 0.950 + 0.57 * x


def limbs(p, joints):
    """Take mass off the forearms and calves without shortening fingers or toes."""
    for side in "lr":
        for a, b, factor in (
            ("uparm", "lowarm", 0.075),
            ("lowarm", "wrist", -0.051),
            ("lowleg", "foot", -0.024),
        ):
            start, end = swap(np.array([joints[side + "_" + key] for key in (a, b)]))
            axis = end - start
            t = np.clip((p - start) @ axis / (axis @ axis), 0, 1)
            radial = p - start - t[:, None] * axis
            weight = smooth(0.078, 0.045, np.linalg.norm(radial, axis=1))
            if a == "uparm":
                weight *= smooth(-0.10, 0.29, t)
            elif a == "lowarm":
                # The clamped end of the segment includes the palm. End
                # the forearm adjustment before it can widen the hand.
                weight *= smooth(1.0, 0.68, t)
            else:
                weight *= smooth(0.99, 0.72, t)
            p -= radial * (factor * weight)[:, None]
        knuckles(p, joints, side)


def knuckles(p, joints, side):
    """Four low heads and the tendons running back towards the wrist."""
    fingers = ("index1", "middle1", "ring1", "pinky1")
    wrist, *row = swap(np.array([joints[side + "_" + k] for k in ("wrist", *fingers)]))
    along = row[1] - wrist
    along /= np.linalg.norm(along)
    back = np.cross(row[0] - row[-1], along)
    back *= (1 if side == "l" else -1) / np.linalg.norm(back)
    across = np.cross(along, back)
    near = np.linalg.norm(p - wrist, axis=1) < 0.095
    frame = np.stack((along, across, back), axis=1)
    x, y, z = ((p[near] - wrist) @ frame).T
    relief = -0.0016 * np.exp(-(((x - 0.035) / 0.018) ** 2 + (y / 0.028) ** 4))
    for centre in row:
        u, v, h = (centre - wrist) @ frame
        ridge = y - v * (0.52 + 0.48 * x / u)
        tip = 0.0025 * np.exp(-(((x - u) / 0.008) ** 2 + ((y - v) / 0.0058) ** 2))
        tendon = 0.0009 * np.exp(-((ridge / 0.0038) ** 2))
        relief += smooth(h, h + 0.005, z) * (
            tip + tendon * smooth(u, u - 0.012, x) * smooth(-0.006, 0.026, x)
        )
    p[near] += (smooth(-0.004, 0.005, z) * relief)[:, None] * back


def shoulder_form(p):
    """Blend the collarbones into a plain elliptical support inside the folded edge."""
    x, y, z = p.T
    shoulder = smooth(1.018, 0.94, z) * smooth(0.147, 0.114, abs(x))
    shoulder *= smooth(0.74, 0.818, z)
    angle = np.arctan2(x / 0.138, (y + 0.006) / 0.091)
    p[:, 0] += shoulder * (0.084 * np.sin(angle) - x)
    p[:, 1] += shoulder * (0.066 * np.cos(angle) - 0.004 - y)


HEAD_SCALE = 1.065
PIVOT = np.array([0.0, -0.018, 1.272])


def head_size(points):
    """Keep every distance on the accepted portrait at the same scale."""
    return PIVOT + (points - PIVOT) * HEAD_SCALE


def join(o, H):
    """Bridge the two neck rims before subdivision and preserve source ids for skinning."""
    body, triangles, rest, indices, weights = bases.body([0.0])
    p = proportions(body)
    joints = dict(
        zip(rest, proportions(np.array(list(rest.values())))[:, [0, 2, 1]] * [1, 1, -1])
    )
    joints["c_head"] = np.array([0.0, 1.090, 0.023])
    joints["c_jaw"] = np.array([0.0, 1.119, 0.043])
    for side, start in (("l", 21451), ("r", 23021)):
        eye = H[start : start + 770]
        c = np.linalg.lstsq(
            np.c_[2 * eye, np.ones(len(eye))], (eye * eye).sum(1), rcond=None
        )[0][:3]
        joints[side + "_eye"] = c[[0, 2, 1]] * [1, 1, -1]
    limbs(p, joints)
    shoulder_form(p)
    x, _, z = p.T
    # Work downwards from the shoulder. Stop inside the selvedge. Only
    # hands and arms continue past the chest, only lower legs rise into the hem.
    border = np.minimum(0.941, dress_line(x) - 0.032)
    border = np.minimum(border, 0.805 + 0.137 * smooth(0.050, 0.018, abs(x)))
    use = (z < 0.435) | (abs(x) > 0.175) | ((z > border) & (z < 1.040))
    keep = triangles[use[triangles].all(1)]
    me = o.data
    nh = len(me.vertices)
    surface = [
        list(q.vertices)
        for q in me.polygons
        if min(H[i, 2] for i in q.vertices) > 1.046
    ]
    labels = [q.value for q in me.attributes["part"].data]
    # The final contiguous group is ICT's mouth lining.
    lining = sum(labels)
    mat = me.materials[0]
    old = me
    me = bpy.data.meshes.new("Joined skin")
    me.from_pydata(np.vstack((H[:nh], p)).tolist(), [], surface + (keep + nh).tolist())
    me.attributes.new("source", "INT", "POINT").data.foreach_set(
        "value", np.arange(len(me.vertices), dtype=np.int32)
    )
    me.attributes.new("part", "INT", "FACE").data.foreach_set(
        "value", [0] * (len(surface) - lining) + [1] * lining + [0] * len(keep)
    )
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.delete(
        bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS"
    )
    # Follow complete boundary loops. The underside of the chin and the
    # slope of the trapezius put their edges at different heights.
    boundary = {e for e in bm.edges if e.is_boundary}
    rim = []
    while boundary:
        stack = [boundary.pop()]
        group = []
        while stack:
            e = stack.pop()
            group.append(e)
            for v in e.verts:
                for linked in v.link_edges:
                    if linked in boundary:
                        boundary.remove(linked)
                        stack.append(linked)
        xyz = np.array([e.verts[0].co[:] for e in group])
        if 1.009 < xyz[:, 2].mean() < 1.069 and np.max(abs(xyz[:, 0])) < 0.105:
            rim.extend(group)
    bridge = bmesh.ops.bridge_loops(bm, edges=rim)["faces"]
    if not bridge or any(e.is_boundary for e in rim):
        raise ValueError("Open neck seam")
    band = {v for f in bridge for v in f.verts}
    for _ in range(3):
        band |= {e.other_vert(v) for v in band for e in v.link_edges}
    band = [v for v in band if 1.008 < v.co.z < 1.061 and not v.is_boundary]
    for _ in range(12):
        bmesh.ops.smooth_vert(
            bm,
            verts=band,
            factor=0.48,
            use_axis_x=True,
            use_axis_y=True,
            use_axis_z=True,
        )
    print(
        "Closed neck", len(bridge), "faces", len(band), "blended vertices", flush=True
    )
    bm.to_mesh(me)
    bm.free()
    o.data = me
    o.name = "Skin"
    me.materials.append(mat)
    bpy.data.meshes.remove(old)
    me.shade_smooth()
    points = np.array([v.co[:] for v in me.vertices])
    me.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set(
        "vector", points.astype("f").ravel()
    )
    me.update()
    return joints, indices, weights


def dust(me, joints):
    p = np.array([v.co for v in me.vertices])
    dust = 0.62 * smooth(0.105, 0.017, p[:, 2])
    for side in ("l", "r"):
        for joint, radius, offset in (
            ("lowarm", 0.055, [0, 0.023, 0]),
            ("lowleg", 0.072, [0, -0.03, 0]),
        ):
            centre = swap(joints[side + "_" + joint][None])[0] + offset
            dust += 0.36 * smooth(radius, 0.012, np.linalg.norm(p - centre, axis=1))
    me.attributes["dust"].data.foreach_set("value", dust.astype("f"))
