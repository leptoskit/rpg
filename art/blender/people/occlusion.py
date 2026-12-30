"""Attach indirect-light visibility to glTF, independently of the base colour."""

import bpy
import numpy as np
from mathutils import Vector


def cloth_samples(tree, samples):
    """Cosine-weight the sky visible within 38 mm of each cloth vertex."""
    phase = np.arange(16) + 0.5
    angle = phase * (np.pi * (3 - np.sqrt(5)))
    r = np.sqrt(phase / len(phase))
    rays = [
        Vector(p)
        for p in np.stack((r * np.cos(angle), r * np.sin(angle), np.sqrt(1 - r * r)), 1)
    ]
    values = []
    for point, normal in samples:
        start = point + normal * 0.0001
        rot = normal.to_track_quat("Z", "Y")
        count = sum(tree.ray_cast(start, rot @ d, 0.038)[0] is not None for d in rays)
        values.append(1 - 0.85 * count / len(rays))
    return np.array(values)


def attach(tree, image, uv=None):
    output = bpy.data.node_groups.get("glTF Material Output")
    if output is None:
        output = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        output.interface.new_socket(
            name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat"
        )
    group = tree.nodes.new("ShaderNodeGroup")
    group.node_tree = output
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    if uv:
        coords = tree.nodes.new("ShaderNodeUVMap")
        coords.uv_map = uv
        tree.links.new(coords.outputs[0], tex.inputs["Vector"])
    tree.links.new(tex.outputs["Color"], group.inputs["Occlusion"])
    return tex


def visibility(mesh, values, *, materials=None, reflections=False):
    """Use the spare UV set to interpolate per-vertex visibility on a shared ramp."""
    name = "Lid visibility" if reflections else "Ambient visibility"
    ramp = bpy.data.images.get(name)
    if ramp is None:
        ramp = bpy.data.images.new(name, 32, 4, alpha=reflections, is_data=True)
        texels = np.broadcast_to(
            np.linspace(0, 1, 32)[None, :, None], (4, 32, 4)
        ).copy()
        if reflections:
            ramp.alpha_mode = "CHANNEL_PACKED"
        else:
            texels[:, :, 3] = 1
        ramp.pixels.foreach_set(texels.astype("f").ravel())
        ramp.pack()
    indices = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", indices)
    uv = np.column_stack(
        ((0.5 + 31 * np.clip(values[indices], 0, 1)) / 32, np.full(len(indices), 0.5))
    )
    mesh.uv_layers.new(name=name).data.foreach_set("uv", uv.astype("f").ravel())
    for mat in mesh.materials if materials is None else materials:
        tree = mat.node_tree
        tex = attach(tree, ramp, name)
        if reflections:
            # glTF takes occlusion from red and specular weight from alpha.
            # Blender's unit-strength dielectric has a specular level of 0.5.
            level = tree.nodes.new("ShaderNodeMath")
            level.operation = "MULTIPLY"
            level.inputs[1].default_value = 0.5
            tree.links.new(tex.outputs["Alpha"], level.inputs[0])
            shader = tree.nodes["Principled BSDF"]
            tree.links.new(level.outputs[0], shader.inputs["Specular IOR Level"])
