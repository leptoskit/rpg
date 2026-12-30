"""Project overlapping, curved feather meshes onto the coat in tangent space."""

import hashlib
import tomllib
from pathlib import Path

import bpy
import numpy as np
import OpenImageIO as oiio


def barbs(folder):
    # Isolate the fine structure inside one vane. Reject the photograph's
    # colour and broad lighting before applying the relief to either coat.
    path = folder / "feather.jpg"
    with (Path(__file__).resolve().parents[3] / "assets/catalog.toml").open("rb") as f:
        source = next(item for item in tomllib.load(f)["asset"] if item["id"] == "commons-feather-barbs")
    if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
        raise ValueError("Unexpected feather source. See the catalogue.")
    file = oiio.ImageInput.open(str(path))
    mono = file.read_image(format=oiio.UINT8)[1320:2856, 610:2146, 1].astype(float)
    file.close()
    mono = mono.reshape(256, 6, 256, 6).mean(axis=(1, 3))
    mean = sum(np.roll(mono, i, axis=1) for i in range(-9, 10)) / 19
    return np.clip((mono - mean) / 65, -1, 1)


def layers(u, v, wing):
    """Each row leans over the roots of the next. Distances are atlas texels."""
    rng = np.random.default_rng(314 if wing else 337)
    rows = 12 if wing else 25
    step = 512 / rows
    points = []
    colours = []
    for j in range(-3, rows + 1):
        neck = not wing and j < 10
        count = 14 if wing else (38 if neck else 42)
        span = (256 if wing else 512) / count
        for i in range(-3, count + 3):
            x = (i + 0.5 * (j % 2) + rng.uniform(-0.21, 0.21)) * span
            y = (j + rng.uniform(-0.28, 0.28)) * step
            length = step * rng.uniform(2.65, 3.45)
            width = span * rng.uniform(0.83, 1.12)
            tip = rng.uniform(0.19, 0.31) if neck else rng.uniform(0.12, 0.24)
            vane = (0.24 + 0.76 * np.sin(np.pi * v) ** tip) * (1 + 0.13 * u + 0.04 * np.sin(26 * v + 7 * u))
            sweep = rng.uniform(-0.7, 0.7) * span
            xx = x + width * u * vane + sweep * v + span * 0.18 * np.sin(4 * v + i)
            yy = y + length * v - step * (0.39 if neck else 0.25) * u**2 * v**3
            z = 1 + v * rng.uniform(5.8, 8.4) + width * 0.119 * (1 - u**2) + 0.38 * np.exp(-((u / 0.11) ** 2))
            points.append(np.stack((xx, yy, z), axis=-1))
            margin = np.maximum(abs(u), 0.75 * v**3 if neck else v**4)
            gold = np.clip((margin - (0.61 if neck else 0.72)) * 4, 0, 1)
            shaft = np.exp(-((u / 0.069) ** 2))
            tint = rng.uniform(0.74, 1.21)
            base = np.array([37, 24, 17] if neck else [54, 34, 23] if wing else [51, 36, 27])
            edge = np.array([139, 89, 43] if neck else [108, 70, 43] if wing else [94, 65, 42])
            rgb = (base + (edge - base) * (gold + 0.4 * shaft)[..., None]) * tint
            colours.append((rgb / 255) ** 2.2)
    return np.stack(points), np.stack(colours)


def surface(name, xyz, faces):
    data = bpy.data.meshes.new(name)
    data.from_pydata(xyz, [], faces)
    ob = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(ob)
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    data.materials.append(material)
    ob.select_set(True)
    return ob, material.node_tree


def project():
    """Bake emission for pigment and tangent normals for relief. No lamps or AO."""
    v, u = np.mgrid[0:1:11j, -1:1:13j]
    points = []
    colours = []
    for wing, x0 in ((False, 0), (True, 768)):
        xyz, rgb = layers(u, v, wing)
        xyz[..., 0] = np.clip(xyz[..., 0], 0, 256 if wing else 512) + x0
        points.append(xyz)
        colours.append(rgb)
    xyz = np.concatenate(points)
    xyz[..., 1] = 512 - xyz[..., 1]
    count = len(xyz)
    idx = np.arange(count * u.size).reshape(count, *u.shape)[:, :-1, :-1].ravel()
    faces = idx[:, None] + np.array([0, 13, 14, 1])
    high, tree = surface("feather_rows", xyz.reshape(-1, 3) * 0.001, faces)
    high.data.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    attr = high.data.color_attributes.new(name="pigment", type="FLOAT_COLOR", domain="POINT")
    rgba = np.ones((len(high.data.vertices), 4), np.float32)
    rgba[:, :3] = np.concatenate(colours).reshape(-1, 3)
    attr.data.foreach_set("color", rgba.ravel())
    vertex = tree.nodes.new("ShaderNodeVertexColor")
    vertex.layer_name = "pigment"
    emit = tree.nodes.new("ShaderNodeEmission")
    tree.links.new(vertex.outputs[0], emit.inputs[0])
    tree.links.new(emit.outputs[0], tree.nodes["Material Output"].inputs[0])
    plane, nodes = surface("receiver", [(0, 0, 0), (1.024, 0, 0), (1.024, 0.512, 0), (0, 0.512, 0)], [[0, 1, 2, 3]])
    plane.data.uv_layers.new().data.foreach_set("uv", [0, 0, 1, 0, 1, 1, 0, 1])
    bpy.context.view_layer.objects.active = plane
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    dest = nodes.nodes.new("ShaderNodeTexImage")
    nodes.nodes.active = dest
    maps = []
    for mode in ("EMIT", "NORMAL"):
        image = bpy.data.images.new(mode, 1024, 512, float_buffer=True, is_data=True)
        dest.image = image
        bpy.ops.object.bake(
            type=mode, use_selected_to_active=True, cage_extrusion=0.019, max_ray_distance=0.03, margin=0
        )
        pixels = np.empty(1024 * 512 * 4, np.float32)
        image.pixels.foreach_get(pixels)
        maps.append(pixels.reshape(512, 1024, 4)[::-1, :, :3].copy())
    print(f"BAKE {count} feathers, {2 * len(faces)} triangles", flush=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    pigment, normal = maps
    if np.mean(pigment[:, :512, 0] > 0) < 0.99 or normal[:, :512, 0].std() < 0.01:
        raise ValueError("Incomplete feather projection")
    return pigment.clip(0, 1) ** (1 / 2.2) * 255, normal * 2 - 1
