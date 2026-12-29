"""Blender lighting studies and a wind preview driven by the exported UVs."""

import argparse
import sys
from math import cos, pi, sin, tau
from pathlib import Path
from random import Random

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
from forest import UP, Plant, materials, plume, pose, ray
from forest_bake import FROND, LEAFLET
from forest_look import load, shot, studio, surface
from kit import srgb
from mathutils import Vector as V


class Stand:
    """Link repeated meshes and materials within the study."""

    def __init__(self, out):
        self.out = out
        self.prototypes = {}

    def plant(self, name, x, y, size=1, angle=0, z=0):
        if name not in self.prototypes:
            objects = load(self.out, name)
            for o in objects:
                o.hide_render = True
            self.prototypes[name] = objects
        copies = []
        for ob in self.prototypes[name]:
            obj = ob.copy()
            bpy.context.collection.objects.link(obj)
            obj.hide_render = False
            obj.location = (
                x + size * (ob.location.x * cos(angle) - ob.location.y * sin(angle)),
                y + size * (ob.location.y * cos(angle) + ob.location.x * sin(angle)),
                z + ob.location.z * size,
            )
            obj.scale *= size
            obj.rotation_euler.z += angle
            copies.append(obj)
        return copies


def texture(mat, scale, dark, light, relief, detail=5):
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes["Principled BSDF"]
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = detail
    links.new(
        nodes.new("ShaderNodeNewGeometry").outputs["Position"], noise.inputs["Vector"]
    )
    ramp = nodes.new("ShaderNodeValToRGB")
    for point, hex_code, x in zip(
        ramp.color_ramp.elements, [dark, light], [0.24, 0.75]
    ):
        point.color = (*srgb(hex_code), 1)
        point.position = x
    links.new(noise.outputs[0], ramp.inputs[0])
    links.new(ramp.outputs[0], shader.inputs[0])
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Distance"].default_value = relief
    bump.inputs["Strength"].default_value = 0.43
    links.new(noise.outputs[0], bump.inputs["Height"])
    links.new(bump.outputs[0], shader.inputs["Normal"])


def sky(scene, gold):
    nodes, links = scene.world.node_tree.nodes, scene.world.node_tree.links
    direction = nodes.new("ShaderNodeTexCoord").outputs["Normal"]
    split = nodes.new("ShaderNodeSeparateXYZ")
    links.new(direction, split.inputs[0])
    height = nodes.new("ShaderNodeMath")
    height.operation = "MULTIPLY"
    height.inputs[1].default_value = -1.4
    links.new(split.outputs[2], height.inputs[0])
    ramp = nodes.new("ShaderNodeValToRGB")
    for el, col in zip(
        ramp.color_ramp.elements, ["ffcf8a", "6c86ae"] if gold else ["ccd5b4", "698ca2"]
    ):
        el.color = (*srgb(col), 1)
    links.new(height.outputs[0], ramp.inputs[0])
    clouds = nodes.new("ShaderNodeTexNoise")
    clouds.inputs["Scale"].default_value = 4.5
    clouds.inputs["Detail"].default_value = 6
    clouds.inputs["Distortion"].default_value = 0.34
    links.new(direction, clouds.inputs[0])
    amount = nodes.new("ShaderNodeMapRange")
    amount.inputs["From Min"].default_value = 0.48
    amount.inputs["From Max"].default_value = 0.64
    links.new(clouds.outputs[0], amount.inputs[0])
    mix = nodes.new("ShaderNodeMixRGB")
    mix.inputs[2].default_value = (1, 0.78, 0.52, 1) if gold else (0.62, 0.81, 0.85, 1)
    links.new(amount.outputs[0], mix.inputs[0])
    links.new(ramp.outputs[0], mix.inputs[1])
    bg = nodes["Background"]
    links.new(mix.outputs[0], bg.inputs[0])
    bg.inputs[1].default_value = 1.22
    scene.render.film_transparent = False


