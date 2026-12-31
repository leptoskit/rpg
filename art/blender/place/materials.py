"""Shared scan sets. The GLB keeps tint and the independent wet/mud/wear channels."""

from pathlib import Path

import bpy
import numpy as np
import OpenImageIO as oiio
import scene

from . import adze, bark, clay
from .surface import SPECULAR, TRANSLUCENCY, WET_COLOUR, WET_ROUGHNESS

DRY_MIX = 0.75
DRY_TARGET = 0.75

CLAY = "red_dirt_mud_01"
MUD = "brown_mud_02"
SILT = "silt"
CRUMB = "crumb"
BARK = "tree_bark_03"
PLATES = "bark_willow_02"
MANGO = "mango_bark"
FLAKES = "japanese_zelkova_bark"
MANGROVE = "mangrove_bark"
RINGS = "palm_bark"
PALM = "palm_trunk"
WOOD = "rough_wood"
HULL = "adze"


def scan_path(out, key, kind):
    stem = f"{key}_{kind}_{'2k' if key in (WOOD, BARK) else '4k'}"
    return out / "scans" / stem / (stem + ".jpg")


def path(out, key, kind):
    if key == CRUMB:
        return out / ("crumb_arm.jpg" if kind == "arm" else f"crumb_{kind}.png")
    if key == SILT and kind == "arm":
        return scan_path(out, MUD, kind)
    if key in (HULL, MANGO, MANGROVE, PALM, SILT):
        return out / f"{key}_{kind}.png"
    if key == CLAY and kind in ("diff", "disp", "nor_gl"):
        return out / f"compacted_{kind}.png"
    return scan_path(out, key, kind)


def prepare(out, *, clay_tint=None):
    # Each Blender process reads the same prepared maps. An interrupted
    # write must not count as a completed bake.
    for source, key, maps, recipe, build in (
        (CLAY, CLAY, ("diff", "disp", "nor_gl"), clay, clay.compact),
        (WOOD, HULL, ("diff", "nor_gl", "arm"), adze, adze.carve),
        (PLATES, MANGO, ("diff", "nor_gl", "arm"), bark, bark.plates),
        (FLAKES, MANGROVE, ("diff", "nor_gl", "arm"), bark, bark.flakes),
        (RINGS, PALM, ("diff", "nor_gl", "arm"), bark, bark.rings),
    ):
        stamp = out / f"{key}.ready"
        inputs = [Path(recipe.__file__), *[scan_path(out, source, k) for k in maps]]
        if (
            stamp.is_file()
            and (key != CLAY or stamp.read_text() == (str(clay_tint) if clay_tint else ""))
            and all(f.stat().st_mtime <= stamp.stat().st_mtime for f in inputs)
            and all(path(out, key, k).is_file() for k in maps)
        ):
            continue
        stamp.unlink(missing_ok=True)
        build(out, lambda k, source=source: scan_path(out, source, k), **({"tint": clay_tint} if key == CLAY else {}))
        stamp.write_text(str(clay_tint) if key == CLAY and clay_tint else "")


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


def scan(tree, out, key, smooth_bark=False):
    outputs = []
    for kind in ("diff", "nor_gl", "arm"):
        tex = tree.nodes.new("ShaderNodeTexImage")
        source = path(out, key, kind)
        if key == BARK and smooth_bark:
            source = out / f"ceiba_{kind}.png"
        elif key == BARK and kind == "diff":
            source = bark_colour(out)
        tex.image = bpy.data.images.load(str(source), check_existing=True)
        if kind != "diff":
            tex.image.colorspace_settings.name = "Non-Color"
        outputs.append(tex.outputs[0])
    return outputs


def channels(tree, color):
    split = tree.nodes.new("ShaderNodeSeparateColor")
    tree.links.new(color, split.inputs[0])
    return split.outputs


def material(name, out=None, key=None, rough=0.7, *, lift_bounce=False, smooth_bark=False, mud_key=MUD, damp_key=None):
    mat = scene.flat(name, (1, 1, 1), rough)
    tree = mat.node_tree
    n, l = tree.nodes, tree.links
    shader = n["Principled BSDF"]
    tint = attribute(tree, "tint")
    base = tint
    if key:
        albedo, normal, arm = scan(tree, out, key, smooth_bark)
        if key == CLAY:
            wet, mud, wear = channels(tree, attribute(tree, "wet"))[:3]
            other = scan(tree, out, mud_key)
            other[0] = mix(tree, other[0], (1.22, 1.18, 1.13, 1), 1, "MULTIPLY")
            if damp_key:
                # Match the shader's dry-to-damp interval in the red channel.
                transition = n.new("ShaderNodeMapRange")
                transition.interpolation_type = "SMOOTHSTEP"
                transition.inputs["From Min"].default_value = 40 / 255
                transition.inputs["From Max"].default_value = 128 / 255
                l.new(wet, transition.inputs["Value"])
                damp = scan(tree, out, damp_key)
                albedo, normal, arm = [
                    mix(tree, a, b, transition.outputs[0]) for a, b in zip((albedo, normal, arm), damp)
                ]
            else:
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
        if key == HULL:
            grain = mix(tree, grain, (0.19, 0.19, 0.19, 1), attribute(tree, "hull_wet"))
        if key == CLAY:
            grain = mix(tree, grain, (DRY_TARGET,) * 3 + (1,), DRY_MIX)
            grain = mix(tree, grain, (WET_ROUGHNESS,) * 3 + (1,), wet)
            shader.inputs["Specular IOR Level"].default_value = 0.48
            # Wet, mud and wear remain separate from albedo in the GLB.
            base = mix(tree, base, mix(tree, base, (*WET_COLOUR, 1), 1, "MULTIPLY"), wet)
            if lift_bounce:
                # Warm return from sunlit red clay beneath the eaves. Limit the
                # lift to indirect diffuse paths. The bench gets the same sun,
                # camera and sky and a dry base layer for its own lighting.
                indirect = n.new("ShaderNodeLightPath").outputs["Is Diffuse Ray"]
                bounced = mix(tree, base, (3.12, 2.58, 1.97, 1), 1, "MULTIPLY")
                bounced.node.use_clamp = True
                base = mix(tree, base, bounced, indirect)
                base.node.name = "Clay bounce"
            # Silt scatters light through the grains. Reserve strong Fresnel
            # reflections for the tiny flooded pockets and the creek itself.
            dull = n.new("ShaderNodeBsdfDiffuse")
            l.new(base, dull.inputs["Color"])
            l.new(mapping.outputs[0], dull.inputs["Normal"])
            layer = n.new("ShaderNodeMixShader")
            l.new(
                mix(
                    tree,
                    (SPECULAR["dry"],) * 3 + (1,),
                    (SPECULAR["wet"],) * 3 + (1,),
                    mix(tree, wet, wet, 1, "MULTIPLY"),
                ),
                layer.inputs[0],
            )
            l.new(dull.outputs[0], layer.inputs[1])
            l.new(shader.outputs[0], layer.inputs[2])
            l.new(layer.outputs[0], n["Material Output"].inputs[0])
        l.new(grain, shader.inputs["Roughness"])
    l.new(base, shader.inputs["Base Color"])
    if transmission := TRANSLUCENCY.get(name):
        leaf = n.new("ShaderNodeBsdfTranslucent")
        l.new(base, leaf.inputs[0])
        both = n.new("ShaderNodeMixShader")
        both.inputs[0].default_value = transmission
        l.new(shader.outputs[0], both.inputs[1])
        l.new(leaf.outputs[0], both.inputs[2])
        l.new(both.outputs[0], n["Material Output"].inputs[0])
    return mat
