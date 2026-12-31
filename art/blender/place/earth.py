"""Shared surface layers, footprint relief and seamless tile normals."""

import struct
import zlib

import numpy as np
import OpenImageIO as oiio
from kit import noise, smoothstep
from texture_mips import from_srgb, to_srgb

from . import materials
from .geometry import mesh, unit

LAYERS = ["dry_clay", "damp_clay", "wet_silt"]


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


def repeat(out, *, mud_key=materials.MUD, damp_key=None):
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
        mud = source(mud_key, kind)
        if kind == "diff":
            # Return the damp scan to a dry reference before engine wetting.
            mud *= np.array([1.26, 1.22, 1.18]) ** 2.2
            clay = np.dstack([clay, source(materials.CLAY, "disp")[:, :, 0]])
            mud = np.dstack([mud, source(mud_key, "disp")[:, :, 0]])
        for i, weight in enumerate([0, 0.42, 1]):
            if i == 1 and damp_key:
                data = source(damp_key, kind)
                if kind == "diff":
                    data = np.dstack([data, source(damp_key, "disp")[:, :, 0]])
            else:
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


def press(x, y, z, prints, *, soft_from=None):
    depth = np.zeros_like(x)
    for px, py, a, side, scale, force in prints:
        soft = soft_from is not None and py >= soft_from
        mask = (abs(x - px) < 0.19) & (abs(y - py) < 0.19)
        u, v = (
            np.column_stack([x[mask] - px, y[mask] - py]) @ np.array([unit(a)[:2], unit(a + np.pi / 2)[:2]]).T / scale
        ).T
        v *= side

        # Heel, outside arch, forefoot and a fan of toes, big toe inboard.
        def ellipse(cx, cy, rx, ry, u=u, v=v):
            return np.hypot((u - cx) / rx, (v - cy) / ry)

        d = np.minimum.reduce(
            [
                ellipse(-0.069, 0.004, 0.044, 0.036) if soft else ellipse(-0.069, 0.004, 0.049, 0.033),
                ellipse(-0.011, 0.008, 0.069, 0.029) if soft else ellipse(-0.011, 0.019, 0.059, 0.016),
                ellipse(0.033, 0, 0.044, 0.044),
            ]
        )
        if soft:
            # The second toe leads. The last two curl back around the outer ball.
            for along, across, radius in [(94, -36, 16), (98, -7, 11), (94, 16, 10), (85, 36, 9), (72, 52, 8)]:
                d = np.minimum(d, ellipse(along / 1000, across / 1000, radius * 0.00116, radius / 1000))
        else:
            for i in range(5):
                r = 0.0117 - i * 0.00151
                d = np.minimum(d, ellipse(0.099 - 0.00125 * i * i, -0.037 + 0.022 * i, r * 1.08, r * 0.93))
        broken = np.sin(219 * u + 31 * v) * np.cos(411 * v - 36 * u)
        d += 0.079 * broken + 0.041 * np.sin(298 * v)
        # The return wash takes the seaward lip. Pieces survive on the
        # landward side where the foot has forced up drier clay.
        p = np.column_stack([x[mask], y[mask], z[mask]])
        squeeze = noise(p, 16, 926) + 0.16 * noise(p, 53, 927)
        rim = smoothstep(-0.46, 0.27, squeeze + 0.34 * np.tanh(33 * v))
        # A wider, lower ridge passes behind the ball of the foot. Only
        # occasional grains hold together at the outer ends of the toes.
        lip = np.exp(-(((d - 1.20 - 0.064 * squeeze) / (0.39 + 0.13 * squeeze)) ** 2))
        rim *= (0.42 + 0.58 * smoothstep(-0.089, 0.048, u)) * smoothstep(0.101, 0.072, u)
        if soft:
            rim = (rim + 0.59 + 0.19 * squeeze) * (1 - 0.68 * smoothstep(0.054, 0.077, u))
            # A rolling step presses the ball and heel deeper. The outer
            # toes leave shallower pits with a narrow ridge between them.
            force = force * (1.73 - (0.34 + 3.1 * v) * smoothstep(0.063, 0.086, u))
        elif py > 23:
            rim *= smoothstep(0.012, -0.031, x[mask] - px + 0.22 * (y[mask] - py))
        depth[mask] += force * (
            (0.010 + 0.005 * smoothstep(-0.015, -0.065, u)) * smoothstep(1.08, 0.56, d)
            - rim * (0.0042 + 0.00072 * broken) * lip
        )
    return depth


def tiles_mesh(points, faces, uv, tint, wetness, mat, tile_name, origin, shape):
    xy = points[:, :2]
    vectors = points[faces]
    face_normals = np.cross(vectors[:, 1] - vectors[:, 0], vectors[:, 2] - vectors[:, 0])
    normals = np.zeros_like(points)
    for indices in faces.T:
        np.add.at(normals, indices, face_normals)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True).clip(1e-12)
    tiles = ((vectors[:, :, :2].mean(axis=1) - origin) // 4).astype(int)
    for i in range(shape[0]):
        for j in range(shape[1]):
            tris = faces[(tiles[:, 0] == i) & (tiles[:, 1] == j)]
            if not len(tris):
                # Water or a neighbouring place has the whole tile.
                continue
            ids, local = np.unique(tris, return_inverse=True)
            obj = mesh(tile_name(i, j), mat, points[ids], local.reshape(-1, 3), uv[ids], tint[ids], wetness[ids])
            local_uv = (xy[ids] - [origin[0] + 4 * i, origin[1] + 4 * j]) / 4
            tile = obj.data.uv_layers.new(name="tile")
            tile.data.foreach_set("uv", local_uv[local.ravel()].astype(np.float32).ravel())
            obj.data.uv_layers.active_index = 0
            obj.data.normals_split_custom_set_from_vertices(normals[ids].tolist())
    return normals
