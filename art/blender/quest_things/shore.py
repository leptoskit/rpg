"""Build and inspect the shore objects in metres, with the approved quest cameras."""

import argparse
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import build
import crossing
import kapok
import pigment
import shore_views
import shore_wood
import strands_atlas

# How much of the light that reaches a thin sheet leaves by its other side.
THIN = {"floss": 0.45, "leaf": 0.36}
CUTOFF = 0.42


def once(out, name, bake):
    """Bake a set of maps, unless this folder has it already."""
    if not (out / f"{name}_colour.png").exists():
        bake()


def maps(out, landing, cache):
    colour, disp = crossing.scan(cache)
    once(out, "schist", lambda: crossing.stone_maps(out, colour, disp))
    once(out, "wood", lambda: shore_wood.maps(out, landing))
    once(out, "pod", lambda: kapok.maps(out))
    once(out, "floss", lambda: strands_atlas.paint(out))
    return disp


def material(out, name):
    """Moss tips are cut out. Silk is blended, because its hairs are finer than a pixel."""
    found = bpy.data.materials.get(name)
    if found:
        return found
    mat = pigment.material(out, {"leaf": "wood"}.get(name, name))
    mat.name = name
    if name == "wood":
        # Damp mud and old bark throw back less of the sky than a hard, clean surface.
        mat.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.30
    if name not in ("floss", "schist"):
        return mat
    tree = mat.node_tree
    alpha = tree.nodes["Principled BSDF"].inputs["Alpha"]
    colour = next(n for n in tree.nodes if n.type == "TEX_IMAGE" and "colour" in n.image.name)
    if name == "floss":
        tree.links.new(colour.outputs["Alpha"], alpha)
        return mat
    cut = tree.nodes.new("ShaderNodeMath")
    cut.operation = "GREATER_THAN"
    cut.inputs[1].default_value = CUTOFF
    tree.links.new(colour.outputs["Alpha"], cut.inputs[0])
    tree.links.new(cut.outputs[0], alpha)
    return mat


def join(obj, part):
    """Make `part` one draw with `obj`. Both keep their own normals."""
    with bpy.context.temp_override(active_object=obj, selected_editable_objects=[obj, part]):
        bpy.ops.object.join()


def weld(obj):
    """Close the seam of a shape with keys, which must keep one vertex order."""
    edit = bmesh.new()
    edit.from_mesh(obj.data)
    bmesh.ops.remove_doubles(edit, verts=list(edit.verts), dist=1e-6)
    edit.to_mesh(obj.data)
    edit.free()
    obj.data.update()


def make(out, asset, lod, disp):
    if asset == "stepping_stones":
        return crossing.rocks(lod, disp).make(asset, material(out, "schist"))
    if asset == "white_fluff":
        return kapok.tufts(lod).make(asset, material(out, "floss"))
    if asset == "seed_pod":
        return kapok.shell(lod).make(asset, material(out, "pod"))
    if asset == "split_pod":
        shell = kapok.shell(lod, True).make(asset, material(out, "pod"))
        bed, silk = kapok.floss(lod)
        join(shell, bed.make("bed", material(out, "pod")))
        silk.make("floss", material(out, "floss")).parent = shell
        return shell
    relief = np.load(out / "wood_relief.npy")
    if asset == "burnt_stick":
        obj = shore_wood.stick(lod, relief).make(asset, material(out, "wood"))
        build.keys(obj, {"Worn": shore_wood.stick(lod, relief, True)})
        weld(obj)
        return obj
    if asset == "tide_twig":
        return shore_wood.twig(lod, relief).make(asset, material(out, "wood"))
    if asset == "planted_leaf":
        blade, foot = shore_wood.planted(lod)
        obj = blade.make(asset, material(out, "leaf"))
        if foot.v:
            foot.make("leaf_mud", material(out, "wood")).parent = obj
        return obj
    raise ValueError(asset)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--bench", type=Path, required=True)
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--samples", type=int, default=10)
    p.add_argument("--views", nargs="+", default=list(shore_views.SHOTS))
    p.add_argument("--lod", type=int, default=0, help="draw a farther version, to compare it")
    p.add_argument("--near", action="store_true", help="only the close camera")
    p.add_argument("--quick", action="store_true", help="skip Cycles and the sheet")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    landing = art / "landing-real/terms-11"
    if not args.quick:
        build.check_scans(landing)
    disp = maps(out, landing, out.parent)
    for name in args.views:
        bpy.ops.wm.read_factory_settings(use_empty=True)

        def create(key):
            return make(out, key, args.lod, disp)

        shore_views.shoot(out, landing, name, create, args, THIN)
    if not args.quick:
        shore_views.sheet(out, art, args.views, args.near)


if __name__ == "__main__":
    main()
