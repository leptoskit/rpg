"""Convert Cycles graphs to glTF materials. Water and scale figures stay in Cycles."""

import sys
from pathlib import Path

import bpy
import handover
import kit
import numpy as np
import scene
from terrain import GROUND

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gpu_textures


def paddle_copy(source, dest):
    """Rebase Dad's rigid paddle without re-exporting his rig or animation."""
    if dest.resolve() == source.resolve():
        raise ValueError("The original character must stay separate")
    doc, binary = gpu_textures.read(source)
    (index,) = (i for i, n in enumerate(doc["nodes"]) if n.get("name") == "Paddle")
    node = doc["nodes"][index]
    if (
        index not in doc["scenes"][doc.get("scene", 0)]["nodes"]
        or set(node) != {"mesh", "name"}
        or sum(n.get("mesh") == node["mesh"] for n in doc["nodes"]) != 1
        or any(c["target"].get("node") == index for a in doc.get("animations", []) for c in a["channels"])
    ):
        raise ValueError("Expected a static Paddle at Dad's origin")
    (primitive,) = doc["meshes"][node["mesh"]]["primitives"]
    accessor = doc["accessors"][primitive["attributes"]["POSITION"]]
    view = doc["bufferViews"][accessor["bufferView"]]
    if (
        accessor["type"] != "VEC3"
        or accessor["componentType"] != 5126
        or "sparse" in accessor
        or view.get("byteStride", 12) != 12
        or "extensions" in view
    ):
        raise ValueError("Expected uncompressed float paddle positions")
    offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    points = np.frombuffer(binary, "<f4", accessor["count"] * 3, offset).reshape(-1, 3)
    base = (points.min(axis=0) + points.max(axis=0)) / 2
    base[1] = points[:, 1].min()
    local = points - base
    np.testing.assert_allclose(local + base, points, atol=1e-7, rtol=0)
    node["translation"] = base.tolist()
    # Give this node its own buffer range even if another mesh shares the original.
    doc["bufferViews"].append({"buffer": 0, "byteOffset": len(binary), "byteLength": local.nbytes, "target": 34962})
    doc["accessors"].append(
        {
            "bufferView": len(doc["bufferViews"]) - 1,
            "componentType": 5126,
            "type": "VEC3",
            "count": len(local),
            "min": local.min(axis=0).tolist(),
            "max": local.max(axis=0).tolist(),
        }
    )
    primitive["attributes"]["POSITION"] = len(doc["accessors"]) - 1
    doc["buffers"][0]["byteLength"] = len(binary) + local.nbytes
    gpu_textures.write(dest, doc, binary + local.tobytes())
    return dest


def pbr(mat, out, tile=None):
    textures = [n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"]
    if not textures:
        return scene.flat(
            mat.name + " PBR", (1.0, 1.0, 1.0), mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value
        )
    images = dict(zip(("color", "normal", "orm"), textures[:3], strict=True))
    if tile:
        for key, file in (("normal", f"terrain/{tile}_normal.png"), ("orm", "dry_clay_arm.png")):
            images[key] = bpy.data.images.load(str(out / file), check_existing=True)
            images[key].colorspace_settings.name = "Non-Color"
    m = kit.pbr_material(f"{tile}_normal" if tile else mat.name + " PBR", images)
    m.use_backface_culling = False
    tree = m.node_tree
    for n in list(tree.nodes):
        if n.type == "VERTEX_COLOR":
            n.layer_name = "tint"
        if tile and n.type == "NORMAL_MAP":
            n.uv_map = "tile"
            image = n.inputs["Color"].links[0].from_node
            uv = tree.nodes.new("ShaderNodeUVMap")
            uv.uv_map = "tile"
            tree.links.new(uv.outputs[0], image.inputs[0])
    return m


def export(out, level):
    path = out / f"landing_lod{level}.glb"
    meshes = {
        o.data
        for o in bpy.context.scene.objects
        if o.type == "MESH" and "tint" in o.data.color_attributes and not o.name.startswith("cycles_")
    }
    original = {data: data.materials[0] for data in meshes}
    mapping = {}
    try:
        for data, m in original.items():
            if data.name.startswith("landing_ground"):
                data.materials[0] = pbr(m, out, data.name)
            else:
                if m not in mapping:
                    mapping[m] = pbr(m, out)
                data.materials[0] = mapping[m]
        for obj in bpy.context.scene.objects:
            obj.select_set(not obj.name.startswith("cycles_") and (obj.type == "EMPTY" or obj.data in meshes))
        bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            use_selection=True,
            export_tangents=True,
            export_vertex_color="NAME",
            export_vertex_color_name="tint",
            export_all_vertex_colors=False,
            export_animations=False,
            export_extras=True,
            export_yup=True,
        )
    finally:
        for data, m in original.items():
            data.materials[0] = m
    # Blender's ID properties cannot hold arbitrary JSON arrays of strings.
    document, binary = gpu_textures.read(path)
    for mesh in document["meshes"]:
        if mesh["name"].startswith("landing_ground"):
            for primitive in mesh["primitives"]:
                m = document["materials"][primitive["material"]]
                m["extras"] = {"ground": GROUND}
    # The exporter emits new texture references for the same sampler/image
    # pair in each tile material. Keep the individual tile normal bindings.
    unique = {}
    remap = []
    for texture in document["textures"]:
        key = tuple(sorted(texture.items()))
        remap.append(unique.setdefault(key, len(unique)))
    document["textures"] = [dict(k) for k in unique]
    for material in document["materials"]:
        for group in (material, material.get("pbrMetallicRoughness", {})):
            for key, entry in group.items():
                if key.endswith("Texture"):
                    entry["index"] = remap[entry["index"]]
    handover.specular(document)
    gpu_textures.write(path, document, binary)
    print("exported", path.name, path.stat().st_size, flush=True)
