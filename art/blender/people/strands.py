"""Grow tapered strands from points sampled in posed space."""

import math

import bpy
import numpy as np
from mathutils.bvhtree import BVHTree

norm = lambda a: a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)


def curves(sc, name, P, rad, mat, taper=0.5):
    n, k = P.shape[:2]
    c = bpy.data.hair_curves.new(name)
    c.add_curves([k] * n)
    c.attributes["position"].data.foreach_set("vector", P.astype(np.float32).ravel())
    a = c.attributes.get("radius") or c.attributes.new("radius", "FLOAT", "POINT")
    a.data.foreach_set(
        "value", np.tile(np.linspace(1, taper, k) * rad, n).astype(np.float32)
    )
    c.materials.append(mat)
    o = bpy.data.objects.new(name, c)
    sc.collection.objects.link(o)
    return o


def surface(o):
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
    m = e.to_mesh()
    m.calc_loop_triangles()
    n = len(m.vertices)
    p = np.zeros(n * 3, np.float32)
    m.vertices.foreach_get("co", p)
    q = np.zeros(n * 3, np.float32)
    m.vertices.foreach_get("normal", q)
    t = np.zeros(len(m.loop_triangles) * 3, np.int32)
    m.loop_triangles.foreach_get("vertices", t)
    at = {}
    for k in (
        "scalp",
        "beard",
        "face",
        "lip",
        "dark",
        "fore",
        "nose",
        "cheek",
        "chest",
    ):
        a = np.zeros(n, np.float32)
        m.attributes[k].data.foreach_get("value", a)
        at[k] = a
    r = (
        p.reshape(-1, 3).astype(float),
        q.reshape(-1, 3).astype(float),
        t.reshape(-1, 3),
        at,
    )
    e.to_mesh_clear()
    return r


def scatter(rng, S, w, n, *, field=None):
    p, nn, t, _ = S
    T = p[t]
    ar = np.linalg.norm(
        np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1
    ) * np.clip(w[t].mean(1), 0, 1)
    i = rng.choice(len(t), n, p=ar / ar.sum())
    b = rng.dirichlet((1, 1, 1), n)
    samples = (
        np.einsum("ij,ijk->ik", b, T[i]),
        norm(np.einsum("ij,ijk->ik", b, nn[t[i]])),
    )
    if field is None:
        return samples
    return *samples, np.einsum("ij,ij...->i...", b, field[t[i]])


def coil(rng, root, d, length, r, turns, k, lie=0.0):
    n = len(root)
    u = norm(np.cross(d, rng.normal(size=(n, 3))))
    v = np.cross(d, u)
    s = np.linspace(0, 1, k)[None, :, None]
    L = (length * rng.uniform(0.65, 1.15, n))[:, None, None]
    ph = rng.uniform(0, 6.28, n)[:, None, None]
    tn = (turns * rng.uniform(0.7, 1.3, n))[:, None, None]
    a = ph + s * tn * 2 * math.pi
    R = (r * rng.uniform(0.6, 1.3, n))[:, None, None] * np.minimum(s * 4, 1)
    return (
        root[:, None]
        + d[:, None] * s * L
        + u[:, None] * (np.cos(a) - np.cos(ph)) * R
        + v[:, None] * (np.sin(a) - np.sin(ph)) * R
    )


