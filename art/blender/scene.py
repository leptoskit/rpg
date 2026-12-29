"""Sunlit pictures of the village buildings, from places a player will stand.

    blender --background --factory-startup --python-exit-code 1 \
        --python art/blender/scene.py -- MODELS OUT_DIR --shots street_gold court wall_half ...

MODELS is the folder home.py wrote. The sun, sky and haze come from the light
tables in docs/art-direction.md. The ground, the forest and the grey figures
are only here to judge by, and are not game assets. The figures stand 1.70 m
and 1.25 m, which are an adult and the boy.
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
from home import HOME_PATHS
from kit import srgb
from mathutils import Vector

LIGHT = {
    # Azimuth is where the sun stands, in degrees from north, going east.
    "gold": {
        "sun": "FFB066",
        "power": 3.6,
        "height": 8,
        "azimuth": 247,
        "fill": 1.35,
        "bounce": 0.9,
        "haze": ("EDB987", 900),
    }
    | {"zenith": "6C86AE", "horizon": "FFCF8A", "cloud": "F4C79C"},
    "noon": {
        "sun": "FFF4E2",
        "power": 3.2,
        "height": 64,
        "azimuth": 190,
        "fill": 1.65,
        "bounce": 1.3,
        "haze": ("DCE3DE", 2600),
    }
    | {"zenith": "5E93C4", "horizon": "DCE3DE", "cloud": "F2F3EE"},
    # Half past three. Between the table's noon and golden hour, and ours to judge.
    "afternoon": {
        "sun": "FFE0B4",
        "power": 4.3,
        "height": 33,
        "azimuth": 246,
        "fill": 1.25,
        "bounce": 1.15,
        "haze": ("E3D9BE", 2400),
    }
    | {"zenith": "6190BC", "horizon": "EFE2C2", "cloud": "F6EBD6"},
}

# name: (model, light, eye, look at, lens as vertical degrees, size, figures)
ADULT, BOY = 1.70, 1.25
SHOTS = {
    "street_gold": (
        "home_lod0",
        "gold",
        (-13.5, -13.0, 1.55),
        (-2.2, -2.5, 2.35),
        40,
        (1600, 900),
        [(-7.6, -8.4, ADULT), (-6.9, -8.6, BOY)],
    ),
    "street_noon": (
        "home_lod0",
        "noon",
        (-13.5, -13.0, 1.55),
        (-2.2, -2.5, 2.35),
        40,
        (1600, 900),
        [(-7.6, -8.4, ADULT), (-6.9, -8.6, BOY)],
    ),
    "door_boy": (
        "home_lod0",
        "gold",
        (-3.35, -10.3, 1.15),
        (-2.95, -5.0, 1.45),
        50,
        (1200, 900),
        [(-1.6, -8.1, ADULT)],
    ),
    "court": (
        "home_lod0",
        "noon",
        (-2.7, -1.45, 1.30),
        (1.9, 1.15, 1.55),
        62,
        (1600, 900),
        [(3.55, 0.55, ADULT), (0.9, 1.1, BOY)],
    ),
    "wall_boy": ("home_lod0", "gold", (-12.9, 0.6, 1.15), (-8.0, 0.0, 1.22), 48, (1600, 900), []),
    "wall_scale": (
        "home_lod0",
        "gold",
        (-12.9, 0.9, 1.45),
        (-8.0, 0.2, 1.22),
        48,
        (1600, 900),
        [(-9.0, -1.9, ADULT), (-9.1, 0.95, BOY)],
    ),
    "wall_close": ("home_lod0", "gold", (-10.2, 0.55, 1.15), (-8.0, 0.55, 1.05), 40, (1200, 900), []),
    "hut_gold": ("hut_lod0", "gold", (-8.6, -10.6, 1.50), (0.0, -0.6, 2.75), 40, (1600, 900), [(-1.2, -4.6, ADULT)]),
    "hut_noon": ("hut_lod0", "noon", (8.0, -10.4, 1.50), (0.0, -0.6, 2.75), 40, (1600, 900), [(4.6, -4.6, ADULT)]),
    "kit": ("kit", "noon", (0, -26.0, 12.5), (0, -0.6, 1.5), 25, (1600, 900), [(7.6, -5.4, ADULT)]),
    "above": ("home_lod0", "gold", (-17.0, -15.0, 13.0), (0, 0, 1.6), 40, (1600, 900), []),
    "eave": ("home_lod0", "gold", (-7.2, -8.6, 1.15), (-4.4, -6.2, 2.05), 50, (1200, 900), []),
}


def haze_group(color, reach):
    """Mixes any surface toward the haze with distance from the camera."""
    group = bpy.data.node_groups.new("haze", "ShaderNodeTree")
    group.interface.new_socket("Shader", socket_type="NodeSocketShader", in_out="INPUT")
    group.interface.new_socket("Shader", socket_type="NodeSocketShader", in_out="OUTPUT")
    nodes, links = group.nodes, group.links
    start, end = nodes.new("NodeGroupInput"), nodes.new("NodeGroupOutput")
    camera, air, mix = (
        nodes.new("ShaderNodeCameraData"),
        nodes.new("ShaderNodeEmission"),
        nodes.new("ShaderNodeMixShader"),
    )
    amount = nodes.new("ShaderNodeMath")
    amount.operation, amount.inputs[1].default_value = "MULTIPLY", -3.912 / reach
    power = nodes.new("ShaderNodeMath")
    power.operation = "EXPONENT"
    invert = nodes.new("ShaderNodeMath")
    invert.operation, invert.inputs[0].default_value = "SUBTRACT", 1.0
    links.new(camera.outputs["View Distance"], amount.inputs[0])
    links.new(amount.outputs[0], power.inputs[0])
    links.new(power.outputs[0], invert.inputs[1])
    air.inputs[0].default_value = (*srgb(color), 1)
    links.new(invert.outputs[0], mix.inputs[0])
    links.new(start.outputs[0], mix.inputs[1])
    links.new(air.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], end.inputs[0])
    return group


def through_haze(material, group):
    nodes, links = material.node_tree.nodes, material.node_tree.links
    if material.name.startswith("Forest leaves"):
        # These pictures do not trace rays, so nothing stands between a leaf and the sky. A leaf deep in
        # a crown would mirror the whole blue zenith and lose its green. Its neighbours hide most of that.
        nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.06
    out = next(n for n in nodes if n.type == "OUTPUT_MATERIAL")
    target = out.inputs[0]
    shader = target.links[0].from_node
    # Cutouts must also cut the haze. A transparent texel would otherwise
    # add another layer of air for every card between the camera and the wall.
    if (
        shader.type == "MIX_SHADER"
        and shader.inputs[1].is_linked
        and shader.inputs[1].links[0].from_node.type == "BSDF_TRANSPARENT"
    ):
        target = shader.inputs[2]
    source = target.links[0].from_socket
    node = nodes.new("ShaderNodeGroup")
    node.node_tree = group
    links.new(source, node.inputs[0])
    links.new(node.outputs[0], target)
    shader = source.node
    if shader.type == "BSDF_PRINCIPLED" and shader.inputs["Alpha"].links:
        # The air in front of a hole in a leaf is the air behind it. Cut the hole last.
        alpha = shader.inputs["Alpha"].links[0]
        solid = alpha.from_socket
        links.remove(alpha)
        shader.inputs["Alpha"].default_value = 1
        cut, clear = nodes.new("ShaderNodeMixShader"), nodes.new("ShaderNodeBsdfTransparent")
        links.new(solid, cut.inputs[0])
        links.new(clear.outputs[0], cut.inputs[1])
        links.new(node.outputs[0], cut.inputs[2])
        links.new(cut.outputs[0], target)


def flat(name, color, rough=0.9):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = rough
    return material


def sky(light):
    """A gradient from the light table, with cloud over a third of it."""
    world = bpy.data.worlds.new("sky")
    world.use_nodes = True
    nodes, links = world.node_tree.nodes, world.node_tree.links
    shown, lamp = nodes["Background"], nodes.new("ShaderNodeBackground")
    where, split = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeSeparateXYZ")
    links.new(where.outputs["Generated"], split.inputs[0])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (*srgb(light["horizon"]), 1)
    ramp.color_ramp.elements[1].color, ramp.color_ramp.elements[1].position = (*srgb(light["zenith"]), 1), 0.55
    links.new(split.outputs["Z"], ramp.inputs[0])
    puff = nodes.new("ShaderNodeTexNoise")
    stretch = nodes.new("ShaderNodeMapping")
    stretch.inputs["Scale"].default_value = (1.6, 1.6, 5.5)
    puff.inputs["Detail"].default_value, puff.inputs["Scale"].default_value = 6, 1.5
    links.new(where.outputs["Generated"], stretch.inputs[0])
    links.new(stretch.outputs[0], puff.inputs[0])
    cover = nodes.new("ShaderNodeMapRange")
    cover.inputs[1].default_value, cover.inputs[2].default_value, cover.inputs[4].default_value = 0.50, 0.64, 0.85
    links.new(puff.outputs[0], cover.inputs[0])
    both = nodes.new("ShaderNodeMix")
    both.data_type = "RGBA"
    links.new(cover.outputs[0], both.inputs["Factor"])
    links.new(ramp.outputs[0], both.inputs["A"])
    both.inputs["B"].default_value = (*srgb(light["cloud"]), 1)
    links.new(both.outputs["Result"], shown.inputs[0])
    # The whole sky lights the scene, and most of it is not the bright horizon.
    soft = nodes.new("ShaderNodeMix")
    soft.data_type = "RGBA"
    soft.inputs["Factor"].default_value = 0.35
    links.new(both.outputs["Result"], soft.inputs["A"])
    soft.inputs["B"].default_value = (*srgb(light["zenith"]), 1)
    # Below the horizon is sunlit ground, which lights whatever faces down.
    below = nodes.new("ShaderNodeMath")
    below.operation, below.inputs[1].default_value = "LESS_THAN", 0.0
    links.new(split.outputs["Z"], below.inputs[0])
    bounce = nodes.new("ShaderNodeMix")
    bounce.data_type = "RGBA"
    links.new(below.outputs[0], bounce.inputs["Factor"])
    links.new(soft.outputs["Result"], bounce.inputs["A"])
    bounce.inputs["B"].default_value = (*((0.45 * srgb("c98f66") + 0.55 * srgb("a9a6a4")) * light["bounce"]), 1)
    links.new(bounce.outputs["Result"], lamp.inputs[0])
    shown.inputs[1].default_value, lamp.inputs[1].default_value = 1.0, light["fill"]
    path, choose = nodes.new("ShaderNodeLightPath"), nodes.new("ShaderNodeMixShader")
    links.new(path.outputs["Is Camera Ray"], choose.inputs[0])
    links.new(lamp.outputs[0], choose.inputs[1])
    links.new(shown.outputs[0], choose.inputs[2])
    links.new(choose.outputs[0], next(n for n in nodes if n.type == "OUTPUT_WORLD").inputs[0])
    return world


def yard(paths):
    """Swept ground from the shared sheet's own strip, with `paths` worn across it."""
    from surfaces import STRIPS
    from village import Part

    part = Part()
    for y in np.arange(-24, 24):
        x = np.linspace(-30, 30, 121)
        points = np.stack([np.stack([x, np.full(len(x), q), 0 * x], 1) for q in np.linspace(y, y + 1.0, 3)])
        part.grid(points, x, STRIPS["ground"].v([0, 0.5, 1]), "ground", smooth="yard")
    from village import House

    house = House(3, seed=2)
    house.place(part, bent=False)
    house.bend = lambda p: p
    house.paths = paths
    house.build(shade=False)


