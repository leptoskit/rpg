"""Firewood burnt at one end, and the twig and the leaf that mark the tide.

One set of maps. The relief painted here also moves the mesh, so bark and
char break the outline as well as the shading.
"""

import json
import math

import numpy as np
import pigment
import texture_mips
from place.geometry import Batch
from strands_atlas import blur

TAU = math.tau
SIZE = 1024
# x, y, width, height in texels. V runs up from row 0, along the grain.
STICK = (0, 0, 592, 1024)
TWIG = (608, 0, 152, 1024)
BARK = (776, 800, 248, 224)
SPLIT = (776, 616, 248, 168)
MUD = (776, 408, 248, 192)
LEAF = (776, 0, 248, 392)
LONG = 0.150
# Metres of relief for one unit in the height map.
RELIEF = 0.00016


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def around(field, w):
    """Blend the last columns into the first, so the grain meets at the seam."""
    n = 40
    t = np.linspace(0, 1, n)[None, :]
    out = field[:, :w].copy()
    out[:, :n] = field[:, w : w + n] * (1 - t) + out[:, :n] * t
    return out


def scan(landing, name, channel):
    file = f"{name}_{channel}_2k"
    return texture_mips.pixels(landing / "scans" / file / (file + ".jpg"))[::-1]


def firewood(landing, noise):
    """Grey bark in rags on pale dry wood, then scorch, then char."""
    w, h = STICK[2:]
    y, x = np.indices((h, w), dtype=np.float32)
    v, u = y / h, x / w

    def field(*size):
        return around(noise(*size), w)

    grain = field(2.2, 170) + 0.7 * field(1.3, 60) + 0.5 * field(5, 260)
    fine = field(1.1, 9)
    blot = field(70, 120) + 0.6 * field(24, 44) + 0.3 * field(9, 15)
    plank = scan(landing, "rough_wood", "diff")[: 2 * h, 300 : 300 + 2 * (w + 40)].mean(axis=2)
    plank = plank.reshape(h, 2, -1, 2).mean(axis=(1, 3))
    plank = around(plank - blur(plank, 40), w) * 4.2
    # Bare wood, dried and checked along its length.
    check = np.clip(field(2.6, 210) + 0.5 * field(1.6, 80) - 1.95, 0, 1)
    wood = np.array([0.790, 0.645, 0.440]) + (0.035 * grain + 0.030 * blot + 0.10 * plank)[..., None] * [0.9, 1.0, 1.05]
    grey = np.clip(0.35 + 0.35 * field(60, 150), 0, 0.8)[..., None]
    wood = wood * (1 - grey) + grey * np.array([0.615, 0.512, 0.385]) * (1 + 0.05 * grain[..., None])
    wood *= 1 - 0.72 * check[..., None]
    high = 0.55 * grain + 1.2 * plank - 5.0 * check
    rough = 0.80 + 0.03 * blot
    # Bark hangs on in long rags. Its edge stands about a millimetre proud.
    rag = field(62, 150) + 0.62 * field(26, 66) + 0.34 * field(10, 24) + 0.16 * field(4, 9)
    rag += 1.5 * np.exp(-(((v - 0.53) / 0.13) ** 2)) - 1.3 * smooth(0.13, 0.0, v) - 0.12
    bark = smooth(-0.03, 0.07, rag)
    thick = bark * (6.0 + 1.4 * np.clip(rag, 0, 1.5))
    ridge = scan(landing, "tree_bark_03", "disp")[200 : 200 + h, 420 : 420 + w + 40, 0]
    ridge = around(ridge - blur(ridge, 30), w)
    skin = np.array([0.495, 0.378, 0.262]) + (0.05 * blot + 0.030 * fine + 0.9 * ridge)[..., None] * [1.0, 0.92, 0.82]
    pale = np.clip(field(14, 30) - 0.9, 0, 1)[..., None]
    skin += pale * [0.16, 0.145, 0.12]
    under = np.clip(blur(bark, 5) - bark, 0, 1) * 2.2
    lip = np.clip(bark - blur(bark, 3), 0, 1) * 2.0
    colour = wood * (1 - 0.68 * under.clip(0, 1)[..., None])
    colour = colour * (1 - bark[..., None]) + (skin + lip[..., None] * [0.15, 0.12, 0.08]) * bark[..., None]
    high = high * (1 - bark) + thick + bark * (13 * ridge + 0.4 * fine) + 1.2 * lip
    rough = rough * (1 - bark) + (0.88 + 0.02 * blot) * bark
    # Heat browns it for a finger's width before it blackens.
    line = v + 0.020 * field(44, 44) + 0.012 * field(13, 13) + 0.006 * field(4, 20)
    scorch = smooth(0.535, 0.645, line)[..., None]
    colour = colour * (1 - scorch * [0.66, 0.77, 0.85])
    char = smooth(0.640, 0.652, line)
    # It shrinks into blocks as it burns: split along, then across.
    rows = 9.5 * (v - 0.64) / 0.36 + 0.26 * field(60, 40) + 0.10 * field(16, 12)
    row = np.floor(rows)
    count = 9
    shift = np.sin(row * 12.9898) * 43758.5453
    lane = u * count + 0.42 * (shift - np.floor(shift)) + 0.17 * field(30, 60) + 0.05 * field(8, 14)
    across = abs(rows - row - 0.5) * 2
    along = abs(lane - np.floor(lane) - 0.5) * 2
    gap = np.maximum(smooth(0.80, 0.985, across), smooth(0.83, 0.99, along))
    split = np.clip(field(2.6, 24) + 0.5 * field(1.6, 12) - 1.5, 0, 1)
    dome = (1 - across**4) * (1 - along**4)
    block = np.sin(row * 78.233 + np.floor(lane) * 37.719)
    soot = 0.150 + 0.018 * fine + 0.016 * block + 0.02 * grain - 0.09 * gap - 0.05 * split
    ash = smooth(0.5, 1.6, field(20, 26) + 0.5 * field(6, 8)) * (1 - gap) * smooth(0.70, 0.95, v)
    black = soot[..., None] * [1.0, 0.975, 0.955] + ash[..., None] * [0.150, 0.143, 0.135]
    coal = 6.0 + 1.7 * dome + 0.7 * block - 6.8 * gap - 1.6 * split + 0.35 * grain
    colour = colour * (1 - char[..., None]) + black * char[..., None]
    high = high * (1 - char) + coal * char
    rough = rough * (1 - char) + (0.50 + 0.25 * gap + 0.28 * ash + 0.05 * block) * char
    return colour, high, rough


