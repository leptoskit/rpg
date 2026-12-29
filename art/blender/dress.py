"""Gives a plain hard-edged model painted surfaces.

    blender -b --factory-startup --python-exit-code 1 --python dress.py -- \
        IN.glb OUT.glb [--size 1024] [--samples 32]

The input is a GLB of separate parts, such as the one cannon.py writes. They are
joined, unwrapped and baked onto one set of maps. A material whose metallic
value is over a half is treated as iron (rust in the hollows, bare metal on the
edges); anything else is treated as wood, with its grain along the longest side
of the first part that uses it.
"""

import argparse
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import kit


class Graph:
    """Shorthand for building a node tree in Python."""

    def __init__(self, material):
        material.use_nodes = True
        self.nodes, self.links = material.node_tree.nodes, material.node_tree.links

    def add(self, kind, inputs=(), **settings):
        node = self.nodes.new("ShaderNode" + kind)
        for key, value in settings.items():
            setattr(node, key, value)
        for key, value in dict(inputs).items():
            if isinstance(value, bpy.types.NodeSocket):
                self.links.new(value, node.inputs[key])
            else:
                node.inputs[key].default_value = value
        return node

    def math(self, operation, a, b=0.0, clamp=True):
        return self.add("Math", {0: a, 1: b}, operation=operation, use_clamp=clamp).outputs[0]

    def ramp(self, value, low, high):
        return self.add("MapRange", {"Value": value, "From Min": low, "From Max": high}).outputs[0]

    def mix(self, factor, a, b):
        node = self.nodes.new("ShaderNodeMix")
        node.data_type = "RGBA"
        for key, value in (("Factor", factor), ("A", a), ("B", b)):
            if isinstance(value, bpy.types.NodeSocket):
                self.links.new(value, node.inputs[key])
            else:
                node.inputs[key].default_value = value if key == "Factor" else (*value, 1)
        return node.outputs["Result"]


def surface(material, color, metallic, roughness, grain):
    """Rebuilds `material` as weathered iron or oiled wood.

    Returns the sockets to bake: colour, and roughness with metalness.
    """
    graph = Graph(material)
    graph.nodes.clear()
    place = graph.add("Attribute", attribute_name="Rest").outputs["Vector"]
    # Rounded normals against flat ones find the edges; occlusion, the hollows.
    soft = graph.add("Bevel", {"Radius": 0.012}, samples=8).outputs[0]
    flat = graph.add("NewGeometry").outputs["Normal"]
    bend = graph.add("VectorMath", {0: soft, 1: flat}, operation="DOT_PRODUCT").outputs["Value"]
    rubbing = graph.add("TexNoise", {"Vector": place, "Scale": 14, "Detail": 5}).outputs[0]
    edge = graph.math("MULTIPLY", graph.ramp(bend, 0.985, 0.86), graph.ramp(rubbing, 0.36, 0.58))
    hollow = graph.add("AmbientOcclusion", {"Distance": 0.12}, samples=8).outputs["AO"]
    dirt = graph.ramp(hollow, 0.85, 0.3)
    tone = np.array(color)
    if metallic > 0.5:
        pits = graph.add("TexNoise", {"Vector": place, "Scale": 60, "Detail": 6}).outputs[0]
        rust = graph.math("MAXIMUM", graph.math("MULTIPLY", dirt, 0.8), graph.ramp(rubbing, 0.6, 0.74))
        base = graph.mix(rust, tuple(tone), (0.16, 0.055, 0.02))
        base = graph.mix(edge, base, tuple(np.minimum(tone * 2.4 + 0.12, 0.7)))
        rough = graph.add("MapRange", {"Value": rust, "To Min": roughness, "To Max": 0.9}).outputs[0]
        metal = graph.math("SUBTRACT", 1.0, rust)
        height, depth = pits, 0.0025
    else:
        along = graph.add("Mapping", {"Vector": place, "Scale": grain}).outputs[0]
        fibre = graph.add("TexNoise", {"Vector": along, "Scale": 9, "Detail": 7, "Distortion": 0.6}).outputs[0]
        fine = graph.add("TexNoise", {"Vector": along, "Scale": 46, "Detail": 3}).outputs[0]
        base = graph.mix(graph.ramp(fibre, 0.32, 0.68), tuple(tone * 0.55), tuple(tone * 1.5))
        base = graph.mix(graph.math("MULTIPLY", graph.ramp(fine, 0.5, 0.72), 0.55), base, tuple(tone * 0.3))
        base = graph.mix(graph.math("MULTIPLY", dirt, 0.7), base, tuple(tone * 0.18))
        base = graph.mix(graph.math("MULTIPLY", edge, 0.75), base, tuple(np.minimum(tone * 2.2 + 0.09, 0.9)))
        rough = graph.add("MapRange", {"Value": edge, "To Min": roughness, "To Max": 0.5}).outputs[0]
        metal = graph.math("ADD", 0.0, 0.0)
        height = graph.math("SUBTRACT", graph.math("MULTIPLY", fibre, 0.8), graph.math("MULTIPLY", fine, 0.45))
        depth = 0.006
    bump = graph.add("Bump", {"Height": height, "Distance": depth, "Normal": soft}).outputs[0]
    shader = graph.add("BsdfPrincipled", {"Base Color": base, "Normal": bump})
    pack = graph.add("CombineColor", {"Green": rough, "Blue": metal}).outputs[0]
    emission = graph.add("Emission")
    output = graph.add("OutputMaterial")
    slot = graph.add("TexImage", name="target")
    graph.nodes.active = slot

    def show(what):
        source = {"color": base, "surface": pack}.get(what)
        if source is None:
            graph.links.new(shader.outputs[0], output.inputs[0])
        else:
            graph.links.new(source, emission.inputs["Color"])
            graph.links.new(emission.outputs[0], output.inputs[0])

    return show, slot


