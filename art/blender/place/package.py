"""External BC mip chains shared by all four meshopt levels."""

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import gpu_textures

from .surface import check_normal_scales, leaf_transmission, normal_scales

# The dry ground layer already contains both of the fallback material maps.
# B of the surface is soak, so turn off metallic in the ordinary glTF slot.
GROUND = {
    "compacted_diff": "dry_clay_colour",
    "dry_clay_arm": "dry_clay_surface",
    "compacted_nor_gl": "dry_clay_normal",
}


def shared_colours(paths):
    """Use the brightest version of each albedo across LODs, even if its mesh disappears."""
    best = {}
    for path in paths:
        doc, binary = gpu_textures.read(path)
        for image in doc["images"]:
            extras = image.get("extras", {})
            gain = extras.get("tintGain", 1)
            name = image["name"]
            if gain <= best.get(name, (1,))[0]:
                continue
            view = doc["bufferViews"][image["bufferView"]]
            start = view.get("byteOffset", 0)
            best[name] = gain, extras["tintSource"], binary[start : start + view["byteLength"]]
    return best


def separate(source, dest, store_image, colours=None):
    doc, binary = gpu_textures.read(source)
    views = doc["bufferViews"]
    removed = set()
    roles = gpu_textures.image_roles(doc)
    ratios = {}
    for i, image in enumerate(doc["images"]):
        index = image.pop("bufferView")
        removed.add(index)
        view = views[index]
        start = view.get("byteOffset", 0)
        name = image["name"]
        target = dest.parent / (GROUND.get(name, name) + ".ktx2")
        if name not in GROUND and name not in GROUND.values():
            data = binary[start : start + view["byteLength"]]
            if colours and name in colours:
                gain, digest, shared = colours[name]
                extras = image.get("extras", {})
                if extras.get("tintSource", hashlib.sha256(data).hexdigest()) != digest:
                    raise ValueError(f"Different albedo sources across levels: {name}")
                ratios[i] = extras.get("tintGain", 1) / gain
                data = shared
                image["mimeType"] = "image/png"
            store_image(target, data, image["mimeType"], *roles[i])
        elif image.get("extras", {}).get("tintGain", 1) > 1:
            raise ValueError(f"Terrain layers require an unscaled fallback: {name}")
        image.update(uri=target.name, mimeType="image/ktx2")
    # Remove the image data itself, keeping all accessor indices valid.
    packed = bytearray()
    remap = {}
    for i, view in enumerate(views):
        if i in removed:
            continue
        remap[i] = len(remap)
        start = view.get("byteOffset", 0)
        packed.extend(bytes(-len(packed) % 4))
        view["byteOffset"] = len(packed)
        packed.extend(binary[start : start + view["byteLength"]])
    doc["bufferViews"] = [views[i] for i in remap]
    for accessor in doc["accessors"]:
        accessor["bufferView"] = remap[accessor["bufferView"]]
    doc["buffers"][0]["byteLength"] = len(packed)
    for texture in doc["textures"]:
        texture["extensions"] = {"KHR_texture_basisu": {"source": texture.pop("source")}}
    for key in ("extensionsUsed", "extensionsRequired"):
        doc[key] = sorted({*doc.get(key, []), "KHR_texture_basisu"})
    for mat in doc["materials"]:
        pbr = mat.get("pbrMetallicRoughness", {})
        if "baseColorTexture" in pbr:
            tex = doc["textures"][pbr["baseColorTexture"]["index"]]
            ratio = ratios.get(tex["extensions"]["KHR_texture_basisu"]["source"], 1)
            if ratio != 1:
                rgba = pbr.get("baseColorFactor", [1, 1, 1, 1])
                pbr["baseColorFactor"] = [*(c * ratio for c in rgba[:3]), rgba[3]]
        if mat.get("alphaMode") in ("MASK", "BLEND"):
            # gltfpack cannot see alpha through the KTX2 container, and would make this solid.
            pbr.setdefault("baseColorFactor", [1, 1, 1, 1])[3] = 0.999
        orm = pbr.get("metallicRoughnessTexture")
        if orm:
            image = doc["textures"][orm["index"]]["extensions"]["KHR_texture_basisu"]["source"]
            # The dry surface carries soak in B even beyond the wetness tiles.
            if "ground" in mat.get("extras", {}) or doc["images"][image]["uri"] == "dry_clay_surface.ktx2":
                pbr["metallicFactor"] = 0
    gpu_textures.write(dest, doc, bytes(packed))


