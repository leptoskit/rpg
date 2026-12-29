"""Shared scan sets. The GLB keeps tint and the independent wet/mud/wear channels."""

import bpy
import numpy as np
import OpenImageIO as oiio
import scene

CLAY = "red_dirt_mud_01"
MUD = "brown_mud_02"
BARK = "tree_bark_03"
WOOD = "rough_wood"


def path(out, key, kind):
    stem = f"{key}_{kind}_{'4k' if key in (CLAY, MUD) else '2k'}"
    return out / "scans" / stem / (stem + ".jpg")


def relief(out, key):
    buf = oiio.ImageBuf(str(path(out, key, "disp")))
    return buf.get_pixels(oiio.FLOAT)[:, :, 0]


def attribute(tree, name):
    vertex = tree.nodes.new("ShaderNodeVertexColor")
    vertex.layer_name = name
    return vertex.outputs[0]


def mix(tree, a, b, fac=1, mode="MIX"):
    node = tree.nodes.new("ShaderNodeMixRGB")
    node.blend_type = mode
    for i, value in enumerate([fac, a, b]):
        if isinstance(value, bpy.types.NodeSocket):
            tree.links.new(value, node.inputs[i])
        else:
            node.inputs[i].default_value = value
    return node.outputs[0]


def bark_colour(out):
    # Suppress the yellow-green lichen in the albedo, including the actual
    # image embedded in glTF. Keep its luminance and the scan's relief.
    dest = out / "weathered_bark.png"
    if not dest.exists():
        image = oiio.ImageBuf(str(path(out, BARK, "diff")))
        rgb = image.get_pixels(oiio.FLOAT)[:, :, :3]
        light = rgb.mean(axis=2, keepdims=True)
        toned = (0.10 * rgb + 0.90 * light) * np.array([0.90, 0.836, 0.763])
        buf = oiio.ImageBuf(np.ascontiguousarray(toned.clip(0, 1), np.float32))
        if not buf.write(str(dest), oiio.UINT8):
            raise RuntimeError(buf.geterror())
    return dest


def scan(tree, out, key):
    outputs = []
    for kind in ("diff", "nor_gl", "arm"):
        tex = tree.nodes.new("ShaderNodeTexImage")
        source = bark_colour(out) if key == BARK and kind == "diff" else path(out, key, kind)
        tex.image = bpy.data.images.load(str(source), check_existing=True)
        if kind != "diff":
            tex.image.colorspace_settings.name = "Non-Color"
        outputs.append(tex.outputs[0])
    return outputs


def channels(tree, color):
    split = tree.nodes.new("ShaderNodeSeparateColor")
    tree.links.new(color, split.inputs[0])
    return split.outputs


def material(name, out=None, key=None, rough=0.7, transmission=0):
    mat = scene.flat(name, (1, 1, 1), rough)
    tree = mat.node_tree
    n, l = tree.nodes, tree.links
    shader = n["Principled BSDF"]
    tint = attribute(tree, "tint")
    base = tint
    if key:
        albedo, normal, arm = scan(tree, out, key)
        if key == CLAY:
            wet, mud, wear = channels(tree, attribute(tree, "wet"))[:3]
            other = scan(tree, out, MUD)
            other[0] = mix(tree, other[0], (1.68, 1.56, 1.44, 1), 1, "MULTIPLY")
            blend = mix(tree, wear, (0.29, 0.29, 0.29, 1), 1, "MULTIPLY")
            mud = mix(tree, mud, blend, 1, "ADD")
            albedo, normal, arm = [mix(tree, a, b, mud) for a, b in zip((albedo, normal, arm), other)]
        base = mix(tree, albedo, tint, 1, "MULTIPLY")
        mapping = n.new("ShaderNodeNormalMap")
        mapping.inputs["Strength"].default_value = 0.39 if key == CLAY else 0.85
        if key == CLAY:
            normal = mix(tree, normal, (0.5, 0.5, 1, 1), mix(tree, wear, (0.79, 0.79, 0.79, 1), 1, "MULTIPLY"))
        l.new(normal, mapping.inputs["Color"])
        l.new(mapping.outputs[0], shader.inputs["Normal"])
        grain = channels(tree, arm)[1]
        if key == CLAY:
            grain = mix(tree, grain, (0.75, 0.75, 0.75, 1), 0.75)
            grain = mix(tree, grain, (0.30, 0.30, 0.30, 1), wet)
            shader.inputs["Specular IOR Level"].default_value = 0.26
            # Wet, mud and wear remain separate from albedo in the GLB.
            base = mix(tree, base, mix(tree, base, (0.63, 0.57, 0.53, 1), 1, "MULTIPLY"), wet)
            # Silt scatters light through the grains. Reserve strong Fresnel
            # reflections for the tiny flooded pockets and the creek itself.
            dull = n.new("ShaderNodeBsdfDiffuse")
            l.new(base, dull.inputs["Color"])
            l.new(mapping.outputs[0], dull.inputs["Normal"])
            layer = n.new("ShaderNodeMixShader")
            l.new(
                mix(tree, (0.076, 0.076, 0.076, 1), (0.44, 0.44, 0.44, 1), mix(tree, wet, wet, 1, "MULTIPLY")),
                layer.inputs[0],
            )
            l.new(dull.outputs[0], layer.inputs[1])
            l.new(shader.outputs[0], layer.inputs[2])
            l.new(layer.outputs[0], n["Material Output"].inputs[0])
        l.new(grain, shader.inputs["Roughness"])
    l.new(base, shader.inputs["Base Color"])
    if transmission:
        leaf = n.new("ShaderNodeBsdfTranslucent")
        l.new(base, leaf.inputs[0])
        both = n.new("ShaderNodeMixShader")
        both.inputs[0].default_value = transmission
        l.new(shader.outputs[0], both.inputs[1])
        l.new(leaf.outputs[0], both.inputs[2])
        l.new(both.outputs[0], n["Material Output"].inputs[0])
    return mat
