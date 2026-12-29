"""Pictures of the Meeting Shed and the Landing, standing in the village they belong to.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/places.py -- ART_DIR --shots opening square ...

ART_DIR holds the folders home, forest, shed and landing that the other scripts
wrote. Everything stands where the map in docs/story/world.md puts it: x is east
and y is north, in metres. The ground, the water and the grey figures are only
here to judge by. The plants are the game's own.
"""

import argparse
import json
import math
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bmesh
import bpy
import kit
import landing
from kit import smoothstep, srgb
from mathutils import Matrix, Vector
from mathutils.geometry import convex_hull_2d
from scene import LIGHT, figure, flat, haze_group, sky, through_haze
from village import distance_to

SHED, LANDING, TREE, HOME = (100, 124), (32, 92), (100, 100), (70, 126)
HUTS = [(130, 122, 170), (112, 146, 200), (62, 100, 80), (122, 70, 20), (44, 82, 60)]
FRONT = [(94.0, 124.0), (92.0, 118.0), (97.0, 110.0)]
PATHS = [
    [*FRONT, (100, 114)],
    [(100, 121), (100, 114)],
    [(84, 112), (74, 114.5), (67, 117), (56, 118), (50, 108), (46, 98), (40, 94)],
    [(67, 117), (67, 120)],
    [(94, 119), (84, 112)],
    [(100, 86), (96, 74), (95, 62)],
    [(114, 104), (124, 114), (130, 119)],
    [(107, 112), (110, 132), (112, 142)],
    [(110, 132), (134, 146), (152, 158)],
    [(86, 96), (72, 92), (60, 88), (48, 86)],
]

ADULT, BOY = 1.70, 1.25


def local(place, x, y, z):
    return (place[0] + x, place[1] + y, z)


# name: (light, eye, look at, lens as vertical degrees, size, figures)
SHOTS = {
    "opening": ("afternoon", (SHED, -5.34, -0.13, 0.42), (SHED, -5.09, -1.60, 0.20), 54, (1920, 1080), []),
    "square": ("afternoon", (SHED, -12.5, -29.5, 1.55), (SHED, 0.4, 0.0, 4.2), 31, (1920, 1080), []),
    "shed_scale": (
        "afternoon",
        (SHED, -11.8, -8.2, 1.55),
        (SHED, -1.4, 0.0, 2.85),
        46,
        (1600, 900),
        [(SHED, -5.4, -3.4, ADULT), (SHED, -4.8, -3.9, BOY), (SHED, 0.6, -0.9, ADULT)],
    ),
    "shed_boy": ("afternoon", (SHED, -9.4, -1.9, 1.15), (SHED, -1.0, 0.1, 2.35), 58, (1600, 900), []),
    "shed_inside": ("afternoon", (SHED, 2.75, -1.15, 1.15), (SHED, -3.6, 0.25, 1.55), 64, (1600, 900), []),
    "shed_noon": ("noon", (SHED, 7.0, -14.5, 1.55), (SHED, -0.3, 0.0, 2.75), 40, (1600, 900), []),
    "shed_gold": ("gold", (SHED, -13.5, -6.5, 1.15), (SHED, -1.2, 0.0, 3.0), 44, (1600, 900), []),
    "board": ("afternoon", (SHED, -5.42, -0.30, 0.46), (SHED, -5.24, -0.80, 0.13), 46, (1600, 900), []),
    "landing": ("gold", (LANDING, 10.4, 3.5, 1.16), (LANDING, 0.6, -2.35, 0.62), 41, (1920, 1080), []),
    "log": ("gold", (LANDING, -0.15, -5.75, 0.55), (LANDING, -9.0, -9.9, -0.35), 52, (1920, 1080), []),
    "landing_scale": (
        "gold",
        (LANDING, 10.0, -7.5, 1.55),
        (LANDING, 0.0, 1.0, 0.3),
        46,
        (1600, 900),
        [(LANDING, 3.0, -4.2, ADULT), (LANDING, 5.4, 0.6, BOY)],
    ),
    "net": ("gold", (LANDING, 2.75, 1.75, 0.98), (LANDING, 1.12, 0.78, 0.10), 44, (1600, 900), []),
    "shelter": ("gold", (LANDING, 5.9, 0.9, 1.15), (LANDING, 3.3, -2.5, 0.55), 56, (1600, 900), []),
    "canoes": ("gold", (LANDING, 5.8, 2.2, 1.45), (LANDING, -3.2, 5.0, -0.5), 48, (1600, 900), []),
    "trap": ("gold", (LANDING, -2.4, -7.6, 0.85), (LANDING, -6.6, -10.4, -0.45), 50, (1600, 900), []),
    "bank": ("afternoon", (LANDING, 3.6, 0.4, 1.15), (LANDING, -3.0, 0.9, -0.75), 52, (1600, 900), []),
    "landing_noon": ("noon", (LANDING, 12.0, 12.5, 6.5), (LANDING, -1.5, -1.0, -0.4), 46, (1600, 900), []),
    "drum": ("afternoon", (SHED, -3.9, -1.6, 1.15), (SHED, -1.7, 0.7, 0.72), 50, (1600, 900), []),
}