def sweat(sc, o):
    import materials as look

    rng = np.random.default_rng(18)
    S = surface(o)
    # sweat: beads that sit on the forehead, temples and nose
    p, n = scatter(
        rng,
        S,
        S[3]["fore"] ** 2
        * (1 - S[3]["scalp"])
        * (1 - S[3]["nose"])
        * np.clip(S[3]["scalp"] + abs(S[0][:, 0]) / 0.043 - 0.50, 0, 1),
        205,
    )
    V, Fq = [], []
    a = np.linspace(0, 2 * math.pi, 12, endpoint=False)
    e = np.linspace(-0.15, 1.45, 6)
    for c, z, r in zip(p, n, 0.00019 + 0.00055 * rng.beta(1.2, 4, len(p))):
        u = norm(np.cross(z, [1, 0, 0.1]))
        v = np.cross(z, u) * rng.uniform(1, 1.35)
        k0 = len(V)
        [
            V.append(
                c
                + (u * math.cos(t) + v * math.sin(t)) * r * math.cos(q)
                + z * r * 0.32 * math.sin(q)
            )
            for q in e
            for t in a
        ]
        Fq += [
            (
                k0 + i * 12 + j,
                k0 + i * 12 + (j + 1) % 12,
                k0 + (i + 1) * 12 + (j + 1) % 12,
                k0 + (i + 1) * 12 + j,
            )
            for i in range(5)
            for j in range(12)
        ] + [tuple(range(k0 + 60, k0 + 72))]
    m = bpy.data.meshes.new("sweat")
    m.from_pydata([tuple(x) for x in V], [], Fq)
    m.shade_smooth()
    m.materials.append(look.water())
    q = bpy.data.objects.new("sweat", m)
    sc.collection.objects.link(q)
    q.modifiers.new("s", "SUBSURF").render_levels = 1


def ringlets(rng, root, normal, growth, length, radius, pitch, count, steps):
    """A group shares a spring, with smaller coils wandering off its axis."""
    n = len(root)
    axis = norm(growth + rng.normal(0, 0.25, (n, 3)))
    tangent = norm(np.cross(axis, rng.normal(size=(n, 3))))
    bitangent = np.cross(axis, tangent)
    angle = rng.uniform(0, 2 * math.pi, n)
    sign = rng.choice([-1, 1], n)
    lengths = length * rng.uniform(0.74, 1.15, n)
    radii = radius * rng.uniform(0.72, 1.32, n)
    t = np.linspace(0, 1, steps)[None, :, None]
    out = []
    for strand in range(count):
        phase = angle + rng.normal(0, 0.26, n)
        a = (
            phase[:, None, None]
            + sign[:, None, None]
            * t
            * (lengths * rng.uniform(0.93, 1.07, n))[:, None, None]
            * 2
            * math.pi
            / pitch
        )
        r = radii[:, None, None] * rng.uniform(0.76, 1.16, (n, 1, 1))
        bend = np.cos(a) * tangent[:, None] + np.sin(a) * bitangent[:, None]
        axis_jitter = rng.normal(0, 0.18 if strand == 0 else 0.033, (n, 3))
        drift = (
            norm(axis + axis_jitter)[:, None]
            * t
            * (lengths * rng.uniform(0.80, 1.06, n))[:, None, None]
        )
        origin = root - 0.00042 * normal + rng.normal(0, 0.00026, root.shape)
        out.append(
            (origin[:, None] + drift + r * bend * np.minimum(1, t * 6)).astype("f")
        )
    return np.stack(out, axis=1).reshape(-1, steps, 3)


