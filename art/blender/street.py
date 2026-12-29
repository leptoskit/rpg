"""Pictures of a character in the village sun, for judging them against the art direction.

    blender --background --factory-startup --python-exit-code 1 --python art/blender/street.py -- \\
        MODEL.glb OUT_FOLDER SHOTS.json

SHOTS is a list of objects. Each needs `out` and takes, all optional:
`clip`, `time`, `light` ("noon" or "golden"), `yaw`, `distance`, `aim`,
`pitch`, `fov`, `size`, `blur` (f-stop), `solid` (true for solid black),
`bone` (aim at this bone, `aim` metres above it), `turn` (which way he faces), `frames` (a whole loop, walking), and
`samples`. One run loads the model once, so ask for many pictures together.

The numbers for sun, sky and ground come from the light tables in
docs/art-direction.md. The face gets the fill those rules ask for.
"""

import json
import math
import os
import sys

import bpy
from mathutils import Euler, Vector

LIGHTS = {
    # sun height, key colour, sky overhead, sky at the horizon, light from the ground, haze
    "noon": (64, "FFF4E2", "5E93C4", "DCE3DE", "C98F66", "DCE3DE"),
    "golden": (8, "FFB066", "6C86AE", "FFCF8A", "C98F66", "EDB987"),
}
ADAPTED = {"noon": 1.0, "golden": 0.45}  # how much of the sun's colour is left once the picture is graded
SHADE = 1 / 3  # brightness of open shade when full sun is 1
BOUNCE = 0.8  # light from the ground as a share of that; EEVEE's own bounce adds the rest
FACE_FILL = 0.26  # what the fill adds on him, to bring his face to 2 : 1


def srgb(code):
    value = [int(code[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in value]


class Nodes:
    """Shorthand for building a material."""

    def __init__(self, name):
        self.material = bpy.data.materials.new(name)
        self.material.use_nodes = True
        self.tree = self.material.node_tree
        self.surface = self.tree.nodes["Principled BSDF"]

    def add(self, kind, inputs=(), **settings):
        node = self.tree.nodes.new(kind)
        for key, value in settings.items():
            setattr(node, key, value)
        for key, value in dict(inputs).items():
            if isinstance(value, bpy.types.NodeSocket):
                self.tree.links.new(value, node.inputs[key])
            else:
                node.inputs[key].default_value = value
        return node

    def set(self, key, value):
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, self.surface.inputs[key])
        else:
            self.surface.inputs[key].default_value = value


def earth(name, light, dark, scale, bump, period=None, rough=0.95):
    """Mottled earth. With a `period` it repeats along Y, so a walk can loop."""
    n = Nodes(name)
    place = n.add("ShaderNodeNewGeometry").outputs["Position"]
    if period:
        split = n.add("ShaderNodeSeparateXYZ", {0: place})
        around = n.add("ShaderNodeMath", {0: split.outputs[1], 1: 2 * math.pi / period}, operation="MULTIPLY").outputs[0]
        size = period / (2 * math.pi)
        ring = [n.add("ShaderNodeMath", {0: n.add("ShaderNodeMath", {0: around}, operation=op).outputs[0], 1: size}, operation="MULTIPLY").outputs[0]
                for op in ("COSINE", "SINE")]
        height = n.add("ShaderNodeMath", {0: split.outputs[2], 1: ring[1]}, operation="ADD").outputs[0]
        place = n.add("ShaderNodeCombineXYZ", {0: split.outputs[0], 1: ring[0], 2: height}).outputs[0]
    big = n.add("ShaderNodeTexNoise", {"Vector": place, "Scale": scale, "Detail": 5.0, "Roughness": 0.6})
    fine = n.add("ShaderNodeTexNoise", {"Vector": place, "Scale": scale * 14, "Detail": 3.0})
    both = n.add("ShaderNodeMath", {0: big.outputs[0], 1: n.add("ShaderNodeMath", {0: fine.outputs[0], 1: 0.35}, operation="MULTIPLY").outputs[0]}, operation="ADD")
    ramp = n.add("ShaderNodeMapRange", {0: both.outputs[0], 1: 0.45, 2: 0.95})
    color = n.add("ShaderNodeMix", {0: ramp.outputs[0], 6: (*srgb(dark), 1), 7: (*srgb(light), 1)}, data_type="RGBA")
    n.set("Base Color", color.outputs[2])
    n.set("Roughness", rough)
    n.set("Normal", n.add("ShaderNodeBump", {"Height": both.outputs[0], "Strength": bump, "Distance": 0.02}).outputs[0])
    return n.material


def plain(name, color, rough=0.95, glow=0.0):
    n = Nodes(name)
    n.set("Base Color", (*srgb(color), 1))
    n.set("Roughness", rough)
    n.set("Emission Color", (*srgb(color), 1))
    n.set("Emission Strength", glow)
    return n.material


def block(name, material, corners, low, high):
    """An upright slab over a rectangle on the ground, with rounded edges."""
    (x0, y0), (x1, y1) = corners
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2, (y0 + y1) / 2, (low + high) / 2))
    obj = bpy.context.object
    obj.name, obj.scale = name, (x1 - x0, y1 - y0, high - low)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bevel = obj.modifiers.new("round", "BEVEL")
    bevel.width, bevel.segments = 0.06, 4
    obj.data.materials.append(material)
    return obj


