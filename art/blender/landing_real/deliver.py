"""Convert Cycles graphs to glTF materials. Water and scale figures stay in Cycles."""

import sys
from pathlib import Path

import bpy
import kit
import scene
from terrain import GROUND

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import gpu_textures


def pbr(mat, tile=None):
    textures = [n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE"]
    if not textures:
        return scene.flat(
            mat.name + " PBR", (1.0, 1.0, 1.0), mat.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value
        )
    images = dict(zip(("color", "normal", "orm"), textures[:3], strict=True))
    if tile:
        images["normal"] = bpy.data.images.load(str(tile), check_existing=True)
        images["normal"].colorspace_settings.name = "Non-Color"
    m = kit.pbr_material(tile.stem if tile else mat.name + " PBR", images)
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
                data.materials[0] = pbr(m, out / "terrain" / f"{data.name}_normal.png")
            else:
                if m not in mapping:
                    mapping[m] = pbr(m)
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
    gpu_textures.write(path, document, binary)
    print("exported", path.name, path.stat().st_size, flush=True)
