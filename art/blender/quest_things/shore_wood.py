"""Firewood, the tide line and the silk-cotton capsule."""

import math

import numpy as np
import pigment
import texture_mips
from place.geometry import Batch

TAU = math.tau


def maps(out, landing):
    n = 1024

    def bark(channel):
        name = f"tree_bark_03_{channel}_2k"
        a = texture_mips.pixels(landing / "scans" / name / (name + ".jpg"))[::-1]
        return a[::2, ::2, 0]

    y, x = np.indices((n, n), dtype=np.float32) / n
    noise = pigment.variation(x.shape, 36)
    fine = noise(1.1, 4.3)
    grain = noise(2.1, 28)
    patch = noise(15, 38)
    g = bark("diff") * 0.95 + 0.28 + 0.045 * fine + 0.068 * grain + 0.048 * patch
    h = bark("disp") * 18 + 0.62 * fine + 0.85 * grain
    dry = np.clip(0.84 + 0.055 * patch, 0.62, 0.96)
    colour = g[:, :, None] * [1, 0.915, 0.752]
    # Brown scorched transition between bare bark/wood and the cracked char.
    scorch = np.clip(22 * (y - 0.56 + 0.015 * patch + 0.006 * grain), 0, 1)
    colour = colour * (1 - 0.62 * scorch[:, :, None]) + scorch[:, :, None] * [0.16, 0.095, 0.052]
    # Char shrinks across the grain, leaving deep square fissures between platelets.
    warped_x = x + 0.006 * patch + 0.001 * grain
    warped_y = y + 0.005 * patch + 0.001 * fine
    cracks = np.minimum(abs(np.sin(warped_x * 92)), abs(np.sin(warped_y * 86)))
    depth = np.exp(-((cracks / 0.18) ** 2))
    char = np.clip(58 * (y - 0.675 + 0.012 * patch + 0.006 * grain), 0, 1)
    # Subtle grey ash bloom on the worn charred tip.
    ash = np.clip(18 * (y - 0.86 + 0.025 * patch), 0, 1) * (0.45 + 0.55 * (1 - depth))
    soot = 0.135 + 0.022 * patch + 0.018 * fine - 0.105 * depth + 0.21 * ash
    colour += char[:, :, None] * (soot[:, :, None] * [1, 0.965, 0.925] - colour)
    h = h * (1 - char) + (0.28 * grain + 0.42 * fine + 0.75 * patch - 5.2 * depth) * char
    # A drying meniscus on the lower strip for the tide twig.
    wet = np.clip((0.23 - y + 0.008 * patch) * 95, 0, 1)
    colour *= 1 - 0.48 * wet[:, :, None]
    rough = dry * (1 - wet * 0.68) + char * (0.09 + 0.06 * ash)
    # Smooth, dark wet mud swatch in the lower-right corner for the twig/leaf collars.
    mud_zone = (x > 0.64) & (y < 0.26)
    mud_h = 0.45 * patch + 0.22 * fine
    mud_c = np.array([0.23, 0.165, 0.11]) + (0.025 * patch + 0.012 * fine)[:, :, None]
    colour = np.where(mud_zone[:, :, None], mud_c, colour)
    h = np.where(mud_zone, mud_h, h)
    rough = np.where(mud_zone, np.clip(0.24 + 0.06 * patch, 0.18, 0.36), rough)
    pigment.maps(out, "fibre", colour.clip(0, 0.98), h, rough.clip(0.16, 0.98))

    # Fine fibre normal/surface maps for the opaque cream kapok mounds.
    mound_h = (
        1.8 * np.sin(x * 185 + 2.1 * patch)
        + 1.5 * np.sin(y * 165 - 1.9 * patch)
        + 1.2 * np.sin((x + y) * 140 + 1.4 * fine)
        + 0.7 * fine
    )
    mound_rgb = np.clip(
        np.array([0.96, 0.92, 0.86], dtype=np.float32) + (0.028 * fine + 0.02 * patch)[:, :, None],
        0,
        0.98,
    )
    mound_rough = np.clip(0.92 + 0.04 * patch, 0.86, 0.97)
    pigment.maps(out, "kapok_mound", mound_rgb, mound_h, mound_rough)

    # Tangled kapok. Airy multi-scale curved strands with warm cream variation
    # and raised coverage so fine hairs survive mipmapping at 0.35 m.
    a = np.zeros((n, n), dtype=np.float32)
    shade = np.zeros((n, n), dtype=np.float32)
    rng = np.random.default_rng(2009)
    t = np.linspace(0, 1, n)
    for k in range(250):
        long = k < 155
        start = rng.uniform(-0.04, 0.28 if long else 0.42)
        end = rng.uniform(0.72 if long else 0.58, 1.04)
        u = start + (end - start) * t
        spread = 0.095 if long else 0.145
        v = (
            0.5
            + rng.normal(0, spread)
            + rng.normal(0, 0.09) * np.sin(t * rng.uniform(2.8, 5.2) + rng.uniform(0, TAU))
            + 0.065 * np.sin(t * 7.5 + rng.uniform(0, TAU))
            + 0.025 * np.sin(t * rng.uniform(11, 23) + rng.uniform(0, TAU))
        )
        i, j = (n * u).astype(int), (n * v).astype(int)
        valid = (i >= 0) & (i < n) & (j >= 0) & (j < n)
        weight = rng.uniform(0.62, 1.0)
        strand_tint = rng.uniform(0.80, 1.0)
        # Thicken strands by 1-2 px so they do not vanish in smaller mip levels.
        for dj in (-1, 0, 1):
            jj = j[valid] + dj
            ok = (jj >= 0) & (jj < n)
            w = weight * (1.0 if dj == 0 else 0.55)
            np.add.at(a, (jj[ok], i[valid][ok]), w)
            np.maximum.at(shade, (jj[ok], i[valid][ok]), strand_tint)
    rad = np.hypot((x - 0.5) * 2.1, (y - 0.5) * 2.2)
    envelope = np.clip(1.18 - rad**1.75 + 0.20 * noise(24), 0, 1)
    alpha = np.clip(a * 0.62 * envelope, 0, 1)
    # Match sRGB #E6D8BC warm cream range, strictly R >= G >= B and under 1.0.
    base_luma = (0.80 + 0.14 * np.clip(shade, 0, 1) + 0.03 * noise(12)) * (0.90 + 0.10 * (1 - rad.clip(0, 1)))
    floss_rgb = base_luma[:, :, None] * np.array([0.85, 0.74, 0.56], dtype=np.float32)
    pigment.save(out / "kapok_colour.png", np.dstack((floss_rgb.clip(0, 0.90), alpha)))


