"""Turns the PNG textures of a GLB into GPU blocks LeptosKit can upload as they are.

    python3 art/gpu_textures.py IN.glb OUT.glb [--target bc7|astc] [--quality 1]

LeptosKit reads KTX2 with plain BC7 or ASTC blocks, not the Basis Universal
kind that gltfpack and glTF-Transform write. BC7 suits desktop GPUs and ASTC
phones, so a web build needs one file of each. Needs `ktx` from KTX-Software.
Run it before gltfpack, which moves the buffers it compresses.

Colour is tagged sRGB. Alpha, ARM and normals stay linear. Use --check to
verify the filters and the resulting KTX2 formats.
"""

import argparse
import importlib.util
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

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


def image_roles(document):
    """Match image indices to the filtering required by each material slot."""
    roles = {}
    textures = document.get("textures", [])
    for material in document.get("materials", []):
        pbr = material.get("pbrMetallicRoughness", {})
        cutoff = None
        if material.get("alphaMode") == "MASK":
            factor = pbr.get("baseColorFactor", [1] * 4)[3]
            cutoff = material.get("alphaCutoff", 0.5) / min(factor, 0.999) if factor else 2
        elif material.get("alphaMode") == "BLEND":
            cutoff = 0  # Premultiply to avoid dark fringes, without preserving coverage.
        for slot, role, threshold in (
            (pbr.get("baseColorTexture"), "colour", cutoff),
            (material.get("emissiveTexture"), "colour", None),
            (material.get("normalTexture"), "normal", None),
            (material.get("occlusionTexture"), "data", None),
            (pbr.get("metallicRoughnessTexture"), "data", None),
        ):
            if slot is None:
                continue
            index = textures[slot["index"]]["source"]
            known, clip = roles.setdefault(index, (role, threshold))
            if (known, clip) == (role, threshold):
                continue
            # A solid surface reads no alpha, so it may wear a sheet that another surface clips. The sheet is
            # packed for the clip, and a texel with no alpha has no colour then: the solid one keeps off those.
            if known == role == "colour" and None in (clip, threshold):
                roles[index] = role, threshold if clip is None else clip
                continue
            raise ValueError(f"Image {index} needs separate textures for different filters or cutoffs")
    return roles


def main():
    # Reuse the same image libraries as the model builder on a bare Python.
    args = sys.argv[sys.argv.index("--") + 1 :] if "bpy" in sys.modules else sys.argv[1:]
    if importlib.util.find_spec("OpenImageIO") is None or importlib.util.find_spec("numpy") is None:
        if "bpy" in sys.modules:
            raise RuntimeError("Blender must include OpenImageIO and NumPy to filter textures")
        blender = shutil.which("blender") or "/Applications/Blender.app/Contents/MacOS/Blender"
        subprocess.run(
            [blender, "-b", "--factory-startup", "-t", "4", "--python-exit-code", "1", "-P", __file__, "--", *args],
            check=True,
            timeout=1800,
        )
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import texture_mips

    if args == ["--check"]:
        texture_mips.check()
        return
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--target", choices=("bc7", "astc"), default="bc7")
    parser.add_argument("--quality", type=int, default=1, help="UASTC effort, 0 to 4")
    options = parser.parse_args(args)

    document, binary = read(options.source)
    views, images = document["bufferViews"], document.get("images", [])
    chunks = [binary[v.get("byteOffset", 0) :][: v["byteLength"]] if not v.get("buffer") else None for v in views]
    roles = image_roles(document)
    with tempfile.TemporaryDirectory() as tmp:
        for index, image in enumerate(images):
            view = image["bufferView"]
            role, cutoff = roles.get(index, ("data", None))
            source = Path(tmp) / ("in.jpg" if image["mimeType"] == "image/jpeg" else "in.png")
            source.write_bytes(chunks[view])
            dest = source.with_suffix(".ktx2")
            extras = image.get("extras", {})
            texture_mips.encode(
                source,
                dest,
                role,
                options.target,
                options.quality,
                cutoff,
                tiles=extras.get("alphaTiles"),
                max_side=extras.get("maxSide"),
            )
            chunks[view] = dest.read_bytes()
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
