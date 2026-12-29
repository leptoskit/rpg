"""Blender check that air behind a transparent leaf is counted exactly once."""

import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scene
from place import plants


def check(out):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = "CYCLES"
    s.cycles.samples = 4
    s.cycles.use_denoising = False
    s.render.resolution_x = s.render.resolution_y = 32
    s.render.resolution_percentage = 100
    bpy.ops.object.camera_add(location=(0, 0, 4))
    s.camera = bpy.context.object
    air = scene.haze_group("AFBED0", 12)
    bpy.ops.mesh.primitive_plane_add(size=8)
    wall = scene.flat("wall", (0.25, 0.13, 0.08))
    bpy.context.object.data.materials.append(wall)
    tree = wall.node_tree
    emission = tree.nodes.new("ShaderNodeEmission")
    emission.inputs[0].default_value = (0.42, 0.16, 0.07, 1)
    tree.links.new(emission.outputs[0], tree.nodes["Material Output"].inputs[0])
    scene.through_haze(wall, air)

    def render(name):
        path = out / f"cycles_haze_{name}.png"
        s.render.filepath = str(path)
        bpy.ops.render.render(write_still=True)
        return np.array(bpy.data.images.load(str(path)).pixels[:]).reshape(32, 32, 4)

    plain = render("wall")
    bpy.ops.mesh.primitive_plane_add(size=4, location=(0, 0, 2))
    card = scene.flat("leaf", (0.08, 0.23, 0.04))
    bpy.context.object.data.materials.append(card)
    tree = card.node_tree
    uv = tree.nodes.new("ShaderNodeTexCoord").outputs["UV"]
    distance = tree.nodes.new("ShaderNodeVectorMath")
    distance.operation = "DISTANCE"
    tree.links.new(uv, distance.inputs[0])
    distance.inputs[1].default_value = (0.5, 0.5, 0)
    solid = tree.nodes.new("ShaderNodeMath")
    solid.operation = "GREATER_THAN"
    tree.links.new(distance.outputs["Value"], solid.inputs[0])
    solid.inputs[1].default_value = 0.11
    plants.cutout(tree, solid.outputs[0])
    scene.through_haze(card, air)
    leaf = render("hole")
    np.testing.assert_array_equal(leaf[12:20, 12:20], plain[12:20, 12:20])
    if np.array_equal(leaf[:4, :4], plain[:4, :4]):
        raise ValueError("No solid leaf around the aperture")
    print("Haze through the hole matches all 64 wall pixels", flush=True)


if __name__ == "__main__":
    check(Path(sys.argv[sys.argv.index("--") + 1]))
