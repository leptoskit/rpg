import math

import bpy
import numpy as np


def build(sc, side, pts, look):
    A = np.c_[2 * pts, np.ones(len(pts))]
    x = np.linalg.lstsq(A, (pts**2).sum(1), rcond=None)[0]
    c = x[:3]
    R = math.sqrt(x[3] + c @ c)
    print("eye", side, "centre", c.round(4), "radius mm", round(R * 1000, 2))
    gaze = np.array(sc["fixation"]) - c
    gaze /= np.linalg.norm(gaze)
    u = np.cross(gaze, [0, 0, 1])
    u /= np.linalg.norm(u)
    w = np.cross(u, gaze)
    lim = 0.0051
    Rc = 0.0078
    th = np.r_[np.linspace(0, 0.56, 40), np.linspace(0.58, math.pi, 40)]
    n = 96
    zl = math.sqrt(R * R - lim * lim)
    zc = zl - math.sqrt(Rc * Rc - lim * lim)
    vs, rr = [], []
    for t in th:
        r, z = R * math.sin(t), R * math.cos(t)
        if t < math.pi / 2:
            k = 1 / (1 + math.exp((r - lim) / 0.00028))
            zb = zc + math.sqrt(max(Rc * Rc - min(r, Rc) ** 2, 0))
            z = z + max(zb - z, 0) * k
        for a in np.linspace(0, 2 * math.pi, n, endpoint=False):
            vs.append(c + gaze * z + (u * math.cos(a) + w * math.sin(a)) * r)
            rr.append(
                (
                    r * math.cos(a) * 1000,
                    r * math.sin(a) * 1000,
                    r * 1000 if t < math.pi / 2 else 99,
                )
            )
    fs = [
        (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
        for i in range(len(th) - 1)
        for j in range(n)
    ]
    mk(sc, "eyeball_" + side, vs, fs, rr, look.eyeball())
    vs, rr, fs = [], [], []
    rad = np.linspace(0.0012, lim + 0.0006, 40)
    for r in rad:
        z = (
            zl
            - 0.0004
            - 0.0007 * (1 - r / lim)
            - 0.0003 * math.exp(-(((r - 0.0026) / 0.0008) ** 2)) * -1
        )
        for a in np.linspace(0, 2 * math.pi, n, endpoint=False):
            vs.append(c + gaze * z + (u * math.cos(a) + w * math.sin(a)) * r)
            rr.append((r * math.cos(a) * 1000, r * math.sin(a) * 1000, r * 1000))
    fs = [
        (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
        for i in range(len(rad) - 1)
        for j in range(n)
    ]
    mk(sc, "iris_" + side, vs, fs, rr, look.iris())
    vs = [
        c + gaze * (zl - 0.0016) + (u * math.cos(a) + w * math.sin(a)) * 0.0045
        for a in np.linspace(0, 2 * math.pi, 48, endpoint=False)
    ]
    mk(sc, "pupil_" + side, vs, [tuple(range(48))], [(0, 0, 0)] * 48, look.black())


def mk(sc, n, vs, fs, rr, mat):
    m = bpy.data.meshes.new(n)
    m.from_pydata([tuple(v) for v in vs], [], fs)
    o = bpy.data.objects.new(n, m)
    sc.collection.objects.link(o)
    a = m.attributes.new("eye", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", np.array(rr, np.float32).ravel())
    m.materials.append(mat)
    m.shade_smooth()
    m.update()
    import bmesh

    b = bmesh.new()
    b.from_mesh(m)
    bmesh.ops.recalc_face_normals(b, faces=b.faces)
    b.to_mesh(m)
    b.free()
    return o


from strands import curves, norm


def lashes(sc, X, look, o):
    from mathutils.bvhtree import BVHTree

    tree = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    rng = np.random.default_rng(15)
    # lashes, from the lid margins
    out = []

    def lash(ids, m, le, up, ctr):
        ln = X[ids]
        groups = rng.integers(0, m // 4, m)
        t = np.clip(
            rng.uniform(0.11, 0.89, m // 4)[groups] + rng.normal(0, 0.011, m),
            0.02,
            0.98,
        ) * (len(ids) - 1)
        i = t.astype(int)
        f = (t - i)[:, None]
        h = lambda k: ln[np.clip(i + k, 0, len(ids) - 1)]
        c = 0.5 * (
            2 * h(0)
            + (h(1) - h(-1)) * f
            + (2 * h(-1) - 5 * h(0) + 4 * h(1) - h(2)) * f**2
            + (3 * h(0) - h(-1) - 3 * h(1) + h(2)) * f**3
        )
        o_ = norm((c - ctr) * [1, 0, 0] * 1.2 + [0, -0.016, 0])
        o_ = norm(
            o_
            + rng.normal(0, 0.15, (m // 4, 3))[groups]
            + rng.normal(0, 0.06, o_.shape)
        )
        q = np.linspace(0, 1, 9)[None, :, None]
        l = (le * rng.uniform(0.42, 1.12, m))[:, None, None]
        if up > 0:
            rim = c[c[:, 0].argsort()] + [0, -0.00034, 0.00016]
            curves(sc, "Lid margin", rim[None], 0.00032, look.hairmat(), 0.8)
        if up < 0:
            order = c[:, 0].argsort()
            strip = c[order] + [0, -0.00047, 0.00017]
            curves(sc, "Tear line", strip[None], 0.00029, look.tear(), 0.8)
        c[:, 2] += 0.00055 * up
        for root in c:
            hit = tree.find_nearest(root)[0]
            if hit:
                root[:] = hit
        out.append(
            c[:, None]
            + [0, 0.00012, 0]
            + o_[:, None] * l * q * (1 - 0.25 * q)
            + np.array([0, 0, 1.0]) * l * (up * (1.15 * q**2 - 0.22 * q))
        )

    for a in (36, 42):
        ctr = X[a : a + 6].mean(0)
        lash([a, a + 1, a + 2, a + 3], 108, 0.0057, 0.34, ctr)
        lash([a + 3, a + 4, a + 5, a], 54, 0.0033, -0.53, ctr)
    curves(sc, "hair_lashes", np.vstack(out), 0.000046, look.hairmat(), 0.15)


def portrait(sc, H, X, f, o):
    import materials as look
    from model import mesh

    for side, start in [("L", 21451), ("R", 23021)]:
        build(sc, side, H[start : start + 770], look)
    mesh(
        "Meniscus",
        H[24591:24999],
        [[i - 24591 for i in q] for q in f[24692:25018]],
        look.tear(),
    )
    import studio

    duct = studio.simple("Lacrimal caruncle", (0.118, 0.053, 0.038), 0.26)
    for i in (39, 42):
        sign = np.sign(X[i, 0])
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=24,
            ring_count=12,
            radius=1,
            location=X[i] + [sign * 0.0019, 0.001, 0.0003],
        )
        bead = bpy.context.object
        bead.name = "Caruncle"
        bead.scale = (0.00165, 0.00095, 0.0011)
        bead.data.shade_smooth()
        bead.data.materials.append(duct)
    lashes(sc, X, look, o)
