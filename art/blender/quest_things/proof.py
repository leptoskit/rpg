"""Matched contact plates. Hands and the support are never exported with the item."""

import json
import math
import shutil

import bpy
import gpu_textures
import grips
import kit
import numpy as np
import scene
from mathutils import Vector
from place import camera
from place.geometry import Batch

THIN = 0.57


def export(path, thin=None):
    thin = thin or {"shy": THIN}
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_tangents=True,
        export_animations=False,
        export_vertex_color="NAME",
        export_vertex_color_name="tint",
        export_all_vertex_colors=False,
        export_extras=True,
        export_try_sparse_sk=False,
        export_morph=True,
        export_morph_normal=True,
    )
    doc, data = gpu_textures.read(path)
    for m in doc["materials"]:
        if m["name"] in thin:
            m["doubleSided"] = True
            ext = "KHR_materials_diffuse_transmission"
            m.setdefault("extensions", {})[ext] = {
                "diffuseTransmissionFactor": thin[m["name"]],
                "diffuseTransmissionColorTexture": m["pbrMetallicRoughness"]["baseColorTexture"].copy(),
            }
            doc["extensionsUsed"] = sorted({*doc.get("extensionsUsed", []), ext})
    gpu_textures.write(path, doc, data)


def tint_leaves(mat, thin=THIN):
    tree = mat.node_tree
    diffuse = tree.nodes["Principled BSDF"]
    trans = tree.nodes.new("ShaderNodeBsdfTranslucent")
    tree.links.new(diffuse.inputs["Base Color"].links[0].from_socket, trans.inputs["Color"])
    tree.links.new(diffuse.inputs["Normal"].links[0].from_socket, trans.inputs["Normal"])
    mix = tree.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = thin
    tree.links.new(diffuse.outputs[0], mix.inputs[1])
    tree.links.new(trans.outputs[0], mix.inputs[2])
    tree.links.new(mix.outputs[0], tree.nodes["Material Output"].inputs[0])
    if diffuse.inputs["Alpha"].links:
        # A cutout cuts both sides of the sheet.
        clear = tree.nodes.new("ShaderNodeBsdfTransparent")
        cut = tree.nodes.new("ShaderNodeMixShader")
        tree.links.new(diffuse.inputs["Alpha"].links[0].from_socket, cut.inputs[0])
        tree.links.new(clear.outputs[0], cut.inputs[1])
        tree.links.new(mix.outputs[0], cut.inputs[2])
        tree.links.new(cut.outputs[0], tree.nodes["Material Output"].inputs[0])


def support(landing, plant, z):
    paths = (
        ["compacted_diff.png", "compacted_nor_gl.png", "dry_clay_arm.png"]
        if plant
        else ["adze_diff.png", "adze_nor_gl.png", "adze_arm.png"]
    )
    images = {}
    for name, file in zip(["color", "normal", "orm"], paths, strict=True):
        im = bpy.data.images.load(str(landing / file))
        if name != "color":
            im.colorspace_settings.name = "Non-Color"
        images[name] = im
    mat = kit.pbr_material("proof_support", images)
    for n in mat.node_tree.nodes:
        if n.type == "VERTEX_COLOR":
            n.layer_name = "tint"
        if plant and n.type == "NORMAL_MAP":
            n.inputs["Strength"].default_value = 0.39
        if plant and n.type == "BSDF_PRINCIPLED":
            n.inputs["Specular IOR Level"].default_value = 0.017
    if z is None:
        return mat
    x, y = np.meshgrid(np.linspace(-5, 5, 80), np.linspace(-5, 5, 80))
    ground = Batch()
    ground.grid(
        np.stack([x, y, np.full_like(x, z)], axis=2),
        [0.48, 0.32, 0.19] if plant else [0.24, 0.15, 0.09],
        np.stack([x, y], axis=2) * 0.96,
    )
    ground.make("proof_support", mat)


