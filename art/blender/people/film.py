"""Render two synchronized 720p angles of a GLB. Keep the floor fixed under the soles."""

import argparse
import math
import subprocess
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio


def tile_floor(collection):
    # Short marks every 25 cm in capture space. The camera tracks the pelvis
    # but the ticks never follow a foot while it is planted.
    points = []
    faces = []
    for x in np.arange(-2.7, 0.75, 0.25):
        for y in np.arange(-2.4, 2.4, 0.25):
            for a, b in [(0.021, 0.0016), (0.0016, 0.021)]:
                i = len(points)
                points.extend(
                    [
                        (x - a, y - b, 0),
                        (x + a, y - b, 0),
                        (x + a, y + b, 0),
                        (x - a, y + b, 0),
                    ]
                )
                faces.append((i, i + 1, i + 2, i + 3))
    mesh = bpy.data.meshes.new("Steps")
    mesh.from_pydata(points, [], faces)
    m = studio.simple("Tile seams", (0.085, 0.067, 0.05), 0.82)
    m.diffuse_color = (0.085, 0.067, 0.05, 1)
    mesh.materials.append(m)
    collection.objects.link(bpy.data.objects.new("Steps", mesh))


def pair(sc):
    original = list(sc.objects)
    take = bpy.data.collections.new("Captured walk")
    for o in original:
        # Blender imports the rig's hidden bone display object too. It must
        # stay out of both instances even if the collection becomes visible.
        if o.hide_render or o.hide_get() or o.name.startswith("Icosphere"):
            print("Display only", o.name, flush=True)
            continue
        for source in list(o.users_collection):
            source.objects.unlink(o)
        take.objects.link(o)
    tile_floor(take)
    copies = []
    for name, angle in [("Three quarter", 145), ("Side", 90)]:
        instance = bpy.data.objects.new(name, None)
        instance.instance_type = "COLLECTION"
        instance.instance_collection = take
        sc.collection.objects.link(instance)
        instance.rotation_euler[2] = math.radians(angle)
        copies.append(instance)
    cam = bpy.data.cameras.new("Walk")
    cam.type = "ORTHO"
    cam.ortho_scale = 7.04
    camera = bpy.data.objects.new("Walk", cam)
    sc.collection.objects.link(camera)
    camera.location = (0, -8, 1.55)
    studio.aim(camera, (0, 0, 0.907))
    sc.camera = camera
    return copies


def encode(folder, file, sc):
    text = "Cycles" if sc.render.engine == "CYCLES" else "Blender Workbench"
    title = "fontsize=24:fontcolor=white:box=1:boxcolor=black@0.65:boxborderw=8:y=18"
    filters = "drawbox=x=1279:y=0:w=2:h=ih:color=black@.4:t=fill"
    for x, view in [(19, "front three-quarter"), (1299, "side")]:
        filters += (
            f",drawtext=text='{text}   /   {view}   /   {file.stem}':{title}:x={x}"
        )
    path = file.parent / f"cycles_{file.stem}_walk.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-loglevel",
            "error",
            "-y",
            "-threads",
            "2",
            "-framerate",
            "15",
            "-i",
            str(folder / "%03d.png"),
            "-frames:v",
            "90",
            "-an",
            "-filter_threads",
            "2",
            "-vf",
            filters,
            "-c:v",
            "libx264",
            "-threads",
            "3",
            "-preset",
            "fast",
            "-crf",
            "16",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(path),
        ],
        check=True,
        timeout=195,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--workbench", action="store_true")
    parser.add_argument("--frames", type=int, default=90, choices=range(1, 91))
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    file = args.file.resolve()
    sc = studio.new(1)
    sc.render.fps = 30
    bpy.ops.import_scene.gltf(filepath=str(file))
    for mat in bpy.data.materials:
        if mat.node_tree is None:
            continue
        bs = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bs is not None:
            mat.diffuse_color = bs.inputs["Base Color"].default_value
    arm = next(o for o in sc.objects if o.type == "ARMATURE")
    # Filter just the camera track. Keep the imported animation untouched.
    centres = []
    for i in range(205):
        sc.frame_set(i)
        centres.append(np.array(arm.matrix_world @ arm.pose.bones["pelvis"].head))
    centres = np.array(centres)
    print("Travel", np.ptp(centres, axis=0), flush=True)
    assert np.ptp(centres, axis=0).max() > 1
    copies = pair(sc)
    sc.render.resolution_x, sc.render.resolution_y = 2560, 720
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.compression = 4
    sc.render.use_persistent_data = True
    if args.workbench:
        sc.render.engine = "BLENDER_WORKBENCH"
        sc.display.render_aa = "FXAA"
        sc.display.shading.light = "STUDIO"
        sc.display.shading.color_type = "TEXTURE"
        sc.display.shading.show_specular_highlight = False
        sc.display.shading.show_cavity = True
        sc.display.shading.show_object_outline = False
        sc.view_settings.exposure = 1.15
        sc.world.color = (0.38, 0.36, 0.32)
    else:
        sc.cycles.max_bounces = 1
        sc.cycles.transparent_max_bounces = 24
        sc.cycles.use_denoising = False
        studio.area(sc, (-2.1, -4.3, 5.1), 470, 4.8, (0, 0, 1), (1, 0.94, 0.87))
        studio.area(sc, (3.1, 1.4, 4.1), 400, 3.2, (0, 0, 1), (1, 0.81, 0.59))
    bpy.ops.mesh.primitive_plane_add(size=50, location=(0, 0, -0.001))
    floor = studio.simple("Stage", (0.19, 0.165, 0.128), 0.8)
    floor.diffuse_color = (0.19, 0.165, 0.128, 1)
    bpy.context.object.data.materials.append(floor)
    folder = file.parent / f"cycles_{file.stem}_frames"
    folder.mkdir(exist_ok=True)
    start = time.monotonic()
    for i in range(args.frames):
        frame = 14 + i * 2
        sc.frame_set(frame)
        x, y, _ = centres[frame - 6 : frame + 7].mean(0)
        for copy, centre in zip(copies, (-1.76, 1.76)):
            copy.location = Vector(
                (centre, 0, 0)
            ) - copy.rotation_euler.to_matrix() @ Vector((x, y, 0))
        sc.render.filepath = str(folder / f"{i:03d}.png")
        bpy.ops.render.render(write_still=True)
        if i % 10 == 0:
            print("Walk", i, round(time.monotonic() - start, 2), "s", flush=True)
    if args.frames == 90:
        encode(folder, file, sc)


main()
