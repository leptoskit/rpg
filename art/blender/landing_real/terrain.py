"""Bake unlit, dry ground data shared across levels. See docs/engine-steps.md."""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import layout
from bank import PRINTS, SHOAL_FILL, Bank, press, tile_name
from handover import BANK_RELIEF, BANK_SCAN, CLAY_TINT, GROUND_NORMAL_SCALE
from kit import smoothstep
from place.earth import LAYERS, png, repeat
from place.materials import CRUMB, SILT
from place.surface import GROUND_RESPONSE

ORIGIN = [-18, 5]
GROUND = {
    "mask": "landing_mask.ktx2",
    "origin_xz": ORIGIN,
    "size_m": 40,
    "layers": LAYERS,
    "normal_scale": GROUND_NORMAL_SCALE,
    **GROUND_RESPONSE,
}


def drain_creek(depth):
    """Clear positive water connected to the offshore corner, one horizontal run at a time."""
    height, width = depth.shape
    pending = [(height - 1, width - 1)]
    while pending:
        y, x = pending.pop()
        row = depth[y]
        if row[x] <= 0:
            continue
        left = np.flatnonzero(row[:x] <= 0)
        right = np.flatnonzero(row[x:] <= 0)
        start = left[-1] + 1 if left.size else 0
        end = x + right[0] if right.size else width
        row[start:end] = 0
        for neighbour in (y - 1, y + 1):
            if 0 <= neighbour < height:
                wet = depth[neighbour, start:end] > 0
                # One seed per connected run in the overlap. Diagonal corners stay separate.
                starts = np.flatnonzero(wet & ~np.r_[False, wet[:-1]])
                pending.extend((neighbour, start + i) for i in starts)


def shoal_pools(channels, q):
    """Integrate partial coverage. A small toe fits between two texel centres."""
    delta = (q[1] - q[0]) * np.arange(-2, 3) / 5
    for step in PRINTS[-2:]:
        px, py = step[:2]
        cols = np.flatnonzero(abs(ORIGIN[0] + q - px) < 0.2)
        rows = np.flatnonzero(abs(-ORIGIN[1] + q - py) < 0.2)
        x, y = np.meshgrid(ORIGIN[0] + q[cols, None] + delta, -ORIGIN[1] + q[rows, None] + delta)
        depth = press(x.ravel(), y.ravel(), layout.ground(x, y).ravel(), [step], soft_from=23)
        water = np.maximum(depth - SHOAL_FILL, 0).reshape(len(rows), 5, len(cols), 5)
        # Give the deepest portion of the pit more weight where a raised
        # ridge cuts through a pixel. Preserve the creek until flood fill.
        pool = np.sqrt((water**2).mean((1, 3)))
        alpha = channels[..., 3]
        region = np.ix_(rows, cols)
        alpha[region] = np.maximum(alpha[region], pool / 0.05)


def mask(out, bank):
    size = 2048
    channels = np.zeros((size, size, 4), np.float32)
    q = (np.arange(size) + 0.5) * 40 / size
    for start in range(0, size, 64):
        x, y = np.meshgrid(ORIGIN[0] + q, -ORIGIN[1] + q[start : start + 64])
        xy = np.column_stack((x.ravel(), y.ravel()))
        z, _, wet, mud, depth = bank.surface(xy)
        wear = np.maximum(layout.trodden(*xy.T), smoothstep(0.002, 0.014, depth))
        puddle = np.where(xy[:, 1] > 23, 0, np.maximum(depth - 0.007, 0) * smoothstep(0.006, 0.019, depth))
        pool = np.maximum(layout.WATER - z, puddle)
        channels[start : start + 64] = np.column_stack([wet, mud, wear, pool / 0.05]).reshape(64, size, 4)
    shoal_pools(channels, q)
    drain_creek(channels[..., 3])
    alpha = channels[..., 3]
    interior = alpha > 0
    blurred = alpha.copy()
    for _ in range(3):
        blurred = 0.5 * blurred + 0.25 * (np.roll(blurred, 1, 0) + np.roll(blurred, -1, 0))
        blurred = 0.5 * blurred + 0.25 * (np.roll(blurred, 1, 1) + np.roll(blurred, -1, 1))
    # Feather puddle edges into the surrounding mud so no texel stairstep shows at 1 m.
    channels[..., 3] = np.clip(np.where(interior, 0.35 * alpha + 0.65 * blurred, blurred * 0.85), 0, 1)
    png(out / "landing_mask.png", channels)
    print("Mask ranges", channels.min((0, 1)), channels.max((0, 1)), flush=True)


