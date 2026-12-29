"""Ship the desktop mip chains from 1K down, keeping the mesh and tile maps."""

import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import footprint
import gpu_textures
import sheets

FORMATS = {141: "BC5_UNORM_BLOCK", 145: "BC7_UNORM_BLOCK", 146: "BC7_SRGB_BLOCK"}
# Both columns use level 1 and the same camera in glTF metres.
CAMERAS = {
    "feet": ([0.05, 1.27, -2.52], [0.49, -0.02, -3.60], 40),
    "hull": ([2.94, 0.14, -7.38], [4.08, -0.56, -8.29], 38),
    "post": ([-0.66, 1.37, -5.54], [-1.21, 1.67, -6.16], 40),
}


def blocks(data, level):
    start, size, raw = struct.unpack_from("<QQQ", data, 80 + 24 * level)
    if raw != size or start + size > len(data):
        raise ValueError("Expected an uncompressed KTX2 level")
    return data[start : start + size]


def downshift(source, target):
    data = source.read_bytes()
    fmt, _, w, h, depth, layers, faces, count, compression = struct.unpack_from("<9I", data, 12)
    if (w, h, depth, layers, faces, count, compression) != (2048, 2048, 0, 0, 1, 12, 0):
        raise ValueError(f"Expected a full 2048 mip chain in {source.name}")
    # Let KTX-Software write the new level index, alignment and format descriptor.
    # No decoding, resizing or second lossy encode.
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        files = []
        for level in range(1, count):
            path = Path(tmp) / f"{level}.raw"
            path.write_bytes(blocks(data, level))
            files.append(path)
        subprocess.run(
            [
                "ktx",
                "create",
                "--raw",
                "--format",
                FORMATS[fmt],
                "--width",
                "1024",
                "--height",
                "1024",
                "--levels",
                str(len(files)),
                *files,
                target,
            ],
            check=True,
            timeout=30,
        )
    subprocess.run(["ktx", "validate", target], check=True, timeout=30)
    result = target.read_bytes()
    if struct.unpack_from("<I", result, 12)[0] != fmt or any(
        blocks(result, i - 1) != blocks(data, i) for i in range(1, count)
    ):
        raise ValueError(f"Block or colour space mismatch in {target.name}")


def build(out):
    desktop, web = out / "shared", out / "web"
    web.mkdir(exist_ok=True)
    ground = json.loads((desktop / "ground.json").read_text())
    # Keep 2 cm samples. A 4 cm mask loses much of the water in a toe print.
    keep = {ground["mask"], *(tile["normal"] for tile in ground["tiles"])}
    for source in sorted(desktop.iterdir()):
        if source.name == "sizes.json" or source.suffix not in (".ktx2", ".json", ".glb", ".exr"):
            continue
        target = web / source.name
        if source.suffix == ".ktx2" and source.name not in keep:
            downshift(source, target)
        elif source.name == "look.json":
            look = json.loads(source.read_text())
            look["model"] = "landing_lod1.glb"
            target.write_text(json.dumps(look, indent=2) + "\n")
        else:
            shutil.copyfile(source, target)
    footprint.measure(web)


def embedded_pair(out, folder):
    """Keep full XYZ normals for benches that cannot reconstruct Z from BC5."""
    import numpy as np
    import OpenImageIO as oiio
    import shared
    import texture_mips

    doc, data = gpu_textures.read(out / "landing_lod1.glb")
    roles = gpu_textures.image_roles(doc)
    replacements = {"1K": {}, "2K": {}}
    for i, image in enumerate(doc["images"]):
        name = image["name"]
        if name.startswith("landing_ground"):
            continue  # Both sets keep the original tile normals.
        view_index = image["bufferView"]
        view = doc["bufferViews"][view_index]
        if name in shared.GROUND:
            source = out / (shared.GROUND[name] + ".png")
        else:
            source = folder / ("source.jpg" if image["mimeType"] == "image/jpeg" else "source.png")
            offset = view.get("byteOffset", 0)
            source.write_bytes(data[offset : offset + view["byteLength"]])
        image["mimeType"] = "image/png"
        chain = texture_mips.levels(texture_mips.pixels(source), *roles[i])
        for label, size in (("2K", 2048), ("1K", 1024)):
            rgba = next(chain)
            if rgba.shape[:2] != (size, size):
                raise ValueError(f"Expected {size} pixels on {name}")
            # These are opaque surfaces. Alpha on the clay stores height.
            rgb = oiio.ImageBuf(np.ascontiguousarray(rgba[:, :, :3]))
            dest = folder / "map.png"
            if not rgb.write(str(dest), oiio.UINT8):
                raise ValueError(rgb.geterror())
            replacements[label][view_index] = dest.read_bytes()
    for mat in doc["materials"]:
        if "ground" in mat.get("extras", {}):
            mat["pbrMetallicRoughness"]["metallicFactor"] = 0
    original = [view.copy() for view in doc["bufferViews"]]
    for label, images in replacements.items():
        packed = bytearray()
        for index, view in enumerate(original):
            offset = view.get("byteOffset", 0)
            chunk = images[index] if index in images else data[offset : offset + view["byteLength"]]
            packed.extend(bytes(-len(packed) % 4))
            doc["bufferViews"][index].update(byteOffset=len(packed), byteLength=len(chunk))
            packed.extend(chunk)
        doc["buffers"][0]["byteLength"] = len(packed)
        gpu_textures.write(folder / f"landing_{label}.glb", doc, bytes(packed))


def compare(out, bench):
    """Compare self-contained level 1 models before block compression."""
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        folder = Path(tmp)
        embedded_pair(out, folder)
        rows = []
        for camera, (eye, target, fov) in CAMERAS.items():
            pair = []
            for label in ("1K", "2K"):
                look = json.loads((out / "look.json").read_text())
                look["model"] = f"landing_{label}.glb"
                look["sky"]["file"] = "../cycles_sky.exr"
                look["terrain"] = "../ground.json"
                look["cameras"] = {camera: {"eye": eye, "target": target, "fov_degrees": fov}}
                (folder / "look.json").write_text(json.dumps(look, indent=2) + "\n")
                frame = out / f"engine_{camera}_{label.lower()}.png"
                subprocess.run(
                    [bench, "shot", folder, "--camera", camera, "--size", "1920x1080", "--plain", "--out", frame],
                    env={**os.environ, "RAYON_NUM_THREADS": "4"},
                    timeout=120,
                    check=True,
                )
                dest = folder / frame.name
                sheets.label(
                    frame, dest, f"ENGINE    /    {camera.upper()}    /    {label}    /    L1    /    PNG", 1920
                )
                pair.append(dest)
            row = folder / f"engine_{camera}.png"
            sheets.magick(*pair, "+append", row)
            rows.append(row)
        sheets.magick(*rows, "-append", out / "engine_web_sheet.png")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--bench", type=Path, required=True, help="Path to a release rpg-look binary")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else None)
    compare(args.out.resolve(), args.bench.resolve())