def street(period):
    """A swept path, a long earthen wall, a house and the forest, all kept plain."""
    bpy.ops.mesh.primitive_plane_add(size=160)
    bpy.context.object.data.materials.append(earth("path", "CB946B", "B47A54", 2.3, 0.35, period))
    wall = earth("wall", "BF7051", "AF6143", 1.3, 0.25, period)
    thatch = earth("thatch", "C9A35C", "8C7A5E", 5.0, 0.8, period)
    block("wall", wall, ((-4.4, -40), (-4.0, 40)), -0.2, 1.75)
    block("coping", thatch, ((-4.65, -40), (-3.75, 40)), 1.68, 1.92)
    block("house", wall, ((1.5, 13), (9, 18)), -0.2, 2.5)
    bpy.ops.mesh.primitive_cone_add(vertices=4, radius1=6.4, radius2=1.6, depth=2.8, location=(5.2, 15.5, 3.7), rotation=(0, 0, math.pi / 4))
    bpy.context.object.scale = (1.15, 0.85, 1)
    bpy.context.object.data.materials.append(thatch)
    leaves = [plain("leaf", c, 0.9, 0.16) for c in ("5C7258", "6B8159", "64795A")]  # far enough off to be pale
    import random

    rng = random.Random(4)
    for i in range(46):
        x, size = -46 + i * 2.05 + rng.uniform(-0.8, 0.8), rng.uniform(2.6, 5.0)
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=size, location=(x * 1.7, 74 + rng.uniform(-3, 5), size * 0.5 + rng.uniform(0, 1.5)))
        obj = bpy.context.object
        obj.scale.z = rng.uniform(0.9, 1.5)
        lump = obj.modifiers.new("lump", "DISPLACE")
        lump.texture = bpy.data.textures.get("lumps") or bpy.data.textures.new("lumps", "CLOUDS")
        lump.texture.noise_scale, lump.strength = 1.1, 1.5
        obj.data.materials.append(leaves[i % 3])
        obj.data.polygons.foreach_set("use_smooth", [True] * len(obj.data.polygons))


