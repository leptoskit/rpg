"""Pigment and grain on the peel and on a river-worn pebble. No lighting."""

import bpy
import numpy as np
from kit import fbm, mix, noise, smoothstep
from place.earth import png


def peel(x, y, z, v, field, grain):
    # Each state keeps the same pores and scabs. The soft spot spreads in
    # from one cheek, with a sharper broken patch at the centre.
    flush = 0.32 * x - 0.24 * z + field(2) + 0.32 * field(9)
    scab = smoothstep(0.65, 0.83, field(32, 1) + 0.17 * grain)
    freckles = smoothstep(0.63, 0.89, field(58, 1, 21))
    pores = smoothstep(0.49, 0.95, grain)
    socket = smoothstep(0.978, 0.999, z + 0.006 * grain)
    bruise = np.hypot(x - 0.11, z - 0.16) + 0.12 * field(9) + 0.04 * grain + np.maximum(0, y)
    stem = v > 0.895
    fibre = field(12, 1) + grain
    relief = field(13) * 0.25 + grain * 0.15 - pores * 0.17 - scab * 0.52 - freckles * 0.26
    for state, offset in (("green", -0.30), ("ripe", 0.42), ("bruised", 0.12)):
        skin = mix([66, 87, 25], [209, 171, 37], smoothstep(-0.25, 0.68, flush + offset))
        if state == "bruised":
            skin = mix(skin, [110, 67, 23], 1 - smoothstep(0.25, 0.53, bruise))
            skin = mix(skin, [65, 39, 19], 1 - smoothstep(0.10, 0.31, bruise))
        skin += (field(6) * 24 + field(27) * 11 + grain * 8)[:, None]
        skin = mix(skin, [237, 207, 124], pores * 0.49)
        skin = mix(skin, [92, 51, 24], np.maximum.reduce([scab, freckles, socket]))
        skin[stem] = [107, 73, 41] + (fibre[stem] * 42)[:, None]
        yield "bush_mango_" + state, skin, relief


def rock(x, y, z, field, grain):
    bedding = z + 0.45 * x - 0.21 * y + field(3) * 0.17 + field(17) * 0.033
    quartz = np.abs(bedding - 0.46 + grain * 0.008)
    band = smoothstep(0.1, 0.9, np.cos(16 * bedding) + 0.5 * field(10))
    colour = mix([72, 69, 64], [135, 118, 99], 0.5 + field(2) * 0.75 + band * 0.14)
    flecks = smoothstep(0.38, 0.84, field(49, 1) + grain * 0.35)
    colour = mix(colour, [202, 190, 163], 1 - smoothstep(0.006, 0.034, quartz))
    colour = mix(colour, [59, 55, 47], flecks)
    colour += (field(8) * 27 + field(34) * 21 + 21 * grain)[:, None]
    yield "beach_stone", colour, grain * 0.21 + field(22) * 0.49 - flecks * 0.45


def maps(tmp, fruit):
    # Evaluate in 3D so pigment is continuous across the longitude seam.
    rows, cols = 256, 512
    j, i = np.indices((rows, cols)).reshape(2, -1)
    v = 1 - (j + 0.5) / rows
    lat = np.pi * (np.clip((v - 0.025) / 0.84, 0, 1) - 0.5)
    lon = 2 * np.pi * (i + 0.5) / cols
    x, y, z = np.cos(lon) * np.cos(lat), np.sin(lon) * np.cos(lat), np.sin(lat)
    p = np.stack([x, y, z], axis=-1)
    if fruit:
        stem = v > 0.895
        p[stem] = np.stack([np.cos(lon[stem]), np.sin(lon[stem]), 4 * v[stem]], axis=-1)

    def field(scale, octaves=3, seed=13):
        return fbm(p, scale, octaves, seed) if octaves > 1 else noise(p, scale, seed)

    grain = field(96, 1, 39)
    name = "bush_mango" if fruit else "beach_stone"
    normal = tmp / (name + "_normal.png")
    materials = {}
    for state, rgb, relief in peel(x, y, z, v, field, grain) if fruit else rock(x, y, z, field, grain):
        if not materials:
            heights = relief.reshape(rows, cols)
            du = (np.roll(heights, 1, 1) - np.roll(heights, -1, 1)) / 2
            n = np.dstack([du, np.gradient(heights, axis=0), np.ones_like(du)])
            png(normal, 0.5 + 0.5 * n / np.linalg.norm(n, axis=2, keepdims=True))
        pigment = tmp / (state + "_colour.png")
        png(pigment, rgb.reshape(rows, cols, 3) / 255)
        material = bpy.data.materials.new(state)
        material.use_nodes = True
        material.use_backface_culling = True
        tree = material.node_tree
        bsdf = tree.nodes.get("Principled BSDF")
        bsdf.inputs["Roughness"].default_value = 0.45 if fruit else 0.68
        colour = tree.nodes.new("ShaderNodeTexImage")
        colour.image = bpy.data.images.load(str(pigment))
        tree.links.new(colour.outputs[0], bsdf.inputs["Base Color"])
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(normal), check_existing=True)
        tex.image.colorspace_settings.name = "Non-Color"
        bump = tree.nodes.new("ShaderNodeNormalMap")
        tree.links.new(tex.outputs[0], bump.inputs["Color"])
        tree.links.new(bump.outputs[0], bsdf.inputs["Normal"])
        materials[state] = material
    return materials
