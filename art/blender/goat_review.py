"""Round-trip the delivered GLB, test the skin and render the performances.

blender -b --factory-startup --python-exit-code 1 -P art/blender/goat_review.py -- OUT --check --roof HOME --film
"""

import argparse
import json
import os
import sys
from math import pi
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import kit
import scene
from goat_look import setup, shot
from goat_motion import GAITS, LENGTHS
from mathutils import Vector


def load(out, level=0):
    sc = kit.reset()
    sc.render.fps = 30
    bpy.ops.import_scene.gltf(filepath=str(out / f"village_doe_lod{level}.glb"))
    arm = next(o for o in sc.objects if o.type == "ARMATURE")
    arm.animation_data.use_nla = False
    return arm


def sample(arm, clip, f):
    arm.animation_data.action = bpy.data.actions[clip]
    bpy.context.scene.frame_set(f)


def check(arm):
    mesh = arm.children[0]
    assert len(mesh.data.uv_layers) == 2 and len(mesh.data.materials) == 1
    assert len(arm.data.bones) <= 45
    assert all(1 <= len(v.groups) <= 4 and abs(sum(g.weight for g in v.groups) - 1) < 1e-4 for v in mesh.data.vertices)
    endpoints = {}
    coordinates = np.empty((len(mesh.data.vertices), 3), dtype=np.float32)
    feet = ["fore_foot.L", "fore_foot.R", "hind_foot.L", "hind_foot.R"]
    # Use a real sole vertex per foot. Check skinning after export, including
    # the last-to-first contact of a stride that spans the loop boundary.
    soles = []
    for bone in feet:
        group = mesh.vertex_groups[bone].index
        soles.append(
            min(
                (v for v in mesh.data.vertices if any(g.group == group and g.weight > 0.99 for g in v.groups)),
                key=lambda v: v.co.z,
            ).index
        )
    for name, n in LENGTHS.items():
        assert abs(bpy.data.actions[name].frame_range[1] - n) < 0.001
        track = []
        low = 1
        flight = []
        for f in range(n + 1):
            sample(arm, name, f)
            evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
            evaluated.data.vertices.foreach_get("co", coordinates.ravel())
            track.append(coordinates[soles])
            low = min(low, coordinates[:, 2].min())
            if name == "run" and 6 <= f <= 8:
                flight.append(float(coordinates[:, 2].min()) * 1000)
            if f in (0, n):
                endpoints[name, bool(f)] = coordinates.copy()
        print(name, "lowest mm", round(low * 1000, 2))
        assert low > -0.0002, (name, low)
        if name == "run":
            print("Bound clearance in mm at 6–8", [round(z, 1) for z in flight])
            assert min(flight) > 25 and flight[1] > 60
        if name in GAITS:
            gait = GAITS[name]
            for k, strike in enumerate(gait.strikes):
                steps = np.arange(gait.stance + 1)
                sole = np.asarray(track)[(strike + steps) % n, k] * 1000
                sole[:, 0] += steps * gait.speed * 1000 / 30
                error = np.linalg.norm(sole - sole[0], axis=1).max()
                print(feet[k], "travel error mm", round(error, 4))
                assert error < 0.15 and abs(sole[:, 2]).max() < 0.15
    joins = {
        "alert": ("idle", "watch"),
        "bleat": ("ridge", "ridge"),
        "brace": ("idle", "idle"),
        "sneeze": ("carried", "carried"),
        "descend": ("ridge", "idle"),
        "graze": ("idle", "idle"),
        "seek": ("idle", "idle"),
        "settle": ("idle", "rest"),
    }
    for name in LENGTHS:
        for end, loop in enumerate(joins.get(name, (name, name))):
            error = np.abs(endpoints[name, end] - endpoints[loop, False]).max()
            assert error < 0.0001, (name, end, loop, error)
    print("All loop and transition endpoints within 0.1 mm")


def ear_light(model):
    """Recover a thin-skin mask from the ear weights for offline lighting.

    The native glTF viewer has no per-texel subsurface input. The base
    material stays portable and this scattering lobe only runs in Blender.
    """
    ears = {model.vertex_groups["ear" + side].index for side in (".L", ".R")}
    mask = model.data.attributes.new("ear_skin", "FLOAT", "POINT")
    for v in model.data.vertices:
        mask.data[v.index].value = 0.53 * sum(g.weight for g in v.groups if g.group in ears)
    graph = model.data.materials[0].node_tree
    attr = graph.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = mask.name
    shader = next(node for node in graph.nodes if node.type == "BSDF_PRINCIPLED")
    shader.inputs["Subsurface Radius"].default_value = (1.0, 0.54, 0.28)
    shader.inputs["Subsurface Scale"].default_value = 0.019
    graph.links.new(attr.outputs["Fac"], shader.inputs["Subsurface Weight"])


