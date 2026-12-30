"""Round-trip the delivered GLB, test the skin and render the performances.

blender -b -t 4 --factory-startup --python-exit-code 1 -P art/blender/goat_review.py -- OUT --check --roof HOME --film
"""

import argparse
import json
import os
import sys
from math import pi, radians, tan
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import kit
import scene
from goat_look import setup, shot
from goat_motion import GAITS, LENGTHS, RIDGE_Z
from mathutils import Matrix, Vector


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


def check_lids(arm):
    """Test the skinned L0 lid surface, including the space between vertices."""
    from mathutils.geometry import closest_point_on_tri

    mesh = arm.children[0]
    data = mesh.data
    uv = data.uv_layers[0].data
    lids = {"R": [], "L": []}
    # Exclude the two closing fans behind each eye. The guard hairs
    # repeat their own atlas over these same UVs.
    for face in data.polygons:
        if face.material_index != 0:
            continue
        points = [uv[i].uv * 2048 for i in face.loop_indices]
        if all(1152 < p.x < 2048 and 1800 < p.y < 1908 for p in points):
            lids["R" if points[0].x < 1600 else "L"].append(face.vertices[:])
    nearest = 1
    for f in range(44, 50):
        sample(arm, "idle", f)
        vertices = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices
        for side, triangles in lids.items():
            centre = arm.pose.bones["eye." + side].head
            assert triangles
            for tri in triangles:
                q = closest_point_on_tri(centre, *(vertices[i].co for i in tri))
                nearest = min(nearest, (q - centre).length)
    clearance = nearest * 1000 - 15.1
    print("Minimum blink clearance mm", round(clearance, 3))
    assert clearance > 0, clearance