class Stand:
    """Loads each model once and stands linked copies of it about."""

    def __init__(self, root):
        self.root, self.ready = root, {}

    def put(self, file, x, y, z=0.0, turn=0.0, size=1.0):
        if file not in self.ready:
            before = set(bpy.data.objects)
            bpy.ops.import_scene.gltf(filepath=os.path.join(self.root, f"{file}.glb"))
            group = bpy.data.collections.new(file)
            for obj in set(bpy.data.objects) - before:
                for owner in list(obj.users_collection):
                    owner.objects.unlink(obj)
                group.objects.link(obj)
            self.ready[file] = group
        obj = bpy.data.objects.new(file, None)
        obj.instance_type, obj.instance_collection = "COLLECTION", self.ready[file]
        obj.location, obj.scale = (x, y, z), (size,) * 3
        obj.rotation_euler.z = math.radians(turn)
        bpy.context.scene.collection.objects.link(obj)
        return obj

    def node(self, file, name):
        """Where a named node of a loaded model is."""
        return next(o for o in self.ready[file].objects if o.name.split(".")[0] == name).matrix_world


def openness(x, y):
    """How bare the ground is: 1 on swept clay and paths, 0 under the trees."""
    p = np.stack([x, y], -1)
    ragged = 0.9 * kit.noise(np.stack([x, y, 0 * x], -1).reshape(-1, 3), 0.35, 3).reshape(x.shape)
    ragged += 0.4 * kit.noise(np.stack([x, y, 0 * x], -1).reshape(-1, 3), 1.3, 4).reshape(x.shape)
    path = distance_to(PATHS, p.reshape(-1, 2)).reshape(x.shape)
    bare = 1 - smoothstep(0.9, 2.3, path + 0.5 * ragged)
    for cx, cy, r in (
        (*TREE, 15.5),
        (SHED[0] - 0.6, SHED[1] - 1, 8.4),
        (*HOME, 12.0),
        *((a, b, 7.0) for a, b, _ in HUTS),
    ):
        bare = np.maximum(bare, 1 - smoothstep(r - 1.2, r + 1.4, np.hypot(x - cx, y - cy) + ragged))
    return bare


