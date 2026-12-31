"""Shared modelling kit: noise, parametric patches, baking and glTF export.

Every shape is a `Patch`: a function from (u, v) to a position, plus a `paint`
function that gives height, colour and roughness. The game mesh samples the
patch coarsely. The bake source samples the same patch densely and pushes it
out by the painted height, so the two always line up.

Runs inside Blender's Python, which ships NumPy. Z is up and -Y is the front,
which glTF export turns into Y up and +Z front.
"""

import math
import os
from dataclasses import dataclass
from typing import Callable

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# --- Noise ---------------------------------------------------------------


def _hash(ix, iy, iz, seed):
    """A float in [0, 1) for each integer cell."""
    h = (
        ix.astype(np.uint32) * np.uint32(374761393)
        + iy.astype(np.uint32) * np.uint32(668265263)
        + iz.astype(np.uint32) * np.uint32(2147483647)
        + np.uint32(seed * 974711 & 0xFFFFFFFF)
    )
    h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
    h = (h ^ (h >> np.uint32(16))) * np.uint32(2246822519)
    return (h ^ (h >> np.uint32(13))).astype(np.float64) / 4294967296.0


def noise(p, scale=1.0, seed=0):
    """Smooth value noise in [-1, 1] at points `p` of shape (N, 3)."""
    q = np.asarray(p, dtype=np.float64) * scale
    cell = np.floor(q).astype(np.int64)
    f = q - cell
    f = f * f * f * (f * (f * 6 - 15) + 10)
    total = np.zeros(len(q))
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                weight = (
                    (f[:, 0] if dx else 1 - f[:, 0])
                    * (f[:, 1] if dy else 1 - f[:, 1])
                    * (f[:, 2] if dz else 1 - f[:, 2])
                )
                total += weight * _hash(cell[:, 0] + dx, cell[:, 1] + dy, cell[:, 2] + dz, seed)
    return total * 2 - 1


def fbm(p, scale=1.0, octaves=4, seed=0, gain=0.5):
    total, amplitude, norm = 0.0, 1.0, 0.0
    for octave in range(octaves):
        total = total + amplitude * noise(p, scale * 2.03**octave, seed + octave * 17)
        norm += amplitude
        amplitude *= gain
    return total / norm


def cracks(p, scale, seed=0):
    """Distance to the nearest Voronoi edge, in cells: 0 on a crack."""
    q = np.asarray(p, dtype=np.float64) * scale
    cell = np.floor(q).astype(np.int64)
    first = np.full(len(q), 9.0)
    second = np.full(len(q), 9.0)
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for dz in (-1, 0, 1):
                c = cell + (dx, dy, dz)
                point = c + np.stack([_hash(c[:, 0], c[:, 1], c[:, 2], seed + k) for k in range(3)], 1)
                d = np.linalg.norm(point - q, axis=1)
                second = np.where(d < first, first, np.minimum(second, d))
                first = np.minimum(first, d)
    return second - first


