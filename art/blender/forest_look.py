"""Review the exported plants in Blender. Run after forest.py."""

import argparse
import sys
import time
from math import radians
from pathlib import Path

import bpy
from mathutils import Vector as V

sys.path.insert(0, str(Path(__file__).parent))
import kit
from forest import pose


def surface(name, color, rough=0.8):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*kit.srgb(color), 1)
    shader.inputs["Roughness"].default_value = rough
    return mat


def studio(gold=False):
    scene = kit.reset()
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 12
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    cam = bpy.data.objects.new("Lens", bpy.data.cameras.new("Lens"))
    scene.collection.objects.link(cam)
    scene.camera = cam
    cam.data.clip_start = 0.004
    cam.data.clip_end = 500
    cam.data.sensor_fit = "VERTICAL"
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    scene.collection.objects.link(sun)
    sun.data.energy = 5.5 if gold else 4.6
    sun.data.color = kit.srgb("ffb066" if gold else "fff4e2")
    sun.data.angle = 0.048
    sun.rotation_euler = (
        V((-0.88, -0.47, 0.141 if gold else 2.05)).to_track_quat("Z", "Y").to_euler()
    )
    scene.world = bpy.data.worlds.new("Sky")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes["Background"]
    bg.inputs[0].default_value = (0.6, 0.77, 1, 1)
    bg.inputs[1].default_value = 0.67
    return scene


def shot(scene, path, eye, target, fov=47, width=768, height=768):
    cam = scene.camera
    cam.location = eye
    cam.rotation_euler = (V(target) - V(eye)).to_track_quat("-Z", "Y").to_euler()
    cam.data.angle_y = radians(fov)
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.filepath = str(path)
    start = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    print(path.name, round(time.perf_counter() - start, 3), "s", flush=True)


def load(out, name):
    bpy.ops.import_scene.gltf(filepath=str(out / (name + ".glb")))
    return [o for o in bpy.context.selected_objects if o.type == "MESH"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("names", nargs="*")
    parser.add_argument("--grey", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    scene = studio()
    for name in args.names or sorted(f.stem for f in out.glob("*.glb")):
        objects = load(out, name)
        if args.grey:
            for ob in objects:
                for mat in ob.data.materials:
                    port = mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"]
                    for link in list(port.links):
                        mat.node_tree.links.remove(link)
                    port.default_value = (0.45, 0.45, 0.45, 1)
            for x, h in ((-1.35, 1.7), (-0.65, 1.26)):
                for z, w, d in ((0.43, 0.093, 0.43), (0.93, 0.081, 0.076)):
                    bpy.ops.mesh.primitive_uv_sphere_add(location=(x, -3, h * z))
                    bpy.context.object.scale = (w * h, w * h, d * h)
                    objects.append(bpy.context.object)

        def look(tag, eye, target, fov, name=name):
            shot(scene, out / (name + "-" + tag + ".png"), eye, target, fov)

        if name.startswith(("plantain", "fern", "broad", "grass")):
            scale, aim = {
                "plantain": (8, 2.48),
                "fern": (2.1, 0.29),
                "broad": (2.36, 0.58),
                "grass": (0.96, 0.14),
            }[name.split("_")[0]]
            look("full", (0, -scale, min(1.15, scale * 0.54)), (0, 0, aim), 49)
            if name.endswith("lod0"):
                if name.startswith("plantain"):
                    look("close", (1.45, -2.2, 2.5), (0, -0.54, 1.85), 43)
                else:
                    look(
                        "close",
                        (0.24 * scale, -0.39 * scale, 0.6 * scale),
                        (0, 0, aim),
                        47,
                    )
                look("near", (0, -5, 1.15), (0, 0, aim), 54)
                look("far", (0, -50, 1.15), (0, 0, aim), 43)
        elif name.startswith("mangrove"):
            look("full", (0, -14, 1.15), (0, 0, 4), 49)
            if name.endswith("lod0"):
                look("close", (0, -5, 1.15), (0, 0, 1.3), 56)
                look("crawl", (0, -2.6, 0.59), (0, 0, 0.73), 72)
                look("far", (0, -50, 1.15), (0, 0, 4), 43)
        elif name.startswith(("iroko", "fork")):
            look("full", (0, -41, 1.15), (0, 0, 17), 49)
            if name.endswith("lod0"):
                look("close", (0.45, -5, 1.15), (0, 0, 2), 62)
                look("far", (0, -50, 1.15), (0, 0, 17), 43)
        elif name.startswith(("oil", "young")):
            tall = name.startswith("oil")
            h = 9.8 if tall else 1.65
            look(
                "full",
                (0, -18 if tall else -10, 1.15),
                (0, 0, 7.6 if tall else 2.7),
                50,
            )
            if name.endswith("lod0"):
                look("close", (0.45, -2.1, h - 0.7), (0, 0, h - 0.17), 53)
                look("near", (0, -5, 1.15), (0, 0, h), 74)
                look("far", (0, -50, 1.15), (0, 0, h * 0.7), 43)
        elif name.startswith(("shy", "carried", "patch")):
            for fold, label in [(0, "full"), (0.5, "half"), (1, "closed")]:
                for ob in objects:
                    if ob.data.shape_keys:
                        ob.data.shape_keys.animation_data_clear()
                        pose(ob, fold)
                aim = 0.041 if name.startswith("carried") else 0.065
                if name == "patch":
                    look(label, (0, -1.12, 1.15), (0, 0, 0.05), 51)
                    if fold != 0.5:
                        look(label + "-4m", (0, -4, 1.15), (0, 0, 0.05), 43)
                else:
                    look(label, (0.09, -0.26, 0.27), (0, 0, aim), 46)
                    if name == "shy_lod0" and fold == 0:
                        look("close", (0.035, -0.069, 0.16), (0, 0, 0.062), 53)
                    if name == "carried_lod0" and fold == 0:
                        look("close", (0.043, -0.14, -0.046), (0, 0, -0.019), 48)
                    if name == "shy_lod0" and fold != 0.5:
                        look(label + "-5m", (0, -5, 1.15), (0, 0, 0.05), 43)
                        look(label + "-50m", (0, -50, 1.15), (0, 0, 0.05), 43)
                        look(label + "-4m", (0, -4, 1.15), (0, 0, 0.05), 43)
        else:
            if name.endswith("lod0"):
                look("roots", (6, -9, 1.15), (0, 0, 2.6), 48)
            look("full", (0, -50, 1.15), (0, 0, 21), 51)
            if name.endswith("lod0"):
                look("close", (0.45, -5, 1.15), (0, 0, 2.1), 78)
                look("far", (0, -200, 1.15), (0, 0, 20), 43)
        for obj in objects:
            bpy.data.objects.remove(obj, do_unlink=True)


if __name__ == "__main__":
    main()