def bark_twig(landing, noise):
    """A mangrove shoot: scarred at its nodes, dark where the tide has been."""
    w, h = TWIG[2:]
    y, x = np.indices((h, w), dtype=np.float32)
    v = y / h

    def field(*size):
        return around(noise(*size), w)

    # A narrow strip of the scanned trunk, four times smaller than life.
    crust = scan(landing, "tree_bark_03", "disp")[: 2 * h : 2, 600 : 600 + 2 * (w + 40) : 2, 0]
    crust = around(crust - blur(crust, 14), w) * 9
    grain = field(2.6, 34) + 0.6 * field(1.4, 12)
    fleck = field(2.4, 3.0) + 0.6 * field(1.3, 1.6)
    blot = field(34, 60) + 0.7 * field(13, 22) + 0.45 * field(6, 8)
    colour = np.array([0.430, 0.318, 0.214]) + (0.018 * grain + 0.052 * blot + 0.030 * fleck + 0.070 * crust)[
        ..., None
    ] * [
        1.0,
        0.86,
        0.68,
    ]
    crack = np.clip(field(2.0, 20) - 1.5, 0, 1)
    colour *= 1 - 0.55 * crack[..., None]
    # The outer skin has scuffed off in places, down to tan.
    peel = smooth(0.95, 1.45, field(10, 26) + 0.6 * field(4, 7) + 0.3 * field(2, 3))
    colour = colour * (1 - 0.60 * peel[..., None]) + 0.60 * peel[..., None] * [0.600, 0.470, 0.325]
    pores = np.clip(field(4.2, 2.6) - 1.55, 0, 1)
    colour += pores[..., None] * [0.17, 0.14, 0.10]
    high = 0.35 * grain + 0.5 * fleck - 2.0 * crack + 1.8 * pores + 2.0 * crust - 1.5 * peel
    for i, at in enumerate(NODES):
        # A leaf fell from one side only. It left a lip and a dark, corky scar.
        g = scar_angle(i) / TAU * w
        across = (x - g + w / 2) % w - w / 2
        rise = (v - at) * h / 9 + 0.10 * fleck
        d = np.hypot(across / 21, rise)
        colour += smooth(1.0, 0.7, d)[..., None] * [0.055, 0.045, 0.030]
        rim = np.exp(-(((d - 1.10) / 0.17) ** 2))
        under = rim * smooth(0.35, -0.5, rise)
        colour *= 1 - 0.55 * under[..., None]
        colour += (rim * smooth(-0.3, 0.5, rise))[..., None] * [0.10, 0.082, 0.058]
        high += 2.2 * rim - 3.0 * under
    edge = 0.345 - v + 0.018 * field(30, 60) + 0.012 * field(9, 24)
    wet = smooth(-0.030, 0.030, edge)
    slick = smooth(0.12, 0.20, edge)
    colour *= 1 - wet[..., None] * [0.54, 0.59, 0.62]
    silt = np.clip(0.6 * field(9, 14) + 0.5 * field(3, 4) - 0.75, 0, 1) * wet
    colour += silt[..., None] * (np.array([0.40, 0.32, 0.24]) - colour) * 0.7
    rough = 0.84 + 0.03 * blot - 0.36 * wet - 0.16 * slick + 0.2 * silt
    return colour, high + 1.6 * silt, rough


