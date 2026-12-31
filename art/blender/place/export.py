"""Export a named scene, retaining tile normals and material response."""

import sys
from pathlib import Path

import bpy
import kit
import scene

from . import tints
from .surface import CUTOUTS, ONE_SIDED, check_normal_scales, leaf_transmission, specular

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gpu_textures


def normal_strength(mat):
    maps = [node for node in mat.node_tree.nodes if node.type == "NORMAL_MAP"]
    if not maps:
        return None
    if len(maps) != 1 or maps[0].inputs["Strength"].is_linked:
        raise ValueError(f"{mat.name} needs one constant normal strength for glTF")
    return maps[0].inputs["Strength"].default_value


def pbr(mat, out, tile=None, *, compact=False):
    textures = [n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"]
    if len(textures) == 1:
        # Single-image leaves carry unlit colour and optional alpha.
        m = scene.flat(
            mat.name + " PBR", (1, 1, 1), mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value
        )
        n, l = m.node_tree.nodes, m.node_tree.links
        tex = n.new("ShaderNodeTexImage")
        tex.image = textures[0]
        shader = n["Principled BSDF"]
        l.new(tex.outputs[0], shader.inputs["Base Color"])
        if mat.name in CUTOUTS:
            cut = n.new("ShaderNodeMath")
            cut.operation = "ROUND"
            l.new(tex.outputs["Alpha"], cut.inputs[0])
            l.new(cut.outputs[0], shader.inputs["Alpha"])
        m.use_backface_culling = mat.name in ONE_SIDED
        return m
    if not textures:
        return scene.flat(
            mat.name + " PBR", (1.0, 1.0, 1.0), mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value
        )
    images = dict(zip(("color", "normal", "orm"), textures[:3], strict=True))
    if tile:
        for key, file in (("normal", f"terrain/{tile}_normal.png"), ("orm", "dry_clay_arm.png")):
            images[key] = bpy.data.images.load(str(out / file), check_existing=True)
            images[key].colorspace_settings.name = "Non-Color"
    if compact and images["color"].name.startswith("compacted_diff"):
        # Keep embedded review models small too. The ordinary glTF preview
        # has the same dry clay as the shared KTX2 set.
        for key, kind in (("color", "colour"), ("normal", "normal"), ("orm", "surface")):
            if key == "normal" and tile:
                continue
            images[key] = bpy.data.images.load(str(out / f"dry_clay_{kind}.png"), check_existing=True)
            if key != "color":
                images[key].colorspace_settings.name = "Non-Color"
    m = kit.pbr_material(f"{tile}_normal" if tile else mat.name + " PBR", images, cutout=mat.name in CUTOUTS)
    m.use_backface_culling = False
    tree = m.node_tree
    for n in list(tree.nodes):
        if n.type == "VERTEX_COLOR":
            n.layer_name = "tint"
        if n.type == "NORMAL_MAP":
            n.inputs["Strength"].default_value = normal_strength(mat)
        if tile and n.type == "NORMAL_MAP":
            n.uv_map = "tile"
            image = n.inputs["Color"].links[0].from_node
            uv = tree.nodes.new("ShaderNodeUVMap")
            uv.uv_map = "tile"
            tree.links.new(uv.outputs[0], image.inputs[0])
    return m


def export(out, level, place, ground, *, compact=False, variants=None):
    path = out / f"{place}_lod{level}.glb"
    meshes = {
        o.data
        for o in bpy.context.scene.objects
        if o.type == "MESH" and "tint" in o.data.color_attributes and not o.name.startswith("cycles_")
    }
    original = {data: data.materials[0] for data in meshes}
    mapping = {}
    expected = {}
    try:
        for data, m in original.items():
            if data.name.startswith(f"{place}_ground"):
                data.materials[0] = pbr(m, out, data.name, compact=compact)
            else:
                if m not in mapping:
                    mapping[m] = pbr(m, out, compact=compact)
                data.materials[0] = mapping[m]
            strength = normal_strength(m)
            if strength is not None:
                expected[data.materials[0].name] = strength
        for obj in bpy.context.scene.objects:
            obj.select_set(not obj.name.startswith("cycles_") and (obj.type == "EMPTY" or obj.data in meshes))
        with tints.normalise(meshes) as peaks:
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
    check_normal_scales(document, expected)
    binary = tints.apply(document, binary, peaks, path, variants or {})
    for mesh in document["meshes"]:
        if mesh["name"].startswith(f"{place}_ground"):
            for primitive in mesh["primitives"]:
                m = document["materials"][primitive["material"]]
                m["extras"] = {"ground": ground}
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
    for mat in document["materials"]:
        if mat["name"].removesuffix(" PBR") in CUTOUTS and "baseColorTexture" in mat.get("pbrMetallicRoughness", {}):
            mat.update(alphaMode="MASK", alphaCutoff=0.5, doubleSided=True)
        pbr_map = mat.get("pbrMetallicRoughness", {})
        orm = pbr_map.get("metallicRoughnessTexture")
        if orm:
            index = document["textures"][orm["index"]]["source"]
            if document["images"][index]["name"] == "dry_clay_surface":
                # B is water absorption, not metal content.
                pbr_map["metallicFactor"] = 0
    specular(document)
    leaf_transmission(document)
    gpu_textures.write(path, document, binary)
    print("exported", path.name, path.stat().st_size, flush=True)
