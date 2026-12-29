"""Turns the PNG textures of a GLB into GPU blocks LeptosKit can upload as they are.

    python3 art/gpu_textures.py IN.glb OUT.glb [--target bc7|astc] [--quality 1]

LeptosKit reads KTX2 with plain BC7 or ASTC blocks, not the Basis Universal
kind that gltfpack and glTF-Transform write. BC7 suits desktop GPUs and ASTC
phones, so a web build needs one file of each. Needs `ktx` from KTX-Software.
Run it before gltfpack, which moves the buffers it compresses.

Colour is stored as UNORM on purpose. LeptosKit's shader turns sRGB into linear
itself, so an sRGB block format would be converted twice and come out too dark.
"""

import argparse
import json
import os
import struct
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

JSON_CHUNK, BINARY_CHUNK = 0x4E4F534A, 0x004E4942


def read(path):
    with open(path, "rb") as file:
        data = file.read()
    length = struct.unpack_from("<I", data, 12)[0]
    return json.loads(data[20 : 20 + length]), data[28 + length :]


def write(path, document, binary):
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    binary += b"\0" * (-len(binary) % 4)
    with open(path, "wb") as file:
        file.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(binary)))
        file.write(struct.pack("<II", len(text), JSON_CHUNK) + text)
        file.write(struct.pack("<II", len(binary), BINARY_CHUNK) + binary)


def encode(png, target, quality):
    with tempfile.TemporaryDirectory() as folder:
        source, basis, blocks = (os.path.join(folder, name) for name in ("in.png", "basis.ktx2", "out.ktx2"))
        with open(source, "wb") as file:
            file.write(png)
        subprocess.run(
            ["ktx", "create", "--format", "R8G8B8A8_UNORM", "--assign-tf", "linear", "--assign-primaries", "bt709"]
            + ["--generate-mipmap", "--mipmap-filter", "lanczos4"]
            + ["--encode", "uastc", "--uastc-quality", str(quality), source, basis],
            check=True,
        )
        subprocess.run(["ktx", "transcode", "--target", target, basis, blocks], check=True)
        with open(blocks, "rb") as file:
            return file.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--target", choices=("bc7", "astc"), default="bc7")
    parser.add_argument("--quality", type=int, default=1, help="UASTC effort, 0 to 4")
    options = parser.parse_args()

    document, binary = read(options.source)
    views, images = document["bufferViews"], document.get("images", [])
    chunks = [binary[v.get("byteOffset", 0) :][: v["byteLength"]] if not v.get("buffer") else None for v in views]

    def convert(index):
        view = images[index]["bufferView"]
        return view, encode(chunks[view], options.target, options.quality)

    with ThreadPoolExecutor(3) as pool:
        for view, blocks in pool.map(convert, range(len(images))):
            chunks[view] = blocks
    for image in images:
        image["mimeType"] = "image/ktx2"
    for texture in document.get("textures", []):
        texture["extensions"] = {"KHR_texture_basisu": {"source": texture.pop("source")}}
    for material in document.get("materials", []):
        if material.get("alphaMode", "OPAQUE") != "OPAQUE":
            # gltfpack cannot see alpha inside KTX2, and makes the material
            # opaque unless its colour factor is a little transparent as well.
            surface = material.setdefault("pbrMetallicRoughness", {})
            red, green, blue, alpha = surface.get("baseColorFactor", [1, 1, 1, 1])
            surface["baseColorFactor"] = [red, green, blue, min(alpha, 0.999)]
    for key in ("extensionsUsed", "extensionsRequired"):
        document[key] = sorted({*document.get(key, []), "KHR_texture_basisu"})

    packed = bytearray()
    for view, chunk in zip(views, chunks):
        if chunk is not None:
            # KTX2 levels are aligned to their 16-byte blocks.
            packed += b"\0" * (-len(packed) % 16)
            view["byteOffset"], view["byteLength"] = len(packed), len(chunk)
            packed += chunk
    document["buffers"][0]["byteLength"] = len(packed)
    write(options.output, document, bytes(packed))
    print(f"{options.output}: {os.path.getsize(options.output)} bytes")


if __name__ == "__main__":
    main()