def beard(sc, o, X):
    import materials as look
    from skin import seg

    rng = np.random.default_rng(8)
    S = surface(o)
    hm = look.hairmat()
    a = S[0]
    mid = X[48, 2]
    height = a[:, 2] - mid
    x = abs(a[:, 0])
    face = a[:, 1] < X[48, 1] + 0.012
    upper = face * (height > -0.002) * (height < 0.022) * (x < 0.034)
    cheek = np.clip((height + 0.031) / 0.034, 0, 1)
    density = S[3]["beard"] ** 1.45 * (1 - 0.74 * cheek) * (1 - upper.astype(float))
    # A clear arc below the lip and two breaks either side of the small central tuft.
    arc = face * (x < 0.023) * (height > -0.023 + 8 * x * x) * (height < 0.0)
    patch = face * (x < 0.008) * (height > -0.019) * (height < -0.012)
    density[arc] = 0
    density[patch] = 0.67
    # The corner height alone does not track the lower lip as the jaw
    # drops. Reject individual roots after sampling triangles at the edge.
    line = X[[48, 59, 58, 57, 56, 55, 54]]
    lower = np.interp(a[:, 0], line[:, 0], line[:, 2])
    density[face & (x < 0.027) & (a[:, 2] > lower - 0.004)] = 0
    p, n = scatter(rng, S, density, 2300)
    near_lip = seg(p[:, [0, 2]], line[:, [0, 2]]) < 0.0036
    keep = ~near_lip | (p[:, 1] > X[48, 1] + 0.012)
    p, n = p[keep], n[keep]
    chin = np.clip((mid - p[:, 2]) / 0.034, 0, 1)
    h = ringlets(
        rng,
        p,
        n,
        n * 0.72 + [0, -0.1, -0.63],
        0.0045 + 0.005 * chin,
        0.00147,
        0.0048,
        10,
        28,
    )
    curves(sc, "Beard", h, 0.000044, hm, 0.64)
    # Root above the vermilion. Cross the midline at the philtrum.
    edge = seg(a[:, [0, 2]], X[48:55][:, [0, 2]])
    border = np.interp(a[:, 0], X[48:55, 0], X[48:55, 2])
    mask = (
        upper
        * (a[:, 2] > border + 0.001)
        * np.exp(-(((edge - 0.0046) / 0.0031) ** 2))
        * (1 - S[3]["lip"])
    )
    mask *= np.where(x < 0.009, 2.8, 1)
    p, n = scatter(rng, S, mask, 1880)
    direction = (
        n * 0.44
        + np.c_[
            np.tanh(p[:, 0] * 260) * 0.58 - 0.13,
            np.zeros(len(p)),
            np.full(len(p), -0.52),
        ]
    )
    curves(
        sc,
        "Moustache",
        ringlets(rng, p, n, direction, 0.0051, 0.00052, 0.0063, 9, 16),
        0.000044,
        hm,
        0.58,
    )
    p, n = scatter(rng, S, S[3]["chest"], 1500)
    d = norm(n * 0.35 + [0, 0, -0.5] + rng.normal(0, 0.45, n.shape))
    curves(
        sc,
        "hair_chest",
        coil(rng, p - n * 0.0002, d, 0.010, 0.0016, 1.2, 20),
        0.000028,
        hm,
    )


