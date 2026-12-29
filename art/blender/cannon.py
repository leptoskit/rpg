"""A ship's gun on a truck carriage: the plain shape, ready for dress.py.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/cannon.py -- OUT_DIR

Writes shape.glb, with every part separate. It has no textures: dress.py bakes
them, taking its iron, its wood and the way the grain runs from the materials
and parts made here. The barrel points along -Y.
"""

import argparse
import json
import math
import os
import sys
import time
from itertools import pairwise

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
import kit
from mathutils import Matrix

SIDES = (-1, 1)
AXLES = (-0.45, 0.55)  # front and back, along Y
AXLE_HEIGHT = 0.13
BARREL_HEIGHT = 0.62
BREECH = 0.75  # where the barrel starts, along Y
TRUNNION = -0.05  # where the barrel rests on the carriage, along Y

# Radius, and distance from the breech towards the muzzle.
BARREL = [
    (0, -0.10),  # the knob behind the breech
    (0.045, -0.10),
    (0.055, -0.06),
    (0.035, -0.02),
    (0.14, 0.0),
    (0.165, 0.02),  # the base ring
    (0.165, 0.05),
    (0.145, 0.065),
    (0.142, 0.42),
    (0.155, 0.43),  # the first band
    (0.155, 0.47),
    (0.132, 0.48),
    (0.122, 0.86),
    (0.134, 0.87),  # the second band
    (0.134, 0.90),
    (0.114, 0.91),
    (0.088, 1.62),
    (0.098, 1.64),  # the neck ring
    (0.098, 1.67),
    (0.086, 1.68),
    (0.105, 1.78),  # the muzzle
    (0.112, 1.82),
    (0.10, 1.845),
    (0, 1.845),
]

# Both seen from the side: Y and Z.
CHEEK = [
    (-0.62, 0.17),
    (-0.62, 0.30),
    (-0.60, 0.56),
    (-0.56, 0.60),
    (0.14, 0.60),  # steps down to the back
    (0.16, 0.50),
    (0.34, 0.50),
    (0.36, 0.40),
    (0.54, 0.40),
    (0.56, 0.30),
    (0.74, 0.30),
    (0.76, 0.17),
]
STRAP = [
    (-0.13, 0.655),
    (-0.125, 0.60),
    (-0.10, 0.60),  # under the arch, over the trunnion
    (-0.09, 0.64),
    (-0.05, 0.665),
    (-0.01, 0.64),
    (0, 0.60),
    (0.025, 0.60),
    (0.03, 0.655),  # back over the top
    (-0.01, 0.68),
    (-0.05, 0.69),
    (-0.09, 0.68),
]
BOLTS = [(-0.50, 0.50), (-0.50, 0.25), (0.05, 0.40), (0.25, 0.40), (0.45, 0.30), (0.65, 0.23)]

# Turns a shape made along Z to lie along another axis.
ALONG = {
    "x": Matrix.Rotation(math.pi / 2, 4, "Y"),
    "y": Matrix.Rotation(math.pi / 2, 4, "X"),  # upwards becomes -Y
    "z": Matrix(),
}

# --- Shapes --------------------------------------------------------------


def lathe(outline, segments, at, axis, closed=False):
    """Turns (radius, height) points once round their axis."""
    shape = bmesh.new()
    points = [shape.verts.new((radius, 0, height)) for radius, height in outline]
    edges = [shape.edges.new(pair) for pair in pairwise(points)]
    if closed:
        edges.append(shape.edges.new((points[-1], points[0])))
    bmesh.ops.spin(
        shape,
        geom=points + edges,
        axis=(0, 0, 1),
        cent=(0, 0, 0),
        angle=2 * math.pi,
        steps=segments,
        use_merge=True,
    )
    bmesh.ops.remove_doubles(shape, verts=shape.verts, dist=1e-5)
    shape.transform(Matrix.Translation(at) @ ALONG[axis])
    return shape


def torus(radius, thickness, segments, at, axis):
    """A ring with a six-sided section."""
    angles = [2 * math.pi * i / 6 for i in range(6)]
    section = [(radius + thickness * math.cos(a), thickness * math.sin(a)) for a in angles]
    return lathe(section, segments, at, axis, closed=True)


def cylinder(radius, length, segments, at, axis):
    shape = bmesh.new()
    bmesh.ops.create_cone(
        shape,
        cap_ends=True,
        segments=segments,
        radius1=radius,
        radius2=radius,
        depth=length,
    )
    shape.transform(Matrix.Translation(at) @ ALONG[axis])
    return shape


def box(size, at):
    shape = bmesh.new()
    bmesh.ops.create_cube(shape, size=1)
    shape.transform(Matrix.Translation(at) @ Matrix.Diagonal((*size, 1)))
    return shape


def plate(outline, middle, thickness):
    """A flat (y, z) outline, given thickness along X."""
    shape = bmesh.new()
    left = middle - thickness / 2
    face = shape.faces.new([shape.verts.new((left, y, z)) for y, z in outline])
    extruded = bmesh.ops.extrude_face_region(shape, geom=[face])["geom"]
    moved = [item for item in extruded if isinstance(item, bmesh.types.BMVert)]
    bmesh.ops.translate(shape, vec=(thickness, 0, 0), verts=moved)
    return shape


