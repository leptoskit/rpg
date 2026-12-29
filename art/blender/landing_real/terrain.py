"""Bake unlit, dry ground data shared across levels. See docs/engine-steps.md."""

import json
import struct
import sys
import zlib
from pathlib import Path

import numpy as np
import OpenImageIO as oiio

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import layout
import materials
from bank import PRINTS, Bank, press, tile_name
from handover import GROUND_RESPONSE
from kit import smoothstep
from texture_mips import from_srgb, to_srgb

LAYERS = ["dry_clay", "damp_clay", "wet_silt"]
ORIGIN = [-18, 5]
GROUND = {"mask": "landing_mask.ktx2", "origin_xz": ORIGIN, "size_m": 40, "layers": LAYERS, **GROUND_RESPONSE}


def png(file, values):
    """Raw data PNG. Alpha carries independent heights, even where it is zero."""
    data = np.rint(values.clip(0, 1) * 255).astype("uint8")
    rows, columns, channels = data.shape

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    header = struct.pack(">IIBBBBB", columns, rows, 8, {3: 2, 4: 6}[channels], 0, 0, 0)
    scanlines = np.pad(data.reshape(rows, -1), ((0, 0), (1, 0))).tobytes()
    file.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(scanlines, 2))
        + chunk(b"IEND", b"")
    )


def repeat(out):
    def source(key, kind):
        image = oiio.ImageBuf(str(materials.path(out, key, kind)))
        v = image.get_pixels(oiio.FLOAT)[:, :, :3]
        if kind == "diff":
            v = from_srgb(v)
        if kind == "arm":
            # Mix the scan once, before downsampling. The 4K glTF fallback
            # and every tiled layer then store the same dry roughness in G.
            v[..., 1] = (1 - materials.DRY_MIX) * v[..., 1] + materials.DRY_MIX * materials.DRY_TARGET
            if key == materials.CLAY:
                v[..., 2] = 0  # Clay is a dielectric in the fallback.
                png(out / "dry_clay_arm.png", v)
        return v.reshape(2048, 2, 2048, 2, -1).mean(axis=(1, 3))

    for kind, suffix in [("diff", "colour"), ("nor_gl", "normal"), ("arm", "surface")]:
        clay = source(materials.CLAY, kind)
        mud = source(materials.MUD, kind)
        if kind == "diff":
            # Return the damp scan to a dry reference before engine wetting.
            mud *= np.array([1.26, 1.22, 1.18]) ** 2.2
            clay = np.dstack([clay, source(materials.CLAY, "disp")[:, :, 0]])
            mud = np.dstack([mud, source(materials.MUD, "disp")[:, :, 0]])
        for i, weight in enumerate([0, 0.42, 1]):
            data = clay * (1 - weight) + mud * weight
            if kind == "diff":
                rgb = data[..., :3]
                rgb[:] = to_srgb(rgb)
            if kind == "nor_gl":
                normal = data * 2 - 1
                normal /= np.linalg.norm(normal, axis=2, keepdims=True).clip(1e-6)
                data = 0.5 + 0.5 * normal
            if kind == "arm":
                data[:, :, 2] = [0.73, 0.56, 0.34][i]
            png(out / f"{LAYERS[i]}_{suffix}.png", data)
    print("Three 2048 dry reference layers", flush=True)


def mask(out, bank):
    size = 2048
    channels = np.zeros((size, size, 4), np.float32)
    q = (np.arange(size) + 0.5) * 40 / size
    for start in range(0, size, 64):
        x, y = np.meshgrid(ORIGIN[0] + q, -ORIGIN[1] + q[start : start + 64])
        xy = np.column_stack((x.ravel(), y.ravel()))
        z, _, wet, mud, depth = bank.surface(xy)
        wear = np.maximum(layout.trodden(*xy.T), smoothstep(0.002, 0.014, depth))
        pool = np.maximum(layout.WATER - z, depth - 0.007)
        channels[start : start + 64] = np.column_stack([wet, mud, wear, pool / 0.05]).reshape(64, size, 4)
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
    index = ((a / 2.0 % 1) * bank.dry.shape[1]).astype(int)
    row = ((b / 2.0 % 1) * bank.dry.shape[0]).astype(int)
    mud = smoothstep(-0.06, -0.39, base)
    grains = (1 - mud) * bank.dry[-1 - row, index] + mud * bank.wet[-1 - row, index]
    depth = press(a.ravel(), b.ravel(), base.ravel()).reshape(a.shape)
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
    repeat(out)
    mask(out, bank)
    folder = out / "terrain"
    folder.mkdir(exist_ok=True)
    tiles = []
    for i in range(8):
        for j in range(10):
            x, y = -18 + 4 * i, -5 + 4 * j
            near = any(x - 0.2 <= px < x + 4.2 and y - 0.2 <= py < y + 4.2 for px, py, *_ in PRINTS)
            size = 1024 if near or (x == -2 and y in (3, 7)) else 256
            name = tile_name(i, j)
            file = folder / f"{name}_normal.png"
            png(file, tile_normal(bank, x, y, size))
            tiles.append({"node": name, "origin_xz": [x, -y], "size": size, "normal": str(file.relative_to(out))})
    meta = {**GROUND, "width_m": 4, "tiles": tiles}
    (out / "ground.json").write_text(json.dumps(meta, indent=2) + "\n")
    print("Baked", len(tiles), "tile normals", flush=True)


if __name__ == "__main__":
    bake(Path(sys.argv[sys.argv.index("--") + 1]))