def rock(x, y, z, size, material):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, location=(x, y, z))
    obj = bpy.context.object
    rng = Random(int(x * 6287 + y * 3921))
    for vert in obj.data.vertices:
        vert.co *= rng.uniform(0.85, 1.13)
        vert.co.z = min(vert.co.z, rng.uniform(0.61, 0.92))
    obj.scale = (
        size[0],
        size[1] * rng.uniform(0.71, 1.28),
        size[2] * rng.uniform(0.64, 1.33),
    )
    obj.rotation_euler.x = rng.uniform(-0.19, 0.19)
    obj.rotation_euler.z = sin(x * 73 + y * 48) * 3
    obj.data.materials.append(material)
    for p in obj.data.polygons:
        p.use_smooth = True


def floor(material, z=0):
    bpy.ops.mesh.primitive_plane_add(size=240, location=(0, 0, z))
    bpy.context.object.data.materials.append(material)


def air(scene, gold):
    """Distance veil for the two still studies, with diffuse sky separate from camera sky."""
    scene.eevee.use_raytracing = True
    scene.eevee.use_fast_gi = True
    scene.eevee.fast_gi_method = "AMBIENT_OCCLUSION_ONLY"
    scene.eevee.fast_gi_distance = 2.5
    nodes, links = scene.world.node_tree.nodes, scene.world.node_tree.links
    mix = nodes.new("ShaderNodeMixRGB")
    bg = nodes["Background"]
    links.new(nodes.new("ShaderNodeLightPath").outputs["Is Camera Ray"], mix.inputs[0])
    links.new(bg.inputs[0].links[0].from_socket, mix.inputs[2])
    mix.inputs[1].default_value = (
        (0.34, 0.39, 0.58, 1) if gold else (0.25, 0.49, 0.53, 1)
    )
    links.new(mix.outputs[0], bg.inputs[0])
    fog = srgb("e5bc94" if gold else "86b3ae")
    for material in bpy.data.materials:
        if not material.node_tree:
            continue
        nodes, links = material.node_tree.nodes, material.node_tree.links
        shader = nodes.get("Principled BSDF")
        if not shader:
            continue
        distance = nodes.new("ShaderNodeCameraData")
        density = nodes.new("ShaderNodeMapRange")
        density.inputs["From Min"].default_value = 32 if gold else 3
        density.inputs["From Max"].default_value = 108 if gold else 34
        density.inputs["To Max"].default_value = 0.73
        links.new(distance.outputs["View Distance"], density.inputs[0])
        shader.inputs["Emission Color"].default_value = (*fog, 1)
        links.new(density.outputs[0], shader.inputs["Emission Strength"])


def swept(clay):
    """Lift the laterite along the buried roots. Grain is in world metres."""
    xy = np.linspace(-9, 9, 192)
    x, y = np.meshgrid(xy, xy)
    r = np.hypot(x, y)
    theta = np.arctan2(y, x)
    h = np.zeros_like(x)
    for i, (a, length) in enumerate(
        [
            (0.12, 5.4),
            (0.86, 3.2),
            (1.52, 6.3),
            (2.36, 3.1),
            (2.95, 6.3),
            (3.76, 4.8),
            (4.51, 3.5),
            (5.41, 5.1),
        ]
    ):
        angle = (
            a
            + 0.079 * sin(i * 2 + 1)
            + (-1) ** i * 0.26 * np.sin(np.minimum(1.5, r / length) * 1.37)
        )
        angular = np.sin((theta - angle) * 0.5) * r * 2
        h += 0.16 * np.exp(-(((r - length - 0.54) / 1.75) ** 2) - (angular / 0.52) ** 2)
    h += np.maximum(0, 1 - r / 8) * (
        0.073 + 0.031 * np.sin(8 * x + 2 * y) * np.sin(5 * y)
    )
    verts = np.stack([x, y, h - 0.005], axis=-1).reshape(-1, 3)
    n = len(xy)
    faces = [(j, j + 1, j + 1 + n, j + n) for j in range(n * n - n) if (j + 1) % n]
    mesh = bpy.data.meshes.new("Root bank")
    mesh.from_pydata(verts, [], faces)
    mesh.materials.append(clay)
    obj = bpy.data.objects.new("Root bank", mesh)
    bpy.context.collection.objects.link(obj)