def forest():
    """A dark green wall of round crowns to the north and east, and low scrub."""
    rng = np.random.default_rng(5)
    leaf = flat("forest", srgb("2e4a2f"))
    palm = flat("scrub", srgb("5f7f3a"))
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=1)
    ball = bpy.context.object
    p = np.array([v.co[:] for v in ball.data.vertices])
    p *= (1 + 0.20 * kit.noise(p, 2.2, 5) + 0.13 * kit.noise(p, 6, 6) + 0.07 * kit.noise(p, 15, 7))[:, None]
    ball.data.vertices.foreach_set("co", p.astype(np.float32).ravel())
    ball.data.polygons.foreach_set("use_smooth", np.ones(len(ball.data.polygons), dtype=bool))
    ball.data.materials.append(leaf)
    low = ball.data.copy()
    low.materials[0] = palm
    ball.location.z = -60
    for _ in range(90):
        a = rng.uniform(-0.40 * math.pi, 0.80 * math.pi)  # the west is open to the creek and the sun
        r = rng.uniform(34, 62)
        obj = bpy.data.objects.new("tree", ball.data)
        size = rng.uniform(4, 8.5)
        obj.scale = (size, size, size * rng.uniform(0.8, 1.35))
        obj.location = (r * math.cos(a), r * math.sin(a), size * 0.75)
        obj.rotation_euler.z = rng.uniform(0, 6)
        bpy.context.scene.collection.objects.link(obj)
    for _ in range(46):
        a = rng.uniform(-0.45 * math.pi, 0.85 * math.pi)
        r = rng.uniform(20, 33)
        obj = bpy.data.objects.new("scrub", low)
        size = rng.uniform(0.7, 1.9)
        obj.scale, obj.location = (size * 1.4, size * 1.3, size), (r * math.cos(a), r * math.sin(a), 0.1)
        bpy.context.scene.collection.objects.link(obj)