def light(name, sun_from):
    """Sun, sky and bounce. A matte surface facing the sun shows its own colour."""
    height, key, top, edge, ground, _ = LIGHTS[name]
    scene = bpy.context.scene
    for obj in [o for o in scene.objects if o.type == "LIGHT"]:
        bpy.data.objects.remove(obj)

    def even(color):
        """The hue of a light, at a brightness of one."""
        r, g, b = srgb(color)
        level = 0.2126 * r + 0.7152 * g + 0.0722 * b
        return [r / level, g / level, b / level]

    a = math.radians(height)
    way = Vector((math.cos(a) * math.sin(sun_from), -math.cos(a) * math.cos(sun_from), math.sin(a)))
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    # The eye gets used to warm light: lit surfaces stay close to their own colour.
    sun.data.color = [1 + ADAPTED[name] * (c - 1) for c in even(key)]
    sun.data.shadow_maximum_resolution = 0.0002
    sun.data.use_shadow_jitter = True  # or shadows end in small teeth, which look like stubble up close
    sun.data.energy = math.pi * (1 - SHADE)
    sun.data.angle = math.radians(1.0 if name == "noon" else 2.0)
    sun.rotation_euler = way.to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(sun)

    world = bpy.data.worlds.new("sky")
    world.use_nodes = True
    tree = world.node_tree
    view = tree.nodes.new("ShaderNodeTexCoord")
    up = tree.nodes.new("ShaderNodeSeparateXYZ")
    tree.links.new(view.outputs["Generated"], up.inputs[0])

    def gradient(stops):
        ramp = tree.nodes.new("ShaderNodeValToRGB")
        shift = tree.nodes.new("ShaderNodeMapRange")
        shift.inputs[1].default_value = -1.0
        tree.links.new(up.outputs[2], shift.inputs[0])
        tree.links.new(shift.outputs[0], ramp.inputs[0])
        while len(ramp.color_ramp.elements) < len(stops):
            ramp.color_ramp.elements.new(0.5)
        for element, (at, color) in zip(ramp.color_ramp.elements, stops):
            element.position, element.color = (at + 1) / 2, (*color, 1)
        return ramp.outputs[0]

    seen = gradient([(-0.1, srgb(edge)), (0.02, srgb(edge)), (0.35, [(p + q) / 2 for p, q in zip(srgb(top), srgb(edge))]), (0.9, srgb(top))])
    dim = lambda color, k: [k * c for c in even(color)]
    cool = [0.7 * p + 0.3 * q for p, q in zip(even(top), even(edge))]
    felt = gradient([(-1.0, dim(ground, SHADE * BOUNCE)), (-0.05, dim(ground, SHADE * BOUNCE)), (0.05, [SHADE * 1.1 * c for c in cool]), (0.9, [SHADE * 1.1 * c for c in cool])])
    which = tree.nodes.new("ShaderNodeLightPath")
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    tree.links.new(which.outputs["Is Camera Ray"], mix.inputs[0])
    tree.links.new(felt, mix.inputs[6])
    tree.links.new(seen, mix.inputs[7])
    tree.links.new(mix.outputs[2], tree.nodes["Background"].inputs[0])
    scene.world = world
    return way


def fill(camera, aim, sky):
    """A broad soft fill beside the camera, as from a sunlit wall, and a sky rim from above and behind."""
    away = (camera.location - aim).normalized()
    side = away.cross(Vector((0, 0, 1))).normalized()
    for name, spot, size, share, color in (
        ("fill", aim + away * 2.2 + side * 0.9 + Vector((0, 0, 0.9)), 1.7, FACE_FILL, [1.0, 0.76, 0.54]),
        ("rim", aim - away * 1.8 - side * 0.7 + Vector((0, 0, 1.9)), 1.6, 0.07, [0.5 + 0.5 * c / max(srgb(sky)) for c in srgb(sky)]),
    ):
        lamp = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        lamp.data.size, lamp.data.color = size, color
        far = (spot - aim).length
        lamp.data.energy = share * math.pi * math.pi * far * far
        lamp.location = spot
        lamp.rotation_euler = (spot - aim).to_track_quat("Z", "Y").to_euler()
        lamp.data.use_shadow = name == "fill"
        lamp.data.use_shadow_jitter = True
        lamp.data.shadow_maximum_resolution = 0.0002
        bpy.context.scene.collection.objects.link(lamp)


def play(clip):
    """Puts one clip on the skeleton and on every mesh with face shapes."""
    for obj in bpy.context.scene.objects:
        holders = [obj] if obj.type == "ARMATURE" else [obj.data.shape_keys] if obj.type == "MESH" and obj.data.shape_keys else []
        for holder in holders:
            data = holder.animation_data
            if data is None:
                continue
            tracks = [t for t in data.nla_tracks]
            chosen = next((t.strips[0] for t in tracks if t.name == clip or t.strips[0].name.startswith(clip)), None)
            for t in tracks:
                t.mute = True
            if chosen:
                data.action = chosen.action
                data.action_slot = chosen.action_slot


def show(scene, seconds):
    at = seconds * scene.render.fps
    scene.frame_set(int(at), subframe=at % 1)
    bpy.context.view_layer.update()