def blade_maps(noise):
    """A leathery leaf: fine pale midrib, arching side veins, a few bruises."""
    w, h = LEAF[2:]
    y, x = np.indices((h, w), dtype=np.float32)
    v, u = (y + 0.5) / h, (x + 0.5) / w * 2 - 1
    blot = noise(36) + 0.5 * noise(13) + 0.25 * noise(5)
    fine = noise(1.4)
    d = abs(u)
    mid = np.exp(-((d / (0.034 - 0.020 * v)) ** 2))
    phase = 9.2 * (v - 0.36 * d + 0.10 * d * d) + 0.30 * (u > 0) + 0.05 * blot
    side = np.exp(-((np.sin(np.pi * phase) / 0.085) ** 2)) * smooth(1.02, 0.55, d) * smooth(0, 0.05, v)
    net = np.exp(-((np.sin(np.pi * (phase * 5 + 1.2 * noise(9))) / 0.22) ** 2)) * 0.5
    net += np.exp(-((np.sin(np.pi * (d * 11 + 1.1 * noise(8))) / 0.22) ** 2)) * 0.5
    green = np.array([0.262, 0.352, 0.112]) + (0.034 * blot + 0.012 * fine)[..., None] * [1.2, 1.0, 0.5]
    green += mid[..., None] * [0.26, 0.225, 0.13] + side[..., None] * [0.100, 0.096, 0.045]
    green -= net[..., None] * [0.020, 0.024, 0.010]
    rim = smooth(0.90, 0.99, d)[..., None]
    green = green * (1 - 0.5 * rim) + 0.5 * rim * [0.56, 0.52, 0.22]
    bruise = np.clip(2.2 * (noise(10) + 0.6 * noise(4) + 0.3 * noise(2) - 1.62), 0, 1)[..., None]
    green = green * (1 - 0.75 * bruise) + 0.75 * bruise * [0.235, 0.135, 0.060]
    high = 2.6 * mid - 1.5 * side - 0.35 * net + 0.12 * blot
    return green, high, 0.47 + 0.04 * blot + 0.12 * bruise[..., 0]


