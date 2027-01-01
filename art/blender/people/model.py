"""Join the two skins at the neck, keeping stable source vertex indices."""

import math

import bases as B
import bmesh
import bpy
import face as F
import numpy as np
import sculpt
from mathutils import Matrix
from mathutils.bvhtree import BVHTree


def swap(v):
    return np.stack([v[:, 0], -v[:, 2], v[:, 1]], 1)


def mesh(name, vertices, faces, mat=None, level=1):
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(vertices).tolist(), [], faces)
    me.shade_smooth()
    o = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(o)
    if mat:
        me.materials.append(mat)
    if level:
        md = o.modifiers.new("Surface", "SUBSURF")
        md.levels = md.render_levels = level
    return o


def fit_pivots(joints, head, pivot, scale):
    """Fit gaze and jaw pivots before creating the rig, still in Y-up source space."""
    from eyes import sphere

    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("HEAD_SCALE must be a positive finite number")
    for side, start in (("l", 21451), ("r", 23021)):
        centre, _ = sphere(head[start : start + 770])
        joints[side + "_eye"] = pivot + scale * (centre - pivot)
    joints["c_jaw"] = pivot + scale * (joints["c_jaw"] - pivot)


def build(target, clay, fit_only=False):
    f = B.topology()
    identity, expression, cameras = F.fit(target)
    H = (F.V + np.tensordot(identity, F.IDS, 1)) / 1000
    if not fit_only or not hasattr(target, "portrait"):
        expression["eyeBlink"] += target.BLINK
        expression.update(getattr(target, "REST", {}))
    for key, amount in expression.items():
        for side in "LR":
            H += amount * F.delta(f"{key}_{side}") / 1000
    if hasattr(target, "portrait"):
        H -= H[F.L[36:48]].mean(0)
        fitted = None if fit_only else F.warp(target.proportions(H), target, cameras)
        o, h = target.portrait(H, fitted, f, clay)
        return o, h, h[F.L], f, np.eye(3), None, None, None, cameras, expression
    bv, bf, joints, indices, weights = B.body(target.BODY)
    if not fit_only:
        H = F.warp(H, target, cameras)
    P = joints["c_head"]
    # --- put the head on the body: match skull and neck by rigid ICP, no scaling
    bt = BVHTree.FromPolygons(bv.tolist(), bf.tolist())
    src = H[np.r_[9409:11248:3, 0:9409:9]]
    src = src[src[:, 1] > np.sort(H[:11248, 1])[0] + 0.10]
    R, t = (
        np.eye(3),
        np.array(
            [0, bv[:, 1].max() - H[:11248, 1].max(), P[2] - np.median(src[:, 2]) + 0.02]
        ),
    )
    for _ in range(40):
        q = src @ R.T + t
        near = np.array([bt.find_nearest(x)[0] for x in q])
        d = np.linalg.norm(near - q, axis=1)
        k = d < np.quantile(d, 0.8)
        a, b = q[k] - q[k].mean(0), near[k] - near[k].mean(0)
        U, _, Vt = np.linalg.svd(a.T @ b)
        r = Vt.T @ np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))]) @ U.T
        a = math.atan2(r[2, 1], r[2, 2])
        r = np.array(Matrix.Rotation(a, 3, "X"))
        t = r @ t + near[k].mean(0) - r @ q[k].mean(0)
        R = r @ R
        t[0] = 0
    print("icp residual mm", round(float(d[k].mean() * 1000), 2))
    H = H @ R.T + t
    if hasattr(target, "physique"):
        # A build of the profile's own below the collar. The head is already placed.
        bv = target.physique(bv, joints)
        bt = BVHTree.FromPolygons(bv.tolist(), bf.tolist())
    C = H[F.L[36:48]].mean(0)
    if not fit_only:
        H = sculpt.lids_lips(H, C, F.L, **getattr(target, "LID_RELIEF", {}))

    # --- blend the ICT bust on to the body's own surface, low on the neck
    nh = 11248
    hf = f[:11144]
    chin = H[F.L[8], 1]
    e = {}
    for q in hf:
        for i, j in zip(q, q[1:] + q[:1]):
            e[(min(i, j), max(i, j))] = e.get((min(i, j), max(i, j)), 0) + 1
    rim = [k for k, n in e.items() if n == 1]
    adj = {}
    for i, j in rim:
        adj.setdefault(i, []).append(j)
        adj.setdefault(j, []).append(i)
    loops, seen = [], set()
    for s in adj:
        if s in seen:
            continue
        st, l = [s], []
        while st:
            x = st.pop()
            if x in seen:
                continue
            seen.add(x)
            l.append(x)
            st += adj[x]
        loops.append(l)
    loop = min(loops, key=lambda l: H[l, 1].mean())
    ring = H[loop]
    y = H[:nh, 1]
    tt = np.clip((chin - 0.012 - y) / (chin - 0.012 - ring[:, 1].mean() - 0.03), 0, 1)
    tt = (tt * tt * (3 - 2 * tt)) ** 1.7
    tt[y > chin - 0.012] = 0
    near = np.array([bt.find_nearest(p)[0] for p in H[:nh]])
    H[:nh] += (near - H[:nh]) * tt[:, None]
    # faces of the body that the bust replaces: grow from the crown, stop near the rim
    ht = BVHTree.FromPolygons(H[:nh].tolist(), hf)
    rs = set(loop)
    rimf = {i for i, q in enumerate(hf) if any(x in rs for x in q)}
    cov = np.zeros(len(bv), bool)
    for i, p in enumerate(bv):
        if p[1] < ring[:, 1].min() - 0.02 or abs(p[0]) > 0.2:
            continue
        _, _, fi, dist = ht.find_nearest(p)
        cov[i] = p[1] > chin or (fi not in rimf and dist < 0.04)
    keep = bf[~cov[bf].any(1)]

    # --- one mesh
    nb = len(H)
    V = np.vstack([H, bv])
    faces = hf + (keep + nb).tolist()
    extra = f[11144:14034]
    me = bpy.data.meshes.new("dad")
    me.from_pydata(swap(V).tolist(), [], faces + extra)
    me.attributes.new("source", "INT", "POINT").data.foreach_set(
        "value", np.arange(len(V), dtype=np.int32)
    )
    part = me.attributes.new("part", "INT", "FACE")
    part.data.foreach_set("value", [0] * len(faces) + [1] * len(extra))
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(
        bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS"
    )
    bm.edges.ensure_lookup_table()
    cz = float(np.mean(ring[:, 1]))
    be = [
        x
        for x in bm.edges
        if x.is_boundary
        and x.link_faces[0][bm.faces.layers.int["part"]] == 0
        and cz - 0.12 < x.verts[0].co.z < cz + 0.12
        and abs(x.verts[0].co.x) < 0.22
    ]
    r = bmesh.ops.bridge_loops(bm, edges=be)
    print("bridge edges", len(be), "new faces", len(r["faces"]))
    sv = {v for q in r["faces"] for v in q.verts}
    for _ in range(4):
        sv |= {x.other_vert(v) for v in list(sv) for x in v.link_edges}
    sv = [v for v in sv if not v.is_boundary]
    for _ in range(12):
        bmesh.ops.smooth_vert(
            bm, verts=sv, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True
        )
    if hasattr(target, "relax_collar"):
        target.relax_collar(bm, C[1])
    bmesh.ops.recalc_face_normals(
        bm, faces=[q for q in bm.faces if q[bm.faces.layers.int["part"]] == 0]
    )
    for q in bm.faces:
        q.smooth = True
    bm.to_mesh(me)
    bm.free()
    o = bpy.data.objects.new("Skin", me)
    bpy.context.collection.objects.link(o)
    me.materials.append(clay)
    md = o.modifiers.new("Surface", "SUBSURF")
    md.levels = 1
    md.render_levels = 2
    p = np.array([v.co for v in me.vertices])
    p = sculpt.anatomy(p, C[1])
    me.vertices.foreach_set("co", p.astype("f").ravel())
    me.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set(
        "vector", p.astype("f").ravel()
    )
    if hasattr(target, "HEAD_SCALE"):
        fit_pivots(joints, H, H[F.L[36:48]].mean(0), target.HEAD_SCALE)
    return o, swap(H), swap(H[F.L]), f, R, joints, indices, weights, cameras, expression