def land(west=10.0):
    """The village's ground: swept clay, and leaf litter under the trees. Only a backdrop."""
    xs, ys = np.arange(west, 190.1, 0.5), np.arange(30, 190.1, 0.5)
    gx, gy = np.meshgrid(xs, ys)
    bare = openness(gx, gy)
    z = 0.05 * (1 - bare) - 0.004
    mesh = bpy.data.meshes.new("land")
    rows, columns = gx.shape
    index = np.arange(rows * columns).reshape(rows, columns)
    quads = np.stack([index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]], -1).reshape(-1, 4)
    mesh.from_pydata(np.stack([gx, gy, z], -1).reshape(-1, 3), [], quads.tolist())
    rgba = np.repeat(bare.ravel()[:, None], 4, 1).astype(np.float32)
    mesh.color_attributes.new("bare", "FLOAT_COLOR", "POINT").data.foreach_set("color", rgba.ravel())
    mesh.shade_smooth()
    material = flat("land", (1, 1, 1), 0.92)
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = nodes["Principled BSDF"]
    where = nodes.new("ShaderNodeNewGeometry").outputs["Position"]

    def speckle(scale, detail, low, high):
        noise, ramp = nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeValToRGB")
        noise.inputs["Scale"].default_value, noise.inputs["Detail"].default_value = scale, detail
        links.new(where, noise.inputs["Vector"])
        for stop, color, at in zip(ramp.color_ramp.elements, (low, high), (0.32, 0.68)):
            stop.color, stop.position = (*srgb(color), 1), at
        links.new(noise.outputs[0], ramp.inputs[0])
        return ramp.outputs[0], noise.outputs[0]

    def mix(a, b, factor):
        node = nodes.new("ShaderNodeMix")
        node.data_type = "RGBA"
        for value, socket in ((a, "A"), (b, "B"), (factor, "Factor")):
            links.new(value, node.inputs[socket])
        return node.outputs["Result"]

    clay, _ = speckle(0.35, 5, "b57d58", "cf9870")
    grit, rough = speckle(9.0, 6, "a8704e", "d6a47c")
    litter, lumps = speckle(6.0, 8, "4a3a24", "77693c")
    share = nodes.new("ShaderNodeValue")
    share.outputs[0].default_value = 0.28
    attribute = nodes.new("ShaderNodeVertexColor")
    attribute.layer_name = "bare"
    split = nodes.new("ShaderNodeSeparateColor")
    links.new(attribute.outputs[0], split.inputs[0])
    links.new(mix(litter, mix(clay, grit, share.outputs[0]), split.outputs[0]), shader.inputs["Base Color"])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value, bump.inputs["Strength"].default_value = 0.012, 0.35
    links.new(rough, bump.inputs["Height"])
    links.new(bump.outputs[0], shader.inputs["Normal"])
    mesh.materials.append(material)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("land", mesh))
    return lumps


REACH = (-0.92, -0.39)  # the creek runs away to the south-west, and the sun goes down over it


def channel(x, y):
    """How far a place on the far side is from the middle of the reach, in metres."""
    return np.abs((x + 30) * -REACH[1] + (y + 13) * REACH[0])