def bilinear(a, j, i):
    j0, i0 = j.astype(int), i.astype(int)
    fj, fi = (j - j0)[..., None], (i - i0)[..., None]
    top = a[j0, i0] * (1 - fi) + a[j0, i0 + 1] * fi
    low = a[j0 + 1, i0] * (1 - fi) + a[j0 + 1, i0 + 1] * fi
    return top * (1 - fj) + low * fj


def maps(out, landing):
    colour = np.zeros((SIZE, SIZE, 3), np.float32) + [0.3, 0.24, 0.18]
    high = np.zeros((SIZE, SIZE), np.float32)
    rough = np.full((SIZE, SIZE), 0.8, np.float32)
    noise = pigment.variation((SIZE, SIZE), 36)

    def put(box, rgb, h, r):
        x, y, w, d = box
        colour[y : y + d, x : x + w] = rgb[:d, :w]
        high[y : y + d, x : x + w] = h[:d, :w]
        rough[y : y + d, x : x + w] = r[:d, :w]

    wood = firewood(landing, noise)
    put(STICK, *wood)
    put(TWIG, *bark_twig(landing, noise))
    put(LEAF, *blade_maps(pigment.variation((LEAF[3], LEAF[2]), 5)))
    blot, fine = noise(30) + 0.5 * noise(11), noise(1.5)
    ridge = scan(landing, "tree_bark_03", "disp")[600:1100, 700:1200, 0]
    ridge = ridge - blur(ridge, 24)
    _, _, w, h = BARK
    ridge = ridge[:h, :w]
    b = np.array([0.450, 0.355, 0.268]) + (0.05 * blot[:h, :w] + 0.02 * fine[:h, :w] + 0.9 * ridge)[..., None]
    put(BARK, b, 13 * ridge, np.full((h, w), 0.88))
    fibre = noise(1.6, 60) + 0.8 * noise(3.4, 110) + 0.5 * noise(1.1, 20)
    gap = np.clip(noise(2.2, 90) - 1.2, 0, 1)
    s = np.array([0.835, 0.700, 0.510]) + (0.050 * fibre)[..., None] * [0.9, 1.0, 1.1] - 0.42 * gap[..., None]
    put(SPLIT, s, 1.1 * fibre - 3 * gap, np.full_like(fibre, 0.86))
    # The bank's own silt, at the bank's own scale, soaked the way the engine soaks it.
    lump = 0.8 * noise(19) + 0.8 * noise(9) + 0.5 * noise(4.5)
    _, _, w, h = MUD
    j, i = np.indices((h, w)) / 4.1
    raw = texture_mips.pixels(landing / "silt_diff.png")[900:960, 700:780, :3]
    m = bilinear(raw, j, i) + (0.036 * lump + 0.006 * fine)[:h, :w, None]
    # `ground.json` wets linear colour. This is the same, in the map's coding.
    m = m.clip(0, 1) * (
        np.array(json.loads((landing / "ground.json").read_text())["wet_colour"]) * [0.86, 0.76, 0.67]
    ) ** (1 / 2.2)
    put(MUD, m, (3.4 * lump + 0.10 * fine)[:h, :w], (0.30 - 0.04 * lump)[:h, :w])
    np.save(out / "wood_relief.npy", high)
    pigment.maps(out, "wood", colour.clip(0.015, 0.97), high, rough.clip(0.16, 0.97))


def texels(box, u, v):
    x, y, w, h = box
    return np.stack(np.broadcast_arrays(x + 0.5 + u * (w - 1), y + 0.5 + v * (h - 1)), axis=-1) / SIZE


def ground(relief, uv):
    q = (uv * SIZE).astype(int).clip(0, SIZE - 1)
    return blur(relief, 2)[q[..., 1], q[..., 0]] * RELIEF


