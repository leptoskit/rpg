"""Grow a spreading bush and an upright sapling from scanned leaf blades."""

import math

import bpy
import numpy as np
from place import materials
from place.geometry import Batch, unit
from place.plants import UP


def blade(batch, origin, angle, length, inclination, twist, tint, steps, inset=1.0):
    # Follow one midrib in Poly Haven's Pachira scan. The mesh cuts the outline
    # inside the photographed margin. Each blade bends and rolls on its own.
    # With `inset` below one the cut stays clear of the paler ground round the
    # leaf, which shows as a rim when the colour is lifted.
    v = np.linspace(0, 1, steps)
    u = np.array([-1, 0, 1])
    side = unit(angle + math.pi / 2)
    axis = unit(angle) * math.cos(inclination) + UP * math.sin(inclination)
    path = origin + np.outer(v * length, axis) + np.outer(v * (1 - v) * length * 0.58, UP)
    width = 0.034 + 0.137 * np.sin(v * math.pi) ** 0.85
    if length > 0.22:
        width *= 0.61
        path += np.outer(-(v**3) * length * 0.41, UP)
    roll = v * twist
    edge = np.outer(np.cos(roll), side) + np.outer(np.sin(roll), np.cross(axis, side))
    vertices = path[:, None, :] + length * width[:, None, None] * edge[:, None, :] * u[None, :, None]
    vertices[:, 1] -= 0.021 * length * UP
    across = (u[None, :, None] * width[:, None, None]) * (inset * np.array([315, 84]))
    uv = [294, 1024 - 383] + np.outer(v, [-88, 330])[:, None, :] + across
    batch.grid(vertices, tint, uv / 1024)


def build(folder, tall):
    stems, leaves = Batch(), Batch()
    rng = np.random.default_rng(582 if tall else 857)
    tint = [0.136, 0.082, 0.04]
    height = 1.91 if tall else 1.19
    t = np.linspace(0, 1, 23)
    trunk = np.stack([0.031 * np.sin(6 * t), 0.025 * np.sin(8 * t), height * t], -1)
    stems.tube(trunk, 0.036 * (1 - t) + 0.003, tint, 9, caps=False)
    for j in range(24):
        angle = j * 2.4 + rng.normal(0, 0.18)
        base = trunk[3 + j * 18 // 24]
        length = rng.uniform(0.24, 0.38) if tall else rng.uniform(0.37, 0.67)
        length *= 1 - 0.52 * (j / 24) ** 4
        end = base + unit(angle) * length + UP * rng.uniform(0.07, 0.31)
        mid = 0.5 * (base + end) + unit(angle + 1.57) * rng.normal(0, 0.043) - UP * 0.033
        stems.tube([base, mid, end], [0.014, 0.008, 0.002], tint, 6, caps=False)
        for k in range(5):
            start = mid + (end - mid) * k * 0.25
            hand = angle + 1.28 * (-1) ** k
            tip = start + unit(hand) * rng.uniform(0.077, 0.19) + UP * rng.uniform(0.011, 0.16)
            stems.tube([start, tip], [0.004, 0.0015], tint, 4, caps=False)
            for i in range(7):
                pos = start + (tip - start) * (i + 1) / 7
                blade(
                    leaves,
                    pos,
                    hand + i * 2.4,
                    rng.uniform(0.101, 0.166),
                    rng.uniform(-0.8, 0.61),
                    rng.uniform(-1.1, 1.1),
                    np.array([0.91, 1, 0.92]) * rng.uniform(0.69, 1.3),
                    10,
                )
    stems.make("twigs", materials.material("wood"))
    leaves.make("blades", material(folder))


def material(folder):
    mat = materials.material("broad leaves", rough=0.29)
    tree = mat.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(
        str(folder / "sources/pachira_aquatica_01/textures/pachira_aquatica_01_leaves_diff_1k.jpg")
    )
    pigment = materials.mix(tree, tex.outputs[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    tree.links.new(pigment, tree.nodes["Principled BSDF"].inputs["Base Color"])
    thin = next(n for n in tree.nodes if n.type == "BSDF_TRANSLUCENT")
    tree.links.new(pigment, thin.inputs[0])
    return mat


def spear(batch, origin, angle, length, lift, twist, tint, inset=1.0):
    """Distant blade. Clip a diamond from the same photograph."""
    axis = unit(angle) * math.cos(lift) + UP * math.sin(lift)
    lateral = unit(angle + math.pi / 2)
    side = (math.cos(twist) * lateral + math.sin(twist) * np.cross(axis, lateral)) * length * 0.173
    end = origin + axis * length
    mid = origin + axis * length * 0.47 + UP * length * 0.091
    across = inset * np.array([54, 14])
    batch.grid(
        [[origin, mid - side], [mid + side, end]],
        tint,
        np.array([[[294, 641], [252, 806] - across], [[252, 806] + across, [206, 971]]]) / 1024,
    )
