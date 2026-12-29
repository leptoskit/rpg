"""Attach indirect-light visibility to glTF, independently of the base colour."""

import bpy
import numpy as np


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


def visibility(mesh, values, *, materials=None):
    """Use the spare UV set to interpolate per-vertex visibility on a shared ramp."""
    name = "Ambient visibility"
    ramp = bpy.data.images.get(name)
    if ramp is None:
        ramp = bpy.data.images.new(name, 32, 4, alpha=False, is_data=True)
        texels = np.broadcast_to(
            np.linspace(0, 1, 32)[None, :, None], (4, 32, 4)
        ).copy()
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
        attach(mat.node_tree, ramp, name)