def roof(out, arm, home):
    sc = bpy.context.scene
    sample(arm, "ridge", 46)
    ear_light(arm.children[0])
    arm.location = (0.042, -4.066, 5.753)
    bpy.ops.import_scene.gltf(filepath=str(home / "home_lod0.glb"))
    light = scene.LIGHT["gold"]
    sc.world = scene.sky(light)
    bpy.ops.object.light_add(type="SUN", location=(-10, -6, 5))
    sun = bpy.context.object
    sun.data.color = 0.75 * kit.srgb(light["sun"]) + 0.25
    sun.data.energy = 4.8
    sun.data.angle = 0.045
    sun.rotation_euler = Vector((0.86, -0.51, 0.14)).to_track_quat("Z", "Y").to_euler()
    sc.view_settings.view_transform = "Khronos PBR Neutral"
    bpy.ops.object.camera_add()
    sc.camera = bpy.context.object
    sc.cycles.samples = 24
    sc.cycles.use_denoising = True
    shot(out / "pictures", "roof", (2.7, -13.1, 1.15), (0.2, -4.06, 5.96), 2.28, (1480, 880))


def studio(out, arm, opts):
    sc = setup()
    pics = out / "pictures"
    model = arm.children[0]
    # One curved backdrop with a matte floor, turned to follow each camera.
    curve = [(-12, 0), (0.47, 0)]
    curve.extend((0.47 + 0.75 * np.sin(t), 0.75 * (1 - np.cos(t))) for t in np.linspace(0, pi / 2, 33)[1:])
    curve.append((1.22, 6))
    sweep = bpy.data.meshes.new("cyclorama")
    sweep.from_pydata(
        [(x, y, z) for y, z in curve for x in (-15, 15)],
        [],
        [(i, i + 1, i + 3, i + 2) for i in range(0, len(curve) * 2 - 2, 2)],
    )
    wall = bpy.data.objects.new("sweep", sweep)
    sc.collection.objects.link(wall)
    mat = scene.flat("backcloth", kit.srgb("536662"))
    sweep.materials.append(mat)
    for poly in sweep.polygons:
        poly.use_smooth = True
    bpy.ops.object.light_add(type="SUN", location=(2, -4, 4))
    sun = bpy.context.object
    sun.rotation_euler = Vector((0.54, -0.78, 1.96)).to_track_quat("Z", "Y").to_euler()
    sun.data.angle = 0.14
    sun.data.energy = 1.65
    sun.data.color = kit.srgb("fff4e2")
    if opts.clay or opts.stills:
        sample(arm, "idle", 0)
        original = model.data.materials[0]
        model.data.materials[0] = scene.flat("stone", kit.srgb("867e74"))
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 10
        sc.cycles.use_denoising = True
        shot(pics, "clay-side", (0.085, -2, 0.425), (0.085, 0, 0.34), 1.01, ortho=True)
        shot(pics, "clay-back", (-2, 0, 0.55), (-0.1, 0, 0.345), 0.95)
        shot(pics, "clay-boy", (1.24, -1.42, 1.15), (0.1, 0, 0.35), 1.09)
        shot(pics, "clay-legs", (0.77, -1.63, 0.26), (0.0, 0, 0.176), 0.71, (960, 550))
        model.data.materials[0] = original
    if opts.stills:
        ear_light(model)
        sample(arm, "idle", 0)
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 12
        sc.cycles.use_denoising = True
        shot(pics, "front", (2, 0, 0.55), (0.1, 0, 0.345), 0.95)
        shot(pics, "side", (0.085, -2, 0.425), (0.085, 0, 0.34), 1.01, ortho=True)
        shot(pics, "back", (-2, 0, 0.55), (-0.1, 0, 0.345), 0.95)
        shot(pics, "boy", (1.24, -1.42, 1.15), (0.1, 0, 0.35), 1.09)
        shot(pics, "face", (0.81, -0.6, 0.65), (0.394, 0, 0.55), 0.392, (1024, 820))
        shot(pics, "feet", (0.91, -0.38, 0.078), (0.172, -0.005, 0.097), 0.343, (840, 560))
        shot(pics, "tail", (-0.62, -0.76, 0.55), (-0.29, 0, 0.426), 0.264, (840, 560))
        old_direction = sun.rotation_euler.copy()
        sun.rotation_euler = Vector((-1, 0.44, 0.35)).to_track_quat("Z", "Y").to_euler()
        sun.data.energy = 6.5
        sc.cycles.samples = 32
        shot(pics, "ear", (1.34, -0.49, 0.657), (0.358, -0.103, 0.588), 0.222, (840, 560))
        sun.rotation_euler, sun.data.energy = old_direction, 1.65
        sc.cycles.samples = 12
        for label, clip, f in [
            ("flex", "trot", 6),
            ("reach", "run", 7),
            ("neck", "graze", 54),
            ("kneel", "settle", 53),
        ]:
            sample(arm, clip, f)
            shot(pics, label, (0.39, -2, 0.59), (0.076, 0, 0.313), 1.25, (750, 490))
        sample(arm, "rest", 0)
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0.315, 0.66))
        plaster = bpy.context.object
        plaster.scale = (4, 0.31, 1.32)
        plaster.data.materials.append(scene.flat("earth", kit.srgb("a76449")))
        shot(pics, "wall", (0.8, -1.45, 0.44), (0.12, 0, 0.162), 1.17, (1140, 620))
        plaster.hide_render = True
        sample(arm, "ridge", 46)
        black = scene.flat("black", (0, 0, 0))
        nodes = black.node_tree.nodes
        glow = nodes.new("ShaderNodeEmission")
        glow.inputs[0].default_value = (0, 0, 0, 1)
        black.node_tree.links.new(glow.outputs[0], nodes["Material Output"].inputs[0])
        old = model.data.materials[0]
        model.data.materials[0] = black
        shot(pics, "black", (0.84, -1.9, 0.57), (0.02, 0, 0.348), 1.05)
        sc.cycles.samples = 4
        sc.camera.data.clip_end = 100
        shot(pics, "distance30", (0, -30, 1.15), (0.02, 0, 0.35), 31.2, (1920, 1080))
        model.data.materials[0] = old
        sample(arm, "idle", 0)
        shot(pics, "distance20", (0, -20, 1.15), (0.02, 0, 0.35), 20.8, (1920, 1080))
    if not opts.film:
        return
    wall.rotation_euler.z = 0
    sc.render.engine = "BLENDER_EEVEE"
    sc.eevee.taa_render_samples = 8
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    sc.render.resolution_x, sc.render.resolution_y = 960, 600
    cam = sc.camera
    cam.data.type = "ORTHO"
    cam.data.ortho_scale = 1.39
    # Marks on the floor are stationary in world space. Track the actor
    # through the walk, trot and run, so the contacts can be judged at speed.
    chalk = scene.flat("rule", kit.srgb("c19e7a"))
    ticks = []
    for j in range(-5, 11):
        bpy.ops.mesh.primitive_plane_add(size=1, location=(j * 0.2, -0.242, 0.0002))
        ticks.append(bpy.context.object)
        ticks[-1].scale = (0.006, 0.083 if j % 5 == 0 else 0.044, 1)
        ticks[-1].data.materials.append(chalk)
    bpy.ops.mesh.primitive_cube_add(size=1, location=(-0.652, 0, 0.15))
    ledge = bpy.context.object
    ledge.scale = (1.704, 1, 0.30)
    ledge.data.materials.append(scene.flat("step", kit.srgb("90573b")))
    for name, n in LENGTHS.items():
        if opts.clips and name not in opts.clips:
            continue
        sample(arm, name, 0)
        ledge.hide_render = name != "descend"
        for tick in ticks:
            tick.hide_render = name not in GAITS
        cam.data.ortho_scale = 1.98 if name == "descend" else 1.39
        for f in range(n):
            t = min(1, max(0, (f - 17) / 10))
            arm.location = (GAITS[name].stride * 0.001 * f / n, 0, 0) if name in GAITS else (0, 0, 0)
            if name == "descend":
                arm.location = (0.76 * t, 0, 0.30 * (1 - t) + 0.545 * t * (1 - t))
            aim = Vector((0.44, 0, 0.49)) if name == "descend" else Vector((0.075 + arm.location.x, 0, 0.353))
            cam.location = aim + Vector((0.166, -3, 0.29))
            cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
            arm.keyframe_insert("location", frame=f)
            cam.keyframe_insert("location", frame=f)
        sc.frame_start, sc.frame_end = 0, n - 1
        sc.render.filepath = str(out / "frames" / name) + os.sep
        bpy.ops.render.render(animation=True)
        cam.animation_data_clear()
        # Object motion for the proof only. Do not put it in the GLB.
        arm.location = (0, 0, 0)
    (out / "lengths.json").write_text(json.dumps(LENGTHS))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--roof", type=Path)
    parser.add_argument("--film", action="store_true")
    parser.add_argument("--clips", nargs="+", choices=LENGTHS)
    parser.add_argument("--clay", action="store_true")
    parser.add_argument("--stills", action="store_true")
    parser.add_argument("--level", type=int, default=0)
    opts = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = opts.out.resolve()
    arm = load(out, opts.level)
    if opts.check:
        check(arm)
    if opts.film or opts.stills or opts.clay:
        studio(out, arm, opts)
    if opts.roof:
        arm = load(out)
        roof(out, arm, opts.roof.resolve())


if __name__ == "__main__":
    main()