def normalize(v):
    return v / np.linalg.norm(v, axis=-1, keepdims=True).clip(1e-8)


def tile_normal(bank, x, y, size):
    # Surface derivatives in the local tangent frame of the sloped bed.
    # The extra samples give centred differences alongside the tile seams.
    step = 4 / size
    s = (np.arange(-1, size + 1) + 0.5) * step
    a, b = np.meshgrid(x + s, y + s)
    # Interpolate the low-frequency slope on a 64² lattice. Mud grains and
    # impressions are evaluated at every texel, down to 3.9 mm near the hands.
    g = np.linspace(-step, 4 + step, 65)
    i, j = np.meshgrid(x + g, y + g)
    z = layout.ground(i, j)

    def interpolate(field):
        rows = np.array([np.interp(s, g, r) for r in field])
        return np.array([np.interp(s, g, r) for r in rows.T]).T

    dzdy, dzdx = [interpolate(v) for v in np.gradient(z, g[1] - g[0])]
    base = interpolate(z)
    u, v = bank.coordinates(a, b)
    index = ((u % 1) * bank.dry.shape[1]).astype(int)
    row = ((v % 1) * bank.dry.shape[0]).astype(int)
    wet = smoothstep(layout.HIGH + 0.32, layout.HIGH, base)
    mud = smoothstep(0.05, -0.38, layout.shore(b) - a)
    grains = (1 - wet) * bank.dry[-1 - row, index] + wet * bank.damp[-1 - row, index]
    grains = grains * (1 - mud) + bank.wet[-1 - row, index] * mud
    depth = press(a.ravel(), b.ravel(), base.ravel(), PRINTS, soft_from=23).reshape(a.shape)
    fine = 0.006 * grains - depth
    dv, du = np.gradient(fine, step)
    up = np.ones_like(base)
    tangent = normalize(np.stack([up, up * 0, dzdx], -1))
    normal = normalize(np.stack([-dzdx, -dzdy, up], -1))
    bitangent = np.cross(normal, tangent)
    detail = normalize(np.stack([-dzdx - du, -dzdy - dv, up], -1))
    xyz = np.stack([(detail * v).sum(-1) for v in (tangent, bitangent, normal)], -1)
    return (0.5 + 0.5 * xyz)[-2:0:-1, 1:-1]


def bake(out):
    bank = Bank(out)
    repeat(out, mud_key=SILT, damp_key=CRUMB)
    mask(out, bank)
    folder = out / "terrain"
    folder.mkdir(exist_ok=True)
    tiles = []
    for i in range(8):
        for j in range(10):
            x, y = -18 + 4 * i, -5 + 4 * j
            near = any(x - 0.2 <= px < x + 4.2 and y - 0.2 <= py < y + 4.2 for px, py, *_ in PRINTS)
            size = 1024 if near or (x == -2 and y in (3, 7)) else 256
            if y in (-5, -1) and x in (-6, -2) and size == 256 or (x, y) == (2, -1):
                size = 512
            name = tile_name(i, j)
            file = folder / f"{name}_normal.png"
            png(file, tile_normal(bank, x, y, size))
            tiles.append({"node": name, "origin_xz": [x, -y], "size": size, "normal": str(file.relative_to(out))})
    meta = {
        **GROUND,
        "bank_scan": BANK_SCAN,
        "bank_relief": BANK_RELIEF,
        "clay_tint": CLAY_TINT,
        "width_m": 4,
        "tiles": tiles,
    }
    (out / "ground.json").write_text(json.dumps(meta, indent=2) + "\n")
    print("Baked", len(tiles), "tile normals", flush=True)


if __name__ == "__main__":
    bake(Path(sys.argv[sys.argv.index("--") + 1]))
