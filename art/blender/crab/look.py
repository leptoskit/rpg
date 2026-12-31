"""The crab beside its drawing: clay, Cycles and the engine, from the drawing's own cameras."""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "quest_things"), str(HERE.parents[1])]
import body
import kit
import plates
import proof
import shore_views
from mathutils import Vector
from place import camera
from place.sheets import label, magick

LANDING = "landing-real/terms-11"
# From where the camera stands: degrees round from its face to its left, degrees up, and what it looks at.
VIEWS = {
    "above": (180, 80, (0, 0.0, 2.1), 27.8),
    "face": (0, 16, (0, 0, 1.95), 26.3),
    "side": (77, 21, (0, 0, 2.0), 26.3),
    "near": (22, 24, (0, 0.3, 2.7), 11.0),
    "claw": (-14, 20, (-1.0, 2.6, 2.3), 6.5),
}
# Where each view stands in the drawing.
PANEL = {"above": 0, "face": 336, "side": 672}
AWAY = 0.62
# The drawings were lit by a pale sun, not by the Landing's evening one.
SUN = (1.0, 0.86, 0.68)


def clay(normal=None):
    """Grey all over, so that only the shape shows. With `normal`, the relief of its map is part of the shape."""
    mat = bpy.data.materials.new("clay")
    mat.use_nodes = True
    tree = mat.node_tree
    shader = tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (0.42, 0.40, 0.37, 1)
    shader.inputs["Roughness"].default_value = 0.6
    if normal:
        picture, bump = tree.nodes.new("ShaderNodeTexImage"), tree.nodes.new("ShaderNodeNormalMap")
        picture.image = normal
        tree.links.new(picture.outputs["Color"], bump.inputs["Color"])
        tree.links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    return mat


def shoot(out, landing, view, args):
    round_, up, goal, span = VIEWS[view]
    folder = out / view
    folder.mkdir(exist_ok=True)
    a, e = math.radians(round_), math.radians(up)
    goal = np.array(goal) * [0.01, -0.01, 0.01]
    toward = np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
    eye = goal + toward * AWAY
    fov = math.degrees(2 * math.atan(span * 0.005 / AWAY))
    shore_views.silt(landing) if "proof_support" in bpy.data.objects else (
        proof.support(landing, True, 0),
        shore_views.silt(landing),
    )
    # Darker than the Landing's bank, as the mud in the drawing is.
    tint = bpy.data.objects["proof_support"].data.color_attributes["tint"]
    for item in tint.data:
        item.color = (*(k * c for k, c in zip((0.62, 0.63, 0.58), item.color[:3], strict=True)), 1)
    if not args.clay:
        proof.export(folder / "proof.glb", {})
    s, eye, aim, fov = proof.setup(folder, landing, False, False, False, view=(eye, goal, fov))
    # Light it as the drawing is lit: low, and from the left of the picture.
    side = np.array([-math.cos(a), -math.sin(a), 0])
    away = -toward * [1, 1, 0] / max(math.cos(e), 0.02) if up < 80 else np.array([0, -1.0, 0])
    sun = side * 0.75 + away * (0.05 if up < 80 else 0.45) + np.array([0, 0, 0.75])
    sun /= np.linalg.norm(sun)
    lamp = next(o for o in bpy.data.objects if o.type == "LIGHT")
    lamp.data.color = SUN
    lamp.rotation_euler = Vector(sun).to_track_quat("Z", "Y").to_euler()
    path = folder / "look.json"
    cfg = json.loads(path.read_text())
    cfg["sun"]["power_cycles"] = lamp.data.energy = 0.62 * lamp.data.energy
    cfg["sun"]["colour"] = SUN
    cfg["sun"]["sun_normal_rgb"] = [k * cfg["sun"]["power_cycles"] for k in SUN]
    cfg["sun"]["direction_to_sun"] = [sun[0], sun[2], -sun[1]]
    path.write_text(json.dumps(cfg, indent=2) + "\n")
    kind = "clay" if args.clay else "detail"
    if view in PANEL:
        # Only the part that stands beside the drawing.
        s.render.use_border = True
        s.render.border_min_x, s.render.border_max_x = 0.37, 0.63
        s.render.border_min_y, s.render.border_max_y = 0.27, 0.73
    if args.clay or not args.quick:
        camera.shoot(s, folder / f"cycles_{kind}.png", args.width, args.samples, eye, aim, fov)
    if not args.clay:
        plates.capture(folder, args.bench, args.width)


def sheet(out, art):
    """The drawing, the clay, Cycles and the engine at one scale, over two closer looks in the engine."""
    rows = []
    for view, left in PANEL.items():
        folder, panels = out / view, []
        shots = (
            ("target", art / "targets/target_crab.png", f"336x340+{left}+216", "THE DRAWING"),
            ("cycles", folder / "cycles_clay.png", "672x680+1008+416", "CLAY"),
            ("cycles", folder / "cycles_detail.png", "672x680+1008+416", "COLOUR"),
            ("engine", folder / "engine_detail.png", "672x680+1008+416", "COLOUR"),
        )
        for i, (kind, source, box, text) in enumerate(shots):
            path = folder / f"{kind}_{i}_label.png"
            magick(source, "-crop", box, "+repage", "-filter", "Lanczos", "-resize", "672x680!", path)
            label(path, path, f"{kind.upper()}   /   {text}, {view.upper()}", 672)
            panels.append(path)
        rows.append(folder / "engine_row.png")
        magick(*panels, "+append", rows[-1])
    panels = []
    for view in ("near", "claw"):
        panels.append(out / view / "engine_label.png")
        magick(out / view / "engine_detail.png", "-resize", "1344x756!", panels[-1])
        label(panels[-1], panels[-1], f"ENGINE   /   {VIEWS[view][3]:g} cm across the picture", 1344)
    rows.append(out / "engine_row.png")
    magick(*panels, "+append", rows[-1])
    magick(*rows, "-append", "-quality", "93", out / "engine_sheet.jpg")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--bench", type=Path)
    p.add_argument("--width", type=int, default=1344)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--views", nargs="+", default=list(VIEWS))
    p.add_argument("--clay", action="store_true", help="the shape alone, in grey")
    p.add_argument("--quick", action="store_true", help="skip Cycles")
    p.add_argument("--bake", action="store_true", help="make the maps again")
    p.add_argument("--sheet", action="store_true", help="only lay out the pictures that are there")
    p.add_argument("--draft", action="store_true", help="bake quickly, and roughly")
    p.add_argument("--far", action="store_true", help="the version for four metres and beyond")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if args.sheet:
        return sheet(out, args.art.resolve())
    if not args.clay and (args.bake or not (out / "crab_color.png").exists()):
        kit.reset().cycles.device = "CPU"
        body.bake(out, args.draft)
    level = body.FAR if args.far else body.LOW
    for view in args.views:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.world = bpy.data.worlds.new("World")
        if args.clay:
            # Once the maps are baked, the clay wears their relief, as the game will light it.
            relief = kit.load_maps("crab", str(out))["normal"] if (out / "crab_normal.png").exists() else None
            obj, _ = body.build(clay(relief), None, level)
        else:
            maps = kit.load_maps("crab", str(out))
            obj, _ = body.build(kit.pbr_material("crab", maps), kit.pbr_material("bristles", maps, cutout=True), level)
        print("CRAB", kit.triangles(obj), "triangles", [round(k, 4) for k in obj.dimensions], flush=True)
        shoot(out, args.art.resolve() / LANDING, view, args)


if __name__ == "__main__":
    main()