def square(out, hut):
    scene = studio(True)
    scene.eevee.taa_render_samples = 32
    sky(scene, True)
    bpy.data.objects["Sun"].rotation_euler = (1.43, 0, -1.76)
    stand = Stand(out)
    rng = Random(380)
    clay = surface("Swept clay", "b8694a", 0.68)
    texture(clay, 9.8, "975537", "bd7951", 0.006, 3)
    floor(clay)
    swept(clay)
    stand.plant("ceiba_lod0", 0, 0)
    for i in range(55):
        x, y = rng.uniform(-60, 60), rng.uniform(26, 68)
        stand.plant(
            rng.choice(["iroko_lod2", "fork_lod2"]), x, y, rng.uniform(0.55, 0.99), i
        )
        stand.plant("oil_lod1", x, y - 5, rng.uniform(0.6, 1.1), i)
        stand.plant("young_lod1", x, y - 7, 1, i)
    if hut:
        stand.prototypes["hut"] = load(hut.parent, hut.stem)
        for o in stand.prototypes["hut"]:
            o.hide_render = True
        for i, (x, y, a) in enumerate(
            [
                (-14, 6, 0.43),
                (15, 8, -0.48),
                (-7, 19, 0.06),
                (5, 18, -0.13),
                (-15, -6, 1.2),
                (17, -5, -1),
            ]
        ):
            stand.plant("hut", x, y, rng.uniform(0.83, 1.05), a)
    for x, y in [
        (-11, 7),
        (13, -1),
        (-11, -14),
        (11, 15),
        (7, 20),
        (-13, -18),
        (15, -21),
    ]:
        stand.plant("oil_lod0", x, y, rng.uniform(0.8, 1.1), x)
        stand.plant("plantain_lod1", x + 1.4, y + 2, 0.92, x)
    for i in range(130):
        a = rng.uniform(0, tau)
        r = rng.uniform(15, 23)
        stand.plant(
            rng.choice(["grass_lod1", "broad_lod1", "fern_lod1"]),
            r * cos(a),
            r * sin(a),
            rng.uniform(0.58, 1.6),
            i,
        )
    for i in range(24):
        stand.plant(
            "grass_lod1",
            rng.uniform(-4, 4),
            rng.uniform(-30, -27),
            rng.uniform(0.56, 1.14),
            i,
        )
    for x, y in [(-10, -24), (8, -24), (-13, -22)]:
        stand.plant("plantain_lod0", x, y, 1.4, x)
    air(scene, True)
    shot(scene, out / "square.png", (1, -38, 1.15), (0, 0, 18.5), 65, 1536, 960)
    shot(scene, out / "shade.png", (2, -12, 1.15), (0, 0, 2.72), 48, 1280, 720)


def gust(obj):
    """Read the same data as the shader, including Blender's inverted V."""
    obj.data = obj.data.copy()
    mesh = obj.data
    coords = mesh.uv_layers[1].data
    wind = np.zeros((len(mesh.vertices), 2))
    for loop in mesh.loops:
        bend, v = coords[loop.index].uv
        wind[loop.vertex_index] = (bend, 1 - v)
    if mesh.shape_keys is None:
        obj.shape_key_add(name="Basis")
    else:
        mesh.shape_keys.animation_data_clear()
    basis = mesh.shape_keys.key_blocks[0]
    key = obj.shape_key_add(name="Gust", from_mix=False)
    key.value = 1
    original = np.array([v.co[:] for v in basis.data])
    direction = np.array([0.97, 0.23, 0])
    horizontal = np.array(obj.matrix_world.inverted().to_3x3()) @ direction
    along = (
        original @ np.array(obj.matrix_world.to_3x3()).T + obj.location[:]
    ) @ direction

    def move(time):
        wave = 2.7 * time - 1.5 * along
        amount = wind[:, 0] * (
            0.48 + 0.32 * np.sin(wave) + 0.2 * np.sin(2.1 * wave + tau * wind[:, 1])
        )
        key.data.foreach_set(
            "co", (original + amount[:, None] * horizontal).astype("f").ravel()
        )
        mesh.update()

    return move


