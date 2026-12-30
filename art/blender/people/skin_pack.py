"""Add skin scattering to a sealed GPU release. Run in Blender with ktx on PATH.

blender -b -t 4 --python-exit-code 1 -P skin_pack.py -- SHIPPING PNG_L0 OUT --ear-x 0.080

PNG_L0 is the matching dressed GLB *before* gpu_textures.py. All levels
share its skin UV layout. ear-x is the distance from the midline to the
root of the ear in metres. No character names are special.
"""

import argparse
import hashlib
import math
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import OpenImageIO as oiio
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import gpu_textures
import texture_mips
from lap_shape import accessor

BASIS = "KHR_texture_basisu"
SCATTER = "KHR_materials_scatter"
VOLUME = "KHR_materials_volume"
TRANSMISSION = "KHR_materials_transmission"
SOLID = 0.03
SIZE = 1024
RAYS = 48


def skin(doc):
    """The shared exporter gives the face and body one named atlas."""
    matches = [m for m in doc["materials"] if m.get("name") == "Skin • atlas"]
    if len(matches) != 1 or "emissiveTexture" in matches[0]:
        raise ValueError("Expected one skin atlas with a free emissive slot")
    return matches[0]


def view(doc, data, index):
    v = doc["bufferViews"][index]
    start = v.get("byteOffset", 0)
    return memoryview(data)[start : start + v["byteLength"]]


def original(doc, data, slot, tmp):
    texture = doc["textures"][slot["index"]]
    image = doc["images"][texture["source"]]
    if image["mimeType"] != "image/png":
        raise ValueError("Supply the original PNG model, before compression")
    path = tmp / "source.png"
    path.write_bytes(view(doc, data, image["bufferView"]))
    return texture_mips.pixels(path)


def attenuation(rgba):
    """Convert the median non-black albedo into RGB mean free paths in metres."""
    rgb = rgba[..., :3].reshape(-1, 3)
    samples = rgb[rgb.sum(1) > 0.02]
    if not len(samples):
        raise ValueError("Empty skin colour atlas")
    a = texture_mips.from_srgb(np.median(samples, axis=0).astype(float))
    s = 4.09712 + 4.20863 * a - np.sqrt(9.59217 + 41.6808 * a + 17.7126 * a**2)
    path = np.array([1, 0.34, 0.19]) * 0.0013 * np.sqrt(3 * s**2)
    return float(path[0]), np.exp(-path[0] / path).tolist()


