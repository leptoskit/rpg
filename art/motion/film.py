"""Draw clips on a dressed character, from the side and the front.

blender -b -t 3 --factory-startup -P art/motion/film.py -- dressed.glb out_dir walk [--fast]
"""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector


def options():
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("clips", nargs="+")
    parser.add_argument(
        "--fast", action="store_true", help="Workbench, for a first look"
    )
    parser.add_argument("--views", default="side,front")
    parser.add_argument(
        "--every", type=int, default=1, help="draw one stored frame in so many"
    )
    parser.add_argument("--height", type=int, default=480)
    parser.add_argument("--samples", type=int, default=10)
    parser.add_argument("--tall", type=float, default=1.35)
    parser.add_argument("--stills", default="", help="only these stored frames")
    return parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])


def ground(scene):
    """A sandy floor with a line every 100 mm and a bold one every metre, so that a slide shows."""
    for i in range(-20, 121):
        thick = 0.006 if i % 10 == 0 else 0.0018
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, -i * 0.1, -0.0008))
        bpy.context.object.scale = (3, thick, 0.002)
        bpy.context.object.data.materials.append(paint("line", (0.12, 0.09, 0.06)))
    bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0))
    bpy.context.object.data.materials.append(paint("sand", (0.42, 0.34, 0.24)))


def paint(name, colour):
    found = bpy.data.materials.get(name)
    if found:
        return found
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*colour, 1)
    material.use_nodes = True
    material.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (
        *colour,
        1,
    )
    material.node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value = 0.9
    return material


def fruit(size):
    """A small thing in a hand, about as long as a palm."""
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=20)
    made = bpy.context.object
    for v in made.data.vertices:
        v.co = [c * w / 2 for c, w in zip(v.co, size)]
    made.data.materials.append(paint("fruit", (0.55, 0.42, 0.10)))
    bpy.ops.object.shade_smooth()
    return made


def basket(wide, tall):
    """A basket of split cane, as those of the village: `place/palm.py` has the shape."""
    shape = [(0.0, 0.87), (0.15, 0.92), (0.3, 0.955), (0.63, 1.0), (1.0, 0.95)]
    rings = [(0.0, 0.0), *((w, h) for h, w in shape)]
    rings += [(w - 0.06, max(h, 0.05)) for h, w in reversed(shape)] + [(0.0, 0.05)]
    sides, points, faces = 48, [], []
    for n, (away, high) in enumerate(rings):
        for k in range(sides):
            a = 2 * math.pi * k / sides
            r = away * wide / 2 + (0.007 if k % 2 else 0.002) * (away > 0)
            points.append((r * math.cos(a), r * math.sin(a), high * tall))
            if n:
                m, k2 = (n - 1) * sides, (k + 1) % sides
                faces.append((m + k, m + k2, n * sides + k2, n * sides + k))
    mesh = bpy.data.meshes.new("Basket")
    mesh.from_pydata(points, [], faces)
    made = bpy.data.objects.new("Basket", mesh)
    mesh.materials.append(paint("cane", (0.36, 0.22, 0.10)))
    bpy.context.scene.collection.objects.link(made)
    return made


def spear(long, thick):
    """A pole with a point, for looking only. The game has its own."""
    bpy.ops.mesh.primitive_cylinder_add(radius=thick / 2, depth=long, vertices=16)
    pole = bpy.context.object
    pole.data.materials.append(paint("shaft", (0.42, 0.30, 0.17)))
    # Blender's +Z is up, and the point runs along glTF's +Z.
    pole.data.transform(Matrix.Rotation(math.pi / 2, 4, "X"))
    bpy.ops.mesh.primitive_cone_add(radius1=thick * 0.6, depth=0.2, vertices=16)
    point = bpy.context.object
    point.data.materials.append(paint("iron", (0.12, 0.12, 0.13)))
    ahead = Matrix.Translation((0, -long / 2 - 0.1, 0))
    point.data.transform(ahead @ Matrix.Rotation(math.pi / 2, 4, "X"))
    pole.select_set(True)
    bpy.context.view_layer.objects.active = pole
    bpy.ops.object.join()
    return pole


def put(thing, path, seconds):
    """Move the thing to where it is at this time. glTF has +Y up, Blender +Z."""
    times = path["times"]
    k = min(range(len(times)), key=lambda n: abs(times[n] - seconds))
    x, y, z = path["at"][k]
    a, b, c, w = path["turn"][k]
    thing.location = (x, -z, y)
    thing.rotation_mode = "QUATERNION"
    thing.rotation_quaternion = Quaternion((w, a, -c, b))