def clip(out, scene):
    scene.eevee.taa_render_samples = 8
    scene.eevee.use_raytracing = False
    scene.render.fps = 24
    # Keep the visible fronds, grass and patch in a single travelling gust.
    bpy.context.view_layer.update()
    moves = []
    plants = []
    for obj in list(scene.objects):
        if obj.hide_render or obj.type != "MESH" or len(obj.data.uv_layers) < 2:
            continue
        if obj.location.length > 3.2 or obj.name in ("Leaf litter", "Undercut bank"):
            continue
        moves.append(gust(obj))
        if obj.name.startswith("shy"):
            plants.append(obj)
    print("Moving meshes", len(moves), "plants", len(plants), flush=True)
    assert len(plants) == 20

    def ease(t):
        t = min(1, max(0, t))
        return t * t * (3 - 2 * t)

    scene.camera.data.dof.use_dof = True
    scene.camera.data.dof.aperture_fstop = 4
    scene.camera.data.dof.focus_distance = 1.04
    for frame in range(216):
        time = frame / 24
        for move in moves:
            move(time)
        for i, obj in enumerate(plants):
            pose(
                obj, ease((time - 0.76) / 0.34) - ease((time - 6.76 - i * 0.064) / 0.78)
            )
        shot(
            scene,
            out / "frames" / f"{frame:04d}.png",
            (-0.27, -0.98, 0.45),
            (-0.41, 0, 0.061),
            44,
            960,
            540,
        )


def pool():
    """Flat water inside a low, scalloped mud bank."""
    wet = surface("Water mark", "4b3628", 0.33)
    texture(wet, 11, "241e1c", "654534", 0.012)
    water = surface("Pool", "567868", 0.21)
    texture(water, 5.6, "224139", "527565", 0.047)
    bank = Plant()
    origin = V((0, 4, 0.012))
    centre = bank.vertex(origin)
    last = None
    count = 160
    for i, (offset, height) in enumerate([(0, 0), (0.082, 0.022), (0.265, -0.042)]):
        ring = []
        for j in range(count):
            a = j * tau / count
            r = (
                3.19
                + 0.21 * cos(4 * a + 0.41)
                + 0.11 * sin(7 * a - 0.32)
                + 0.06 * cos(21 * a)
                + 0.034 * sin(47 * a)
            )
            r += offset * (1 + 0.27 * sin(24 * a))
            z = height * (1 + 0.35 * sin(7 * a) + 0.29 * cos(13 * a))
            ring.append(bank.vertex(origin + ray(a) * r + UP * z))
        for j in range(count):
            k = (j + 1) % count
            if i:
                bank.face([last[j], ring[j], ring[k], last[k]], [(0, 0)] * 4)
            else:
                bank.face([centre, ring[j], ring[k]], [(0, 0)] * 3, True)
        last = ring
    bank.build("Undercut bank", [wet, water])


