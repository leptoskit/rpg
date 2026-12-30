"""Add a data texture to a finished Blender GLB without reimporting the rig."""

import argparse
import hashlib
import sys
from pathlib import Path

import bpy
import clip_proof
import numpy as np
from close_hair import read


def embed(doc, data, name, rgb, sampler):
    """Encode linear RGB in PNG row order. Blender's first row is the bottom."""
    h, w, _ = rgb.shape
    image = bpy.data.images.new(name, w, h, alpha=False, is_data=True)
    try:
        rgba = np.dstack((rgb[::-1], np.ones((h, w), dtype="f")))
        image.pixels.foreach_set(rgba.astype("f").ravel())
        image.file_format = "PNG"
        image.pack()
        png = image.packed_file.data
    finally:
        bpy.data.images.remove(image)
    view = len(doc["bufferViews"])
    doc["bufferViews"].append(
        {"buffer": 0, "byteOffset": len(data), "byteLength": len(png)}
    )
    data.extend(png)
    data.extend(bytes(-len(data) % 4))
    doc["images"].append({"bufferView": view, "mimeType": "image/png", "name": name})
    doc["textures"].append({"sampler": sampler, "source": len(doc["images"]) - 1})
    return len(doc["textures"]) - 1


def finish(edit):
    """Write copies to a separate directory, leaving the input release intact."""
    parser = argparse.ArgumentParser(description=edit.__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("actors", type=Path, nargs="+")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.output.mkdir(parents=True, exist_ok=True)
    for actor in args.actors:
        output = args.output / actor.name
        if output.exists():
            raise FileExistsError(output)
        _, doc, chunk = read(actor)
        if any(im["mimeType"] != "image/png" for im in doc["images"]):
            raise ValueError("Use the Blender export before GPU texture packing")
        data = bytearray(chunk[8:])
        edit(doc, data, actor)
        clip_proof.write(output, doc, data)
        parts = [p for m in doc["meshes"] for p in m["primitives"]]
        triangles = sum(doc["accessors"][p["indices"]]["count"] // 3 for p in parts)
        digest = hashlib.sha256(output.read_bytes()).hexdigest()
        print(output.name, triangles, "triangles", len(parts), "draws", digest)