def check(arm):
    mesh = arm.children[0]
    assert len(mesh.data.uv_layers) == 2 and 1 <= len(mesh.data.materials) <= 8
    assert arm.data.bones["leaf"].parent.name == "jaw"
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
    # A right hoof rolls on the timber. Its outer toe is lower than
    # the ankle solver's centre, so compare with this same toe at rest.
    sample(arm, "ridge", 0)
    perched = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices
    heights = [perched[i].co.z * 1000 for i in soles]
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
                assert error < 0.15
                if name.startswith("roof_"):
                    assert abs(sole[:, 2] - heights[k]).max() < 0.15
                else:
                    assert abs(sole[:, 2]).max() < 0.15
    joins = {
        "alert": ("idle", "watch"),
        "climb": ("idle", "ridge"),
        "roof_brace": ("ridge", "ridge"),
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


# Blender east, north, up. The imported armature uses quaternion rotation.
PERCH = Matrix.Translation((-0.017, 0, -0.064)) @ Matrix.Rotation(-pi / 2, 4, "Z")


def check_ridge(arm, strip):
    """The strip is the actual Home ridge, with its origin at roof_edge."""
    from mathutils.bvhtree import BVHTree

    mesh = arm.children[0]
    bpy.ops.import_scene.gltf(filepath=str(strip))
    roof_mesh = bpy.context.scene.objects["ridge"]
    tree = BVHTree.FromPolygons(
        [roof_mesh.matrix_world @ v.co for v in roof_mesh.data.vertices],
        [p.vertices[:] for p in roof_mesh.data.polygons],
    )
    groups = {}
    for leg, s in RIDGE_Z:
        name = leg + "_foot." + ("L" if s == 1 else "R")
        group = mesh.vertex_groups[name].index
        groups[name] = [
            v.index for v in mesh.data.vertices if any(g.group == group and g.weight > 0.99 for g in v.groups)
        ]
    for action, f in [("ridge", 46), ("bleat", 14), ("roof_brace", 24)]:
        sample(arm, action, f)
        evaluated = mesh.evaluated_get(bpy.context.evaluated_depsgraph_get())
        clearance = []
        for name, vertices in groups.items():
            distances = []
            for idx in vertices:
                p = PERCH @ evaluated.data.vertices[idx].co
                q, _, _, _ = tree.ray_cast(p + Vector((0, 0, 0.12)), Vector((0, 0, -1)))
                if q is None:
                    raise ValueError(f"Missing roof below {name}")
                distances.append((p.z - q.z) * 1000)
            clearance.append(min(distances))
        print(action, "hoof clearance mm", [round(z, 3) for z in clearance])
        assert max(map(abs, clearance)) < 2, clearance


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


# Both cameras use the Home glTF frame and vertical field of view.
ROOF_CAMERA = {"eye": [-7.71, 5.78, 0.12], "target": [-6.017, 6.07, -0.54], "fov_degrees": 27}
YARD_CAMERA = {"eye": [-12, 1.21, 0.4], "target": [-6, 6, -0.55], "fov_degrees": 9}
HOME_EDGE = Vector((-6, 0.6, 5.8))


def write_look(out, shared, level):
    """Reference the existing Home package. No copies or edits to the house."""
    look = json.loads((shared / "look.json").read_text())
    folder = out / "roof"
    folder.mkdir(exist_ok=True)
    prefix = os.path.relpath(shared, folder)
    for key in ("model", "terrain", "placement"):
        look[key] = os.path.join(prefix, look[key])
    look["sky"]["file"] = os.path.join(prefix, look["sky"]["file"])
    look["cameras"] = {"roof": ROOF_CAMERA, "yard": YARD_CAMERA}
    # The walls node translates the house from village coordinates.
    placement = json.loads((shared / "placement.json").read_text())
    east, north = placement["origin_xy"]
    x, y, z = HOME_EDGE + PERCH.translation
    look["figures"] = [
        {
            "model": f"../village_doe_lod{level}.bc7.glb",
            "at": "walls",
            "offset": [east + x, z, -north - y],
            "turn_degrees": -90,
            "hold": {"clip": "ridge", "seconds": 46 / 30},
        }
    ]
    (folder / "look.json").write_text(json.dumps(look, indent=2) + "\n")


def roof(out, arm, home):
    sc = bpy.context.scene
    sample(arm, "ridge", 46)
    ear_light(arm.children[0])
    arm.matrix_world = Matrix.Translation(HOME_EDGE) @ PERCH
    bpy.ops.import_scene.gltf(filepath=str(home / "home_lod0.glb"))
    look = json.loads((home / "look.json").read_text())
    sc.world = bpy.data.worlds.new("Home")
    sc.world.use_nodes = True
    tree = sc.world.node_tree
    env = tree.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(home / look["sky"]["file"]))
    tree.links.new(env.outputs["Color"], tree.nodes["Background"].inputs["Color"])
    tree.nodes["Background"].inputs["Strength"].default_value = look["sky"]["strength"]
    bpy.ops.object.light_add(type="SUN")
    sun = bpy.context.object
    light = look["sun"]
    sun.data.color = light["colour"]
    sun.data.energy = light["power_cycles"]
    sun.data.angle = light["angle_degrees"] * pi / 180
    x, z, south = light["direction_to_sun"]
    sun.rotation_euler = Vector((x, -south, z)).to_track_quat("Z", "Y").to_euler()
    sc.view_settings.view_transform = look["view_transform"]
    sc.view_settings.look = look["look"]
    sc.view_settings.exposure = look["exposure_ev"]
    bpy.ops.object.camera_add()
    sc.camera = bpy.context.object
    sc.cycles.samples = 12
    sc.cycles.transparent_max_bounces = 32
    sc.cycles.use_denoising = True

    def blender_point(key):
        x, z, south = ROOF_CAMERA[key]
        return Vector((x, -south, z))

    eye, aim = blender_point("eye"), blender_point("target")
    width = 2 * (eye - aim).length * tan(radians(ROOF_CAMERA["fov_degrees"]) / 2) * 790 / 516
    shot(out / "pictures", "roof", eye, aim, width, (790, 516))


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
    original = list(model.data.materials)
    if opts.clay or opts.stills:
        sample(arm, "idle", 0)
        stone = scene.flat("stone", kit.srgb("867e74"))
        # Hide the hair cards completely for the anatomy views.
        invisible = scene.flat("invisible", (0, 0, 0))
        graph = invisible.node_tree
        transparent = graph.nodes.new("ShaderNodeBsdfTransparent")
        graph.links.new(transparent.outputs[0], graph.nodes["Material Output"].inputs[0])
        for slot in model.material_slots:
            slot.material = invisible if slot.material.name.startswith("Guard hairs") else stone
        sc.render.engine = "CYCLES"
        sc.cycles.samples = 10
        sc.cycles.use_denoising = True
        shot(pics, "clay-side", (0.085, -2, 0.425), (0.085, 0, 0.34), 1.01, ortho=True)
        shot(pics, "clay-back", (-2, 0, 0.55), (-0.1, 0, 0.345), 0.95)
        shot(pics, "clay-boy", (1.24, -1.42, 1.15), (0.1, 0, 0.35), 1.09)
        shot(pics, "clay-legs", (0.77, -1.63, 0.26), (0.0, 0, 0.176), 0.71, (960, 550))
        for slot, material in zip(model.material_slots, original):
            slot.material = material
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
        for slot in model.material_slots:
            if slot.material.name.startswith("Guard hairs"):
                # Keep the coverage mask on the silhouette.
                slot.material = slot.material.copy()
                graph = slot.material.node_tree
                shader = next(n for n in graph.nodes if n.type == "BSDF_PRINCIPLED")
                base = shader.inputs["Base Color"]
                graph.links.remove(base.links[0])
                base.default_value = (0, 0, 0, 1)
                shader.inputs["Specular IOR Level"].default_value = 0
            else:
                slot.material = black
        shot(pics, "black", (0.84, -1.9, 0.57), (0.02, 0, 0.348), 1.05)
        sc.cycles.samples = 4
        sc.camera.data.clip_end = 100
        shot(pics, "distance30", (0, -30, 1.15), (0.02, 0, 0.35), 31.2, (1920, 1080))
        for slot, material in zip(model.material_slots, original):
            slot.material = material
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
        jumping = name in ("climb", "descend")
        ledge.hide_render = not jumping
        ledge.location.x = 1.412 if name == "climb" else -0.652
        for tick in ticks:
            tick.hide_render = name not in GAITS
        cam.data.ortho_scale = 1.98 if jumping else 1.39
        for f in range(n):
            t = min(1, max(0, (f - 17) / 10))
            arm.location = (GAITS[name].stride * 0.001 * f / n, 0, 0) if name in GAITS else (0, 0, 0)
            if name == "descend":
                arm.location = (0.76 * t, 0, 0.30 * (1 - t) + 0.545 * t * (1 - t))
            elif name == "climb":
                t = min(1, max(0, (f - 15) / 9))
                arm.location = (0.76 * t, 0, 0.3 * t + 0.441 * t * (1 - t))
            aim = Vector((0.44, 0, 0.49)) if jumping else Vector((0.075 + arm.location.x, 0, 0.353))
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
    parser.add_argument("--ridge-strip", type=Path)
    parser.add_argument("--look", type=Path, help="Home shared folder for rpg-look")
    parser.add_argument("--film", action="store_true")
    parser.add_argument("--clips", nargs="+", choices=LENGTHS)
    parser.add_argument("--clay", action="store_true")
    parser.add_argument("--stills", action="store_true")
    parser.add_argument("--level", type=int, choices=range(4), default=0)
    opts = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = opts.out.resolve()
    if opts.look:
        write_look(out, opts.look.resolve(), opts.level)
    arm = load(out, opts.level)
    if opts.check:
        if opts.level == 0:
            check_lids(arm)
        check(arm)
    if opts.ridge_strip:
        check_ridge(arm, opts.ridge_strip.resolve())
    if opts.film or opts.stills or opts.clay:
        if opts.ridge_strip:
            arm = load(out, opts.level)
        studio(out, arm, opts)
    if opts.roof:
        if opts.ridge_strip or opts.film or opts.stills or opts.clay:
            arm = load(out, opts.level)
        roof(out, arm, opts.roof.resolve())


if __name__ == "__main__":
    main()