def bc5(level):
    """Two independent BC4 blocks per 4×4 tile. Avoid an intermediate lossy codec."""
    h, w = level.shape[:2]
    xy = np.pad(level[:, :, :2], ((0, -h % 4), (0, -w % 4), (0, 0)), mode="edge")
    tiles = xy.reshape(xy.shape[0] // 4, 4, -1, 4, 2).transpose(0, 2, 4, 1, 3)
    values = tiles.reshape(-1, 16).astype(np.uint16)
    hi, lo = values.max(1), values.min(1)
    span = np.maximum(hi - lo, 1)[:, None]
    # Palette order is high, low, then the six interpolants from high to low.
    steps = ((hi[:, None] - values) * 7 + span // 2) // span
    codes = np.array([0, 2, 3, 4, 5, 6, 7, 1], dtype=np.uint64)[steps]
    packed = np.bitwise_or.reduce(codes << (3 * np.arange(16, dtype=np.uint64)), axis=1)
    return ((packed << 16) | (lo << 8) | hi).astype("<u8").tobytes()


def normals(rgba, tmp):
    """Start each smaller LOD at the corresponding unit-vector mip."""
    h, w = rgba.shape[:2]
    if h != w or w & (w - 1):
        raise ValueError("Use a square power-of-two PNG normal")
    files = []
    for i, level in enumerate(texture_mips.levels(rgba, "normal")):
        path = tmp / f"xy{i}"
        path.write_bytes(bc5(level))
        files.append(path)
    return files


def normal_ktx(files, size, tmp):
    levels = files[-size.bit_length() :]
    if len(levels) != size.bit_length() or size & (size - 1):
        raise ValueError(
            "Expected a square power-of-two normal no bigger than its source"
        )
    out = tmp / "normal.ktx2"
    subprocess.run(
        [
            "ktx",
            "create",
            "--raw",
            "--format",
            "BC5_UNORM_BLOCK",
            "--width",
            str(size),
            "--height",
            str(size),
            "--levels",
            str(len(levels)),
            *levels,
            out,
        ],
        check=True,
        timeout=60,
    )
    subprocess.run(["ktx", "validate", out], check=True, timeout=30)
    return out.read_bytes()


def samples(uv):
    """Texel centres inside one triangle, with a one-texel seam margin."""
    p = uv * SIZE - 0.5
    edges = (p[1:] - p[0]).T
    if abs(np.linalg.det(edges)) < 1e-9:
        return
    x0, y0 = np.floor(p.min(0) - 1).astype(int)
    x1, y1 = np.ceil(p.max(0) + 1).astype(int)
    y, x = np.mgrid[y0 : y1 + 1, x0 : x1 + 1].reshape(2, -1)
    u, v = np.linalg.solve(edges, [x - p[0, 0], y - p[0, 1]])
    weights = np.stack((1 - u - v, u, v), axis=1)
    inside = weights.min(1) > -1.2 / max(abs(edges).max(), 1)
    # Start just inside this triangle even for gutter samples.
    weights = np.maximum(weights[inside], 0.02)
    yield from zip(
        y[inside] % SIZE, x[inside] % SIZE, weights / weights.sum(1, keepdims=True)
    )


def thickness(at, normal, flat, ear, phase, face, solids):
    """Equivalent diffuse slab. Count exits only where light can reach the back."""
    if flat.dot(normal) < 0:
        flat = -flat
    side = normal.orthogonal().normalized()
    up = normal.cross(side)
    # Ear cartilage has a longer scattering radius than the face (3.3 vs 1.3 mm).
    scale = 1 + (3.3 / 1.3 - 1) * ear
    reach = 0.0005 * scale
    light = 0
    for i in range(RAYS):
        # Cosine-weighted Fibonacci hemisphere, rotated independently at each texel.
        r = math.sqrt((i + 0.5) / RAYS)
        angle = phase + i * 2.399963
        d = (side * math.cos(angle) + up * math.sin(angle)) * r - normal * math.sqrt(
            1 - r * r
        )
        if d.dot(flat) > -0.02:
            d = d.reflect(flat)
        hit, _, _, distance = face.ray_cast(at + d * 0.0001, d, SOLID)
        if hit is not None and solids.ray_cast(hit + d * 0.0005, d, 0.3)[0] is None:
            light += math.exp(-(distance + 0.0001) / reach)
    if not light:
        return SOLID
    # 1.66 approximates the longer path under illumination from all directions.
    return min(SOLID, -math.log(light / RAYS) * reach / (1.66 * scale))


def ear_map(doc, data, ear_x):
    """Trace the dressed L0 in bind space, with +Y up and glTF's top-down UVs."""
    material = doc["materials"].index(skin(doc))
    base = skin(doc)["pbrMetallicRoughness"]["baseColorTexture"]
    transform = base.get("extensions", {}).get("KHR_texture_transform", {})
    if transform.get("texCoord", base.get("texCoord", 0)) != 0:
        raise ValueError("The skin atlas must use TEXCOORD_0")
    vertices, triangles = [], []
    points = eye_height = None
    for mesh in doc["meshes"]:
        for part in mesh["primitives"]:
            mat = doc["materials"][part["material"]]
            if mat.get("alphaMode", "OPAQUE") != "OPAQUE":
                continue  # A transparent hair card is not a solid blocker.
            attrs = part["attributes"]
            xyz = accessor(doc, data, attrs["POSITION"])
            tri = accessor(doc, data, part["indices"]).reshape(-1, 3).astype(int)
            triangles.extend((tri + len(vertices)).tolist())
            vertices.extend(xyz.tolist())
            if mesh["name"] == "Eye l":
                eye_height = float(xyz[:, 1].mean())
            if mesh["name"] == "Face" and part["material"] == material:
                points, faces = xyz.astype(float), tri
                normals = accessor(doc, data, attrs["NORMAL"])
                uv = accessor(doc, data, attrs["TEXCOORD_0"]).astype(float)
    if points is None or eye_height is None or not 0 < ear_x < abs(points[:, 0]).max():
        raise ValueError("Check the Face, Eye l and distance to the ear in metres")
    if transform:
        angle = transform.get("rotation", 0)
        c, s = math.cos(angle), math.sin(angle)
        uv = (uv * transform.get("scale", [1, 1])) @ [[c, s], [-s, c]]
        uv += transform.get("offset", [0, 0])
    solids = BVHTree.FromPolygons(vertices, triangles, all_triangles=True)
    face = BVHTree.FromPolygons(points.tolist(), faces.tolist(), all_triangles=True)
    dy = points[:, 1] - eye_height
    t = np.clip((abs(points[:, 0]) - ear_x + 0.004) / 0.008, 0, 1)
    ears = t * t * (3 - 2 * t) * (dy > -0.075) * (dy < 0.06)
    total = np.zeros((SIZE, SIZE))
    count = np.zeros_like(total)
    for ids in faces[ears[faces].max(1) > 0]:
        p, n, e = points[ids], normals[ids], ears[ids]
        flat = Vector(np.cross(p[1] - p[0], p[2] - p[0])).normalized()
        for y, x, w in samples(uv[ids]):
            ear = float(w @ e)
            phase = (int(x) * 7 + int(y) * 13) % 16 * math.tau / 16
            depth = thickness(
                Vector(w @ p),
                Vector(w @ n).normalized(),
                flat,
                ear,
                phase,
                face,
                solids,
            )
            total[y, x] += ear / depth + (1 - ear) / SOLID
            count[y, x] += 1
    # Average reciprocal depths where faces meet. Extend across the UV seam.
    for _ in range(3):
        bare = count == 0
        for a in (total, count):
            a[bare] = sum(np.roll(a, d, axis) for d in (-1, 1) for axis in (0, 1))[bare]
    depth = np.divide(count, total, out=np.full_like(total, SOLID), where=count > 0)
    if depth.min() >= SOLID:
        raise ValueError("No thin ear texels. Check the ear root in metres")
    noise = np.random.default_rng(1).random(depth.shape)
    return np.clip(np.floor(depth * (255 / SOLID) + noise), 1, 255).astype(np.uint8)


def pack_depth(depth, tmp, size):
    source = tmp / "depth.png"
    target = tmp / "depth.ktx2"
    image = oiio.ImageOutput.create(str(source))
    if not (
        image.open(str(source), oiio.ImageSpec(SIZE, SIZE, 1, oiio.UINT8))
        # OpenImageIO interprets a 2D array as column-major here.
        and image.write_image(depth[..., None])
        and image.close()
    ):
        raise ValueError(image.geterror())
    texture_mips.encode(source, target, "data", max_side=min(SIZE, size))
    return target.read_bytes()


def image_id(doc, slot):
    return doc["textures"][slot["index"]]["extensions"][BASIS]["source"]


def normal_view(doc):
    material = skin(doc)
    image = image_id(doc, material["normalTexture"])
    for m in doc["materials"]:
        if (
            m is not material
            and "normalTexture" in m
            and image_id(doc, m["normalTexture"]) == image
        ):
            raise ValueError("Skin needs a separate normal map")
    return doc["images"][image]["bufferView"]


def update(doc, data, normal, depth, optics):
    """Replace the old map, then append one linear thickness texture."""
    material = skin(doc)
    base = material["pbrMetallicRoughness"]["baseColorTexture"]
    ext = material.setdefault("extensions", {})
    if ext.keys() & {SCATTER, TRANSMISSION, VOLUME}:
        raise ValueError("Expected the original opaque skin")
    views = doc["bufferViews"]
    old = views[normal_view(doc)]
    start, length = old.get("byteOffset", 0), old["byteLength"]
    # KTX metadata can differ by a few bytes even at equal GPU block counts.
    end = start + length
    shift = (len(normal) - length + 15) // 16 * 16
    result = (
        bytearray(data[:start])
        + normal
        + bytes(length + shift - len(normal))
        + data[end:]
    )
    old["byteLength"] = len(normal)
    for v in views:
        if v.get("byteOffset", 0) >= end:
            v["byteOffset"] += shift
    result.extend(bytes(-len(result) % 16))
    slot = {**base, "index": len(doc["textures"])}
    sampler = doc["textures"][base["index"]].get("sampler")
    texture = {"extensions": {BASIS: {"source": len(doc["images"])}}}
    if sampler is not None:
        texture["sampler"] = sampler
    doc["textures"].append(texture)
    doc["images"].append(
        {"name": "Skin thickness", "mimeType": "image/ktx2", "bufferView": len(views)}
    )
    views.append({"buffer": 0, "byteOffset": len(result), "byteLength": len(depth)})
    result.extend(depth)
    doc["buffers"][0]["byteLength"] = len(result)
    distance, colour = optics
    ext[TRANSMISSION] = {"transmissionFactor": 0.64}
    ext[VOLUME] = {
        "thicknessFactor": SOLID,
        "thicknessTexture": slot,
        "attenuationDistance": distance,
        "attenuationColor": colour,
    }
    ext[SCATTER] = {"scatterStrengthFactor": 1.0, "multiscatterColorTexture": base}
    doc["extensionsUsed"] = sorted(
        set(doc["extensionsUsed"]) | {SCATTER, TRANSMISSION, VOLUME}
    )
    return result


def verify(source, output):
    """Compare the serialised files, including sparse morph views and colour images."""
    old, before = gpu_textures.read(source)
    new, after = gpu_textures.read(output)
    normal = normal_view(old)
    for key in (
        "meshes",
        "nodes",
        "skins",
        "accessors",
        "animations",
        "extensionsRequired",
    ):
        if old.get(key) != new.get(key):
            raise ValueError(f"{source.name}: changed {key}")
    for i in range(len(old["bufferViews"])):
        if i != normal and view(old, before, i) != view(new, after, i):
            raise ValueError(f"{source.name}: changed buffer view {i}")
    extra = 0
    for index, code in ((normal, 141), (len(old["bufferViews"]), 145)):
        raw = view(new, after, index)
        fmt, _, w, h, _, _, _, n, compression = struct.unpack_from("<9I", raw, 12)
        if (fmt, h, n, compression) != (code, w, w.bit_length(), 0):
            raise ValueError("Invalid skin format or incomplete mip chain")
        if code == 141:
            # BC5 replaces BC7 at 16 B/block. The engine also creates an
            # R8 roughness-spread chain starting at half resolution.
            extra += sum((w >> i) ** 2 for i in range(1, n))
        else:
            extra += sum(
                struct.unpack_from("<Q", raw, 88 + i * 24)[0] for i in range(n)
            )
    print(
        f"{source.name}: {normal=}, {len(old['bufferViews']) - 1} other views unchanged, "
        f"file +{output.stat().st_size - source.stat().st_size} B, GPU +{extra} B",
        flush=True,
    )


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def convert(source, twin, output, ear_x):
    if (
        output.exists()
        or output.is_symlink()
        or output.resolve().is_relative_to(source.resolve())
    ):
        raise FileExistsError("Use a fresh destination outside the sealed folder")
    files = {
        p.name: p for p in source.iterdir() if p.is_file() and p.name != "SHA256SUMS"
    }
    sealed = set()
    for line in (source / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split(maxsplit=1)
        if name not in files or digest(files[name]) != expected:
            raise ValueError(f"Source checksum mismatch: {name}")
        sealed.add(name)
    lods = sorted(source.glob("*_L[0-9].glb"))
    if (
        not lods
        or not lods[0].name.endswith("_L0.glb")
        or any(p.name not in sealed or p.stem[:-1] != lods[0].stem[:-1] for p in lods)
    ):
        raise ValueError("Expected sealed character LODs starting at L0")
    doc, data = gpu_textures.read(twin)
    shipped, packed = gpu_textures.read(lods[0])
    images = {im["bufferView"] for im in doc["images"]}
    if (
        doc["meshes"] != shipped["meshes"]
        or doc["accessors"] != shipped["accessors"]
        or [im.get("name") for im in doc["images"]]
        != [im.get("name") for im in shipped["images"]]
        or any(
            view(doc, data, i) != view(shipped, packed, i)
            for i in range(len(doc["bufferViews"]))
            if i not in images
        )
    ):
        raise ValueError("The PNG twin does not match shipping L0")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        tmp = Path(folder)
        stage = tmp / "release"
        stage.mkdir()
        base = skin(doc)["pbrMetallicRoughness"]["baseColorTexture"]
        optics = attenuation(original(doc, data, base, tmp))
        files_xy = normals(original(doc, data, skin(doc)["normalTexture"], tmp), tmp)
        depth = ear_map(doc, data, ear_x)
        print(
            f"Attenuation {optics}, {np.count_nonzero(depth < 255)} ear texels",
            flush=True,
        )
        cache = {}
        for path in lods:
            model, body = gpu_textures.read(path)
            raw = view(model, body, normal_view(model))
            fmt, _, w, h = struct.unpack_from("<4I", raw, 12)
            if fmt != 145 or w != h:
                raise ValueError("Expected a square BC7 skin normal")
            if w not in cache:
                cache[w] = normal_ktx(files_xy, w, tmp), pack_depth(depth, tmp, w)
            result = update(model, body, *cache[w], optics)
            dest = stage / path.name
            gpu_textures.write(dest, model, result)
            verify(path, dest)
        for name, path in files.items():
            if path not in lods and (path.suffix != ".log" or name in sealed):
                shutil.copyfile(path, stage / name)
                if digest(path) != digest(stage / name):
                    raise ValueError(f"Changed companion file {name}")
        sums = "".join(f"{digest(p)}  {p.name}\n" for p in sorted(stage.iterdir()))
        (stage / "SHA256SUMS").write_text(sums)
        stage.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shipping", type=Path)
    parser.add_argument("png_l0", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--ear-x", type=float, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    convert(args.shipping, args.png_l0, args.output, args.ear_x)
