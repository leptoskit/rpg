"""Unscaled crops from the follow camera, plus a matched close pair."""

import json
import math

import bpy
import kit
import numpy as np
import plates
import proof
from place import camera
from place.geometry import Batch
from place.sheets import label, magick

# Asset, drawing crop, camera offset, aim in Blender, field of view.
SHOTS = {
    "stones": ("stepping_stones", "761x469+4+41", (-0.34, -1.97, 0.9), (0, 0.853, 0.07), 39),
    "pods": ("split_pod", "513x497+4+518", (-0.143, -0.248, 0.205), (0, 0.036, 0), 39),
    "stick": ("burnt_stick", "496x497+525+518", (0.145, -0.206, 0.148), (0, 0, 0), 26),
    "twig": ("tide_twig", "502x497+1030+518", (-0.053, -0.434, 0.201), (0.045, 0, 0.114), 37),
}

# A boy crouching over it, and a man standing by: seen through the follow camera.
AWAY = {"crouch": 0.8, "stand": 2.5}


def surface(landing, name):
    """What each thing lies on. It is never part of the shipped model."""
    proof.support(landing, True, 0)
    if name == "stones":
        creek(landing)
    elif name in ("twig", "crab"):
        silt(landing)


def silt(landing):
    """The Landing's own silt, soaked as `ground.json` says the engine soaks it."""
    bpy.data.objects.remove(bpy.data.objects["proof_support"], do_unlink=True)
    wet = json.loads((landing / "ground.json").read_text())
    images = {}
    for key, file in (("color", "silt_diff.png"), ("normal", "silt_nor_gl.png"), ("orm", "silt_arm.png")):
        images[key] = bpy.data.images.load(str(landing / file))
        if key != "color":
            images[key].colorspace_settings.name = "Non-Color"
    mat = kit.pbr_material("proof_support", images)
    tree = mat.node_tree
    shader = tree.nodes["Principled BSDF"]
    tree.links.remove(shader.inputs["Roughness"].links[0])
    shader.inputs["Roughness"].default_value = wet["wet_roughness"] + 0.05
    shader.inputs["Specular IOR Level"].default_value = 0.5 * wet["specular"]["wet"]
    for n in tree.nodes:
        if n.type == "VERTEX_COLOR":
            n.layer_name = "tint"
        if n.type == "NORMAL_MAP":
            n.inputs["Strength"].default_value = wet["normal_scale"] + 0.06
    x, y = np.meshgrid(np.linspace(-4, 4, 160), np.linspace(-3, 6, 180))
    # Soft pools and rises, a hand wide, so the low sun breaks up as it does on a bank.
    z = 0.0030 * np.sin(9 * x + 3 * np.sin(5 * y)) * np.cos(11 * y + 2 * np.sin(4 * x)) - 0.0022
    z *= np.clip(np.hypot(x, y) / 0.25, 0, 1)
    z -= 0.05 * np.clip(y - 0.8, 0, 4)
    ground = Batch()
    ground.grid(np.stack([x, y, z], axis=2), wet["wet_colour"], np.stack([x, y], axis=2) * 0.5)
    ground.make("proof_support", mat)


def creek(landing):
    support = bpy.data.objects["proof_support"]
    mat = support.active_material
    tree = mat.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    for socket in ("Roughness", "Normal", "Base Color"):
        tree.links.remove(bsdf.inputs[socket].links[0])
    bsdf.inputs["Specular IOR Level"].default_value = 0.29
    bsdf.inputs["Roughness"].default_value = 0.116
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(landing / "silt_diff.png"))
    tint = tree.nodes.new("ShaderNodeVertexColor")
    tint.layer_name = "tint"
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1
    tree.links.new(tex.outputs[0], mix.inputs["A"])
    tree.links.new(tint.outputs[0], mix.inputs["B"])
    tree.links.new(mix.outputs["Result"], bsdf.inputs["Base Color"])
    bpy.data.objects.remove(support, do_unlink=True)
    x, y = np.meshgrid(np.linspace(-3.5, 3.5, 420), np.linspace(-2, 7, 448))
    z = 0.0014 * np.sin(31 * y + 5 * np.sin(3.1 * x + 1.3 * y)) + 0.0009 * np.cos(43 * x + 27 * y + 3 * np.sin(2 * y))
    z += 0.0010 * np.sin(17 * x - 22 * y + 2 * np.sin(5 * x))
    plane = Batch()
    plane.grid(np.stack([x, y, z], axis=2), [0.22, 0.29, 0.17], np.stack([x, y], axis=2) * 0.42)
    plane.make("proof_support", mat)