def creek(stand):
    """Still brown water, the far bank, and the mangroves that hold both sides together."""
    x0, y0 = LANDING
    xs, ys = np.arange(-150, 14.1, 1.5), np.arange(-110, 110.1, 1.5)
    gx, gy = np.meshgrid(xs, ys)
    near = landing.ground(gx, np.clip(gy, -26, 26))
    far = smoothstep(26, 32, -gx + 1.6 * np.sin(gy / 7)) * smoothstep(12, 18, channel(gx, gy)) * 1.55 - 2.2
    x_low, x_high, y_low, y_high = landing.AREA
    inside = (gx > x_low + 1) & (gx < x_high - 0.1) & (gy > y_low + 1) & (gy < y_high - 1)
    z = np.where(gx < -14, far, near) - 0.05 - 0.5 * inside
    rows, columns = gx.shape
    index = np.arange(rows * columns).reshape(rows, columns)
    quads = np.stack([index[:-1, :-1], index[:-1, 1:], index[1:, 1:], index[1:, :-1]], -1).reshape(-1, 4)
    mesh = bpy.data.meshes.new("banks")
    mesh.from_pydata(np.stack([gx + x0, gy + y0, z], -1).reshape(-1, 3), [], quads.tolist())
    mesh.shade_smooth()
    mesh.materials.append(flat("banks", srgb("4b4744"), 0.55))
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("banks", mesh))

    bpy.ops.mesh.primitive_plane_add(size=1, location=(x0 - 118, y0, landing.WATER))
    water = bpy.context.object
    water.name = "water"
    water.scale = (260, 420, 1)
    material = flat("water", srgb("5c5a3c") * 0.55, 0.07)
    nodes, links = material.node_tree.nodes, material.node_tree.links
    where, bumped = nodes.new("ShaderNodeNewGeometry").outputs["Position"], None
    for scale, stretch, height in ((0.55, (1.0, 0.35, 1), 0.007), (3.2, (1.0, 0.5, 1), 0.0014)):
        turn, noise, bump = nodes.new("ShaderNodeMapping"), nodes.new("ShaderNodeTexNoise"), nodes.new("ShaderNodeBump")
        turn.inputs["Scale"].default_value = stretch
        links.new(where, turn.inputs[0])
        links.new(turn.outputs[0], noise.inputs["Vector"])
        noise.inputs["Scale"].default_value = scale
        bump.inputs["Distance"].default_value, bump.inputs["Strength"].default_value = height, 1.0
        links.new(noise.outputs[0], bump.inputs["Height"])
        if bumped:
            links.new(bumped, bump.inputs["Normal"])
        bumped = bump.outputs[0]
    links.new(bumped, nodes["Principled BSDF"].inputs["Normal"])
    water.data.materials.append(material)
    bpy.ops.object.lightprobe_add(type="PLANE", location=(x0 - 30, y0, landing.WATER + 0.005))
    probe = bpy.context.object
    probe.scale = (60, 60, 1)
    probe.data.influence_distance = 0.4

    rng = np.random.default_rng(23)

    def tree(x, y, size, level):
        stand.put(f"forest/mangrove_lod{level}", x0 + x, y0 + y, -0.95, rng.uniform(0, 360), size)

    for _ in range(170):
        x, y = -rng.uniform(26.5, 60), rng.uniform(-75, 90)
        if channel(x, y) > 19 + 0.10 * (-x - 29):
            tree(x, y, rng.uniform(0.7, 1.25), 1 if x > -40 else 2)
    for _ in range(80):  # the end of the reach, low and far away
        x, y = -rng.uniform(120, 145), rng.uniform(-90, -10)
        tree(x, y, rng.uniform(0.8, 1.1), 2)
    for k in range(26):  # our own side, up and down stream
        north = k % 2
        y = rng.uniform(17.5, 50) if north else -rng.uniform(18.5, 55)
        tree(
            float(landing.shore(np.clip(y, -26, 26))) + rng.uniform(-3.5, 4),
            y,
            rng.uniform(0.6, 1.0),
            0 if abs(y) < 30 else 1,
        )


def fringe_of_green(stand, eye):
    """Grass, ferns and young palms on the high ground, where nobody lands or walks."""
    rng = np.random.default_rng(29)
    keep = [(landing.SHELTER, 3.2), (landing.LOG, 2.0), ((6.0, 9.6), 2.6), ((5.2, -7.0), 2.6), ((3.4, 6.7), 2.6)]
    kinds = (
        ("grass", 260, 0.9, (0.8, 1.9)),
        ("fern", 46, 1.3, (0.7, 1.3)),
        ("broad", 16, 1.6, (0.7, 1.1)),
        ("young", 9, 3.2, (0.5, 0.8)),
    )
    for name, count, clear, size in kinds:
        for _ in range(count):
            x, y = rng.uniform(4.2, 13.8), rng.uniform(-19, 19)
            height = float(landing.ground(x, y))
            near = float(distance_to(landing.PATHS, np.array([[x, y]]))[0])
            tall = math.dist((x + LANDING[0], y + LANDING[1]), eye[:2]) > (3.0 if name != "grass" else 1.5) + clear
            if (
                height < -0.20
                or near < clear + 0.25
                or not tall
                or any(math.dist((x, y), k[:2]) < r + clear * 0.4 for k, r in keep)
            ):
                continue
            stand.put(
                f"forest/{name}_lod0",
                LANDING[0] + x,
                LANDING[1] + y,
                height - 0.01,
                rng.uniform(0, 360),
                rng.uniform(*size),
            )