def wood(b, path, radii, tint, sides, lo, hi, rough=0.05):
    start = len(b.uv)
    b.tube(path, radii, tint, sides, rough=rough)
    uv = np.array(b.uv[start:])
    uv /= uv.max(axis=0)
    b.uv[start:] = uv * [0.49, hi - lo] + [0.12, lo]


def stick(lod, worn=False):
    b = Batch()
    x = np.array([-74, -66, -55, -40, -25, -17, -8, 6, 18, 24, 32, 38, 45, 51, 57, 65, 70, 73, 75], float)
    # Even shaft thickness (hardly swells) tapering smoothly at the charred tip.
    radius = np.array([7.9, 8.1, 8.2, 8.1, 7.9, 8.0, 7.9, 7.8, 8.0, 7.9, 7.7, 7.6, 7.4, 7.1, 6.7, 5.7, 4.4, 3.0, 1.5])
    if worn:
        x[-5:] = [55, 59, 62, 63.5, 64.2]
        radius[-4:] = [5.8, 5.0, 3.9, 2.3]
    path = np.column_stack([x, 1.5 * np.sin(x * 0.064), 0.00032 * x * x + 0.57 * np.sin(x * 0.14)])
    # Keep dark grey-brown bark along the shaft; let the char region stay neutral soot.
    colour = np.tile([0.58, 0.46, 0.33], (len(path), 1))
    colour[x > 20] = [0.84, 0.81, 0.78]
    wood(b, path * 0.001, radius * 0.001, colour[:, None, :], (24, 12, 7)[lod], 0.24, 0.99, 0.088)
    # Uneven snapped face at a slant across the pale end (no gourd nipple).
    sides = (24, 12, 7)[lod]
    ang = np.linspace(0, TAU, sides + 1)
    rim_x = -0.074 + 0.0055 * np.cos(ang + 0.5) + 0.0012 * np.sin(5 * ang)
    base_y, base_z = path[0, 1] * 0.001, path[0, 2] * 0.001
    r0 = radius[0] * 0.001
    outer = np.stack((rim_x, base_y + r0 * np.cos(ang), base_z + r0 * np.sin(ang)), axis=1)
    inner = np.stack((rim_x - 0.0006, base_y + r0 * 0.05 * np.cos(ang), base_z + r0 * 0.05 * np.sin(ang)), axis=1)
    cap_uv = np.stack((np.full((2, sides + 1), 0.32), np.full((2, sides + 1), 0.34)), axis=2)
    b.grid(np.stack((outer, inner), axis=0), [0.84, 0.69, 0.46], cap_uv)
    # Tight uneven splinters 3-8 mm long along the slanted break.
    rng = np.random.default_rng(41)
    for i in range((8, 4, 2)[lod]):
        a = i * (TAU / (8, 4, 2)[lod]) + rng.uniform(-0.22, 0.22)
        dist = r0 * rng.uniform(0.45, 0.92)
        sx = -0.074 + 0.0055 * math.cos(a + 0.5)
        p = np.array([sx, base_y + dist * math.sin(a), base_z + dist * math.cos(a)])
        length = rng.uniform(0.003, 0.008)
        wood(
            b,
            [p + [0.001, 0, 0], p - [length * 0.5, 0, 0], p - [length, 0, 0]],
            [0.0017, 0.0012, 0.0003],
            [0.82, 0.68, 0.45],
            5,
            0.25,
            0.40,
        )
    # Three or four flakes of darker bark standing 1-2 mm off the wood.
    if lod < 2:
        for i, (cx, ca, flen, fw, lift) in enumerate(
            (
                (-0.048, 1.1, 0.022, 0.006, 0.0016),
                (-0.020, 2.3, 0.019, 0.0055, 0.0014),
                (0.005, 0.7, 0.016, 0.005, 0.0018),
                (-0.033, 3.0, 0.014, 0.0045, 0.0012),
            )
        ):
            idx = int(np.argmin(abs(path[:, 0] * 0.001 - cx)))
            centre = path[idx] * 0.001
            rr = radius[idx] * 0.001
            u = np.linspace(-0.5, 0.5, 4)[:, None]
            v = np.linspace(-0.5, 0.5, 3)[None, :]
            ang_f = ca + v * (fw / max(rr, 1e-4))
            rad_f = rr + lift * (0.35 + 0.65 * (u + 0.5))
            flake = np.stack(
                np.broadcast_arrays(
                    centre[0] + u * flen,
                    centre[1] + rad_f * np.cos(ang_f),
                    centre[2] + rad_f * np.sin(ang_f),
                ),
                axis=2,
            )
            uv_f = np.stack(np.broadcast_arrays(0.28 + 0.08 * v, 0.30 + 0.10 * u), axis=2)
            b.grid(flake, [0.34, 0.25, 0.18], uv_f)
    return b


