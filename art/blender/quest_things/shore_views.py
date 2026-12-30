"""Unscaled crops from the follow camera, plus a matched close pair."""

import json
import math

import bpy
import numpy as np
import plates
import proof
from mathutils import Vector
from place import camera
from place.sheets import label, magick

# Asset, drawing crop, camera offset, aim in Blender, field of view.
SHOTS = {
    "stones": ("stepping_stones", "761x469+4+41", (-0.34, -1.97, 0.9), (0, 0.853, 0.07), 39),
    "pods": ("split_pod", "513x497+4+518", (-0.143, -0.248, 0.205), (0, 0.036, 0), 39),
    "stick": ("burnt_stick", "496x497+525+518", (0.145, -0.206, 0.148), (0, 0, 0), 26),
    "twig": ("tide_twig", "502x497+1030+518", (-0.053, -0.434, 0.201), (0.045, 0, 0.114), 37),
}


def surface(landing, name):
    # A common proxy for the reflective creek and spring. Keep this out of
    # the shipped model. Both viewers see the same opaque rippled surface.
    proof.support(landing, True, 0)
    if name not in ("stones", "twig", "crab"):
        return
    support = bpy.data.objects["proof_support"]
    mat = support.active_material
    tree = mat.node_tree
    bsdf = tree.nodes["Principled BSDF"]
    for socket in ("Roughness", "Normal", "Base Color"):
        tree.links.remove(bsdf.inputs[socket].links[0])
    bsdf.inputs["Specular IOR Level"].default_value = 0.29
    bsdf.inputs["Roughness"].default_value = 0.116 if name == "stones" else 0.255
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
    if name == "stones":
        from place.geometry import Batch

        bpy.data.objects.remove(support, do_unlink=True)
        x, y = np.meshgrid(np.linspace(-3.5, 3.5, 420), np.linspace(-2, 7, 448))
        z = 0.002 * np.sin(83 * y + 4 * np.sin(12 * x)) + 0.0011 * np.cos(92 * x + 61 * y)
        plane = Batch()
        plane.grid(np.stack([x, y, z], axis=2), [0.22, 0.29, 0.17], np.stack([x, y], axis=2) * 0.42)
        plane.make("proof_support", mat)
    else:
        normal = next(n for n in tree.nodes if n.type == "NORMAL_MAP")
        tree.links.new(normal.outputs[0], bsdf.inputs["Normal"])
        normal.inputs["Strength"].default_value = 0.87
        bsdf.inputs["Roughness"].default_value = 0.34


def shoot(base, landing, name, create, args):
    out = base / name
    out.mkdir()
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
    proof.export(out / "proof.glb")
    s, eye, aim, fov = proof.setup(
        out, landing, name == "stones", False, False, view=(np.add(offset, goal), goal, fov), backlit=name != "stick"
    )
    camera.shoot(s, out / "cycles_detail.png", args.width, args.samples, eye, aim, fov)
    plates.capture(out, args.bench, args.width)
    if args.draft:
        return
    path = out / "look.json"
    cfg = json.loads(path.read_text())
    shot = cfg["cameras"]["detail"]
    target = shot["target"]
    dist = math.dist(shot["eye"], target)
    shifted = [t + (e - t) * 2.7 / dist for e, t in zip(shot["eye"], target, strict=True)]
    cfg["cameras"]["orbit"] = {"eye": shifted, "target": target, "fov_degrees": 40.16735}
    path.write_text(json.dumps(cfg, indent=2) + "\n")
    aim = aim.normalized() * 2.7
    camera.shoot(s, out / "cycles_orbit.png", 2560, args.samples, Vector(goal) - aim, aim, 40.16735)
    plates.capture(out, args.bench, 2560, "orbit")


def sheet(out, art, names, draft):
    for distance in ["detail"] if draft else ["detail", "orbit"]:
        rows = []
        for key in names:
            asset, crop, offset, _, _ = SHOTS[key]
            folder = out / key
            panels = []
            for kind in ("target", "cycles", "engine"):
                path = folder / f"{kind}_{distance}_label.png"
                args = (
                    [art / "targets/target_shore_things.png", "-crop", crop, "+repage", "-resize", "768x432"]
                    if kind == "target"
                    else [folder / f"{kind}_{distance}.png"]
                )
                if distance == "detail" and kind != "target":
                    args += ["-resize", "768x432"]
                magick(*args, "-gravity", "center", "-background", "#141b14", "-extent", "768x432", path)
                view = "2.7 m   /   1440p crop" if distance == "orbit" else f"{np.linalg.norm(offset):.2f} m"
                label(
                    path,
                    path,
                    kind.upper() + "   /   " + (asset.replace("_", " ").upper() if kind == "target" else view),
                    768,
                )
                panels.append(path)
            row = folder / f"engine_{distance}_row.png"
            magick(*panels, "+append", row)
            rows.append(row)
        magick(*rows, "-append", out / f"engine_{distance}.png")