def smoothstep(low, high, x):
    t = np.clip((x - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    """Blend colours (N, 3) or (3,) by a mask (N,)."""
    t = np.asarray(t)[:, None]
    return np.asarray(a) * (1 - t) + np.asarray(b) * t


def srgb(hex_code):
    """Linear RGB from an sRGB hex code such as "b5764a"."""
    c = np.array([int(hex_code[i : i + 2], 16) / 255 for i in (0, 2, 4)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


# --- Patches -------------------------------------------------------------


@dataclass
class Patch:
    """A painted surface over the unit square.

    `shape(u, v)` returns (N, 3). `paint(u, v, p)` returns height in metres,
    linear RGB (N, 3) and roughness (N,). `rect` is the patch's place in the
    texture, in fractions: (left, bottom, right, top).
    """

    shape: Callable
    paint: Callable
    rect: tuple
    closed: bool = False  # u wraps round
    pole0: bool = False  # the v = 0 ring is a single point
    pole1: bool = False
    flip: bool = False


class MeshData:
    """Growing arrays for one mesh: quads and triangles with a UV per corner."""

    def __init__(self):
        self.positions, self.colors, self.roughness = [], [], []
        self.faces, self.corner_uvs = [], []
        self.count = 0

    def grid(self, points, us, vs, patch, color, rough=None):
        """Adds a (len(vs), len(us)) grid of points."""
        nu, nv = len(us), len(vs)
        start = self.count
        index = np.arange(nu * nv).reshape(nv, nu)
        if patch.closed:
            index[:, -1] = index[:, 0]
        if patch.pole0:
            index[0, :] = index[0, 0]
        if patch.pole1:
            index[-1, :] = index[-1, 0]
        left, bottom, right, top = patch.rect
        uu = left + (right - left) * np.asarray(us)
        vv = bottom + (top - bottom) * np.asarray(vs)
        i, j = np.meshgrid(np.arange(nu - 1), np.arange(nv - 1))
        i, j = i.ravel(), j.ravel()
        corners = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
        if patch.flip:
            corners.reverse()
        quads = np.stack([index[b, a] for a, b in corners], 1) + start
        uvs = np.stack([np.stack([uu[a], vv[b]], 1) for a, b in corners], 1)
        self.faces.append(quads)
        self.corner_uvs.append(uvs)
        self.positions.append(points)
        self.colors.append(np.broadcast_to(color, (len(points), 3)))
        self.roughness.append(np.full(len(points), 0.9) if rough is None else np.asarray(rough))
        self.count += len(points)

    def build(self, name, sharp_angle=None):
        """Makes a Blender object, dropping collapsed corners and loose points."""
        positions = np.concatenate(self.positions)
        colors = np.concatenate(self.colors)
        roughness = np.concatenate(self.roughness)
        quads = np.concatenate(self.faces)
        uvs = np.concatenate(self.corner_uvs)
        # A corner equal to the next one belongs to a pole: keep it once.
        keep = quads != np.roll(quads, -1, axis=1)
        sizes = keep.sum(1)
        keep[sizes < 3] = False
        sizes = sizes[sizes >= 3]
        loops, loop_uvs = quads[keep], uvs[keep]
        used, loops = np.unique(loops, return_inverse=True)
        positions, colors, roughness = positions[used], colors[used], roughness[used]
        # Which of the points that were added are in the mesh, in its order.
        self.kept = used

        mesh = bpy.data.meshes.new(name)
        mesh.vertices.add(len(positions))
        mesh.vertices.foreach_set("co", positions.astype(np.float32).ravel())
        mesh.loops.add(len(loops))
        mesh.loops.foreach_set("vertex_index", loops.astype(np.int32).ravel())
        mesh.polygons.add(len(sizes))
        starts = np.concatenate([[0], np.cumsum(sizes)[:-1]]).astype(np.int32)
        mesh.polygons.foreach_set("loop_start", starts)
        mesh.polygons.foreach_set("use_smooth", np.ones(len(sizes), dtype=bool))
        layer = mesh.uv_layers.new(name="UVMap")
        layer.data.foreach_set("uv", loop_uvs.astype(np.float32).ravel())
        rgba = np.ones((len(positions), 4), dtype=np.float32)
        rgba[:, :3] = colors
        attribute = mesh.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
        attribute.data.foreach_set("color", rgba.ravel())
        attribute = mesh.attributes.new("Rough", "FLOAT", "POINT")
        attribute.data.foreach_set("value", roughness.astype(np.float32))
        mesh.update(calc_edges=True)
        mesh.validate()
        if sharp_angle is not None:
            mesh.set_sharp_from_angle(angle=math.radians(sharp_angle))
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def parameters(divisions):
    """`divisions` is a count of spans, or the exact parameters to use."""
    if isinstance(divisions, int):
        return np.linspace(0, 1, divisions + 1)
    return np.asarray(divisions, dtype=np.float64)


def add_low(mesh, patch, nu, nv, place=None, color=(1, 1, 1)):
    """Adds the game version of a patch. `place` maps points into the scene."""
    us, vs = parameters(nu), parameters(nv)
    u, v = np.meshgrid(us, vs)
    points = patch.shape(u.ravel(), v.ravel())
    if place is not None:
        points = place(points)
    mesh.grid(points, us, vs, patch, color)


def add_high(mesh, patch, nu, nv, place=None):
    """Adds the dense bake source of a patch, displaced by its painted height."""
    us, vs = parameters(nu), parameters(nv)
    u, v = np.meshgrid(us, vs)
    points = patch.shape(u.ravel(), v.ravel())
    if place is not None:
        points = place(points)
    height, color, rough = patch.paint(u.ravel(), v.ravel(), points)
    shape = (len(vs), len(us), 3)
    grid = points.reshape(shape)
    normal = np.cross(np.gradient(grid, axis=1), np.gradient(grid, axis=0))
    if patch.closed:
        # One-sided differences disagree across the seam; use the wrapped ones.
        along = grid[:, 1] - grid[:, -2]
        up = np.gradient(grid, axis=0)[:, 0]
        normal[:, 0] = normal[:, -1] = np.cross(along, up)
    length = np.linalg.norm(normal, axis=2, keepdims=True)
    normal = normal / np.maximum(length, 1e-9)
    if patch.flip:
        normal = -normal
    points = points + normal.reshape(-1, 3) * np.asarray(height)[:, None]
    mesh.grid(points, us, vs, patch, color, rough)


# --- Scene helpers -------------------------------------------------------


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    preferences = bpy.context.preferences.addons["cycles"].preferences
    preferences.compute_device_type = "METAL" if os.uname().sysname == "Darwin" else "NONE"
    preferences.get_devices()
    for device in preferences.devices:
        device.use = device.type != "CPU"
    scene.cycles.device = "GPU"
    scene.cycles.use_denoising = False
    return scene


def triangles(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)


def shade_vertices(obj, occluders, strength=0.6, rays=64, reach=2.0, darkest=0.0, floor=None):
    """Multiplies vertex colours by ambient occlusion traced against the scene.

    This is the occlusion a tiled or shared texture cannot hold: the dark under
    the eaves and between bundles of thatch.
    """
    trees = [BVHTree.FromObject(o, bpy.context.evaluated_depsgraph_get()) for o in occluders]
    mesh = obj.data
    k = np.arange(rays) + 0.5
    z = 1 - k / rays
    phi = k * math.pi * (3 - math.sqrt(5))
    radial = np.sqrt(1 - z * z)
    directions = [Vector(d) for d in np.stack([radial * np.cos(phi), radial * np.sin(phi), z], 1)]
    attribute = mesh.color_attributes["Color"]
    for vertex, item in zip(mesh.vertices, attribute.data):
        rotation = Vector((0, 0, 1)).rotation_difference(vertex.normal)
        origin = vertex.co + vertex.normal * 0.02
        open_sky = 0.0
        for direction in directions:
            ray = rotation @ direction
            distance = reach
            for tree in trees:
                hit = tree.ray_cast(origin, ray, reach)
                if hit[0] is not None:
                    distance = min(distance, hit[3])
            if floor is not None and ray.z < -1e-3:
                distance = min(distance, max(0.0, (floor - origin.z) / ray.z))
            open_sky += min(1.0, distance / reach) ** 0.5
        light = max(darkest, 1 - strength * (1 - open_sky / rays))
        # Shade goes warm, as it does between lit earth surfaces.
        item.color = (
            item.color[0] * light,
            item.color[1] * light**1.18,
            item.color[2] * light**1.4,
            1.0,
        )


# --- Baking --------------------------------------------------------------


def _emission_material(name, output):
    """A material that emits what `output(nodes, links)` returns."""
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    nodes.clear()
    emission = nodes.new("ShaderNodeEmission")
    links.new(output(nodes, links), emission.inputs["Color"])
    surface = nodes.new("ShaderNodeOutputMaterial")
    links.new(emission.outputs[0], surface.inputs[0])
    return material


def _color_output(nodes, _links):
    node = nodes.new("ShaderNodeVertexColor")
    node.layer_name = "Color"
    return node.outputs["Color"]


def _rough_output(nodes, links):
    node = nodes.new("ShaderNodeAttribute")
    node.attribute_name = "Rough"
    combine = nodes.new("ShaderNodeCombineColor")
    links.new(node.outputs["Fac"], combine.inputs["Green"])
    return combine.outputs[0]


def bake(low, high, size, cage=0.06, ao_samples=64, ao_distance=0.5):
    """Bakes `high` onto the UVs of `low`; returns float arrays by map name."""
    scene = bpy.context.scene
    scene.render.bake.use_selected_to_active = True
    scene.render.bake.cage_extrusion = cage
    scene.render.bake.max_ray_distance = cage * 2.5
    scene.render.bake.margin = max(4, size // 128)
    if scene.world is None:
        scene.world = bpy.data.worlds.new("World")
    scene.world.light_settings.distance = ao_distance

    target = bpy.data.materials.new("bake_target")
    target.use_nodes = True
    slot = target.node_tree.nodes.new("ShaderNodeTexImage")
    target.node_tree.nodes.active = slot
    low.data.materials.clear()
    low.data.materials.append(target)

    bpy.ops.object.select_all(action="DESELECT")
    high.select_set(True)
    low.select_set(True)
    bpy.context.view_layer.objects.active = low

    maps = {}
    for name, kind, samples, output in (
        ("color", "EMIT", 4, _color_output),
        ("rough", "EMIT", 4, _rough_output),
        ("normal", "NORMAL", 8, None),
        ("ao", "AO", ao_samples, None),
    ):
        if output is not None:
            high.data.materials.clear()
            high.data.materials.append(_emission_material(name, output))
        image = bpy.data.images.new(name, size, size, float_buffer=True, is_data=True)
        slot.image = image
        scene.cycles.samples = samples
        bpy.ops.object.bake(type=kind)
        pixels = np.empty(size * size * 4, dtype=np.float32)
        image.pixels.foreach_get(pixels)
        maps[name] = pixels.reshape(size, size, 4)[:, :, :3].copy()
        bpy.data.images.remove(image)
    return maps


def _save(name, rgb, folder, color, alpha=None):
    size = rgb.shape[0]
    if color:
        rgb = np.where(rgb <= 0.0031308, rgb * 12.92, 1.055 * np.maximum(rgb, 1e-6) ** (1 / 2.4) - 0.055)
    image = bpy.data.images.new(name, size, size, alpha=alpha is not None, is_data=not color)
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(rgb, 0, 1)
    if alpha is not None:
        rgba[:, :, 3] = np.clip(alpha, 0, 1)
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = os.path.join(folder, name + ".png")
    image.file_format = "PNG"
    image.save()
    return image


def save_maps(name, maps, folder, ao_in_color=0.35):
    """Packs the baked maps into the three glTF textures and saves them.

    A little occlusion goes into the base colour as well, because occlusion
    textures only dim indirect light and the thatch needs depth in the sun.
    An "alpha" map, (size, size), goes into the colour's alpha.
    """
    ao = maps["ao"][:, :, :1]
    color = maps["color"] * (1 - ao_in_color * (1 - ao))
    orm = np.concatenate([ao, maps["rough"][:, :, 1:3]], axis=2)
    return {
        "color": _save(name + "_color", color, folder, True, maps.get("alpha")),
        "normal": _save(name + "_normal", maps["normal"], folder, False),
        "orm": _save(name + "_orm", orm, folder, False),
    }


def load_maps(name, folder):
    images = {}
    for key in ("color", "normal", "orm"):
        images[key] = bpy.data.images.load(os.path.join(folder, f"{name}_{key}.png"))
        images[key].colorspace_settings.name = "sRGB" if key == "color" else "Non-Color"
    return images


def pbr_material(name, images, cutout=False):
    """A glTF metallic-roughness material tinted by the vertex colours.

    With `cutout`, the colour's alpha cuts holes at one half.
    """
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.use_backface_culling = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = nodes["Principled BSDF"]

    def texture(key):
        node = nodes.new("ShaderNodeTexImage")
        node.image = images[key]
        return node.outputs["Color"]

    tint = nodes.new("ShaderNodeVertexColor")
    tint.layer_name = "Color"
    multiply = nodes.new("ShaderNodeMix")
    multiply.data_type, multiply.blend_type = "RGBA", "MULTIPLY"
    multiply.inputs["Factor"].default_value = 1.0
    links.new(texture("color"), multiply.inputs["A"])
    links.new(tint.outputs["Color"], multiply.inputs["B"])
    links.new(multiply.outputs["Result"], shader.inputs["Base Color"])
    if cutout:
        # The exporter reads a rounded alpha as MASK with a cutoff of 0.5.
        cut = nodes.new("ShaderNodeMath")
        cut.operation = "ROUND"
        links.new(multiply.inputs["A"].links[0].from_node.outputs["Alpha"], cut.inputs[0])
        links.new(cut.outputs[0], shader.inputs["Alpha"])
    normal = nodes.new("ShaderNodeNormalMap")
    links.new(texture("normal"), normal.inputs["Color"])
    links.new(normal.outputs["Normal"], shader.inputs["Normal"])
    split = nodes.new("ShaderNodeSeparateColor")
    links.new(texture("orm"), split.inputs[0])
    links.new(split.outputs["Green"], shader.inputs["Roughness"])
    links.new(split.outputs["Blue"], shader.inputs["Metallic"])
    # One group for every material: the exporter looks for it by name.
    group = bpy.data.node_groups.get("glTF Material Output")
    if group is None:
        group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
        group.interface.new_socket("Occlusion", socket_type="NodeSocketFloat")
    settings = nodes.new("ShaderNodeGroup")
    settings.node_tree = group
    links.new(split.outputs["Red"], settings.inputs["Occlusion"])
    return material


def export(obj, path):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.gltf(
        filepath=path,
        export_format="GLB",
        use_selection=True,
        export_tangents=True,
        export_vertex_color="MATERIAL",
        export_animations=False,
        export_yup=True,
    )
    return os.path.getsize(path)