def brows(sc, o, X, density=1.0, *, swept=False):
    import materials

    rng = np.random.default_rng(18)
    bvh = BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get())
    hm = materials.hairmat() if density == 1 else materials.hairmat(0.99, 0.43)
    # brows: short, nearly flat, sweeping out
    out = []
    for idx, s in ((range(17, 22), -1), (range(26, 21, -1), 1)):
        ln = X[list(idx)]
        m = round(825 * density)
        t = (
            np.r_[
                rng.beta(1.25, 1.1, round(760 * density)),
                rng.uniform(0.70, 1, m - round(760 * density)),
            ]
            * 3.999
        )
        i = t.astype(int)
        f = (t - i)[:, None]
        c = ln[i] * (1 - f) + ln[np.minimum(i + 1, 4)] * f
        u = t / 4  # 0 tail, 1 at the nose
        wd = (
            0.0046
            * (0.72 + 0.28 * density)
            * np.clip(u * 3.2, 0.22, 1)
            * np.where(u > 0.85, 0.92, 1)
        )
        if swept:
            wd *= 0.76
        c = (
            c
            + np.c_[
                np.zeros(m),
                np.zeros(m),
                (rng.random(m) ** 1.07 * 2 - 1) * wd - 0.0024 - 0.0018 * u**4,
            ]
        )
        c[:, 0] += rng.normal(0, 0.0004 + 0.0022 * u**4, m)
        dr = norm(
            np.c_[
                s * (1.05 - 0.55 * u),
                np.zeros(m),
                0.37 * u - 0.17 + rng.normal(0, 0.22, m),
            ]
        )
        if density < 1:
            # Sparse brows have more upright hairs at the nose and a short tail.
            c[:, 0] -= s * (0.0018 + 0.0027 * (1 - u) ** 2)
            c[:, 2] += 0.0016 * (1 - u) ** 2 - 0.0013 * u
            if swept:
                dr[:, 2] = 0.54 * u - 0.29 + 0.59 * u**5 + rng.normal(0, 0.096, m)
            else:
                dr[:, 2] += 1.36 * u**4 + rng.normal(0, 0.15, m)
            dr = norm(dr)
        sz = np.linspace(0, 1, 9)
        hs = np.zeros((m, 9, 3))
        le = rng.uniform(0.004, 0.0076, m)
        if density < 1:
            bend = rng.normal(0.0012, 0.00068, m)
            if swept:
                bend *= 0.52
        for a, q in enumerate(sz):
            w = (
                c
                + dr * (le * q)[:, None]
                + np.c_[np.zeros((m, 2)), -0.0012 * q * q * (1 - u)]
            )
            if density < 1:
                # The root leaves the skin upright before the tip rolls out.
                arc = bend * q * (1 - q) * 3.2
                w[:, 0] -= s * dr[:, 2] * arc
                w[:, 2] += abs(dr[:, 0]) * arc
            for b in range(m):
                h = bvh.ray_cast((w[b, 0], w[b, 1] - 0.04, w[b, 2]), (0, 1, 0))
                hs[b, a] = h[0] if h[0] else w[b]
                hs[b, a, 1] -= 0.00010 + 0.00067 * math.sin(q * 2.6)
        keep = np.abs(c[:, 0] + 0.037 - (c[:, 2] - X[19, 2]) * 0.38) > 0.0011
        if density < 1:
            tail = 0.33 if swept else 0.83
            keep = rng.random(m) > 0.49 * u**8 + tail * (1 - u) ** 2
        out.append(hs[keep])
    curves(
        sc,
        "hair_brows",
        np.vstack(out),
        0.000042 if density == 1 else 0.000059,
        hm,
        0.25,
    )


def crown(sc, o, X):
    """Short coiled hair with a shorter, broken perimeter and exposed temples."""
    import materials as look

    rng = np.random.default_rng(411)
    S = surface(o)
    a = S[0]
    eye = X[36:48].mean(0)
    mask = S[3]["scalp"]
    mask = np.clip(mask * 1.25, 0, 1)
    growth = np.clip(
        0.75
        + 0.22 * np.sin(a[:, 0] * 340 + a[:, 1] * 141)
        + 0.18 * np.cos(a[:, 1] * 460 - a[:, 2] * 133),
        0.06,
        1,
    )
    growth *= 1 + 1.56 * np.exp(-(((a[:, 2] - eye[2] - 0.082) / 0.017) ** 2)) * (
        a[:, 1] < -0.046
    )
    mat = look.hairmat(0.995, 0.265)
    for edge, num, width, steps, copies in [
        (False, 4170, 0.000052, 36, 14),
        (True, 1160, 0.000031, 20, 5),
    ]:
        density = (mask * (1 - mask) if edge else mask**2) * growth
        p, n = scatter(rng, S, density, num)
        direction = n * 0.62 + [0.24, 0.69, -0.09]
        amount = np.clip((p[:, 2] - eye[2] - 0.014) / 0.056, 0, 1)
        length = 0.008 + 0.0028 * amount
        if edge:
            length *= rng.uniform(0.18, 0.64, num)
        h = ringlets(
            rng,
            p,
            n,
            direction,
            length,
            0.0014 if edge else 0.00223,
            0.0039,
            copies,
            steps,
        )
        curves(
            sc, "Hairline" if edge else "Crown", h, width, mat, 0.47 if edge else 0.71
        )