def moss():
    stone = surface("Stone", "6b6661", 0.87)
    texture(stone, 5.3, "30332a", "736e61", 0.028)
    nodes, links = stone.node_tree.nodes, stone.node_tree.links
    shader = nodes["Principled BSDF"]
    geometry = nodes.new("ShaderNodeNewGeometry")

    def vertical(field, start, end):
        axis = nodes.new("ShaderNodeSeparateXYZ")
        links.new(geometry.outputs[field], axis.inputs[0])
        amount = nodes.new("ShaderNodeMapRange")
        amount.inputs["From Min"].default_value = start
        amount.inputs["From Max"].default_value = end
        links.new(axis.outputs["Z"], amount.inputs[0])
        return amount

    wet = vertical("Position", 0.019, 0.061)
    wet.inputs["To Min"].default_value = 0.29
    wet.inputs["To Max"].default_value = 0.91
    radius = nodes.new("ShaderNodeVectorMath")
    radius.operation = "DISTANCE"
    radius.inputs[1].default_value = (0, 4, 0)
    links.new(geometry.outputs["Position"], radius.inputs[0])
    dry = nodes.new("ShaderNodeMapRange")
    dry.inputs["From Min"].default_value = 3.19
    dry.inputs["From Max"].default_value = 3.45
    dry.inputs["To Max"].default_value = 0.78
    links.new(radius.outputs["Value"], dry.inputs[0])
    rough = nodes.new("ShaderNodeMath")
    rough.operation = "MAXIMUM"
    links.new(wet.outputs[0], rough.inputs[0])
    links.new(dry.outputs[0], rough.inputs[1])
    links.new(rough.outputs[0], shader.inputs["Roughness"])
    grow = vertical("Normal", 0.38, 0.89)
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 8.7
    links.new(geometry.outputs["Position"], noise.inputs[0])
    clumps = nodes.new("ShaderNodeMath")
    clumps.operation = "MULTIPLY"
    patch = nodes.new("ShaderNodeMapRange")
    patch.inputs["From Min"].default_value = 0.44
    patch.inputs["From Max"].default_value = 0.63
    links.new(noise.outputs[0], patch.inputs[0])
    links.new(patch.outputs[0], clumps.inputs[0])
    links.new(grow.outputs[0], clumps.inputs[1])
    mix = nodes.new("ShaderNodeMixRGB")
    mix.inputs[2].default_value = (*srgb("576229"), 1)
    links.new(clumps.outputs[0], mix.inputs[0])
    links.new(shader.inputs[0].links[0].from_socket, mix.inputs[1])
    links.new(mix.outputs[0], shader.inputs[0])
    return stone


def litter(out, stand):
    """A few stems catch on the water. The worn approach stays open."""
    rng = Random(364)
    floor = Plant()
    bank = V((0, 4, 0))
    for i in range(2200):
        x, y = rng.uniform(-5, 5), rng.uniform(-2, 9)
        p = V((x, y, 0))
        in_pool = (p - bank).length < 3.28
        if in_pool and (rng.random() > 0.038 or (p - bank).length > 2.94):
            continue
        if abs(x) < 0.76 and y < 0.8 and rng.random() > 0.048:
            continue
        size = rng.uniform(0.053, 0.21)
        a = rng.uniform(0, tau)
        p.z = 0.015 if in_pool else rng.uniform(-0.021, -0.015)
        tint = np.array(
            rng.choice(
                [
                    (0.63, 0.32, 0.077),
                    (0.42, 0.19, 0.067),
                    (0.18, 0.12, 0.056),
                    (0.78, 0.67, 0.2),
                    (0.36, 0.31, 0.11),
                ]
            )
        )
        plume(
            floor,
            LEAFLET,
            p,
            a,
            size,
            size * rng.uniform(0.29, 0.67),
            0.12,
            0.23,
            4,
            tint,
            i,
        )
        if not in_pool and i % 32 == 0:
            stand.plant("broad_lod1", x, y, rng.uniform(0.11, 0.28), a, -0.019)
    for x, y, a in [
        (-1.85, -0.99, 0.68),
        (1.85, 1.09, 4.12),
        (-3.68, 1.46, 0.62),
        (-0.81, 7, 0.02),
        (3.18, 1.85, 0.27),
    ]:
        plume(
            floor,
            FROND,
            V((x, y, -0.008)),
            a,
            1.41,
            0.47,
            0.13,
            0.32,
            9,
            np.array([0.55, 0.34, 0.14]),
            0,
        )
    for i in range(38):
        p = V(((-1) ** i * rng.uniform(1.42, 3.2), rng.uniform(-0.89, 2), -0.034))
        a = rng.uniform(-0.49, 0.62) + (pi if p.x > 0 else 0)
        path = [
            p
            + ray(a + 0.136 * sin(j * 1.63 + i)) * j * 0.14
            + UP * 0.036 * sin(j * 0.74)
            for j in range(8)
        ]
        floor.tube(path, np.linspace(0.036, 0.005, 8), 5, (0.42, 0.33, 0.27))
    floor.wind = [(0, 1)] * len(floor.points)
    floor.build("Leaf litter", materials(out))