def dome(radius, at):
    """A bolt head: a small ball, flattened along X."""
    shape = bmesh.new()
    bmesh.ops.create_uvsphere(shape, u_segments=8, v_segments=4, radius=radius)
    shape.transform(Matrix.Translation(at) @ Matrix.Diagonal((0.6, 1, 1, 1)))
    return shape


# --- Parts ---------------------------------------------------------------


def plain_material(name, color, metallic, roughness):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"].inputs
    shader["Base Color"].default_value = (*color, 1)
    shader["Metallic"].default_value = metallic
    shader["Roughness"].default_value = roughness
    return material


def add_part(name, shape, material):
    bmesh.ops.recalc_face_normals(shape, faces=shape.faces)
    mesh = bpy.data.meshes.new(name)
    shape.to_mesh(mesh)
    shape.free()
    mesh.materials.append(material)
    part = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(part)
    return part


def apply(part, modifier):
    bpy.context.view_layer.objects.active = part
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def combine(part, shape, operation):
    """Cuts a shape out of a part ("DIFFERENCE") or joins it on ("UNION")."""
    tool = add_part("tool", shape, part.data.materials[0])
    modifier = part.modifiers.new("combine", "BOOLEAN")
    modifier.object = tool
    modifier.operation = operation
    modifier.solver = "EXACT"
    apply(part, modifier)
    bpy.data.objects.remove(tool)


def bevel(part, width, segments=1):
    """Takes the corner off every edge sharper than 30 degrees."""
    modifier = part.modifiers.new("bevel", "BEVEL")
    modifier.width = width
    modifier.segments = segments
    modifier.limit_method = "ANGLE"
    modifier.angle_limit = math.radians(30)
    apply(part, modifier)


# --- The gun -------------------------------------------------------------


def add_barrel(iron):
    barrel = add_part("barrel", lathe(BARREL, 28, (0, BREECH, BARREL_HEIGHT), "y"), iron)
    trunnions = cylinder(0.05, 0.62, 16, (0, TRUNNION, BARREL_HEIGHT), "x")
    combine(barrel, trunnions, "UNION")
    bore = cylinder(0.052, 1.5, 20, (0, -0.40, BARREL_HEIGHT), "y")
    combine(barrel, bore, "DIFFERENCE")
    touch_hole = cylinder(0.008, 0.1, 8, (0, BREECH - 0.12, BARREL_HEIGHT + 0.13), "z")
    combine(barrel, touch_hole, "DIFFERENCE")


def add_carriage(oak, oak_across, iron):
    for side in SIDES:
        x = side * 0.21
        cheek = add_part("cheek", plate(CHEEK, x, 0.09), oak)
        bevel(cheek, 0.012)  # before the notch, whose short edges would limit it
        combine(cheek, cylinder(0.054, 0.3, 16, (x, TRUNNION, BARREL_HEIGHT), "x"), "DIFFERENCE")
        add_part("strap", plate(STRAP, x, 0.06), iron)
        add_part("ring", torus(0.05, 0.011, 16, (side * 0.27, 0.1, 0.28), "x"), iron)
        for y, z in BOLTS:
            add_part("bolt", dome(0.02, (side * 0.255, y, z)), iron)
    bed = add_part("bed", box((0.40, 0.80, 0.05), (0, 0.14, 0.24)), oak)
    bevel(bed, 0.012)
    transom = add_part("transom", box((0.40, 0.10, 0.16), (0, -0.48, 0.34)), oak_across)
    bevel(transom, 0.012)
    for y in AXLES:
        axle = add_part("axle", box((0.66, 0.11, 0.11), (0, y, AXLE_HEIGHT)), oak_across)
        bevel(axle, 0.012)


def add_trucks(elm, iron):
    """The four small wheels."""
    for side in SIDES:
        for y in AXLES:
            truck = add_part("truck", cylinder(0.13, 0.09, 22, (side * 0.36, y, AXLE_HEIGHT), "x"), elm)
            bevel(truck, 0.012, segments=2)
            groove = torus(0.085, 0.012, 22, (side * 0.405, y, AXLE_HEIGHT), "x")
            combine(truck, groove, "DIFFERENCE")
            cap = add_part("cap", cylinder(0.035, 0.03, 8, (side * 0.415, y, AXLE_HEIGHT), "x"), iron)
            bevel(cap, 0.006)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = os.path.abspath(options.out)
    os.makedirs(out, exist_ok=True)
    start = time.perf_counter()
    kit.reset()

    # dress.py runs the grain one way for each material, so oak needs two.
    iron = plain_material("iron", (0.2, 0.205, 0.215), 1, 0.42)
    oak = plain_material("oak", (0.2, 0.085, 0.035), 0, 0.7)
    oak_across = plain_material("oak_across", (0.2, 0.085, 0.035), 0, 0.7)
    elm = plain_material("elm", (0.23, 0.11, 0.05), 0, 0.7)
    add_barrel(iron)
    add_carriage(oak, oak_across, iron)
    add_trucks(elm, iron)

    parts = list(bpy.context.scene.objects)
    for part in parts:
        part.data.shade_smooth()
        part.data.set_sharp_from_angle(angle=math.radians(35))
    path = os.path.join(out, "shape.glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB")
    report = {
        "parts": len(parts),
        "triangles": sum(kit.triangles(part) for part in parts),
        "bytes": os.path.getsize(path),
        "seconds": round(time.perf_counter() - start, 2),
    }
    print(json.dumps(report))


main()