def figure(x, y, height):
    """A grey standing person, seven heads tall; five and a half for the boy."""
    clay = bpy.data.materials.get("figure") or flat("figure", (0.10, 0.085, 0.075), 0.6)
    head = height / (7 if height > 1.5 else 5.6)
    body = height - head
    shapes = [((0, 0, height - head / 2), (head * 0.37, head * 0.42, head * 0.5))]
    shapes += [
        ((0, 0, body * 0.78), (height * 0.115, height * 0.07, body * 0.21)),
        ((0, 0, body * 0.52), (height * 0.095, height * 0.072, body * 0.13)),
    ]
    for way in (-1, 1):
        shapes.append(((way * height * 0.05, 0, body * 0.26), (height * 0.047, height * 0.052, body * 0.27)))
        shapes.append(((way * height * 0.142, 0, body * 0.66), (height * 0.028, height * 0.034, body * 0.27)))
    for at, size in shapes:
        bpy.ops.mesh.primitive_uv_sphere_add(
            segments=20, ring_count=12, location=(x + at[0], y + at[1], at[2]), scale=size
        )
        bpy.ops.object.shade_smooth()
        bpy.context.object.data.materials.append(clay)


def shoot(name, options):
    model, when, eye, aim, lens, size, people = SHOTS[name]
    light = LIGHT[when]
    scene = kit.reset()
    if not options.grey:
        for sheet in ("earth", "palm", "painted"):
            file = f"painted_{options.state}" if sheet == "painted" else sheet
            kit.pbr_material(sheet, kit.load_maps(file, os.path.join(options.models, "textures")), sheet == "palm")
        yard(HOME_PATHS if model.startswith("home") else [])
    else:
        bpy.ops.mesh.primitive_plane_add(size=120)
        bpy.context.object.data.materials.append(flat("floor", (0.35, 0.35, 0.35)))
    bpy.ops.import_scene.gltf(filepath=os.path.join(options.models, f"{options.level or model}.glb"))
    if not options.grey:
        # The model carries the state it was exported with. Show the one asked for.
        for obj in bpy.data.objects:
            for slot in obj.material_slots:
                if slot.material.name.startswith("painted"):
                    slot.material = bpy.data.materials["painted"]
    if name != "kit":
        forest()
    for person in people if not options.empty else []:
        figure(*person)
    group = haze_group(*light["haze"])
    for material in bpy.data.materials:
        if material.users and material.node_tree:
            if options.black:
                material.node_tree.nodes.clear()
                glow = material.node_tree.nodes.new("ShaderNodeEmission")
                glow.inputs[0].default_value = (
                    (0.6, 0.6, 0.6, 1) if material.name in ("forest", "scrub") else (0, 0, 0, 1)
                )
                out = material.node_tree.nodes.new("ShaderNodeOutputMaterial")
                material.node_tree.links.new(glow.outputs[0], out.inputs[0])
            else:
                through_haze(material, group)
    if options.wet:
        from surfaces import WET

        for material in bpy.data.materials:
            wet = next((WET[k] for k in WET if material.name.startswith(k)), None)
            if wet and material.users:
                soak(material, wet)
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    sun.data.energy, sun.data.angle, sun.data.color = light["power"], 0.012, tuple(0.45 * srgb(light["sun"]) + 0.55)
    h, a = math.radians(light["height"]), math.radians(light["azimuth"])
    toward = Vector((math.sin(a) * math.cos(h), math.cos(a) * math.cos(h), math.sin(h)))
    sun.rotation_euler = toward.to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(sun)
    scene.world = sky(light)
    camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    camera.data.sensor_fit, camera.data.angle_y = "VERTICAL", math.radians(lens)
    camera.location = eye
    camera.rotation_euler = (Vector(aim) - Vector(eye)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(camera)
    scene.camera = camera
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = options.samples
    # Its screen-space rays colour walls seen through a doorway wrongly, and the
    # engine has nothing like them. The sky and the baked occlusion light the shade.
    scene.eevee.use_raytracing = False
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.render.resolution_x, scene.render.resolution_y = (int(n * options.scale) for n in size)
    scene.render.filepath = os.path.join(os.path.abspath(options.out), f"{options.prefix}{name}.png")
    start = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    print(json.dumps({"shot": name, "seconds": round(time.perf_counter() - start, 1)}))


def soak(material, wet):
    """Applies the wet factors the engine would set: tint and roughness."""
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    for socket, factor in (("Base Color", (*wet["base_color"], 1)), ("Roughness", (wet["roughness"],) * 3 + (1,))):
        source = shader.inputs[socket].links[0].from_socket
        times = nodes.new("ShaderNodeMix")
        times.data_type, times.blend_type = "RGBA", "MULTIPLY"
        times.inputs["Factor"].default_value = 1
        times.inputs["B"].default_value = factor
        links.new(source, times.inputs["A"])
        links.new(times.outputs["Result"], shader.inputs[socket])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("models")
    parser.add_argument("out")
    parser.add_argument("--shots", nargs="+", choices=sorted(SHOTS), default=["street_gold"])
    parser.add_argument("--state", choices=("half", "handprints"), default="half")
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--level", help="use this model instead, such as home_lod2")
    parser.add_argument("--prefix", default="")
    parser.add_argument("--grey", action="store_true")
    parser.add_argument("--black", action="store_true", help="solid black against a pale sky")
    parser.add_argument("--wet", action="store_true")
    parser.add_argument("--empty", action="store_true", help="no figures")
    options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    options.models = os.path.abspath(options.models)
    os.makedirs(options.out, exist_ok=True)
    for name in options.shots:
        shoot(name, options)


if __name__ == "__main__":
    main()
