"""Build the two carried models and compare their scale with the Landing."""

import argparse
import hashlib
import sys
import tempfile
from pathlib import Path

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import gpu_textures
import shape
import skin
from place import camera, occlusion, package, sheets
from place.geometry import link


def inspect(path, names, coarse):
    doc, _ = gpu_textures.read(path)
    nodes = {n["name"]: n for n in doc["nodes"]}
    if len(doc["nodes"]) != len(names) or nodes.keys() != names.keys():
        raise ValueError(f"Expected {names.keys()}, got {nodes.keys()}")
    for name, node in nodes.items():
        if node.keys() != {"name", "mesh"}:
            raise ValueError(f"Unexpected grip transform on {name}")
        (prim,) = doc["meshes"][node["mesh"]]["primitives"]
        attributes = prim["attributes"]
        mat = doc["materials"][prim["material"]]
        if not {"TEXCOORD_0", "TEXCOORD_1", "TANGENT"} <= attributes.keys() or mat["occlusionTexture"]["texCoord"] != 1:
            raise ValueError(f"No self occlusion on {name}")
        tex = doc["textures"][mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]]
        image = doc["images"][tex["extensions"]["KHR_texture_basisu"]["source"]]
        if image["uri"] != name + "_colour.ktx2":
            raise ValueError(f"Wrong pigment for {name}")
        count = doc["accessors"][prim["indices"]]["count"] // 3
        box = doc["accessors"][attributes["POSITION"]]
        size = Vector(box["max"]) - Vector(box["min"])
        mm = [round(d * 1000, 1) for d in size]
        expected = (80, 30, 60) if name == "beach_stone" else (60, 76, 54)
        if any(abs(actual - wanted) > 6 for actual, wanted in zip(mm, expected)) or count > (220 if coarse else 1550):
            raise ValueError(f"Unexpected size or budget on {name}: {mm} mm, {count} triangles")
        print(path.name, name, mm, "mm XYZ,", count, "triangles, UV1", flush=True)


def review(out, tmp, target, names, gpu):
    scene = camera.settings(gpu, 0, "AgX - Medium High Contrast")
    scene.world = bpy.data.worlds.new("sky")
    scene.world.color = (0.48, 0.49, 0.51)
    scene.camera = link("camera", bpy.data.cameras.new("camera"))
    scene.camera.data.clip_start = 0.005
    light = link("window", bpy.data.lights.new("window", "AREA"))
    light.data.energy = 1.9
    light.data.size = 0.26
    light.location = (-0.15, -0.12, 0.21)
    light.rotation_euler = (-light.location).to_track_quat("-Z", "Y").to_euler()
    bpy.ops.mesh.primitive_plane_add(size=8)
    ground = bpy.context.object
    card = bpy.data.materials.new("card")
    card.diffuse_color = (0.135, 0.125, 0.11, 1)
    ground.data.materials.append(card)
    crop = tmp / "target_hand.png"
    sheets.magick(target, "-crop", "96x135+462+386", "+repage", crop)
    sheets.label(crop, crop, "TARGET    /    LANDING", 320)
    for name in names:
        for other in names:
            bpy.data.objects[other].hide_render = other != name
        obj = bpy.data.objects[name]
        ground.location.z = min(v.co.z for v in obj.data.vertices)
        plain = tmp / ("cycles_" + name + ".png")
        eye = Vector((0.076, -0.23, 0.11))
        camera.shoot(scene, plain, 800, 32, eye, -eye, 21)
        sheets.label(plain, plain, "CYCLES    /    " + name.replace("_", " ").upper(), 800)
        sheets.magick(crop, plain, "+append", out / plain.name)


def build(out, tmp, target, gpu):
    encode = package.encoder(tmp)
    for asset in ("bush_mango", "beach_stone"):
        mango = asset == "bush_mango"
        bpy.ops.wm.read_factory_settings(use_empty=True)
        materials = skin.maps(tmp, mango)
        for coarse in (True, False):
            for obj in list(bpy.context.scene.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
            shape.objects(materials, mango, coarse)
            occlusion.bake(materials)
            path = tmp / (asset + ("_lod1.glb" if coarse else ".glb"))
            bpy.ops.export_scene.gltf(
                filepath=str(path), export_format="GLB", export_tangents=True, export_animations=False, export_yup=True
            )
            occlusion.bind(path, materials)
            dest = out / path.name
            package.separate(path, dest, encode)
            inspect(dest, materials, coarse)
        review(out, tmp, target, materials, gpu)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--gpu", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    out.mkdir(exist_ok=True, parents=True)
    if any(out.iterdir()):
        parser.error("Choose an empty output folder")
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        build(out, Path(tmp), args.target.resolve(), args.gpu)
    files = sorted(out.iterdir())
    (out / "locked.sha256").write_text(
        "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in files)
    )


if __name__ == "__main__":
    main()
