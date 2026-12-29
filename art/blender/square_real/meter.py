"""Cosine-weighted sky visibility and the full horizon at a standing eye."""

import json
import math
from pathlib import Path

import bpy
import numpy as np
import OpenImageIO as oiio
import plan
from mathutils import Vector
from place import camera, sheets
from place.surface import CUTOUTS


def check_leaves(scene, name):
    material = bpy.data.materials[name]
    plants = [obj for obj in scene.objects if obj.type == "MESH" and obj.active_material == material]
    for obj in plants:
        if not (obj.visible_diffuse and obj.visible_glossy and obj.visible_transmission and obj.visible_shadow):
            raise ValueError(f"Missing light paths through {obj.name}")
    if not plants:
        raise ValueError("No canopy")
    nodes = material.node_tree.nodes
    color = nodes["Principled BSDF"].inputs["Base Color"].links[0].from_socket
    thin = next(n for n in nodes if n.type == "BSDF_TRANSLUCENT")
    if thin.inputs["Color"].links[0].from_socket != color:
        raise ValueError("Leaf transmission must use the blade pigment")
    print("Foliage blocking indirect light", len(plants), "objects. Translucency uses the leaf colour.", flush=True)


def render(out: Path, gpu, level=0):
    suffix = f"_lod{level}" if level else ""
    s = camera.settings(gpu, 0, "None")
    s.view_settings.view_transform = "Standard"
    s.cycles.samples = 4
    s.cycles.use_denoising = False
    s.cycles.max_bounces = 0
    s.cycles.transparent_max_bounces = 72
    s.world = bpy.data.worlds.new("White sky")
    s.world.use_nodes = True
    s.world.node_tree.nodes["Background"].inputs[0].default_value = (1, 1, 1, 1)
    # Require every leaf material used here, including the Shed roof.
    # The shared list also covers leaves unique to the Landing.
    for name in ("backlit leaves", "tree profiles", "broad leaves", "dried palm"):
        check_leaves(s, name)
    for m in bpy.data.materials:
        if m.users and m.use_nodes:
            tree = m.node_tree
            black = tree.nodes.new("ShaderNodeEmission")
            black.inputs[1].default_value = 0
            socket = tree.nodes["Material Output"].inputs[0]
            if m.name in CUTOUTS:
                # Preserve exactly the alpha-tested holes in the leaf atlas.
                socket = socket.links[0].from_node.inputs[2]
            tree.links.new(black.outputs[0], socket)
    x, y = -5.2, -17.6
    bpy.ops.object.camera_add(location=(x, y, 1.6 + float(plan.ground(x, y))))
    s.camera = bpy.context.object
    lens = s.camera.data
    lens.type = "PANO"
    lens.clip_end = 380
    report = {"eye": list(s.camera.location)}
    for up in [True, False]:
        name = ("sky_share" if up else "horizon") + suffix
        width, height = (448, 448) if up else (1152, 576)
        s.render.resolution_x, s.render.resolution_y = width, height
        s.camera.rotation_euler = Vector((0, 0, 1) if up else (0, 1, 0)).to_track_quat("-Z", "Y").to_euler()
        lens.panorama_type = "FISHEYE_EQUIDISTANT" if up else "EQUIRECTANGULAR"
        lens.fisheye_fov = math.pi
        s.render.image_settings.file_format = "OPEN_EXR"
        s.render.filepath = str(out / f"cycles_{name}.exr")
        bpy.ops.render.render(write_still=True)
        pixels = oiio.ImageBuf(s.render.filepath).get_pixels(oiio.FLOAT)[:, :, 0]
        if up:
            # A pixel covers solid angle proportional to sin(theta)/theta.
            v = (np.arange(width) + 0.5) / width - 0.5
            theta = np.hypot(v[:, None], v) * math.pi
            weight = np.where(theta < math.pi / 2, np.cos(theta) * np.sinc(theta / math.pi), 0)
            report["cosine_sky"] = float(np.average(pixels, weights=weight))
        else:
            latitude = math.pi * (0.5 - (np.arange(height) + 0.5) / height)
            weight = np.cos(latitude) * (abs(latitude) < math.radians(20))
            report["horizon_20_degrees"] = float(np.average(pixels.mean(axis=1), weights=weight))
        path = out / f"cycles_{name}_plain.png"
        s.render.image_settings.file_format = "PNG"
        bpy.data.images["Render Result"].save_render(str(path), scene=s)
        sheets.label(path, out / f"cycles_{name}.png", "CYCLES   /   " + name.upper().replace("_", " "), width)
    print(json.dumps(report), flush=True)
    (out / f"sky_share{suffix}.json").write_text(json.dumps(report, indent=2) + "\n")
