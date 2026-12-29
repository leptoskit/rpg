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
import bpy
import kit
from kit import smoothstep, srgb
from mathutils import Matrix, Vector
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
        "afternoon", (SHED, -11.8, -8.2, 1.55), (SHED, -1.4, 0.0, 2.85), 46, (1600, 900),
        [(SHED, -5.4, -3.4, ADULT), (SHED, -4.8, -3.9, BOY), (SHED, 0.6, -0.9, ADULT)],
    ),
    "shed_boy": ("afternoon", (SHED, -9.4, -1.9, 1.15), (SHED, -1.0, 0.1, 2.35), 58, (1600, 900), []),
    "shed_inside": ("afternoon", (SHED, 2.75, -1.15, 1.15), (SHED, -3.6, 0.25, 1.55), 64, (1600, 900), []),
    "shed_noon": ("noon", (SHED, 7.0, -14.5, 1.55), (SHED, -0.3, 0.0, 2.75), 40, (1600, 900), []),
    "shed_gold": ("gold", (SHED, -13.5, -6.5, 1.15), (SHED, -1.2, 0.0, 3.0), 44, (1600, 900), []),
    "board": ("afternoon", (SHED, -5.42, -0.30, 0.46), (SHED, -5.24, -0.80, 0.13), 46, (1600, 900), []),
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
    for cx, cy, r in ((*TREE, 15.5), (SHED[0] - 0.6, SHED[1] - 1, 8.4), (*HOME, 12.0), *((a, b, 7.0) for a, b, _ in HUTS)):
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
            stand.put(f"forest/{names[rng.integers(len(names))]}_lod{level}", x, y, 0, rng.uniform(0, 360), rng.uniform(*size))
            placed += 1

    scatter(("iroko", "fork"), 110, 100, 7.0, (0.62, 1.0), 22)
    scatter(("oil", "oil", "young"), 80, 80, 2.4, (0.7, 1.1), 9)
    scatter(("plantain", "young", "young"), 90, 60, 1.8, (0.7, 1.1), 8)
    scatter(("fern", "fern", "fern", "broad"), 420, 46, 0.4, (0.9, 1.9), 5)
    scatter(("grass",), 900, 40, 0.1, (1.0, 2.4), 4)
    wall(focus)
    stand.put("forest/ceiba_lod0", *TREE, 0, 20)


def wall(focus):
    """The dark forest behind everything, as round crowns too far off to have leaves."""
    rng = np.random.default_rng(5)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1, location=(0, 0, -80))
    ball = bpy.context.object
    p = np.array([v.co[:] for v in ball.data.vertices])
    p *= (1 + 0.20 * kit.noise(p, 2.2, 5) + 0.13 * kit.noise(p, 6, 6) + 0.09 * kit.noise(p, 17, 7))[:, None]
    ball.data.vertices.foreach_set("co", p.astype(np.float32).ravel())
    ball.data.shade_smooth()
    ball.data.materials.append(flat("forest", srgb("2e4a2f")))
    for _ in range(170):
        a, r = rng.uniform(0, 2 * math.pi), rng.uniform(74, 112)
        x, y = focus[0] + r * math.cos(a), focus[1] + r * math.sin(a)
        if x < 48:
            continue  # the creek, and the sun
        size = rng.uniform(6, 11)
        obj = bpy.data.objects.new("crown", ball.data)
        obj.location, obj.scale = (x, y, size * 0.7), (size, size, size * rng.uniform(0.9, 1.5))
        obj.rotation_euler.z = rng.uniform(0, 6)
        bpy.context.scene.collection.objects.link(obj)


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
    eye, aim = local(*eye), local(*aim)
    light = LIGHT[when]
    scene = kit.reset()
    stand = Stand(options.root)
    if options.bare:
        bpy.ops.mesh.primitive_plane_add(size=300, location=(100, 100, 0))
        bpy.context.object.data.materials.append(flat("land", srgb("c98f66")))
        stand.put(f"shed/shed_lod{options.level}", *SHED)
    else:
        land()
        buildings(stand, options.level)
        grow(stand, SHED, eye)
    for place, x, y, height in people if not options.empty else []:
        figure(place[0] + x, place[1] + y, height)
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
    scene.eevee.use_raytracing = False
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
    parser.add_argument("--bare", action="store_true", help="the place alone on flat clay")
    parser.add_argument("--black", action="store_true", help="solid black against the sky")
    parser.add_argument("--empty", action="store_true", help="no figures")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    options.root = os.path.abspath(options.root)
    os.makedirs(options.out, exist_ok=True)
    for name in options.shots:
        shoot(name, options)


if __name__ == "__main__":
    main()
