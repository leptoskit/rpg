"""Four-year-old proportions in metres, with one continuous neck and no hidden torso."""

import bases
import bmesh
import boy_body
import bpy
import numpy as np
from eyes import sphere
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
from model import mesh, swap
from sculpt import smooth


def proportions(source):
    """Same child cage as her brother. Most of their height difference is in the legs."""
    x, y, z = boy_body.proportions(source).T
    foot = smooth(0.159, 0.063, z)
    arm = smooth(0.13, 0.26, abs(x)) * smooth(0.5, 0.72, z)
    calf = smooth(0.555, 0.318, z)
    w = 0.822 - 0.098 * arm + 0.016 * calf
    width = x * w - np.sign(x) * 0.009 * calf
    depth = y * (0.858 - 0.097 * arm - 0.046 * foot)
    height = np.interp(
        z,
        [0, 0.056, 0.345, 0.651, 0.82, 1.000, 1.216],
        [0, 0.044, 0.246, 0.465, 0.599, 0.742, 0.925],
    )
    return np.column_stack((width, depth, height))


def flesh(points, joints):
    """Round the limbs around their new axes, keeping the toes and fingertips."""
    for side in "lr":
        for a, b, gain in [
            ("uparm", "lowarm", 0.069),
            ("lowarm", "wrist", 0.021),
            ("lowleg", "foot", 0.056),
        ]:
            start, end = swap(np.array([joints[side + "_" + k] for k in (a, b)]))
            axis = end - start
            t = (points - start) @ axis / (axis @ axis)
            radial = points - start - t[:, None] * axis
            weight = smooth(0.059, 0.035, np.linalg.norm(radial, axis=1))
            weight *= smooth(-0.16, 0.19, t) * smooth(1.04, 0.81, t)
            points += radial * (gain * weight)[:, None]
    # Finish the shoulder inside the high, closed cotton lining.
    x, y, z = points.T
    weight = (
        smooth(0.75, 0.664, z) * smooth(0.123, 0.096, abs(x)) * smooth(0.54, 0.61, z)
    )
    angle = np.arctan2(x / 0.093, (y + 0.002) / 0.068)
    x += weight * (0.069 * np.sin(angle) - x)
    y += weight * (0.050 * np.cos(angle) - 0.002 - y)
    # Leave a crease between the descending upper arm and the ribcage.
    arm = smooth(0.099, 0.126, abs(x)) * smooth(0.205, 0.153, abs(x))
    z += 0.014 * arm * smooth(0.754, 0.694, z)


# Toe centres in the transverse plane, distances to nail bed and nail half widths, mm.
TOES = ((61, 83, 4.4), (75, 81, 3.3), (86, 77, 2.9), (96, 71, 2.7), (105, 63, 2.2))


def toes(obj, keratin):
    """Split the ends of the little feet and grow the plates on their new surfaces."""
    me = obj.data
    bm = bmesh.new()
    bm.from_mesh(me)
    try:
        source = bm.verts.layers.int["source"]
        rest = bm.verts.layers.float_vector["rest"]
        edges = [
            e
            for e in bm.edges
            if all(v.co.z < 0.030 and v.co.y < -0.043 for v in e.verts)
        ]
        tree = KDTree(2 * len(edges))
        for edge in edges:
            for v in edge.verts:
                tree.insert(v.co, v[source])
        tree.balance()
        bmesh.ops.subdivide_edges(bm, edges=edges, cuts=2, use_grid_fill=True)
        for v in bm.verts:
            x, y, z = v.co * 1000
            if z >= 30 or y >= -45:
                continue
            v[source] = tree.find(v.co)[1]
            # Let the toes touch. The short indentations soften into the sole.
            groove = 0
            for centre, start in ((68.5, 62), (80.5, 61), (91, 57), (101, 50)):
                dist = abs(x) - centre + 0.08 * (y + 75)
                groove += np.exp(-((dist / 2.85) ** 2)) * smooth(start, start + 14, -y)
            v.co.y += groove * 0.0034 * smooth(49, 75, -y + 0.48 * (abs(x) - 67))
            v.co.z -= groove * 0.0023 * smooth(2.5, 13, z)
            v[rest] = v.co
        bm.to_mesh(me)
    finally:
        bm.free()
    me.update()
    cast = BVHTree.FromPolygons(
        [v.co for v in me.vertices], [f.vertices[:] for f in me.polygons]
    )
    # The same 11 by 9 lattice as the fingernails uses their atlas swatch.
    for side, sign in (("l", 1), ("r", -1)):
        for n, (x, y, radius) in enumerate(TOES):
            points, faces = [], []
            for i, t in enumerate(np.linspace(-1, 1, 9)):
                for j, u in enumerate(np.linspace(-1, 1, 11)):
                    a = sign * (x + radius * u * (1 - 0.21 * t**4))
                    b = -y - radius * (0.83 * t - 0.19 * u**2)
                    hit = cast.ray_cast(
                        (a * 0.001, b * 0.001, 0.033), (0, 0, -1), 0.033
                    )[0]
                    if hit is None:
                        raise ValueError(f"Missing toe surface {side} {n} at {a}, {b}")
                    points.append(
                        (hit.x, hit.y, hit.z + 0.00028 + 0.00034 * (1 - u**2))
                    )
                    if i and j:
                        k = i * 11 + j
                        f = [k - 12, k - 1, k, k - 11]
                        faces.append(f if sign > 0 else f[::-1])
            plate = mesh(f"Toenail {side} {n}", points, faces, keratin, 0)
            plate["bone"] = "ball_" + side
            yield plate


