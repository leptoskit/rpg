"""Account for a single level with its actual dependencies, excluding QA images."""

import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gpu_textures


def texture_bytes(path):
    """Sum raw BC block payloads. Exclude the KTX2 level index and metadata."""
    with path.open("rb") as f:
        header = f.read(80)
        width, height = struct.unpack_from("<II", header, 20)
        count, compression = struct.unpack_from("<II", header, 40)
        if compression or count != max(width, height).bit_length():
            raise ValueError(f"Incomplete mip chain or compressed payload in {path.name}")
        total = 0
        for _ in range(count):
            offset, size, raw = struct.unpack("<QQQ", f.read(24))
            if (
                raw != size
                or size != ((width + 3) // 4) * ((height + 3) // 4) * 16
                or offset + size > path.stat().st_size
            ):
                raise ValueError(f"Invalid block count in {path.name}")
            total += size
            width, height = max(1, width // 2), max(1, height // 2)
        return total


def measure(folder, place, texture_count):
    from compression import zstd

    # One zstd stream per resource, as it would be served over HTTP. A
    # successful round trip matters more than the encoder's size estimate.
    sizes = {}

    def size(file):
        if file not in sizes:
            data = (folder / file).read_bytes()
            wire = zstd.compress(data, level=10)
            if zstd.decompress(wire) != data:
                raise ValueError(f"Failed zstd round trip for {file}")
            sizes[file] = {"disk": len(data), "zstd": len(wire)}
        return sizes[file]

    look = json.loads((folder / "look.json").read_text())
    ground = json.loads((folder / look["terrain"]).read_text())
    layers = {
        ground["mask"],
        *(f"{layer}_{r}.ktx2" for layer in ground["layers"] for r in ("colour", "normal", "surface")),
    }
    normals = {tile["normal"] for tile in ground["tiles"]}
    common = {"look.json", look["terrain"], look["sky"]["file"]}
    reports = []
    for level in range(4):
        file = f"{place}_lod{level}.glb"
        doc, _ = gpu_textures.read(folder / file)
        textures = {image["uri"] for image in doc["images"]}
        if not normals <= textures or len(textures) != texture_count:
            raise ValueError(f"Missing tile or prop textures on level {level}")
        groups = {
            "ground": layers,
            "tiles": normals,
            "props": textures - layers - normals,
            "scene": common,
            "geometry": {file},
        }
        parts = {
            key: {field: sum(size(f)[field] for f in files) for field in ("disk", "zstd")}
            for key, files in groups.items()
        }
        buffers = 0
        for mesh in doc["meshes"]:
            for p in mesh["primitives"]:
                # Static Vertex in leptoskit_3d is 48 bytes. Indices expand to u32.
                buffers += 48 * doc["accessors"][p["attributes"]["POSITION"]]["count"]
                buffers += 4 * doc["accessors"][p["indices"]]["count"]
        blocks = sum(texture_bytes(folder / f) for f in textures | layers)
        embedded = (folder.parent / file).read_bytes()
        transfer = zstd.compress(embedded, level=10)
        if zstd.decompress(transfer) != embedded:
            raise ValueError(f"Failed zstd round trip for embedded {file}")
        report = {
            "level": level,
            "embedded_glb": {"disk": len(embedded), "zstd": len(transfer)},
            "disk": sum(v["disk"] for v in parts.values()),
            "zstd": sum(v["zstd"] for v in parts.values()),
            "gpu_texture_blocks": blocks,
            "gpu_vertices_indices": buffers,
            "parts": parts,
        }
        print(json.dumps(report), flush=True)
        reports.append(report)
    result = {
        "units": "bytes",
        "transport": "independent zstd level 10 streams",
        "levels": reports,
        "all_levels_disk": sum(v["disk"] for v in sizes.values()),
        "resources": dict(sorted(sizes.items())),
    }
    (folder / "sizes.json").write_text(json.dumps(result, indent=2) + "\n")