def tube(b, box, path, radius, sides, relief, v, tint=(1, 1, 1), gain=1.0, start=None, end=None):
    """A stem whose own maps push it in and out. `start` and `end` slide its outer rings."""
    path = np.asarray(path, float)
    a = np.linspace(0, TAU, sides + 1)[None, :]
    along = np.gradient(path, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    side = np.cross(along, [0.0, 0.0, 1.0] if abs(along[0, 2]) < 0.8 else [1.0, 0.0, 0.0])
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    up = np.cross(side, along)
    out = side[:, None] * np.cos(a)[..., None] + up[:, None] * np.sin(a)[..., None]
    uv = texels(box, a / TAU, np.asarray(v)[:, None])
    r = np.asarray(radius)
    r = (r[:, None] if r.ndim == 1 else r) + gain * ground(relief, uv)
    p = path[:, None] + out * r[..., None]
    if start is not None:
        p[0] += along[0] * start[:, None]
        p[1] += along[1] * start[:, None] * 0.35
    if end is not None:
        p[-1] += along[-1] * end[:, None]
    b.grid(p[:, ::-1], tint, uv[:, ::-1])
    return p, out, along


def stick(lod, relief, worn=False):
    b = Batch()
    rows, sides = ((66, 32), (30, 16), (15, 9))[lod]
    s = np.linspace(0, 1, rows)
    s = s - 0.035 * np.sin(TAU * s)
    x = -0.075 + LONG * s
    r = (
        np.interp(s, [0, 0.08, 0.3, 0.55, 0.66, 0.76, 0.86, 0.93, 0.975, 1], [77, 79, 78, 75, 73, 70, 60, 45, 27, 8])
        * 1e-4
    )
    r = r * (1 + 0.025 * np.sin(11 * s) + 0.02 * np.sin(23 * s + 1))
    if worn:
        tip = smooth(0.70, 1.0, s)
        x = x - 0.0115 * tip
        r = r * (1 - 0.10 * tip) + 0.0006 * tip
    path = np.column_stack([x, 0.0022 * np.sin(38 * x + 0.3), 2.0 * x * x - 0.0012 * np.sin(52 * x)])
    a = np.linspace(0, TAU, sides + 1)
    # It broke across a slant and left the grain standing.
    jag = 0.0040 * np.cos(a - 0.9) + 0.0016 * np.sin(5 * a) + 0.0011 * np.sin(9 * a + 2) + 0.0006 * np.sin(14 * a)
    p, out, along = tube(b, STICK, path, r - 0.0006, sides, relief, s, start=-jag - 0.002)
    face = [p[0]]
    rings = (0.86, 0.62, 0.34, 0.0) if lod == 0 else (0.6, 0.0)
    for i, q in enumerate(rings):
        lean = 0.0040 * q * np.cos(a - 0.9)
        rag = (0.0017 * np.sin(4 * a + 2.1 * i) + 0.0014 * np.sin(7 * a - 1.3 * i)) * (q > 0)
        depth = lean + rag + 0.0012 * math.sin(3.1 * i) + 0.0008
        face.append(path[0] + out[0] * (r[0] * q) - along[0] * depth[:, None])
    face = np.array(face)
    uv = texels(SPLIT, (a / TAU)[None, :], np.linspace(0.05, 0.40, len(face))[:, None])
    shade = np.linspace(1.0, 0.80, len(face))[:, None, None] * np.ones(3)
    b.grid(face, shade, uv)
    rng = np.random.default_rng(41)
    for _ in range((11, 5, 0)[lod]):
        g = rng.uniform(0, TAU)
        q = rng.uniform(0.35, 0.92)
        k = int(g / TAU * sides)
        root = path[0] + out[0, k] * r[0] * q - along[0] * (0.004 * q * math.cos(a[k] - 0.9) - 0.0015)
        splinter(
            b, root, -along[0] + rng.normal(0, 0.10, 3), rng.uniform(0.003, 0.0085), rng.uniform(0.0006, 0.0013), rng
        )
    for i, (at, g, long, wide, lift) in enumerate(FLAKES[: (5, 2, 0)[lod]]):
        flake(b, path, r, s, side_frame(path), at, g, long, wide, lift, i)
    return b


# Loose bark: where along, angle around, length, half width as an angle, lift at its free end.
FLAKES = (
    (0.25, 1.80, 0.019, 0.34, 0.0014),
    (0.44, 2.35, 0.023, 0.42, 0.0010),
    (0.35, 0.80, 0.016, 0.32, 0.0013),
    (0.53, 1.45, 0.012, 0.30, 0.0009),
    (0.15, 2.75, 0.014, 0.30, 0.0012),
)


def side_frame(path):
    along = np.gradient(path, axis=0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    side = np.cross(along, [0.0, 0.0, 1.0])
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    return side, np.cross(side, along)


def flake(b, path, r, s, frame, at, angle, long, wide, lift, seed):
    rng = np.random.default_rng(300 + seed)
    m, n = 6, 5
    f = np.linspace(0, 1, m)[:, None]
    q = np.linspace(-1, 1, n)[None, :]
    ragged = 0.12 + 0.88 * np.sin(np.pi * (0.03 + 0.72 * f)) ** 0.8 + rng.uniform(-0.12, 0.12, (m, 1)) * f
    g = angle + wide * q * ragged + 0.10 * (f - 0.5) + rng.uniform(-0.03, 0.03, (m, n))
    where = (
        at
        + (f - 0.5) * long / LONG
        + rng.uniform(-0.010, 0.010, (m, n)) * (f > 0.7)
        + 0.006 * np.sin(5 * q) * (f > 0.9)
    )
    base = np.stack([np.interp(where, s, path[:, i]) for i in range(3)], axis=-1)
    side = np.stack([np.interp(where, s, frame[0][:, i]) for i in range(3)], axis=-1)
    up = np.stack([np.interp(where, s, frame[1][:, i]) for i in range(3)], axis=-1)
    out = side * np.cos(g)[..., None] + up * np.sin(g)[..., None]
    # Its root is still part of the bark. Only the far end has let go.
    high = np.interp(where, s, r) - 0.0008 + 0.0017 * smooth(0, 0.45, f) + lift * f**2.2 + 0.0007 * abs(q) ** 2 * f
    top = base + out * high[..., None]
    low = base + out * (high - 0.0007)[..., None]
    uv = texels(BARK, 0.5 + 0.36 * q, 0.10 + 0.13 * seed % 0.5 + 0.34 * f)
    b.grid(top[:, ::-1], np.ones(3), uv[:, ::-1])
    b.grid(low, np.full(3, 0.55), uv)
    rim = np.vstack([top[:, 0], top[-1, 1:], top[-2::-1, -1]]), np.vstack([low[:, 0], low[-1, 1:], low[-2::-1, -1]])
    edge = np.stack(rim, axis=1)
    run = np.linspace(0, 1, len(edge))[:, None]
    b.grid(edge, np.array([0.62, 0.53, 0.43]), texels(SPLIT, np.array([[0.2, 0.24]]), 0.1 + 0.8 * run))


def splinter(b, root, way, long, wide, rng):
    way = way / np.linalg.norm(way)
    side = np.cross(way, [0.1, 0.3, 1.0])
    side /= np.linalg.norm(side)
    up = np.cross(way, side)
    a = np.linspace(0, TAU, 4)[None, :]
    t = np.array([0, 0.55, 1.0])[:, None]
    w = wide * np.array([1.0, 0.72, 0.10])[:, None]
    bend = rng.normal(0, 0.10) * long * t**2
    p = (
        root
        + (way * (long * t)[..., None])
        + side * (w * np.cos(a) + bend)[..., None]
        + up * (0.55 * w * np.sin(a))[..., None]
    )
    x = rng.uniform(0.1, 0.8)
    b.grid(p, np.ones(3), texels(SPLIT, x + 0.08 * a / TAU, 0.45 + 0.5 * t))


def collar(b, lod, seed, reach=0.030, hole=0.0055):
    """Wet clods heaved up by what was pushed in. Where they sink, the bank takes over."""
    rng = np.random.default_rng(int(seed))
    rings, sides = ((13, 34), (6, 18), (3, 8))[lod]
    a = np.linspace(0, TAU, sides + 1)[None, :]
    t = np.linspace(0, 1, rings)[:, None]
    r = hole * 0.6 + (reach - hole * 0.6) * t**1.1
    x, y = r * np.cos(a), r * np.sin(a)
    lean = rng.uniform(0, TAU)
    z = (
        0.0052
        * np.exp(
            -((np.hypot(x - 0.10 * reach * math.cos(lean), y - 0.10 * reach * math.sin(lean)) / (0.42 * reach)) ** 2)
        )
        - 0.0026
    )
    z = z + 0.0009 * np.sin(3 * a + seed) * (r / reach)
    # Most of it went one way. A few crumbs fell on the other side.
    for size in (0.40, 0.31, 0.27, 0.20, 0.17, 0.14, 0.12, 0.10):
        g = lean + rng.normal(0, 0.75 if size > 0.18 else 2.2)
        size = size * reach
        far = min(hole * 0.7 + size * rng.uniform(0.35, 1.0) + rng.uniform(0, 0.30) * reach, reach - 0.8 * size)
        dx, dy = x - far * math.cos(g), y - far * math.sin(g)
        turn = np.arctan2(dy, dx)
        edge = 1 + 0.16 * np.sin(2 * turn + g * 5) + 0.10 * np.sin(3 * turn + g * 9) + 0.05 * np.sin(5 * turn + g * 4)
        d = np.hypot(dx, dy) / (size * edge)
        dome = (0.44 * size + 0.0018) * (1 - d.clip(0, 1.8) ** 2.1) - 0.0012
        # A soft maximum, because wet clods run together.
        z = 0.5 * (z + dome + np.sqrt((z - dome) ** 2 + 0.0016**2))
    z = np.minimum(z, 0.0078) - 0.0030 * smooth(0.80, 1.0, t)
    deep = np.broadcast_to(0.50 + 0.50 * smooth(-0.002, 0.004, z), x.shape)
    uv = texels(MUD, 0.5 + 0.47 * x / reach, 0.5 + 0.47 * y / reach)
    b.grid(np.stack((x, y, z), axis=-1)[:, ::-1], (deep[..., None] * np.ones(3))[:, ::-1], uv[:, ::-1])


NODES = (0.385, 0.565, 0.70, 0.845)
FOOT = 0.045
TALL = 0.295


def scar_angle(i):
    return (1.0 + 2.6 * i) % TAU


def twig(lod, relief):
    b = Batch(weld=True)
    rows, sides = ((54, 13), (26, 8), (12, 6))[lod]
    t = np.linspace(0, 1, rows - 12 if lod < 2 else rows)
    if lod < 2:
        t = np.unique(np.r_[t, np.ravel([[n - 0.008, n, n + 0.010] for n in NODES])])
    path = np.column_stack(
        (
            0.0034 * np.sin(4.4 * t) + 0.0007 * np.interp(t, [0, *NODES, 1], [0, 1, -0.6, 0.8, -0.3, 0.4]),
            0.0022 * np.cos(4.1 * t + 1) + 0.0006 * np.interp(t, [0, *NODES, 1], [0, -1, 0.7, -0.5, 0.4, 0]),
            t * TALL - FOOT,
        )
    )
    r = 0.0053 - 0.0015 * t
    r = r * (1 + 0.030 * np.sin(17 * t + 1) + 0.020 * np.sin(41 * t))
    a = np.linspace(0, TAU, sides + 1)
    grid = np.repeat(r[:, None], sides + 1, axis=1)
    for i, n in enumerate(NODES):
        # The scar of a lost leaf stands out on one side of the ring.
        near = np.cos(a - scar_angle(i))[None, :].clip(0) ** 4
        grid = grid + (0.0021, 0.0013, 0.0017, 0.0010)[i] * near * np.exp(-(((t - n - 0.004) / 0.011) ** 2))[:, None]
    # The bark tore: high under the long splinter, ragged elsewhere.
    turn = np.linspace(0, TAU, sides + 1)
    torn = 0.0024 * np.cos(turn - 5.5) + 0.0011 * np.sin(3 * turn + 1) + 0.0008 * np.sin(5 * turn)
    p, out, along = tube(b, TWIG, path, grid, sides, relief, t * 0.995, end=torn)
    # Snapped off: pale wood, one long tongue and one short.
    a1 = np.linspace(0, TAU, sides + 1)
    top = path[-1]
    long = np.clip(np.cos(a1 - 5.5), 0, 1) ** 1.6
    rise = 0.0012 + 0.0125 * long + 0.0040 * np.clip(np.cos(a1 - 2.6), 0, 1) ** 4 + 0.0008 * np.sin(5 * a1)
    lip = p[-1]
    inner = top + out[-1] * (r[-1] * 0.86) + along[-1] * (0.0004 + 0.45 * rise)[:, None]
    tips = top + out[-1] * (r[-1] * (0.60 - 0.22 * long))[:, None] + along[-1] * rise[:, None]
    back = top + out[-1] * (r[-1] * 0.26) + along[-1] * (0.0004 + 0.40 * rise)[:, None]
    middle = np.repeat((top + along[-1] * 0.0002)[None], sides + 1, axis=0)
    face = np.array([lip, inner, tips, back, middle])
    uv = texels(SPLIT, (a1 / TAU)[None, :], np.array([0.05, 0.45, 0.60, 0.85, 0.95])[:, None])
    b.grid(face[:, ::-1], np.ones(3), uv[:, ::-1])
    if lod < 2:
        foot = Batch()
        collar(foot, lod, 11)
        shift = np.array([*path[int(np.argmin(abs(path[:, 2]))), :2], 0])
        merge(b, foot, shift)
    return b


def merge(b, other, shift):
    k = len(b.v)
    b.v.extend(np.asarray(other.v) + shift)
    b.uv.extend(other.uv)
    b.c.extend(other.c)
    b.f.extend((np.asarray(other.f) + k).tolist())


def planted(lod):
    """The leaf, and apart from it the mud that holds its stalk."""
    b = Batch(weld=True)
    rows, across = ((22, 9), (12, 5), (6, 3))[lod]
    t = np.linspace(0, 1, rows)[:, None]
    q = np.linspace(-1, 1, across)[None, :]
    half = 0.0245 * np.sin(np.pi * t.clip(0.004, 0.999) ** 0.82) ** 0.80 * (1 - 0.18 * t) + 0.0004
    mid = np.concatenate((0.004 + 0.050 * t**1.35, 0.010 * np.sin(2.6 * t), 0.036 + 0.090 * t - 0.012 * t**3), axis=1)
    wide = np.array([0.86, 0.22, -0.44])
    wide = wide / np.linalg.norm(wide)
    face = np.array([0.16, -0.97, -0.17])
    face = face / np.linalg.norm(face)
    p = mid[:, None] + (half * q)[..., None] * wide
    # Folded a little along the rib, waved at the edge, turned back at the tip.
    p = p + face * ((0.30 * half * (1 - abs(q) ** 1.5)) + 0.0011 * np.sin(17 * t + 2 * q) * abs(q))[..., None]
    b.grid(p, np.ones(3), texels(LEAF, 0.5 + 0.485 * q, t))
    stalk = np.array([[0, 0, -0.016], [0.0006, 0.0006, 0.004], [0.0016, 0.0008, 0.022], mid[0]])
    b.tube(stalk, [0.0017, 0.0015, 0.0012, 0.0009], [1, 1, 1], (7, 5, 3)[lod])
    k = 4 * ((7, 5, 3)[lod] + 1) + 2
    uv = np.array(b.uv[-k:])
    uv = (uv - uv.min(axis=0)) / np.ptp(uv, axis=0).clip(1e-9)
    b.uv[-k:] = texels(LEAF, 0.497 + 0.006 * uv[:, 0], 0.03 + 0.5 * uv[:, 1])
    foot = Batch()
    if lod < 2:
        collar(foot, lod, 23, 0.030, 0.0020)
    return b, foot
