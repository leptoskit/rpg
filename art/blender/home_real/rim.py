"""Sample the same exported bank the player walks on, before removing its preview."""

import json

import gpu_textures
import numpy as np
import track
from survey import HEIGHT


def sample(source, out):
    doc, data = gpu_textures.read(source / "landing_lod0.glb")
    node = next(n for n in doc["nodes"] if n["name"] == "clay beyond home preview")
    attr = doc["meshes"][node["mesh"]]["primitives"][0]["attributes"]

    def column(key, width, dtype):
        a = doc["accessors"][attr[key]]
        v = doc["bufferViews"][a["bufferView"]]
        if "byteStride" in v or a["componentType"] != (5123 if dtype == "<u2" else 5126):
            raise ValueError(f"Unexpected bank format for {key}")
        return np.frombuffer(
            data, dtype, count=a["count"] * width, offset=v.get("byteOffset", 0) + a.get("byteOffset", 0)
        ).reshape(-1, width)

    x, z, south = column("POSITION", 3, "<f4").T
    east, north = track.village(np.column_stack([x, -south])).T
    index = np.flatnonzero(abs(east - track.CUT) < 1e-4)
    index = index[np.argsort(north[index])]
    far = np.flatnonzero(abs(east - 84) < 1e-4)
    far = far[np.argsort(north[far])]
    if len(far) != 2 or len(index) != 53 or not np.allclose(north[index], np.arange(104, 130.5, 0.5)):
        raise ValueError("Landing boundary changed")
    uv = column("TEXCOORD_0", 2, "<f4")[index]
    uv[:, 1] = 1 - uv[:, 1]
    rgb = column("COLOR_0", 4, "<u2")[index, :3] / 65535
    info = {"uv": uv.tolist(), "tint": rgb.tolist(), "east": (z[far] - HEIGHT).tolist()}
    (out / "rim.json").write_text(json.dumps(info, indent=2) + "\n")
    print("Shared rim", len(uv), "samples. East rise", info["east"])