def mud_ring(b, centre, radius, height, seed):
    # Smooth, wet, low (6-8 mm) brown mud lump collar that blends into the ground.
    angles = np.linspace(0, TAU, 17)[None, :]
    v = np.linspace(0, 1, 5)[:, None]
    wobble = 1 + 0.16 * np.sin(3 * angles + seed) + 0.11 * np.cos(5 * angles - seed * 0.7)
    r = radius * np.array([0.45, 0.85, 1.32, 1.82, 2.35])[:, None] * wobble
    z = height * np.array([0.52, 1.0, 0.68, 0.24, -0.04])[:, None] * (0.84 + 0.20 * np.sin(4 * angles + seed))
    ring = np.stack(
        (centre[0] + r * np.cos(angles), centre[1] + r * np.sin(angles), centre[2] + z),
        axis=2,
    )
    # Sample strictly from the smooth dark wet mud swatch (x in 0.68..0.94, y in 0.03..0.22).
    uv = np.stack(np.broadcast_arrays(0.70 + 0.20 * v, 0.04 + 0.16 * (angles / TAU)), axis=2)
    b.grid(ring, [0.58, 0.44, 0.32], uv)


def twig(lod):
    b = Batch()
    t = np.linspace(0, 1, (43, 23, 13)[lod])
    path = np.column_stack((0.0027 * np.sin(6 * t), 0.002 * np.cos(10 * t), t * 0.295 - 0.045))
    r = 0.0054 - 0.0025 * t + 0.00023 * np.sin(41 * t)
    r += 0.00105 * (np.maximum(0, np.cos(24 * t)) ** 8)
    # Dark wet bark below, dry bark above, pale broken tip at the top.
    wet = np.clip((0.36 - t) * 7, 0, 1)[:, None]
    tint = np.array([0.48, 0.34, 0.21]) * (1 - 0.38 * wet)
    tint[-2:] = [0.88, 0.78, 0.58]
    path[-1, 0] += 0.0014
    r[-1] = 0.00085
    wood(b, path, r, tint[:, None, :], (14, 9, 6)[lod], 0.002, 0.56, 0.072)
    for i in range(3):
        p = path[np.argmin(abs(t - [0.26, 0.48, 0.80][i]))]
        wood(b, [p, p + [(-1) ** i * 0.006, 0.001, 0.007]], [0.0028, 0.0012], [0.46, 0.31, 0.19], 5, 0.24, 0.30)
    if lod < 2:
        mud_ring(b, (0, 0, 0), 0.0105, 0.0072, 11)
    return b