def show(scene, arm, span, share):
    """Pose the body some share of the way through the clip. Returns where its hips are."""
    t = span[0] + (span[1] - span[0]) * share
    scene.frame_set(int(t), subframe=t - int(t))
    return arm.matrix_world @ arm.pose.bones["pelvis"].head


def main():
    args = options()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(args.model))
    scene = bpy.context.scene
    arm = next(o for o in scene.objects if o.type == "ARMATURE")
    for o in list(scene.objects):
        if o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o)
    ground(scene)
    scene.world = bpy.data.worlds.new("Sky")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (
        0.62,
        0.72,
        0.86,
        1,
    )
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.75
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    sun.data.energy, sun.data.angle = 3.2, 0.03
    sun.rotation_euler = (math.radians(48), 0, math.radians(38))
    scene.collection.objects.link(sun)
    camera = bpy.data.objects.new("Eye", bpy.data.cameras.new("Eye"))
    scene.collection.objects.link(camera)
    scene.camera = camera
    camera.data.lens = 70
    render = scene.render
    render.resolution_y = args.height
    render.resolution_x = args.height * 3 // 4 // 2 * 2
    render.image_settings.file_format = "PNG"
    if args.fast:
        render.engine = "BLENDER_WORKBENCH"
        scene.display.shading.light = "STUDIO"
        scene.display.shading.color_type = "MATERIAL"
        scene.display.shading.show_shadows = True
        scene.display.shading.show_cavity = True
        scene.display.render_aa = "FXAA"
    else:
        render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = args.samples
        scene.cycles.use_denoising = True
        scene.cycles.max_bounces = 3
        scene.cycles.transparent_max_bounces = 12
        render.use_persistent_data = True
    scene.view_settings.view_transform = "AgX"
    args.out.mkdir(parents=True, exist_ok=True)
    beside = args.model.with_name(
        args.model.stem.replace("_dressed", "") + "_things.json"
    )
    things = json.loads(beside.read_text()) if beside.exists() else {}
    rate = render.fps / render.fps_base
    for name in args.clips:
        action = next(
            a
            for a in bpy.data.actions
            if a.name.split("_Boy")[0] == name or a.name == name
        )
        arm.animation_data_create()
        for track in list(arm.animation_data.nla_tracks):
            arm.animation_data.nla_tracks.remove(track)
        arm.animation_data.action = action
        arm.animation_data.action_slot = action.slots[0]
        span = tuple(action.frame_range)
        frames = round((span[1] - span[0]) / rate * 30)
        if args.stills:
            chosen = [int(k) for k in args.stills.split(",")]
        else:
            chosen = range(0, frames + 1, args.every)

        path = things.get(name)
        thing = None
        if path:
            if "size" in path:
                thing = fruit(path["size"])
            elif "long" in path:
                thing = spear(path["long"], path["thick"])
            else:
                thing = basket(path["wide"], path["tall"])

        # The camera rides at the clip's mean speed, so any surge is the walker's own.
        a, b = show(scene, arm, span, 0), show(scene, arm, span, 1)
        for view in args.views.split(","):
            folder = args.out / f"{name}_{view}"
            folder.mkdir(exist_ok=True)
            for old in folder.glob("*.png"):
                old.unlink()
            for n, k in enumerate(chosen):
                show(scene, arm, span, k / frames)
                if thing:
                    put(thing, path, path["times"][-1] * k / frames)
                at = a.lerp(b, k / frames)
                aim = Vector((at.x, at.y, args.tall * 0.47))
                away = {
                    "side": Vector((1, 0, 0.06)),
                    "front": Vector((0.0, -1, 0.06)),
                    "three": Vector((0.7, -0.72, 0.16)),
                    "feet": Vector((1, 0, 0.12)),
                    "feetfront": Vector((0, -1, 0.2)),
                    "hand_l": Vector((0.6, -0.8, 0.3)),
                    "hand_r": Vector((-0.6, -0.8, 0.3)),
                    "back": Vector((0.0, 1, 0.06)),
                }[view]
                far = args.tall * 2.95
                if view.startswith("feet"):
                    aim.z, far = args.tall * 0.12, args.tall * 1.15
                if view.startswith("hand"):
                    aim = arm.matrix_world @ arm.pose.bones[view].tail
                    far = args.tall * 0.75
                camera.location = aim + away * far
                camera.rotation_euler = (
                    (aim - camera.location).to_track_quat("-Z", "Y").to_euler()
                )
                render.filepath = str(folder / f"{n:04d}.png")
                bpy.ops.render.render(write_still=True)
            print("DREW", folder, len(chosen), flush=True)
        if thing:
            bpy.data.objects.remove(thing)


if __name__ == "__main__":
    main()
    sys.stdout.flush()