def shoot(model, folder, shots):
    """Takes every shot in the list. See the top of this file for what a shot can say."""
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = 30  # before the import, which turns seconds into frames
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(model))
    him = bpy.data.objects.new("him", None)
    scene.collection.objects.link(him)
    skins = [o for o in scene.objects if o.type == "MESH"]
    bones = next(o for o in scene.objects if o.type == "ARMATURE")
    for obj in list(scene.objects):
        if obj.parent is None and obj is not him:
            obj.parent = him
    # Only the nearest level is shown.
    for obj in skins:
        obj.hide_render = "_lod" in obj.name and not obj.name.split("_lod")[1].startswith("0") or obj.name.startswith("Icosphere")
    street(next((s["ground"] for s in shots if "ground" in s), None))
    set_ = [o for o in scene.objects if o.type == "MESH" and o not in skins]
    black = plain("black", "000000", 1.0)
    black.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.0
    own = {o: [s.material for s in o.material_slots] for o in skins}

    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.use_raytracing = True
    scene.eevee.shadow_ray_count = 2
    scene.view_settings.view_transform = "Standard"  # sunlit surfaces show their own colour; Khronos Neutral crushes dark skin
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.sensor_fit = "VERTICAL"
    scene.collection.objects.link(camera)
    scene.camera = camera

    for shot in shots:
        solid = shot.get("solid", False)
        play(shot.get("clip", "idle"))
        him.rotation_euler.z = math.radians(shot.get("turn", 0))
        yaw, pitch = math.radians(shot.get("yaw", 0)), math.radians(shot.get("pitch", 4))
        aim = Vector((*shot.get("beside", (0, 0)), shot.get("aim", 0.64)))
        him.location.y = 0
        if "bone" in shot:
            show(scene, shot.get("time", 0.0))
            aim += bones.matrix_world @ bones.pose.bones[shot["bone"]].head
        far = shot.get("distance", 4.2)
        camera.location = aim + far * Vector((math.sin(yaw) * math.cos(pitch), -math.cos(yaw) * math.cos(pitch), math.sin(pitch)))
        camera.rotation_euler = Euler((math.pi / 2 - pitch, 0, yaw))
        camera.data.angle_y = math.radians(shot.get("fov", 20))
        camera.data.dof.use_dof = "blur" in shot
        camera.data.dof.focus_distance = far - 0.09
        camera.data.dof.aperture_fstop = shot.get("blur", 4)
        name = shot.get("light", "noon")
        light(name, math.radians(shot.get("sun", 42)))
        fill(camera, aim, LIGHTS[name][2])
        for obj in skins:
            for slot, material in zip(obj.material_slots, own[obj]):
                slot.material = black if solid else material
        for obj in set_:
            obj.hide_render = solid
        scene.render.film_transparent = False
        if solid:
            scene.world = bpy.data.worlds.new("white")
            scene.world.use_nodes = True
            scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.9, 0.9, 0.9, 1)
        scene.eevee.taa_render_samples = shot.get("samples", 48)
        scene.render.resolution_x, scene.render.resolution_y = shot.get("size", (560, 760))
        frames = range(shot["frames"]) if "frames" in shot else [None]
        for f in frames:
            seconds = shot.get("time", 0.0) + (f / shot.get("rate", 30) if f is not None else 0)
            show(scene, seconds)
            if "speed" in shot:  # the camera walks with him
                forward = -shot["speed"] * seconds
                him.location.y = forward
                camera.location.y = (aim + far * Vector((0, -math.cos(yaw) * math.cos(pitch), 0))).y + forward
                for lamp in ("fill", "rim"):
                    if f:
                        scene.objects[lamp].location.y -= shot["speed"] / shot.get("rate", 30)
            out = shot["out"] if f is None else f"{shot['out']}_{f:03d}.png"
            scene.render.filepath = os.path.join(os.path.abspath(folder), out)
            bpy.ops.render.render(write_still=True)
        print("made", shot["out"], flush=True)


def main():
    model, folder, shots = sys.argv[sys.argv.index("--") + 1 :][:3]
    with open(shots) as file:
        shoot(model, folder, json.load(file))


if __name__ == "__main__":
    main()