def compress(source, dest, inspect):
    # Float positions avoid per-mesh translations on the anchor nodes and
    # preserve the millimetre relief at the edges of adjacent tiles.
    cmd = [
        "gltfpack",
        "-i",
        source,
        "-o",
        dest,
        "-cc",
        "-ce",
        "ext",
        "-tr",
        "-kn",
        "-km",
        "-ke",
        "-kv",
        "-vpf",
        "-vp",
        "16",
        "-vtf",
        "-tj",
        "4",
    ]
    subprocess.run(cmd, check=True, timeout=240)
    # gltfpack keeps node names, but drops mesh names. Recover them
    # through the owning nodes, even if the optimiser reordered meshes.
    original, _ = gpu_textures.read(source)
    names = {n["name"]: original["meshes"][n["mesh"]]["name"] for n in original["nodes"] if "mesh" in n}
    doc, data = gpu_textures.read(dest)
    check_normal_scales(doc, normal_scales(original))
    leaf_transmission(doc)
    for node in doc["nodes"]:
        if "mesh" in node:
            mesh = doc["meshes"][node["mesh"]]
            name = names[node["name"]]
            if mesh.setdefault("name", name) != name:
                raise ValueError(f"Unexpected merged mesh {name}")
    gpu_textures.write(dest, doc, data)
    inspect(dest)


def encoder(tmp, *, pad_woodland=False, widths=None):
    """Share matching images across models and reject name collisions."""
    import texture_mips

    images = {}

    def encode(target, data, mime, role, cutoff):
        key = hashlib.sha256(data).hexdigest(), role, cutoff
        if target in images:
            if images[target] != key:
                raise ValueError(f"Different image bytes at another level: {target.name}")
            return
        images[target] = key
        source = Path(tmp) / ("source.jpg" if mime == "image/jpeg" else "source.png")
        source.write_bytes(data)
        texture_mips.encode(
            source,
            target,
            role,
            "bc5" if role == "normal" else "bc7",
            cutoff=cutoff,
            max_side=(widths or {}).get(target.name),
            pad_mask=pad_woodland and target.name in {"woodland_colour.ktx2", "leaves.ktx2"},
            tiles={i: (256 * (i % 2), 256 * (i // 2), 256, cutoff) for i in range(4)}
            if pad_woodland and target.name == "leaves.ktx2" and cutoff
            else None,
        )
        print(target.name, target.stat().st_size, flush=True)

    return encode


def build(out, place, inspect, *, widths=None):
    dest = out / "shared"
    dest.mkdir(exist_ok=True)
    ground = json.loads((out / "ground.json").read_text())
    paths = [
        ground["mask"],
        *(f"{layer}_{role}.ktx2" for layer in ground["layers"] for role in ("colour", "normal", "surface")),
    ]
    for name in paths:
        shutil.copyfile(out / name, dest / name)
    with tempfile.TemporaryDirectory(dir=dest) as tmp:
        models(out, dest, encoder(tmp, pad_woodland=place == "landing", widths=widths), place, inspect)
    return dest


def models(out, dest, encode, place, inspect):
    ground = json.loads((out / "ground.json").read_text())
    paths = [out / f"{place}_lod{level}.glb" for level in reversed(range(4))]
    colours = shared_colours(paths)
    for path in paths:
        name = path.name
        loose = dest / "unpacked.glb"
        separate(path, loose, encode, colours)
        compress(loose, dest / name, inspect)
        loose.unlink()
    for tile in ground["tiles"]:
        tile["normal"] = Path(tile["normal"]).stem + ".ktx2"
    (dest / "ground.json").write_text(json.dumps(ground, indent=2) + "\n")
    look = json.loads((out / "look.json").read_text())
    if "zero_bounce" in look:
        look["zero_bounce"] = "../" + look["zero_bounce"]
    for camera in look["cameras"].values():
        for key in ("cycles_image", "target_image"):
            if key in camera:
                camera[key] = "../" + camera[key]
    shutil.copyfile(out / look["sky"]["file"], dest / look["sky"]["file"])
    (dest / "look.json").write_text(json.dumps(look, indent=2) + "\n")


def pack(out):
    import texture_mips

    ground = json.loads((out / "ground.json").read_text())
    names = [
        Path(ground["mask"]).stem,
        *(f"{layer}_{role}" for layer in ground["layers"] for role in ("colour", "normal", "surface")),
    ]
    for name in names:
        dest = out / (name + ".ktx2")
        role = name.split("_")[-1]
        texture_mips.encode(
            out / (name + ".png"),
            dest,
            role if role in ("colour", "normal") else "data",
            "bc5" if role == "normal" else "bc7",
        )
        print(dest.name, dest.stat().st_size, flush=True)
