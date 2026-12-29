"""Renders a GLB the way LeptosKit's `render_model` example frames it.

    blender --background --factory-startup --python art/blender/look.py -- \
        MODEL.glb OUT.png [--engine eevee|cycles] [--samples 32] [--yaw 25] \
        [--distance 9] [--aim-y 2.6] [--pitch 7] [--fov 43] [--size 960x960]

The same yaw, distance, aim, pitch and field of view give the same picture in
both, so a difference between the images is a difference between renderers.
"""

import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import kit
from mathutils import Euler, Vector

parser = argparse.ArgumentParser()
parser.add_argument("model")
parser.add_argument("out")
parser.add_argument("--engine", choices=("eevee", "cycles"), default="eevee")
parser.add_argument("--samples", type=int, default=32)
parser.add_argument("--yaw", type=float, default=0)
parser.add_argument("--distance", type=float, default=9)
parser.add_argument("--aim-y", type=float, default=2.6)
parser.add_argument("--pitch", type=float, default=7)
parser.add_argument("--fov", type=float, default=42.97)
parser.add_argument("--size", default="960x960")
parser.add_argument("--no-ground", action="store_true")
parser.add_argument("--repeat", type=int, default=1, help="render again and report each time")
options = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])

scene = kit.reset()
bpy.ops.import_scene.gltf(filepath=os.path.abspath(options.model))
turn = bpy.data.objects.new("turn", None)
scene.collection.objects.link(turn)
for obj in list(scene.objects):
    if obj.parent is None and obj is not turn:
        obj.parent = turn
turn.rotation_euler.z = math.radians(options.yaw)

if not options.no_ground:
    bpy.ops.mesh.primitive_plane_add(size=80)
    ground = bpy.data.materials.new("ground")
    ground.use_nodes = True
    ground.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.36, 0.22, 0.12, 1)
    ground.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 1
    bpy.context.object.data.materials.append(ground)

pitch = math.radians(options.pitch)
camera = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
camera.data.sensor_fit = "VERTICAL"
camera.data.angle_y = math.radians(options.fov)
camera.location = (0, -options.distance * math.cos(pitch), options.aim_y + options.distance * math.sin(pitch))
camera.rotation_euler = Euler((math.pi / 2 - pitch, 0, 0))
scene.collection.objects.link(camera)
scene.camera = camera

# A low, warm sun over the left shoulder and a cool sky: the village at golden hour.
sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
sun.data.energy, sun.data.angle, sun.data.color = 4.2, 0.03, (1.0, 0.84, 0.62)
sun.rotation_euler = Vector((-0.62, -0.68, 0.62)).to_track_quat("Z", "Y").to_euler()
scene.collection.objects.link(sun)
world = bpy.data.worlds.new("sky")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.55, 0.68, 0.90, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
scene.world = world

scene.render.engine = "BLENDER_EEVEE" if options.engine == "eevee" else "CYCLES"
if options.engine == "eevee":
    scene.eevee.taa_render_samples = options.samples
    scene.eevee.use_raytracing = True
else:
    scene.cycles.samples = options.samples
    scene.cycles.use_denoising = True
scene.view_settings.view_transform = "Khronos PBR Neutral"
scene.render.resolution_x, scene.render.resolution_y = map(int, options.size.split("x"))
scene.render.filepath = os.path.abspath(options.out)

seconds = []
for _ in range(options.repeat):
    start = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    seconds.append(round(time.perf_counter() - start, 3))
print(json.dumps({"out": options.out, "engine": options.engine, "samples": options.samples, "render_seconds": seconds}))
