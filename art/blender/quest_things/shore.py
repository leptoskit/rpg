"""Build and inspect the shore objects in metres, with the approved quest cameras."""

import argparse
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import build
import crossing
import kapok
import pigment
import shore_views
import shore_wood


def floss_material(out):
    image = bpy.data.images.load(str(out / "kapok_colour.png"), check_existing=True)
    mat = bpy.data.materials.new("silk")
    mat.use_nodes = True
    tree = mat.node_tree
    shader = tree.nodes["Principled BSDF"]
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tint = tree.nodes.new("ShaderNodeVertexColor")
    tint.layer_name = "tint"
    mix = tree.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.blend_type = "MULTIPLY"
    mix.inputs["Factor"].default_value = 1.0
    tree.links.new(tex.outputs["Color"], mix.inputs["A"])
    tree.links.new(tint.outputs["Color"], mix.inputs["B"])
    tree.links.new(mix.outputs["Result"], shader.inputs["Base Color"])
    cut = tree.nodes.new("ShaderNodeMath")
    cut.operation = "GREATER_THAN"
    cut.inputs[1].default_value = 0.44
    tree.links.new(tex.outputs["Alpha"], cut.inputs[0])
    tree.links.new(cut.outputs[0], shader.inputs["Alpha"])
    shader.inputs["Roughness"].default_value = 0.94
    shader.inputs["Specular IOR Level"].default_value = 0.12
    return mat


def make(out, asset, lod, disp):
    if asset == "stepping_stones":
        return crossing.rocks(lod, disp).make(asset, pigment.material(out, "schist"))
    if asset == "white_fluff":
        mound_mat = bpy.data.materials.get("kapok_mound") or pigment.material(out, "kapok_mound")
        obj = kapok.fluff_mound(lod, True).make(asset, mound_mat)
        kapok.fluff(lod, True).make("white_fluff_fringe", floss_material(out)).parent = obj
        return obj
    mat = bpy.data.materials.get("fibre") or pigment.material(out, "fibre")
    if asset == "burnt_stick":
        obj = shore_wood.stick(lod).make(asset, mat)
        build.keys(obj, {"Worn": shore_wood.stick(lod, True)})
        return obj
    if asset == "seed_pod":
        return kapok.shell(lod).make(asset, mat)
    if asset == "split_pod":
        shell = kapok.shell(lod, True).make(asset, mat)
        mound_mat = bpy.data.materials.get("kapok_mound") or pigment.material(out, "kapok_mound")
        kapok.fluff_mound(lod).make("silk_mound", mound_mat).parent = shell
        kapok.fluff(lod).make("silk", floss_material(out)).parent = shell
        return shell
    if asset == "tide_twig":
        return shore_wood.twig(lod).make(asset, mat)
    if asset == "planted_leaf":
        return shore_wood.planted(lod).make(asset, mat)
    raise ValueError(asset)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--bench", type=Path, required=True)
    p.add_argument("--width", type=int, default=1280)
    p.add_argument("--samples", type=int, default=10)
    p.add_argument("--views", nargs="+", default=list(shore_views.SHOTS))
    p.add_argument("--draft", action="store_true")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True)
    landing = art / "landing-real/terms-11"
    build.check_scans(landing)
    colour, disp = crossing.scan(out.parent)
    crossing.stone_maps(out, colour, disp)
    shore_wood.maps(out, landing)
    for name in args.views:
        bpy.ops.wm.read_factory_settings(use_empty=True)

        def create(key):
            return make(out, key, 0, disp)

        shore_views.shoot(out, landing, name, create, args)
    shore_views.sheet(out, art, args.views, args.draft)


if __name__ == "__main__":
    main()
