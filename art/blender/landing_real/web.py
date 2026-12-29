"""Ship the desktop mip chains from 1K down, keeping the mesh and tile maps."""

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gpu_textures
import sheets

# Both columns use level 1 and the same camera in glTF metres.
CAMERAS = {
    "feet": ([0.05, 1.27, -2.52], [0.49, -0.02, -3.60], 40),
    "hull": ([2.94, 0.14, -7.38], [4.08, -0.56, -8.29], 38),
    "post": ([-0.66, 1.37, -5.54], [-1.21, 1.67, -6.16], 40),
}


def embedded_pair(out, folder):
    """Keep full XYZ normals for benches that cannot reconstruct Z from BC5."""
    import numpy as np
    import OpenImageIO as oiio
    import texture_mips
    from place import package

    doc, data = gpu_textures.read(out / "landing_lod1.glb")
    roles = gpu_textures.image_roles(doc)
    replacements = {"1K": {}, "2K": {}}
    for i, image in enumerate(doc["images"]):
        name = image["name"]
        if name.startswith("landing_ground"):
            continue  # Both sets keep the original tile normals.
        view_index = image["bufferView"]
        view = doc["bufferViews"][view_index]
        if name in package.GROUND:
            source = out / (package.GROUND[name] + ".png")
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
