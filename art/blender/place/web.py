"""Ship the desktop mip chains from 1K down, keeping the mesh and tile maps."""

import json
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

from . import footprint

FORMATS = {141: "BC5_UNORM_BLOCK", 145: "BC7_UNORM_BLOCK", 146: "BC7_SRGB_BLOCK"}


def blocks(data, level):
    start, size, raw = struct.unpack_from("<QQQ", data, 80 + 24 * level)
    if raw != size or start + size > len(data):
        raise ValueError("Expected an uncompressed KTX2 level")
    return data[start : start + size]


def downshift(source, target, width=1024):
    data = source.read_bytes()
    fmt, _, w, h, depth, layers, faces, count, compression = struct.unpack_from("<9I", data, 12)
    if w not in (1024, 2048) or (h, depth, layers, faces, count, compression) != (w, 0, 0, 1, w.bit_length(), 0):
        raise ValueError(f"Expected a full square 1K or 2K mip chain in {source.name}")
    if width not in (1024, 512, 256) or width >= w:
        raise ValueError(f"Unsupported web texture width {width}")
    first = w.bit_length() - width.bit_length()
    # Let KTX-Software write the new level index, alignment and format descriptor.
    # No decoding, resizing or second lossy encode.
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        files = []
        for level in range(first, count):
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
                str(width),
                "--height",
                str(width),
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
        blocks(result, i - first) != blocks(data, i) for i in range(first, count)
    ):
        raise ValueError(f"Block or colour space mismatch in {target.name}")


def build(out, place, texture_count, *, full_size=(), widths=None):
    desktop, web = out / "shared", out / "web"
    web.mkdir(exist_ok=True)
    ground = json.loads((desktop / "ground.json").read_text())
    # Keep 2 cm samples. A 4 cm mask loses much of the water in a toe print.
    keep = {*full_size, ground["mask"], *(tile["normal"] for tile in ground["tiles"])}
    for source in sorted(desktop.iterdir()):
        if source.name == "sizes.json" or source.suffix not in (".ktx2", ".json", ".glb", ".exr"):
            continue
        target = web / source.name
        if source.suffix == ".ktx2" and source.name not in keep:
            with source.open("rb") as f:
                width = struct.unpack_from("<I", f.read(24), 20)[0]
            requested = (widths or {}).get(source.name, 1024)
            if width <= requested:
                shutil.copyfile(source, target)
            else:
                downshift(source, target, requested)
        elif source.name == "look.json":
            look = json.loads(source.read_text())
            look["model"] = f"{place}_lod1.glb"
            target.write_text(json.dumps(look, indent=2) + "\n")
        else:
            shutil.copyfile(source, target)
    footprint.measure(web, place, texture_count)
