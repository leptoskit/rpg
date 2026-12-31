"""Place directional tree projections in crossed pairs around the same root."""

import math

import bpy
import numpy as np
from place import materials
from place.plants import UP, cutout

from .views import NEAR, SIZE, TREES

FOLD = math.radians(16)  # Each half of a crossed profile swings this far out of its sheet.
TWIST = math.radians(26)  # Its top stands this far round from its foot.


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


def view(uv):
    """The tree a profile shows and which of its views, read back from the corners of its cell."""
    left, low = uv[0, 0] * SIZE
    right, high = uv[1, 1] * SIZE
    for tree in TREES:
        if (round(right - left), round(high - low)) != (tree.width_px, tree.height_px):
            continue
        column = round((left - tree.left) / tree.width_px)
        row = round((SIZE - high - tree.top) / tree.height_px)
        if 0 <= column < tree.columns and 0 <= row * tree.columns + column < tree.count:
            return tree, row * tree.columns + column
    raise ValueError(f"no tree view has the cell {left:.0f}..{right:.0f} by {low:.0f}..{high:.0f}")


def cross(g, eyes, reach):
    """Stand up every profile that comes within `reach` of a point in `eyes`. The rest stay single sheets.

    A flat profile is edge-on to him at some step of his walk. Here it becomes two views a quarter turn apart
    about its own stem, each folded down the middle and twisted from foot to top, so no part of it is ever a line.
    `g` holds one quad for each profile, as `plant` makes them.
    """
    quads = np.asarray(g.v, float).reshape(-1, 2, 2, 3)
    uvs = np.asarray(g.uv, float).reshape(-1, 2, 2, 2)
    tints = np.asarray(g.c, float).reshape(-1, 2, 2, 3)
    marks = np.concatenate([quads.reshape(-1, 4, 3), quads.mean(axis=(1, 2))[:, None]], axis=1)
    gap = np.linalg.norm(marks[:, :, None] - np.asarray(eyes, float), axis=-1).min(axis=(1, 2))
    g.v, g.uv, g.c, g.f = [], [], [], []
    for quad, uv, tint, near in zip(quads, uvs, tints, gap < reach, strict=True):
        if not near:
            g.grid(quad, tint, uv)
            continue
        tree, index = view(uv)
        foot = quad[0].mean(axis=0)
        rise = quad[1].mean(axis=0) - foot
        side = (quad[0, 1] - quad[0, 0]) / 2
        width = np.linalg.norm(side)
        side /= width
        out = np.cross(side, rise)
        out /= np.linalg.norm(out)
        for k in range(2):
            fold = FOLD * (1 - 2 * k)
            points = []
            for v in (0, 0.5, 1):
                turn = k * math.pi / 2 + TWIST * (v - 0.5)
                wings = [width * (math.cos(a) * side + math.sin(a) * out) for a in (turn + math.pi - fold, turn + fold)]
                points.append([foot + rise * v + wings[0], foot + rise * v, foot + rise * v + wings[1]])
            x, y = tree.cell((index + 2 * k) % tree.count)
            u = x + tree.width_px * np.array([0, 0.5, 1])
            v = SIZE - y - tree.height_px * np.array([1, 0.5, 0])
            g.grid(points, tint[0, 0], np.stack(np.meshgrid(u, v), axis=-1) / SIZE)
