"""The spring outlet. Local Z is measured from still water."""

import json
from pathlib import Path

import numpy as np
import pigment
import texture_mips
from place import sources
from place.geometry import Batch

# x, y, half-width, half-length, height, yaw. Offset the third hop away from the bank.
STEPS = (
    (0, 0, 0.327, 0.237, 0.135, 0.33),
    (-0.07, 1.09, 0.271, 0.214, 0.103, -0.28),
    (0.104, 2.156, 0.302, 0.226, 0.123, -0.17),
    (0.157, 3.238, 0.267, 0.206, 0.096, 0.63),
)
# Multipliers on linear base colour and perceptual roughness.
WATER = {"dry": (1, 1), "wet": (0.64, 0.52), "soaked": (0.46, 0.23)}


def scan(cache):
    record = json.loads(sources.MANIFEST.with_name("shore-scans.json").read_text())
    channels = []
    for entry in sources.reviewed(record):
        name = Path(entry["url"])
        file = cache / "scans" / name.stem / name.name
        sources.fetch(file, entry)
        channels.append(texture_mips.pixels(file)[::-1])
    return channels[0][:, :, :3], channels[1][:, :, 0]


def stone_maps(out, colour, displacement):
    n = 1024

    def reduce(a):
        return a.reshape(n, 2, n, 2, *a.shape[2:]).mean(axis=(1, 3))

    base = reduce(colour)
    noise = pigment.variation((n, n), 893)
    pores = noise(1.7)
    chips = noise(8) + 0.47 * pores
    earth = (base.mean(axis=2) * 0.84 + 0.075 + 0.057 * pores + 0.031 * chips)[:, :, None]
    base = 0.4 * base + 0.6 * earth * [1, 0.97, 0.93]
    relief = 17 * reduce(displacement) + 0.22 * pores + 0.43 * chips
    roughness = 0.78 + 0.043 * chips
    # Each quadrant holds a top and its folded-down rim. The last few cm
    # are permanently dark and slick, even when the centre dries.
    y, x = np.indices((n, n)) % (n // 2)
    radius = np.hypot(x - 256, y - 256) / 256
    wet = np.clip((radius - 0.56 + chips * 0.014) * 14, 0, 1)
    base *= 1 - 0.62 * wet[:, :, None]
    pigment.maps(out, "schist", base, relief, (roughness - 0.58 * wet).clip(0.12, 0.95))


def rocks(level, displacement):
    b = Batch(weld=True)
    sides = (42, 24, 14)[level]
    for i, (x, y, w, d, h, yaw) in enumerate(STEPS):
        a = np.linspace(0, 2 * np.pi, sides + 1)[None, :]
        v = np.linspace(0, 1, (12, 8, 5)[level])[:, None]
        # From the foot of the rock inward to the centre.
        r = np.interp(v, [0, 0.22, 0.39, 0.48, 0.61, 1], [0.91, 1.01, 0.98, 0.907, 0.74, 0])
        z = np.interp(v, [0, 0.24, 0.39, 0.5, 0.59, 1], [-0.14, 0, h * 0.69, h * 0.92, h * 0.974, h])
        rim = 1 + 0.07 * np.cos(3 * a + i * 4) + 0.039 * np.sin(5 * a - i) + 0.045 * np.cos(2 * a + 0.3 * i)

        def axis(q):
            return np.sign(q) * abs(q) ** 0.77

        u = r * w * rim * axis(np.cos(a))
        t = r * d * rim * axis(np.sin(a))
        radius = 0.243 * (1 - v)
        uv = np.stack((0.25 + 0.5 * (i % 2) + radius * np.cos(a), 0.25 + 0.5 * (i // 2) + radius * np.sin(a)), axis=2)
        # Use the scan at the same texel as the pigment. Smooth the middle
        # where repeated landings have worn down the high points.
        col, row = (uv * len(displacement)).astype(int).transpose(2, 0, 1)
        pits = displacement[row, col] - 0.5
        dx = np.cos(yaw) * u - np.sin(yaw) * t
        dy = np.sin(yaw) * u + np.cos(yaw) * t
        z = z + pits * (0.014 + 0.081 * r**5) + 0.004 * np.sin(35 * dx + 21 * dy)
        p = np.stack((x + dx, y + dy, z), axis=2)
        # Waterline wet band darkens the soaked lower sides; keep moss as a
        # broken dark olive band just above the wet line on shaded sides only.
        waterline = np.clip((0.058 - z + pits * 0.018) * 18, 0, 1)
        moss_edge = np.clip((0.47 - v + pits * 0.07) * 9, 0, 1)
        moss_break = np.clip(0.86 + 0.58 * np.sin(9 * a + i * 2.1) + 0.28 * np.cos(15 * a) + 2.4 * pits, 0, 1)
        moss = (
            np.clip((-0.80 * dx - dy) * 7.5, 0, 1)
            * moss_edge
            * np.clip((z + 0.008) * 28, 0, 1)
            * moss_break
        )
        wet_tint = 1 - 0.44 * waterline[:, :, None]
        moss_tint = 1 - moss[:, :, None] * [0.71, 0.40, 0.85]
        b.grid(p, wet_tint * moss_tint * [1, 0.98, 0.96], uv)
        # Individual cushions interrupt the shaded rim, below the foothold.
        rng = np.random.default_rng(70 + i)
        for j in range((130, 46, 12)[level]):
            row = rng.integers(1, max(2, int(len(v) * 0.45)))
            col = rng.integers(0, sides)
            if moss[row, col] < 0.34:
                continue
            centre = p[row, col] * 0.62 + p[row, col + 1] * 0.38
            angle = np.linspace(0, 2 * np.pi, 6)[None, :]
            size = rng.uniform(0.006, 0.021)
            widths = np.array([0.77, 1, 0.57, 0])[:, None] * size
            height = np.array([-0.86, 0, 0.56, 0.72])[:, None] * size
            tuft = np.stack(np.broadcast_arrays(widths * np.cos(angle), widths * np.sin(angle), height), axis=2)
            b.grid(centre + tuft, [0.24, 0.36, 0.065], uv[row, col] + tuft[:, :, :2])
    return b
