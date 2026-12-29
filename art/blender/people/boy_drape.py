"""Drape the shoulder cloth over a smooth support, in the skeleton's bind pose."""

import hashlib
from pathlib import Path

import numpy as np
from cloth import Pattern
from sculpt import smooth

KNOT = np.array([0.087, -0.003, 1.069])
SLOPE = np.tan(np.pi / 6)
# Height, half width, half depth, fore/aft centre. The section at the knees
# spans both legs. Near the armholes the corners flatten over the shoulder.
FORM = np.array(
    [
        [0.16, 0.117, 0.061, 0.025],
        [0.395, 0.121, 0.065, 0.021],
        [0.465, 0.128, 0.071, 0.009],
        [0.54, 0.140, 0.084, -0.006],
        [0.59, 0.131, 0.089, 0.001],
        [0.67, 0.113, 0.085, 0.004],
        [0.78, 0.09, 0.069, 0],
        [0.865, 0.086, 0.067, -0.004],
        [0.941, 0.107, 0.070, -0.002],
        [0.979, 0.116, 0.076, 0.004],
        [1.011, 0.122, 0.07, 0.011],
        [1.031, 0.113, 0.060, 0.017],
        [1.052, 0.101, 0.042, 0.013],
        [1.076, 0.041, 0.039, -0.009],
    ]
)


def section(z):
    levels, width, depth, centre = FORM.T
    exponent = 2 + 1.25 * smooth(0.65, 0.54, z) + 1.06 * smooth(0.92, 0.985, z)
    return (
        np.interp(z, levels, width) + 0.004,
        np.interp(z, levels, depth) + 0.004,
        np.interp(z, levels, centre),
        exponent,
    )


def angle(u):
    # The outer corner returns over the inner one, under the left arm.
    return 1.34 + 6.74 * u


def place(u, v):
    """Wrap from left to back, across the right side and back to the left."""
    rise = smooth(0.31, 0.142, v)
    ends = smooth(0.33, 0.04, np.minimum(u, 1 - u))
    a = angle(u) + (1 - 2 * u) * 0.86 * rise - 0.34 * rise * np.sin(2 * np.pi * u)
    s, c = np.sin(a), np.cos(a)
    z = 0.936 + 0.118 * SLOPE * s + 0.070 * ends * rise - WRAP.height * v
    rx, ry, cy, n = section(z)
    hip = smooth(0.7, 0.51, z)
    rx = np.maximum(rx, 0.142 * hip)
    ry = np.maximum(ry, 0.087 * hip)
    gap = 0.003 * u + 0.001 + (0.002 + 0.005 * hip) * np.cos(16 * a + v * 1.8)
    x = (rx + gap) * np.sign(s) * abs(s) ** (2 / n)
    y = cy - (ry + gap) * np.sign(c) * abs(c) ** (2 / n)
    y -= np.sign(c) * 0.024 * rise * smooth(0.30, 0.65, s)
    return np.stack((x, y, z), 2)


def gather(u, v, xyz):
    """Bunch the last handspan of each upper corner before release."""
    length = 0.795 * np.minimum(u, 1 - u)
    side = np.where(u > 0.5, -1, 1)
    depth = length / 0.178
    fold = 8 * np.pi * depth
    target = KNOT + np.stack(
        (
            0.009 * np.sin(fold) - 0.008 * depth,
            side * (0.004 + 0.003 * (1 + np.cos(fold)) + 0.54 * v),
            0.008 * np.cos(fold) - 0.007 * depth - 0.20 * v,
        ),
        2,
    )
    weight = smooth(0.191, 0.138, length) * smooth(0.048, 0.011, v)
    return xyz + (target - xyz) * weight[:, :, None], weight


WRAP = Pattern(
    "Shoulder wrapper",
    0.868,
    0.724,
    place,
    gather,
    spacing=0.015,
    gsm=200,
    friction=0.49,
    bending=0.02,
)


def springs(u, v):
    """Measure lengths on the bias before wrapping. Keep warp, weft and diagonals.

    Paired diagonals resist shear, second neighbours resist bending. Weft
    buckles readily in compression. The upper selvedge takes up four percent.
    """
    rise = np.sin(angle(u)) * 0.12 * SLOPE
    flat = np.stack((u * WRAP.width, v * WRAP.height - rise), 2)
    h, w = u.shape
    bend = WRAP.bending
    for dy, dx, tension, compression in (
        (1, 0, 1, 0.65),
        (0, 1, 0.93, 0.025),
        (1, 1, 0.74, 0.1),
        (1, -1, 0.74, 0.1),
        (2, 0, 2 * bend, bend),
        (0, 2, 2 * bend, 0.5 * bend),
    ):
        a = np.s_[: h - dy, max(0, -dx) : min(w, w - dx)]
        b = np.s_[dy:, max(0, dx) : min(w, w + dx)]
        lengths = np.linalg.norm(flat[b] - flat[a], axis=2)
        if dy == 0:
            lengths *= 1 - 0.04 * (1 - v[a]) ** 6
        yield a, b, lengths, tension, compression


