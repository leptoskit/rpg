"""GLB I/O and packing for the plant library."""

import json
import struct
import subprocess
import sys
import tempfile
from pathlib import Path


def read(path):
    data = path.read_bytes()
    length = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20 : 20 + length]), data[28 + length :]


def write(path, doc, data):
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    data += b"\0" * (-len(data) % 4)
    path.write_bytes(
        struct.pack(
            "<4sIII4s", b"glTF", 2, 28 + len(header) + len(data), len(header), b"JSON"
        )
        + header
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )


def coverage_mips(source, folder, regions):
    """Box filter premultiplied colour. Restore alpha test area per atlas cell."""
    import bpy
    import numpy as np

    img = bpy.data.images.load(str(source))
    img.colorspace_settings.name = "Non-Color"
    img.alpha_mode = "CHANNEL_PACKED"
    n = img.size[0]
    pixels = np.empty(n * n * 4, dtype="f")
    img.pixels.foreach_get(pixels)
    pixels = pixels.reshape(n, n, 4)
    original = pixels[:, :, 3].copy()
    pixels[:, :, :3] **= 2.2
    pixels[:, :, :3] *= pixels[:, :, 3:4]
    paths = [source]
    while n > 1:
        n //= 2
        pixels = pixels.reshape(n, 2, n, 2, 4).mean((1, 3))
        saved = pixels.copy()
        saved[:, :, :3] /= np.maximum(saved[:, :, 3:4], 1e-6)
        saved[:, :, :3] **= 1 / 2.2
        # Solve at the cutoff. Breaking ties with a stable ordering also
        # handles cells of completely opaque texels against a clear background.
        for x, y, x1, y1 in regions if n >= 16 else [(0, 0, 1024, 1024)]:
            step = 1024 // n
            alpha = saved[y // step : y1 // step, x // step : x1 // step, 3]
            if not alpha.size:
                continue
            count = round(alpha.size * np.mean(original[y:y1, x:x1] > 0.5))
            flat = alpha.flatten()
            order = flat.argsort(kind="stable")
            cut = len(flat) - count
            if count:
                threshold = max(0.01, flat[order[cut]])
                flat *= 0.51 / threshold
                flat[order[cut:]] = np.maximum(flat[order[cut:]], 0.54)
            flat[order[:cut]] = np.minimum(flat[order[:cut]], 0.46)
            # At one block per level BC7 and ASTC can both collapse the
            # narrow band about the cutoff. Keep the nearest integer area.
            if n <= 4:
                flat = (flat > 0.5).astype("f")
            alpha[:] = flat.reshape(alpha.shape)
        level = bpy.data.images.new(f"mip{n}", n, n, alpha=True, is_data=True)
        level.alpha_mode = "CHANNEL_PACKED"
        level.pixels.foreach_set(np.clip(saved, 0, 1).ravel())
        level.file_format = "PNG"
        paths.append(folder / f"{source.stem}-{n}.png")
        level.filepath_raw = str(paths[-1])
        level.save()
        print(
            source.stem, n, round(float(np.mean(saved[:, :, 3] > 0.5)), 4), flush=True
        )
    return paths


def encode(out, temp, targets):
    from forest_bake import BROAD, CLOUD, FERN, FROND, LEAFLET, SPRAY

    cells = [
        CLOUD,
        FROND,
        LEAFLET,
        BROAD,
        FERN,
        SPRAY,
        (0, 0, 256, 256),
        (512, 0, 704, 192),
    ]
    for name in ["leaves", "bark_color", "bark_normal", "bark_orm", "distance"]:
        source = out / (name + ".png")
        if name in ("leaves", "distance"):
            regions = (
                cells
                if name == "leaves"
                else [
                    (x, y, x + 256, y + 512)
                    for x in range(0, 1024, 256)
                    for y in (0, 512)
                ]
            )
            levels = coverage_mips(source, temp, regions)
            flags = ["--levels", str(len(levels))]
        else:
            levels, flags = [source], ["--generate-mipmap", "--mipmap-wrap", "wrap"]
        basis = temp / "tmp.ktx2"
        subprocess.run(
            [
                "ktx",
                "create",
                "--format",
                "R8G8B8A8_UNORM",
                "--assign-tf",
                "linear",
                "--assign-primaries",
                "bt709",
                "--encode",
                "uastc",
                "--uastc-quality",
                "2",
                "--threads",
                "4",
                *flags,
                *levels,
                basis,
            ],
            check=True,
            timeout=120,
        )
        for target in targets:
            subprocess.run(
                [
                    "ktx",
                    "transcode",
                    "--target",
                    target,
                    basis,
                    out / target / (name + ".ktx2"),
                ],
                check=True,
                timeout=120,
            )


def replace_images(path, folder, dest):
    doc, data = read(path)
    views = doc["bufferViews"]
    images = {image["bufferView"]: image for image in doc["images"]}
    result = bytearray()
    for i, view in enumerate(views):
        start = view.get("byteOffset", 0)
        contents = data[start : start + view["byteLength"]]
        if i in images:
            item = images[i]
            item["mimeType"] = "image/ktx2"
            contents = (folder / (item["name"] + ".ktx2")).read_bytes()
        result.extend(b"\0" * (-len(result) % 16))
        view.update(byteOffset=len(result), byteLength=len(contents))
        result.extend(contents)
    for texture in doc["textures"]:
        texture["extensions"] = {
            "KHR_texture_basisu": {"source": texture.pop("source")}
        }
    for key in ("extensionsUsed", "extensionsRequired"):
        doc.setdefault(key, []).append("KHR_texture_basisu")
    doc["buffers"][0]["byteLength"] = len(result)
    write(dest, doc, result)


def preserve_masks(source, dest):
    # gltfpack 1.3 drops MASK on pre-encoded BC7/ASTC textures. Only
    # restore the material metadata. Meshopt offsets are BIN-relative.
    original, _ = read(source)
    masks = {m["name"] for m in original["materials"] if m.get("alphaMode") == "MASK"}
    packed, binary = read(dest)
    for mat in packed["materials"]:
        if mat["name"] in masks:
            mat["alphaMode"] = "MASK"
            masks.remove(mat["name"])
    assert not masks, source
    write(dest, packed, binary)
    assert read(dest)[1] == binary


def pack(out, targets):
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        for target in targets:
            (out / target).mkdir(exist_ok=True)
        encode(out, temp, targets)
        for path in sorted(out.glob("*.glb")):
            for target in targets:
                source = temp / "blocks.glb"
                dest = out / target / path.name
                replace_images(path, dest.parent, source)
                subprocess.run(
                    [
                        "npx",
                        "--offline",
                        "gltfpack@1.3.0",
                        "-i",
                        source,
                        "-o",
                        dest,
                        "-c",
                        "-kv",
                        "-vtf",
                        "-kn",
                        "-km",
                        "-vpf",
                        "-af",
                        "0",
                    ],
                    check=True,
                    timeout=60,
                )
                preserve_masks(path, dest)
                doc, _ = read(dest)
                for mesh in doc["meshes"]:
                    for prim in mesh["primitives"]:
                        assert {"TEXCOORD_1", "COLOR_0"} <= prim["attributes"].keys(), (
                            path
                        )
                print(dest.name, target, dest.stat().st_size, flush=True)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).parent))
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--target", action="append", choices=["bc7", "astc"])
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    pack(args.out.resolve(), args.target or ["bc7", "astc"])