def bail(stand, file):
    """Cuts the hulls out of the water. A canoe floats with its floor lower than the creek."""
    water = bpy.data.objects["water"]
    wells = bmesh.new()
    for obj in stand.ready[file].all_objects:
        if obj.type != "MESH" or not obj.name.startswith("canoe_") or "_net" in obj.name:
            continue
        hull = bmesh.new()
        hull.from_mesh(obj.data)
        hull.transform(Matrix.Translation((*LANDING, 0)) @ obj.matrix_world)
        everything = [*hull.verts, *hull.edges, *hull.faces]
        cut = bmesh.ops.bisect_plane(hull, geom=everything, plane_co=(0, 0, landing.WATER), plane_no=(0, 0, 1))
        rings, left = [], {e for e in cut["geom_cut"] if isinstance(e, bmesh.types.BMEdge)}
        beside = {}
        for edge in left:
            for vertex in edge.verts:
                beside.setdefault(vertex, []).append(edge)
        while left:
            ring, front = set(), [left.pop()]
            while front:
                for vertex in front.pop().verts:
                    ring.add(vertex.co.to_2d().freeze())
                    more = [edge for edge in beside[vertex] if edge in left]
                    left.difference_update(more)
                    front += more
            rings.append(np.array(sorted(ring)))
        # The longest ring is the outside of the hull. A long one within it is the inside.
        rings.sort(key=lambda ring: -np.ptp(ring, axis=0).max())
        for ring in rings[1:]:
            if np.ptp(ring, axis=0).max() < 0.5:
                continue
            order = [ring[k] for k in convex_hull_2d([Vector(q) for q in ring])]
            middle = np.mean(order, 0)
            # Half the thickness of the wall wider, so the edge hides in the wood.
            order = [q + 0.012 * (q - middle) / np.linalg.norm(q - middle) for q in order]
            low, high = ([wells.verts.new((*q, landing.WATER + z)) for q in order] for z in (-0.5, 0.5))
            wells.faces.new(low[::-1])
            wells.faces.new(high)
            for k in range(len(order)):
                wells.faces.new((low[k - 1], low[k], high[k], high[k - 1]))
        hull.free()
    mesh = bpy.data.meshes.new("wells")
    bmesh.ops.recalc_face_normals(wells, faces=wells.faces)
    wells.to_mesh(mesh)
    wells.free()
    cutter = bpy.data.objects.new("wells", mesh)
    bpy.context.scene.collection.objects.link(cutter)
    cutter.hide_render = True
    difference = water.modifiers.new("wells", "BOOLEAN")
    difference.operation, difference.solver, difference.object = "DIFFERENCE", "EXACT", cutter


def wet_look(stand, file):
    """What the engine's ground blend will do: the second vertex colour makes mud shine."""
    for obj in stand.ready[file].all_objects:
        if not obj.name.startswith("landing_ground"):
            continue
        names = [c.name for c in obj.data.color_attributes]
        for slot in obj.material_slots:
            material = slot.material.copy()
            obj.data.materials[slot.slot_index] = material
            nodes, links = material.node_tree.nodes, material.node_tree.links
            shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
            wet, split = nodes.new("ShaderNodeVertexColor"), nodes.new("ShaderNodeSeparateColor")
            wet.layer_name = names[1]
            links.new(wet.outputs[0], split.inputs[0])
            mix = nodes.new("ShaderNodeMix")
            # Wetness alone decides the shine. Clay and mud differ in their own, and the join would show.
            links.new(split.outputs[0], mix.inputs[0])
            # Even wet, mud is no mirror: its skin is broken, and the sky lies on it as a soft sheen.
            mix.inputs[2].default_value, mix.inputs[3].default_value = 0.92, 0.55
            links.new(mix.outputs[0], shader.inputs["Roughness"])
            shader.inputs["Specular IOR Level"].default_value = 0.20