def relax(p, free, edges):
    correction = np.zeros_like(p)
    for a, b, length, tension, compression in edges:
        d = p[b] - p[a]
        distance = np.sqrt(np.einsum("ijk,ijk->ij", d, d) + 1e-14)
        strain = (1 - length / distance) * np.where(
            distance > length, tension, compression
        )
        offset = d * (0.192 * strain[:, :, None])
        correction[a] += offset
        correction[b] -= offset
    p += free * correction


def contact(p, previous, u):
    """Resolve the arm and support contacts, then oppose slip along their surface."""
    predicted = p.copy()
    x, y, z = p.transpose(2, 0, 1)
    rx, ry, cy, n = section(z)
    radius = (abs(x / rx) ** n + abs((y - cy) / ry) ** n) ** (1 / n)
    gap = np.maximum((1 + 0.023 * u) / radius - 1, 0)
    x += gap * x
    y += gap * (y - cy)
    arm = np.sqrt(
        np.maximum(0, 1 - ((z - 0.968 + 0.25 * (abs(x) - 0.104)) / 0.072) ** 2)
    )
    side = np.where(u < 0.5, 1.0, -1.0)
    underarm = (
        smooth(0.056, 0.092, abs(x)) * smooth(0.869, 0.929, z) * smooth(1.055, 1.035, z)
    )
    y += side * np.maximum(0, 0.068 * arm + 0.004 - y * side) * underarm
    reaction = p - predicted
    force = np.linalg.norm(reaction, axis=2)
    normal = reaction / np.maximum(force[:, :, None], 1e-12)
    d = p - previous
    tangent = d - normal * np.sum(normal * d, axis=2, keepdims=True)
    slip = np.linalg.norm(tangent, axis=2)
    p -= (
        tangent
        * np.minimum(1, WRAP.friction * force / np.maximum(slip, 1e-9))[:, :, None]
    )


def settle(folder):
    """Reuse the same settled pattern for the four levels of a dressed build."""
    # Align the two sides of the tie and the centre of each quarter panel.
    rows, columns = (4 * round((n - 1) / 4) + 1 for n in WRAP.shape)
    v, u = np.mgrid[0 : 1 : complex(rows), 0 : 1 : complex(columns)]
    stamp = hashlib.sha256(np.__version__.encode())
    for name in ("boy_drape.py", "cloth.py", "sculpt.py"):
        stamp.update(Path(__file__).with_name(name).read_bytes())
    path = folder / f"shoulder_{stamp.hexdigest()[:16]}.npy"
    if path.exists():
        points = np.load(path, allow_pickle=False)
        if points.shape != (rows, columns, 3) or not np.isfinite(points).all():
            raise ValueError("Invalid saved shoulder cloth")
    else:
        points = simulate(u, v)
        np.save(path, points)
    return points, np.stack((u, v), 2)


def simulate(u, v):
    """Use a damped position solve for the overlapping layers and moving free edge."""
    rows, columns = u.shape
    pins, weight = WRAP.tie(u, v, WRAP.place(u, v))
    free = (1 - weight)[:, :, None]
    p = pins.copy()
    displacement = np.zeros_like(p)
    edges = list(springs(u, v))
    # A smaller patch carries less mass. Scale the integration step with
    # sqrt(mass) to keep the same elastic response when refining the grid.
    dt = np.sqrt((WRAP.gsm / 200) * (34 * 44) / ((rows - 1) * (columns - 1))) / 600
    for step in range(int(24 / dt)):
        previous = p.copy()
        displacement[:, :, 2] -= 9.81 * dt * dt
        p += displacement * free
        for _ in range(3):
            relax(p, free, edges)
        # A unilateral constraint resists opening the tucked overlap
        # below the arm, but allows the outside panel to slide farther over.
        overlap = smooth(0.875, 0.811, p[:, 0, 2])
        pull = 0.25 * np.maximum(p[:, 0, 1] - p[:, -1, 1] + 0.042, 0) * overlap
        p[:, 0, 1] -= pull
        p[:, -1, 1] += pull
        contact(p, previous, u)
        p += weight[:, :, None] * (pins - p)
        d = p - previous
        displacement = d * min(0.9, 0.1 + step / 180)
        speed = np.max(np.linalg.norm(d, axis=2)) / dt
        if step * dt >= WRAP.seconds and speed < 0.001:
            print(
                f"Drape {columns} x {rows} at {step * dt:.3f} s, max {speed * 1000:.4f} mm/s",
                flush=True,
            )
            return p
    raise ValueError(f"Shoulder cloth still moving at {speed * 1000:.2f} mm/s")