def setup(folder, landing, plant, held, wide, view=None, *, backlit=False):
    ref = json.loads((landing / "look.json").read_text())
    config = {k: ref[k] for k in ["sky", "sun", "look", "view_transform", "exposure_ev"]}
    config.update(model="proof.glb", local_exposure=False)
    if plant:
        light = scene.LIGHT["afternoon"]
        h = math.radians(light["height"])
        config["sun"].update(
            direction_to_sun=[0.45 * math.cos(h), math.sin(h), -math.sqrt(1 - 0.45**2) * math.cos(h)],
            colour=list(kit.srgb(light["sun"])),
            power_cycles=light["power"],
            sun_to_sky_ratio=2.18,
        )
        config["sky"]["draw"].update(
            zenith=list(kit.srgb(light["zenith"])),
            horizon=list(kit.srgb(light["horizon"])),
            cloud=list(kit.srgb(light["cloud"])),
            blend=0.32,
            zenith_height=0.59,
            glow=[1, 0.81, 0.58],
            visibility=2400,
        )
        config["exposure_ev"] = 0.62
    if not plant:
        # Turn the hand study side-on to the same setting sun.
        x, y, z = config["sun"]["direction_to_sun"]
        if backlit:
            # Look into the same low sun across the oil on the unfolded wrapper.
            azimuth = math.radians(78)
            radius = math.hypot(x, z)
            config["sun"]["direction_to_sun"] = [radius * math.cos(azimuth), y, -radius * math.sin(azimuth)]
        else:
            config["sun"]["direction_to_sun"] = [z, y, -x]
    sun = config["sun"]
    s = camera.settings(False, config["exposure_ev"], config["look"])
    s.world = scene.sky(scene.LIGHT["afternoon" if plant else "gold"])
    if not plant:
        w = s.world.node_tree
        bg = w.nodes.new("ShaderNodeBackground")
        e = w.nodes.new("ShaderNodeTexEnvironment")
        e.image = bpy.data.images.load(str(landing / "cycles_sky.exr"))
        w.links.new(e.outputs[0], bg.inputs[0])
        w.links.new(bg.outputs[0], next(n for n in w.nodes if n.type == "OUTPUT_WORLD").inputs[0])
    bpy.ops.object.light_add(type="SUN")
    lamp = bpy.context.object
    lamp.rotation_euler = Vector(grips.TO_GAME.T @ np.array(sun["direction_to_sun"])).to_track_quat("Z", "Y").to_euler()
    lamp.data.energy = sun["power_cycles"]
    lamp.data.color = sun["colour"]
    lamp.data.angle = math.radians(sun["angle_degrees"])
    bpy.ops.object.camera_add()
    s.camera = bpy.context.object
    s.camera.data.clip_start = 0.01
    goal = Vector((0, 0, 0.022 if plant else 0))
    if held:
        offset = Vector((-0.13, -0.91, 0.65))
    else:
        offset = Vector((-0.76, -0.79, 0.55) if plant else (-0.44, -0.85, 0.62))
    eye = goal + offset.normalized() * 0.30
    fov = 56 if wide else (39 if held else 37 if plant else 30)
    if view:
        eye, goal, fov = view
        eye, goal = Vector(eye), Vector(goal)
    config["cameras"] = {
        "detail": {"eye": list(grips.TO_GAME @ eye), "target": list(grips.TO_GAME @ goal), "fov_degrees": fov}
    }
    shutil.copyfile(landing / "cycles_sky.exr", folder / "cycles_sky.exr")
    (folder / "look.json").write_text(json.dumps(config, indent=2) + "\n")
    return s, eye, goal - eye, fov


def render(out, art, landing, plant, who, width, samples, contact, wide=False):
    if who:
        hand = grips.read(art, who, textures=True)
        mat = grips.skin(out, who, hand[4])
        for side in ("l", "r"):
            grips.fit(hand, "shy" if plant else "parcel", side, contact, mat, pair=who != "dad")
    support(landing, plant, -0.24 if who else (-0.049 if plant else -0.021))
    export(out / "proof.glb")
    if plant:
        tint_leaves(bpy.data.materials["shy"])
    s, eye, aim, fov = setup(out, landing, plant, who, wide)
    camera.shoot(s, out / "cycles_detail.png", width, samples, eye, aim, fov)