def grow(stand, focus, eye, west=44.0):
    """The forest set, planted where feet do not go. `focus` is what the camera looks at."""
    rng = np.random.default_rng(17)

    def scatter(names, count, reach, clear, size, near=0.0, box=None):
        placed = 0
        for _ in range(count * 6):
            if placed == count:
                break
            a, r = rng.uniform(0, 2 * math.pi), math.sqrt(rng.uniform(near**2, reach**2))
            x, y = focus[0] + r * math.cos(a), focus[1] + r * math.sin(a)
            if not (west < x < 190 and 32 < y < 188):
                continue
            # The sun reaches the board every afternoon. Nothing tall has grown in its way.
            along, aside = (x - 94) * -0.914 + (y - 123) * -0.407, (x - 94) * 0.407 - (y - 123) * 0.914
            if near >= 8 and 0 < along < 45 and abs(aside) < 7:
                continue
            if math.dist((x, y), eye[:2]) < 3.2 + clear:
                continue
            ring = np.array([(0, 0), (clear, 0), (-clear, 0), (0, clear), (0, -clear)]) + (x, y)
            if openness(ring[:, 0], ring[:, 1]).max() > 0.45:
                continue
            level = 0 if r < 34 else 1 if r < 60 else 2
            stand.put(
                f"forest/{names[rng.integers(len(names))]}_lod{level}", x, y, 0, rng.uniform(0, 360), rng.uniform(*size)
            )
            placed += 1

    scatter(("iroko", "fork"), 110, 100, 7.0, (0.62, 1.0), 22)
    scatter(("oil", "oil", "young"), 80, 80, 2.4, (0.7, 1.1), 9)
    scatter(("plantain", "young", "young"), 90, 60, 1.8, (0.7, 1.1), 8)
    scatter(("fern", "fern", "fern", "broad"), 420, 46, 0.4, (0.9, 1.9), 5)
    scatter(("grass",), 900, 40, 0.1, (1.0, 2.4), 4)
    wall(stand, focus)
    stand.put("forest/ceiba_lod0", *TREE, 0, 20)


def wall(stand, focus):
    """The forest behind everything: the same trees, thick enough that no gap shows the horizon."""
    rng = np.random.default_rng(5)
    for names, count, near, far, size in (
        (("iroko", "fork", "iroko"), 230, 68, 122, (0.45, 0.95)),
        (("young", "plantain", "oil", "young"), 420, 50, 84, (1.0, 1.7)),
    ):
        for _ in range(count):
            a, r = rng.uniform(0, 2 * math.pi), rng.uniform(near, far)
            x, y = focus[0] + r * math.cos(a), focus[1] + r * math.sin(a)
            name, scale, turn = names[rng.integers(len(names))], rng.uniform(*size), rng.uniform(0, 360)
            if x < 52 or openness(np.array([x]), np.array([y]))[0] > 0.3:
                continue  # the creek, the sun and the village
            stand.put(f"forest/{name}_lod2", x, y, 0, turn, scale)


def buildings(stand, level):
    stand.put(f"shed/shed_lod{level}", *SHED)
    stand.put("home/home_lod0", *HOME)
    for x, y, turn in HUTS:
        stand.put("home/hut_lod1", x, y, 0, turn)
    # The board stands at its node, and nothing else is parented to the Shed.
    at = Matrix.Translation((*SHED, 0)) @ stand.node(f"shed/shed_lod{level}", "board")
    where = at.to_translation()
    stand.put("shed/board", *where, math.degrees(at.to_euler().z))