def spring(out, movie):
    scene = studio()
    sky(scene, False)
    scene.eevee.taa_render_samples = 32
    sun = bpy.data.objects["Sun"]
    sun.rotation_euler = (0.5, -0.52, -0.62)
    sun.data.energy = 5.6
    sun.data.color = srgb("f7ffd4")
    stand = Stand(out)
    rng = Random(42)
    soil = surface("Damp earth", "654933", 0.69)
    texture(soil, 7.7, "24241d", "795632", 0.022)
    floor(soil, -0.018)
    stone = moss()
    pool()
    litter(out, stand)
    for i in range(19):
        a = i * 2.4
        r = rng.uniform(2.91, 3.67)
        size = rng.uniform(0.19, 0.58)
        x, y = r * cos(a), 4 + r * sin(a)
        if abs(x + 0.39) < 1:
            y = max(y, 0.69 + size)
        rock(x, y, 0.025, (size, size * 0.74, size * 0.4), stone)
    rock(-1.97, 1.83, 0.022, (0.57, 0.37, 0.19), stone)
    for i in range(7):
        rock(
            0.55 + 0.81 * sin(i * 0.65),
            0.79 + i * 0.89,
            0.005,
            (0.41 + 0.1 * sin(i * 2), 0.32, 0.098),
            stone,
        )
    for i in range(64):
        x, y = rng.uniform(-20, 20), rng.uniform(10, 41)
        stand.plant(
            rng.choice(["iroko_lod2", "fork_lod2"]), x, y, rng.uniform(0.5, 1), i
        )
        stand.plant(
            rng.choice(["plantain_lod1", "young_lod1", "oil_lod2"]),
            x,
            y - 2,
            rng.uniform(0.67, 1.18),
            i,
        )
    for x, y in [(-4, 3), (5, 5), (-5, 9), (2.5, 10)]:
        stand.plant("iroko_lod0", x, y, 0.74, x)
        stand.plant("plantain_lod1", x * 0.95, y + 1, 1.2, x)
    for i in range(176):
        y = rng.uniform(-4, 11)
        x = (-1) ** i * rng.uniform(max(1.35, 3.74 - abs(y - 4) * 0.4), 6)
        stand.plant(
            rng.choice(["fern_lod1", "broad_lod1", "grass_lod1"]),
            x,
            y,
            rng.uniform(0.56, 1.23),
            i,
            -0.02,
        )
    for i in range(38):
        x, y = rng.uniform(-1.8, 1.8), rng.uniform(-2.5, 0.94)
        if abs(x + 0.04) > 0.86:
            stand.plant("grass_lod0", x, y, rng.uniform(0.47, 1.19), i, -0.021)
    stand.plant("patch", -0.39, 0.04, 1, 0, -0.015)
    stand.plant("fern_lod0", -1.41, 0.23, 1.04, 0.33)
    stand.plant("fern_lod0", 1.07, -0.38, 0.87, 2.5)
    for i in range(45):
        x, y = rng.uniform(-1.85, 1.9), rng.uniform(-1.8, 1.6)
        size = rng.uniform(0.017, 0.088)
        rock(x, y, -0.017, (size, size * 0.69, size * 0.39), stone)
    for i in range(12):
        stand.plant(
            "broad_lod1",
            rng.uniform(-4, 4),
            rng.uniform(7.65, 10),
            rng.uniform(0.67, 1.7),
            i,
        )
    for x, y in [(0.82, -1.49), (-1.31, -1.37), (-0.86, -0.91)]:
        stand.plant("fern_lod0", x, y, 0.61, y)
    air(scene, False)
    if movie:
        clip(out, scene)
        return
    shot(
        scene,
        out / "spring.png",
        (0.19, -2.21, 1.15),
        (-0.22, 1.3, 0.35),
        53,
        1536,
        960,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--hut", type=Path)
    parser.add_argument("--clip", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if not args.clip:
        square(args.out.resolve(), args.hut)
    spring(args.out.resolve(), args.clip)
