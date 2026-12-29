import math

import bpy
import numpy as np


def lid_shadow(points, lid):
    """Soft occlusion in the upper third of the opening, in head space."""
    from sculpt import smooth

    x, _, z = np.asarray(points).T
    top = lid[:4]
    bottom = lid[[0, 5, 4, 3]]
    upper = np.interp(x, top[:, 0], top[:, 2])
    lower = np.interp(x, bottom[:, 0], bottom[:, 2])
    return smooth(0.57, 0.06, (upper - z) / np.maximum(0.001, upper - lower))


def sphere(pts):
    """Fit the rotation centre and radius to the unmodified eyeball vertices."""
    A = np.c_[2 * pts, np.ones(len(pts))]
    x = np.linalg.lstsq(A, (pts**2).sum(1), rcond=None)[0]
    c = x[:3]
    return c, math.sqrt(x[3] + c @ c)


def build(sc, side, pts, look, lid, fibre=None, sclera=1.0):
    c, R = sphere(pts)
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
    globe = mk(sc, "eyeball_" + side, vs, fs, rr, look.eyeball(sclera))
    shadow = globe.data.attributes.new("lid_shadow", "FLOAT", "POINT")
    shadow.data.foreach_set("value", lid_shadow(vs, lid).astype("f"))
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
    mk(sc, "iris_" + side, vs, fs, rr, look.iris(fibre))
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
        groups = np.arange(m) // 3
        roots = np.linspace(0.06, 0.94, int(groups[-1]) + 1)
        roots += rng.normal(0, 0.012, len(roots))
        t = np.clip(
            roots[groups] + rng.normal(0, 0.011, m),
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
            + rng.normal(0, 0.15, (len(roots), 3))[groups]
            + rng.normal(0, 0.06, o_.shape)
        )
        q = np.linspace(0, 1, 9)[None, :, None]
        l = (le * rng.uniform(0.42, 1.12, m))[:, None, None]
        c[:, 2] += 0.00185 * up
        for root in c:
            # On a folded lid the nearest point can lie inside the socket.
            hit = tree.ray_cast(root - [0, 0.03, 0], (0, 1, 0), 0.035)[0]
            if hit is not None:
                root[:] = hit
        order = c[:, 0].argsort()
        if up > 0:
            rim = c[order] + [0, -0.00024, -0.00024]
            curves(sc, "Lid margin", rim[None], 0.00030, look.hairmat(), 0.81)
        else:
            strip = c[order] + [0, -0.00021, 0.00039]
            curves(sc, "Tear line", strip[None], 0.00021, look.tear(), 0.8)
        out.append(
            c[:, None]
            + [0, 0.00012, 0]
            + o_[:, None] * l * q * (1 - 0.25 * q)
            + np.array([0, 0, 1.0]) * l * (up * (1.15 * q**2 - 0.22 * q))
        )

    for a in (36, 42):
        ctr = X[a : a + 6].mean(0)
        lash([a, a + 1, a + 2, a + 3], 132, 0.0060, 0.40, ctr)
        lash([a + 3, a + 4, a + 5, a], 54, 0.0037, -0.53, ctr)
    curves(sc, "hair_lashes", np.vstack(out), 0.000054, look.hairmat(), 0.13)


def portrait(sc, H, X, f, o, profile=None):
    import materials as look
    from model import mesh

    for side, start, lid in [("L", 21451, 42), ("R", 23021, 36)]:
        build(
            sc,
            side,
            H[start : start + 770],
            look,
            X[lid : lid + 6],
            getattr(profile, "IRIS_FIBRE", None),
            getattr(profile, "SCLERA", 1.0),
        )
    mesh(
        "Meniscus",
        H[24591:24999],
        [[i - 24591 for i in q] for q in f[24692:25018]],
        look.tear(),
    )
    import studio

    duct = studio.simple("Lacrimal caruncle", (0.083, 0.028, 0.019), 0.31)
    for i in (39, 42):
        sign = np.sign(X[i, 0])
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=24,
            ring_count=12,
            radius=1,
            location=X[i] + [sign * 0.0016, 0.0013, 0.00015],
        )
        bead = bpy.context.object
        bead.name = "Caruncle"
        bead.scale = (0.00148, 0.0008, 0.00085)
        bead.data.shade_smooth()
        bead.data.materials.append(duct)
    lashes(sc, X, look, o)