def shoot(name, options):
    when, eye, aim, lens, size, people = SHOTS[name]
    place, model = eye[0], "shed" if eye[0] == SHED else "landing"
    eye, aim = local(*eye), local(*aim)
    light = LIGHT[when]
    scene = kit.reset()
    stand = Stand(options.root)
    if options.bare:
        if place == SHED:  # the Landing brings its own ground
            bpy.ops.mesh.primitive_plane_add(size=300, location=(100, 100, 0))
            bpy.context.object.data.materials.append(flat("land", srgb("c98f66")))
        stand.put(f"{model}/{model}_lod{options.level}", *place)
    else:
        if place == LANDING:
            land(LANDING[0] + landing.AREA[1])
            creek(stand)
            stand.put(f"landing/landing_lod{options.level}", *LANDING)
            bail(stand, f"landing/landing_lod{options.level}")
            fringe_of_green(stand, eye)
            wet_look(stand, f"landing/landing_lod{options.level}")
        else:
            land()
        buildings(stand, options.level if place == SHED else 1)
        grow(stand, place, eye, 47.5 if place == LANDING else 44.0)
    for at, x, y, height in people if not options.empty else []:
        before = set(bpy.data.objects)
        figure(at[0] + x, at[1] + y, height)
        if place == LANDING:
            for obj in set(bpy.data.objects) - before:
                obj.location.z += float(landing.ground(x, y))
    group = haze_group(*light["haze"])
    for material in bpy.data.materials:
        if material.users and material.node_tree:
            if options.black:
                material.node_tree.nodes.clear()
                glow = material.node_tree.nodes.new("ShaderNodeEmission")
                glow.inputs[0].default_value = (0, 0, 0, 1)
                out = material.node_tree.nodes.new("ShaderNodeOutputMaterial")
                material.node_tree.links.new(glow.outputs[0], out.inputs[0])
            else:
                through_haze(material, group)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.angle, sun.data.color = light["power"], 0.012, tuple(0.45 * srgb(light["sun"]) + 0.55)
    h, a = math.radians(light["height"]), math.radians(light["azimuth"])
    toward = Vector((math.sin(a) * math.cos(h), math.cos(a) * math.cos(h), math.sin(h)))
    sun.rotation_euler = toward.to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    scene.world = sky(light)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.sensor_fit, camera.data.angle_y = "VERTICAL", math.radians(lens)
    camera.data.clip_start, camera.data.clip_end = 0.03, 600
    camera.location = eye
    camera.rotation_euler = (Vector(aim) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = options.samples
    # Rays for the creek's mirror alone. Let the walls trace the screen too, and they turn olive.
    scene.eevee.use_raytracing = place == LANDING and not options.bare
    scene.eevee.ray_tracing_method = "SCREEN"
    scene.eevee.ray_tracing_options.trace_max_roughness = 0.12
    scene.eevee.ray_tracing_options.resolution_scale = "1"
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.render.resolution_x, scene.render.resolution_y = (int(n * options.scale) for n in size)
    scene.render.filepath = os.path.join(os.path.abspath(options.out), f"{options.prefix}{name}.png")
    start = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    print(json.dumps({"shot": name, "seconds": round(time.perf_counter() - start, 1)}), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("root", help="the folder that holds home, forest, shed and landing")
    parser.add_argument("out")
    parser.add_argument("--shots", nargs="+", choices=sorted(SHOTS), default=["opening"])
    parser.add_argument("--level", type=int, default=0)
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--prefix", default="")
    parser.add_argument("--bare", action="store_true", help="the place alone, with no village round it")
    parser.add_argument("--black", action="store_true", help="solid black against the sky")
    parser.add_argument("--empty", action="store_true", help="no figures")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    options.root = os.path.abspath(options.root)
    os.makedirs(options.out, exist_ok=True)
    for name in options.shots:
        shoot(name, options)


if __name__ == "__main__":
    main()
