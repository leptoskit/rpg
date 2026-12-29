"""Place directional tree projections in crossed pairs around the same root."""

import math

import bpy
import numpy as np
from place import materials
from place.plants import UP, cutout

from .views import NEAR, SIZE


def material(out):
    mat = materials.material("tree profiles", rough=0.36)
    tree = mat.node_tree
    n, l = tree.nodes, tree.links

    def texture(role):
        tex = n.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(out / f"woodland_{role}.png"), check_existing=True)
        if role != "colour":
            tex.image.colorspace_settings.name = "Non-Color"
        return tex.outputs

    colour, normal, arm = [texture(role) for role in ("colour", "normal", "arm")]
    base = materials.mix(tree, colour[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    # The red channel belongs to the real-time renderer. Cycles already
    # traces the branches against each other.
    rough = materials.channels(tree, arm[0])[1]
    shader = n["Principled BSDF"]
    l.new(base, shader.inputs["Base Color"])
    l.new(rough, shader.inputs["Roughness"])
    mapping = n.new("ShaderNodeNormalMap")
    l.new(normal[0], mapping.inputs["Color"])
    l.new(mapping.outputs[0], shader.inputs["Normal"])
    thin = next(node for node in n if node.type == "BSDF_TRANSLUCENT")
    l.new(base, thin.inputs[0])
    l.new(mapping.outputs[0], thin.inputs["Normal"])
    cutout(tree, colour["Alpha"])
    return mat


def plant(g, tree, root, turn, index, scale, tint, axis=UP, *, eye=(0, -12, 1.6)):
    # The two views meet at a fork. Keep the stems out of grazing angles.
    toward = np.array(eye) - root
    toward /= np.linalg.norm(toward)
    axis = axis.copy()
    if abs(axis @ toward) > 0.69:
        axis -= toward * (axis @ toward) * 0.64
        axis /= np.linalg.norm(axis)
    across_view = np.cross(axis, toward)
    across_view /= np.linalg.norm(across_view)
    faces = 2 if tree == NEAR else 1
    for face in range(faces):
        i = face if tree == NEAR else (index + face) % 8
        a = (face - (faces - 1) * 0.5) * math.pi / 4 + turn * 0.47
        x, y = tree.cell(i)
        right = math.cos(a) * across_view + math.sin(a) * np.cross(axis, across_view)
        right /= np.linalg.norm(right)
        pitch = tree.pitch * scale
        offset, z = tree.offset(i)
        mid = root + (offset * right + z * axis) * scale
        across = right * tree.width_px * pitch / 2
        up = axis * tree.height_px * pitch / 2
        uv = np.stack(np.meshgrid([x, x + tree.width_px], [SIZE - y - tree.height_px, SIZE - y]), axis=-1) / SIZE
        g.grid([[mid - across - up, mid + across - up], [mid - across + up, mid + across + up]], tint, uv)
