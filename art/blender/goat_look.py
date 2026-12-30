"""Camera tests for the doe."""

from time import perf_counter

import bpy
import scene
from kit import srgb
from mathutils import Vector
from place.sheets import label


def setup():
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 8
    sc.cycles.use_denoising = True
    sc.cycles.transparent_max_bounces = 32
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.world = scene.sky(scene.LIGHT["noon"])
    bpy.ops.object.camera_add()
    sc.camera = bpy.context.object
    sc.camera.data.clip_start = 0.01
    for pos, power, size, tint in [
        ((1.5, -1.35, 2.5), 140, 1.65, "ffdfbf"),
        ((-0.6, 0.9, 1.5), 85, 1.1, "ffdfad"),
        ((0.7, -0.8, 0.86), 7, 0.23, "e1efff"),
    ]:
        bpy.ops.object.light_add(type="AREA", location=pos)
        area = bpy.context.object
        area.rotation_euler = (Vector((0.1, 0, 0.4)) - area.location).to_track_quat("-Z", "Y").to_euler()
        area.data.energy, area.data.size, area.data.color = power, size, srgb(tint)
    return sc


def shot(out, name, eye, aim, width, size=(820, 660), ortho=False):
    camera = bpy.context.scene.camera
    camera.location = eye
    camera.data.type = "ORTHO" if ortho else "PERSP"
    camera.data.ortho_scale = width
    delta = Vector(aim) - Vector(eye)
    if wall := bpy.data.objects.get("sweep"):
        from math import atan2

        wall.rotation_euler.z = atan2(-delta.x, delta.y)
    camera.data.lens = delta.length * 36 / width
    camera.rotation_euler = delta.to_track_quat("-Z", "Y").to_euler()
    render = bpy.context.scene.render
    render.resolution_x, render.resolution_y = size
    path = out / f"cycles_{name}.png"
    render.filepath = str(path)
    start = perf_counter()
    bpy.ops.render.render(write_still=True)
    label(path, path, f"CYCLES  /  {name}", size[0])
    print(name, round(perf_counter() - start, 3))


def proofs(out, clay):
    setup()
    bpy.ops.mesh.primitive_plane_add(size=160)
    bpy.context.object.data.materials.append(scene.flat("ground", srgb("948778")))
    pics = out / "pictures"
    shot(pics, "side", (0.09, -2, 0.44), (0.09, 0, 0.34), 0.992, ortho=True)
    shot(pics, "boy", (1.24, -1.42, 1.15), (0.1, 0, 0.35), 1.09)
    if clay:
        scene.figure(-0.94, 0.6, 1.7)
        scene.figure(-0.44, 0.55, 1.25)
        shot(pics, "scale", (-0.19, -3.4, 1.15), (-0.26, 0, 0.77), 2.75)
    else:
        shot(pics, "face", (0.8, -0.56, 0.71), (0.39, 0, 0.54), 0.408)
        shot(pics, "front", (2, 0, 0.55), (0.1, 0, 0.35), 0.96)
        shot(pics, "back", (-2, 0, 0.55), (-0.1, 0, 0.35), 0.96)
        for level in range(4):
            for i in range(4):
                bpy.data.objects[f"village_doe_lod{i}"].hide_render = i != level
            shot(pics, f"lod{level}", (0.87, -1.9, 0.63), (0.08, 0, 0.34), 1.06)