def gather(path):
    """Loads a model as one mesh at rest, remembering where each part lay."""
    bpy.ops.import_scene.gltf(filepath=path)
    parts = [o for o in bpy.context.scene.objects if o.type == "MESH"]
    for index, part in enumerate(parts):
        part.data = part.data.copy()
        points = np.empty(len(part.data.vertices) * 3)
        part.data.vertices.foreach_get("co", points)
        points = points.reshape(-1, 3)
        rest = part.data.attributes.new("Rest", "FLOAT_VECTOR", "POINT")
        rest.data.foreach_set("vector", (points + index * 1.37).ravel())
        part.data.transform(part.matrix_world)
        part.parent, part.matrix_world = None, Matrix.Identity(4)
        for name in [layer.name for layer in part.data.uv_layers]:
            part.data.uv_layers.remove(part.data.uv_layers[name])
    grains = {}
    for part in parts:
        longest = int(np.argmax(part.dimensions))
        scale = [2.2, 2.2, 2.2]
        scale[longest] = 0.16
        grains.setdefault(part.data.materials[0].name, scale)
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    return bpy.context.view_layer.objects.active, grains


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--size", type=int, default=1024)
    parser.add_argument("--samples", type=int, default=32)
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    started = time.perf_counter()
    kit.reset()
    model, grains = gather(options.source)
    model.name = os.path.splitext(os.path.basename(options.output))[0]

    bpy.ops.object.mode_set(mode="EDIT")
    bpy.ops.mesh.select_all(action="SELECT")
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=0.004)
    bpy.ops.object.mode_set(mode="OBJECT")

    surfaces = []
    for material in list(model.data.materials):
        shader = material.node_tree.nodes["Principled BSDF"].inputs
        values = (
            shader["Base Color"].default_value[:3],
            shader["Metallic"].default_value,
            shader["Roughness"].default_value,
        )
        surfaces.append(surface(material, *values, grains.get(material.name, (2.2, 0.16, 2.2))))

    scene = bpy.context.scene
    scene.render.bake.use_selected_to_active = False
    scene.render.bake.margin = 8
    scene.world = scene.world or bpy.data.worlds.new("World")
    scene.world.light_settings.distance = 0.4
    maps = {}
    for name, kind, samples in (
        ("color", "EMIT", options.samples),
        ("surface", "EMIT", options.samples),
        ("normal", "NORMAL", options.samples),
        ("ao", "AO", options.samples * 2),
    ):
        image = bpy.data.images.new(name, options.size, options.size, float_buffer=True, is_data=True)
        for show, slot in surfaces:
            show(name)
            slot.image = image
        scene.cycles.samples = samples
        bpy.ops.object.bake(type=kind)
        pixels = np.empty(options.size**2 * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        maps[name] = pixels.reshape(options.size, options.size, 4)[:, :, :3].copy()
        bpy.data.images.remove(image)

    maps["rough"] = maps.pop("surface")
    folder = os.path.dirname(os.path.abspath(options.output))
    images = kit.save_maps(model.name, maps, folder)
    tint = model.data.color_attributes.get("Color") or model.data.color_attributes.new("Color", "BYTE_COLOR", "CORNER")
    tint.data.foreach_set("color", np.ones(len(tint.data) * 4, dtype=np.float32))
    model.data.materials.clear()
    model.data.materials.append(kit.pbr_material(model.name, images))
    for polygon in model.data.polygons:
        polygon.material_index = 0
    size = kit.export(model, os.path.abspath(options.output))
    print(
        json.dumps(
            {"triangles": kit.triangles(model), "bytes": size, "seconds": round(time.perf_counter() - started, 2)}
        )
    )


main()