def bridge(me):
    bm = bmesh.new()
    bm.from_mesh(me)
    try:
        bmesh.ops.delete(
            bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS"
        )
        # Select by connected boundary, not height alone. The neck slopes at the back.
        edges = {e for e in bm.edges if e.is_boundary}
        rims = []
        while edges:
            group = [edges.pop()]
            for edge in group:
                for vert in edge.verts:
                    for adjacent in vert.link_edges:
                        if adjacent in edges:
                            edges.remove(adjacent)
                            group.append(adjacent)
            xyz = np.array([edge.verts[0].co[:] for edge in group])
            if 0.751 < xyz[:, 2].mean() < 0.799 and abs(xyz[:, 0]).max() < 0.103:
                rims.append(group)
        if len(rims) != 2:
            raise ValueError(f"Expected two neck rims, found {len(rims)}")
        rim = rims[0] + rims[1]
        seam = bmesh.ops.bridge_loops(bm, edges=rim)["faces"]
        if not seam or any(e.is_boundary for e in rim):
            raise ValueError("Open neck")
        band = {v for f in seam for v in f.verts}
        for _ in range(3):
            band |= {e.other_vert(v) for v in band for e in v.link_edges}
        band = [v for v in band if 0.746 < v.co.z < 0.799 and not v.is_boundary]
        for _ in range(12):
            bmesh.ops.smooth_vert(
                bm,
                verts=band,
                factor=0.46,
                use_axis_x=True,
                use_axis_y=True,
                use_axis_z=True,
            )
        print("Neck", len(seam), "faces", len(band), "blended vertices")
        bm.to_mesh(me)
    finally:
        bm.free()


def join(obj, head):
    source, faces, rest, indices, weights = bases.body([0.0])
    p = proportions(source)
    pos = proportions(np.array(list(rest.values())))
    joints = dict(zip(rest, pos[:, [0, 2, 1]] * [1, 1, -1], strict=True))
    joints["c_head"] = np.array([0.0, 0.816, 0.016])
    joints["c_jaw"] = np.array([0.0, 0.843, 0.034])
    for side, start in (("l", 21451), ("r", 23021)):
        centre, _ = sphere(head[start : start + 770])
        joints[side + "_eye"] = centre[[0, 2, 1]] * [1, 1, -1]
    flesh(p, joints)
    x, _, z = p.T
    # Only the shins rise inside the hem. Stop the shoulder 4 cm below the armhole.
    keep = (z < 0.287) | (abs(x) > 0.139) | ((z > 0.621) & (z < 0.777))
    cut = faces[keep[faces].all(1)]
    old = obj.data
    n = len(old.vertices)
    skin = [
        list(f.vertices)
        for f in old.polygons
        if min(head[i, 2] for i in f.vertices) > 0.782
    ]
    mouth = sum(v.value for v in old.attributes["part"].data)
    me = bpy.data.meshes.new("Joined skin")
    me.from_pydata(np.vstack((head[:n], p)).tolist(), [], skin + (cut + n).tolist())
    me.attributes.new("part", "INT", "FACE").data.foreach_set(
        "value", [0] * (len(skin) - mouth) + [1] * mouth + [0] * len(cut)
    )
    me.attributes.new("source", "INT", "POINT").data.foreach_set(
        "value", np.arange(len(me.vertices), dtype=np.int32)
    )
    bridge(me)
    me.materials.append(old.materials[0])
    obj.name = "Skin"
    obj.data = me
    bpy.data.meshes.remove(old)
    me.shade_smooth()
    me.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set(
        "vector", np.array([v.co[:] for v in me.vertices], "f").ravel()
    )
    me.update()
    return joints, indices, weights