def pleats(p, uv):
    """Resolve the gathered cloth below the simulation grid, before cutting.

    At the shoulder the compressed picks have nowhere to go but outwards.
    Follow the two fans in material space so the stripes fold with the yarn.
    """
    # Split each coarse quad at the shoulders. The skirt keeps its long
    # nearly vertical spans to leave more of the triangle budget for skin.
    split = np.arange(p.shape[0] - 1)
    rows = np.sort(np.r_[split, split[split < 22] + 0.5, p.shape[0] - 1])
    cols = np.arange(0, p.shape[1] - 0.5, 0.5)

    def sample(field):
        def between(a, t):
            i = np.minimum(t.astype(int), len(a) - 2)
            fraction = (t - i)[:, None, None]
            return a[i] + fraction * (a[i + 1] - a[i])

        return between(between(field, rows).swapaxes(0, 1), cols).swapaxes(0, 1)

    p, uv = sample(p), sample(uv)
    x, y, z = p.transpose(2, 0, 1)
    u, v = uv.transpose(2, 0, 1)
    # Pull the short top edge against the support without cinching the
    # lower edge. Keep both sides of the armhole clear of the upper arm.
    rx, ry, cy, n = section(z)
    radius = (abs(x / rx) ** n + abs((y - cy) / ry) ** n) ** (1 / n)
    edge = smooth(0.093, 0.005, v) * smooth(1.04, 0.985, z)
    waist = smooth(0.62, 0.76, z) * smooth(0.944, 0.82, z)
    draw = np.maximum(0, 1 - 1 / radius) * np.maximum(0.96 * edge, 0.32 * waist)
    x -= x * draw
    y -= (y - cy) * draw
    # Seven folds spread from the two bunched corners. The warp remains
    # continuous as the crests broaden, then die out above the ochre band.
    side = np.where(u < 0.5, 1, -1)
    d = np.minimum(u, 1 - u)
    across = d - 0.086 + 0.017 * side + 0.025 * np.sin(8 * v)
    angle = np.arctan2(across, v + 0.065)
    fan = np.zeros_like(u)
    for i, a in enumerate((-0.24, -0.034, 0.15, 0.354, 0.54, 0.74, 0.94)):
        centre = a + 0.042 * np.sin(12 * v + i * 2.4 + side * 0.35)
        width = 0.053 + 0.019 * np.cos(i * 1.7 + 3 * v)
        offset = (angle - centre) / width
        fan += (0.008 + 0.003 * np.cos(1.83 * i)) * np.exp(-(offset**2))
    fan *= smooth(0.015, 0.081, v) * smooth(0.54, 0.14, v) * smooth(0.54, 0.35, d)
    crease = z + 0.27 * x + 0.021 * np.cos(16 * x + side) - 0.79
    folds = 0.006 * np.exp(-((crease / 0.016) ** 2)) + 0.004 * np.exp(
        -(((crease - 0.04) / 0.012) ** 2)
    )
    folds *= smooth(0.13, -0.06, x) * smooth(0.62, 0.72, z) * smooth(0.93, 0.85, z)
    relief = fan + folds
    radial = np.hypot(x, y - cy)
    x += relief * x / radial
    y += relief * (y - cy) / radial
    z -= relief * 0.41
    # Turn the selvedge in over the shoulder. A strip of the same
    # coloured weave closes the narrow gap left by the shoulder motion.
    rim = p[0]
    inner = rim.copy()
    inward = smooth(0.15, 0.215, d[0])
    inner[:, 1] -= side[0] * inward * 0.018
    inner[:, 0] *= 1 - 0.085 * inward
    inner[:, 2] -= 0.011
    rolled = 0.59 * rim + 0.41 * inner
    rolled[:, 2] += 0.004
    return (
        np.concatenate(([inner, rolled], p)),
        np.concatenate((uv[[0, 0]] + np.array([[[0, 0.028]], [[0, 0.008]]]), uv)),
    )
