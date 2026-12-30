"""Move linear vertex gain into albedo before glTF quantises COLOR_0."""

import hashlib
import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np


def check(rgba, name):
    if not np.isfinite(rgba).all() or rgba.min() < 0 or rgba.max() > 1:
        raise ValueError(f"{name}: vertex colours must be finite and in [0, 1]")


def lift(rgb, gain):
    """Limit the whole texel at once. Independent clipping would change its hue."""
    peak = rgb.max(axis=-1, keepdims=True) * gain
    return rgb * (gain / np.maximum(1, peak)), int(np.count_nonzero(peak > 1))


@contextmanager
def normalise(meshes):
    """Each instanced mesh is visited once. Cycles keeps the original float colours."""
    buffers = {}
    peaks = {}
    for mesh in meshes:
        attr = mesh.color_attributes["tint"]
        rgba = np.empty((len(attr.data), 4), np.float32)
        attr.data.foreach_get("color", rgba.ravel())
        buffers[mesh] = rgba
        # All material slots on one mesh share the same vertex buffer.
        peak = float(rgba[:, :3].max())
        for mat in mesh.materials:
            peaks[mat.name] = max(peaks.get(mat.name, 1), peak)
    try:
        for mesh, rgba in buffers.items():
            gain = peaks[mesh.materials[0].name]
            if any(peaks[mat.name] != gain for mat in mesh.materials):
                raise ValueError(f"{mesh.name}: material slots need different tint gains")
            scaled = rgba.copy()
            scaled[:, :3] /= gain
            check(scaled, mesh.name)
            if gain > 1:
                mesh.color_attributes["tint"].data.foreach_set("color", scaled.ravel())
        yield peaks
    finally:
        for mesh, rgba in buffers.items():
            if peaks[mesh.materials[0].name] > 1:
                mesh.color_attributes["tint"].data.foreach_set("color", rgba.ravel())


def amplify(source, target, gain):
    import OpenImageIO as oiio
    import texture_mips

    data = texture_mips.pixels(source)
    clipped = 0
    for strip in np.array_split(data, 16):
        rgb, count = lift(texture_mips.from_srgb(strip[..., :3]), gain)
        clipped += count
        strip[..., :3] = texture_mips.to_srgb(rgb)
    height, width = data.shape[:2]
    # Keep the mask unassociated. Leave colour underneath it intact.
    channels = 3 if np.all(data[..., 3] == 1) else 4
    image = oiio.ImageOutput.create(str(target))
    spec = oiio.ImageSpec(width, height, channels, oiio.UINT8)
    spec.attribute("oiio:UnassociatedAlpha", 1)
    pixels = np.rint(data[..., :channels] * 255).astype(np.uint8)
    if not image.open(str(target), spec) or not image.write_image(pixels) or not image.close():
        raise ValueError(f"Cannot write {target.name}: {oiio.geterror()}")
    return clipped, height * width


def apply(doc, binary, peaks, path, separate):
    """Share one boosted texture. Each material recovers its own peak with a scalar factor."""
    import tempfile

    source_types = {image["name"]: image["mimeType"] for image in doc["images"]}
    groups = {}
    report = {}
    for mat in doc["materials"]:
        name = mat["name"]
        pbr = mat.get("pbrMetallicRoughness", {})
        gain = peaks[name]
        rgb = pbr.get("baseColorFactor", [1, 1, 1, 1])
        base = pbr.get("baseColorTexture")
        if base is None:
            if gain > 1:
                if max(rgb[:3]) * gain > 1:
                    raise ValueError(f"{name}: tint gain {gain:g} needs a base colour texture")
                pbr["baseColorFactor"] = [*(c * gain for c in rgb[:3]), rgb[3]]
            continue
        texture = doc["textures"][base["index"]]
        image = doc["images"][texture["source"]]
        key = separate.get(name, image["name"])
        groups.setdefault(key, []).append((mat, image, gain))
    replacements = {}
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        for key, group in groups.items():
            gain = max(item[2] for item in group)
            original = group[0][1]
            if any(image is not original for _, image, _ in group):
                raise ValueError(f"Multiple albedos named {key}")
            if gain == 1 and key == original["name"]:
                continue
            view = doc["bufferViews"][original["bufferView"]]
            start = view.get("byteOffset", 0)
            source = Path(folder) / ("input.jpg" if source_types[original["name"]] == "image/jpeg" else "input.png")
            source.write_bytes(binary[start : start + view["byteLength"]])
            target = Path(folder) / "albedo.png"
            count, total = amplify(source, target, gain)
            if key != original["name"]:
                image = dict(original, name=key, bufferView=len(doc["bufferViews"]))
                doc["bufferViews"].append({"buffer": 0})
                doc["images"].append(image)
                for mat, _, _ in group:
                    binding = mat["pbrMetallicRoughness"]["baseColorTexture"]
                    tex = dict(doc["textures"][binding["index"]], source=len(doc["images"]) - 1)
                    binding["index"] = len(doc["textures"])
                    doc["textures"].append(tex)
            else:
                image = original
            image.update(
                mimeType="image/png",
                extras={"tintGain": gain, "tintSource": hashlib.sha256(source.read_bytes()).hexdigest()},
            )
            replacements[image["bufferView"]] = target.read_bytes()
            report[key] = {"gain": gain, "limited": count, "texels": total, "materials": {}}
            for mat, _, value in group:
                pbr = mat["pbrMetallicRoughness"]
                rgb = pbr.get("baseColorFactor", [1, 1, 1, 1])
                pbr["baseColorFactor"] = [*(c * value / gain for c in rgb[:3]), rgb[3]]
                report[key]["materials"][mat["name"]] = value
            print(f"{key} gain {gain:.5f}: {count}/{total} texels limited ({count / total:.3%})", flush=True)
    path.with_suffix(".tints.json").write_text(json.dumps(report, indent=2) + "\n")
    packed = bytearray()
    for i, view in enumerate(doc["bufferViews"]):
        start = view.get("byteOffset", 0)
        payload = replacements[i] if i in replacements else memoryview(binary)[start : start + view["byteLength"]]
        packed.extend(bytes(-len(packed) % 4))
        view.update(byteOffset=len(packed), byteLength=len(payload))
        packed.extend(payload)
    doc["buffers"][0]["byteLength"] = len(packed)
    return packed
