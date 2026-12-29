"""Fit loose ends and pulled hair to the partings on Mum’s scalp."""

import numpy as np
from strands import norm


def roots():
    """Fine loose ends running from the scalp to the first full lobe."""
    from coils import raster

    rng = np.random.default_rng(311)
    t = np.linspace(0, 1, 160)
    curves = []
    for _ in range(6):
        phase = rng.uniform(0, 2 * np.pi) + t * rng.uniform(6, 12)
        y = (
            rng.uniform(-0.42, 0.42) * (1 - 0.28 * t)
            + 0.043 * np.cos(phase + 0.7 * np.sin(phase))
            + rng.uniform(-0.12, 0.12) * np.sin(t * np.pi)
        )
        start = rng.uniform(0.022, 0.61)
        curves.append(np.stack((start + (0.978 - start) * t, 0.5 + y), axis=1))
    alpha = raster(np.array(curves) * [1, 0.66], 192)[:128]
    # Retain coverage at the first two mip levels. An isolated single
    # texel thins below the alpha cutoff at conversation distance.
    alpha = np.maximum.reduce([np.roll(alpha, i, 0) for i in range(-2, 3)])
    alpha *= np.linspace(0.29, 0.96, alpha.shape[1])
    colour = rng.uniform(0.048, 0.090, alpha.shape)
    y, x = np.gradient(alpha)
    return np.dstack([colour, colour * 0.95, colour * 0.93, alpha]), 0.5 + 0.5 * norm(
        np.stack([-x, -y, np.ones_like(x)], 2)
    )


def strays(p, r, up, across, rng, count):
    """Single hairs and pairs rise one to three millimetres above a plait."""
    k = np.rint((len(p) - 1) * rng.uniform(0.13, 0.95, count) ** 1.52).astype(int)
    angle = rng.uniform(-1.56, 1.56, (count, 1))
    normal = np.cos(angle) * up[k] + np.sin(angle) * across[k]
    along = norm(np.gradient(p, axis=0))[k]
    half = along * rng.uniform(0.0053, 0.009, (count, 1))
    axis = norm(normal + rng.uniform(-0.95, 0.95, (count, 1)) * np.cross(normal, along))
    base = p[k] + normal * r[k] * 0.68
    tip = base + axis * (0.40 * r[k] + rng.uniform(0.0008, 0.0027, (count, 1)))
    points = np.stack([base - half, base + half, tip + half, tip - half], axis=1)
    normals = np.repeat(normal[:, None], 4, axis=1)
    faces = np.arange(count * 4).reshape(-1, 4)
    uv = np.tile([[1, 833], [191, 833], [191, 959], [1, 959]], (count, 1, 1))
    uv[:, :, 0] += 192 * rng.integers(0, 4, (count, 1))
    return points, normals, faces, uv.reshape(-1, 2) / 1024, np.zeros_like(points)


def fan(tree, p, r, up, across, rng, level, extra=False):
    """Two ranks sweep up from the temples. Their ends disappear under the first lobe."""
    roots = (16, 4)[level]
    side = (16, 8 + 4 * extra)[level]
    count = roots + side
    n = norm(np.gradient(p, axis=0))
    d = np.r_[0, np.linalg.norm(np.diff(p, axis=0), axis=1).cumsum()]
    faces = []
    tex = []
    points = []
    normals = []
    for j in range(count):
        sign = (-1) ** j
        if j < roots:
            t = np.linspace(0, 1, (4, 3)[level])
            span = rng.uniform(-0.013, 0.013) * (1 - t) ** 1.35 + rng.uniform(
                -0.0045, 0.0045
            ) * np.sin(t * np.pi)
            start = rng.uniform(-0.021, -0.005)
            end = rng.uniform(0.010, 0.018)
            width = rng.uniform(0.00155, 0.0031)
        else:
            t = np.array([0.0, 1.0])
            span = sign * (rng.uniform(0.012, 0.017) * (1 - 0.81 * t))
            start = -0.002 + 0.119 * ((j - roots) // 2) / (side / 2)
            end = start + rng.uniform(0.008, 0.017)
            width = 0.0034
        if j < roots and abs(p[0, 0]) < 0.016:
            # The two rows meeting over the forehead start at a parting.
            # Comb away from it instead of papering over it with both fans.
            start *= 0.44
            width *= 0.48
            span *= 0.61
        along = start + t * (end - start)
        k = np.clip(np.searchsorted(d, along), 0, len(p) - 1)
        centre = p[k] + (along - d[k])[:, None] * n[k] + span[:, None] * across[k]
        tangent = norm(np.gradient(centre, axis=0))
        strip = norm(np.cross(up[k], tangent)) * width * (0.48 + 0.52 * t)[:, None]
        q = np.stack((centre - strip, centre + strip), axis=1)
        for v in q.reshape(-1, 3):
            hit, normal, *_ = tree.find_nearest(v)
            v[:] = np.array(hit) + np.array(normal) * rng.uniform(0.00012, 0.00031)
        if j < roots:
            q[1:-1] += up[k[1:-1], None] * rng.uniform(0.00055, 0.00138)
        q[0] -= up[k[0]] * (-0.00018 if j >= roots else 0.00042)
        q[-1] += up[k[-1]] * r[k[-1]] * 0.44
        first = len(points)
        points.extend(q.reshape(-1, 3))
        normals.extend(np.repeat(up[k], 2, axis=0))
        for h in range(len(t) - 1):
            faces.append(first + 2 * h + np.array([0, 2, 3, 1]))
            lo, hi = 769 + 190 * t[h : h + 2]
            tex.extend([[lo, 833], [hi, 833], [hi, 959], [lo, 959]])
    return (
        np.array(points),
        np.array(normals),
        np.array(faces),
        np.array(tex) / 1024,
        np.zeros_like(points),
    )