def stand_ins(args):
    """Put a shipped file where each thing lies, so the engine draws what the game will load."""
    figures = []
    for obj in [o for o in bpy.data.objects if o.parent is None and o.name != "proof_support"]:
        name = obj.name
        stand = bpy.data.objects.new(f"{name}_at", None)
        stand.matrix_basis = obj.matrix_basis.copy()
        bpy.context.scene.collection.objects.link(stand)
        for part in (*obj.children, obj):
            bpy.data.objects.remove(part, do_unlink=True)
        figures.append({"model": f"{args.packed}/{name}_lod{args.lod}.glb", "at": f"{name}_at"})
    return figures


def shoot(base, landing, name, create, args, thin):
    out = base / name
    out.mkdir(exist_ok=True)
    asset, _, offset, goal, fov = SHOTS[name]
    obj = create(asset)

    if name == "pods":
        obj.location.z = 0.030
        whole = create("seed_pod")
        whole.location = (-0.028, 0.116, 0.03)
        whole.rotation_euler.z = -0.11
        trail = create("white_fluff")
        trail.location = (0.056, 0.041, 0)
        trail.rotation_euler.z = 0.27
    if name == "twig":
        create("planted_leaf").location = (0.076, 0.003, 0)
    if name == "stick":
        obj.location.z = -min(v.co.z for v in obj.data.vertices)
    surface(landing, name)
    figures = stand_ins(args) if args.packed else []
    proof.export(out / "proof.glb", thin)
    for key, share in thin.items():
        if mat := bpy.data.materials.get(key):
            proof.tint_leaves(mat, share)
    s, eye, aim, fov = proof.setup(
        out, landing, name == "stones", False, False, view=(np.add(offset, goal), goal, fov), backlit=name != "stick"
    )
    path = out / "look.json"
    cfg = json.loads(path.read_text())
    cfg["figures"] = figures
    shot = cfg["cameras"]["detail"]
    target = shot["target"]
    dist = math.dist(shot["eye"], target)
    for key, away in AWAY.items():
        eyes = [t + (e - t) * away / dist for e, t in zip(shot["eye"], target, strict=True)]
        cfg["cameras"][key] = {"eye": eyes, "target": target, "fov_degrees": 40.16735}
    path.write_text(json.dumps(cfg, indent=2) + "\n")
    if not args.quick:
        # Wool is more clear layers deep than the 8 that Cycles follows by default.
        s.cycles.transparent_max_bounces = 64
        camera.shoot(s, out / "cycles_detail.png", args.width, args.samples, eye, aim, fov)
    plates.capture(out, args.bench, args.width)
    if args.near:
        return
    for key in AWAY:
        plates.capture(out, args.bench, 2560, key)


def sheet(out, art, names, near):
    """The drawing, Cycles and the engine close to, then the engine alone from two heights."""
    w, h = 768, 432
    rows = []
    for key in names:
        asset, crop, offset, _, _ = SHOTS[key]
        folder = out / key
        fit = ["-resize", f"{w}x{h}"]
        shots = [
            (
                "target",
                [art / "targets/target_shore_things.png", "-crop", crop, "+repage", *fit],
                asset.replace("_", " ").upper(),
            ),
            *(
                (kind, [folder / f"{kind}_detail.png", *fit], f"{np.linalg.norm(offset):.2f} m")
                for kind in ("cycles", "engine")
            ),
        ]
        if not near:
            shots += [
                ("engine", [folder / f"engine_{k}.png"], f"{away} m   /   1440p, unscaled") for k, away in AWAY.items()
            ]
        panels = []
        for i, (kind, source, text) in enumerate(shots):
            path = folder / f"{kind}_{i}_label.png"
            magick(*source, "-gravity", "center", "-background", "#141b14", "-extent", f"{w}x{h}", path)
            label(path, path, f"{kind.upper()}   /   {text}", w)
            panels.append(path)
        row = folder / "engine_row.png"
        magick(*panels, "+append", row)
        rows.append(row)
    magick(*rows, "-append", out / "engine_sheet.png")