def planted(lod):
    b = Batch()
    t = np.linspace(0, 1, (23, 14, 7)[lod])[:, None]
    across = np.linspace(-1, 1, (9, 5, 3)[lod])[None, :]
    w = 0.021 * np.sin(t * np.pi) ** 0.89 * (1 - 0.31 * (t - 0.4))
    mid = np.concatenate((0.005 + t**1.5 * 0.053, 0.012 * np.sin(4 * t), 0.037 + t * 0.092), axis=1)
    wood(
        b, [[0, 0, -0.016], [0.002, 0.002, 0.019], mid[0]], [0.0014, 0.001, 0.0007], [0.34, 0.31, 0.085], 6, 0.27, 0.52
    )
    blade = mid[:, None, :] + (w * across)[:, :, None] * [0.86, 0.39, -0.5]
    blade[:, :, 1] -= 0.004 * (1 - abs(across)) * np.sin(t * np.pi)
    # Fine pale midrib rather than a heavy yellow stripe.
    midrib = np.exp(-((across / 0.11) ** 2))[:, :, None]
    leaf_base = np.array([0.18, 0.37, 0.055])
    rib_col = np.array([0.36, 0.52, 0.15])
    tint = leaf_base * (1 - midrib) + rib_col * midrib
    b.grid(blade, tint, np.stack(np.broadcast_arrays(0.3 + across * 0.035, 0.29 + t * 0.26), axis=2))
    if lod == 0:
        for i in range(3, len(t) - 3, 4):
            for j in (0, -1):
                p = blade[i, blade.shape[1] // 2]
                q = blade[i + 2, j]
                wood(b, [p, (p + q) / 2, q], [0.00018, 0.00011, 0.00004], [0.34, 0.49, 0.14], 3, 0.35, 0.48)
    if lod < 2:
        mud_ring(b, (0, 0, 0), 0.0092, 0.0064, 23)
    return b
