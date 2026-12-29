"""Export just the close groom on the dressed character's bind skeleton."""

import argparse
import json
import os
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy

sys.path.insert(0, str(Path(__file__).parent))
import studio
import vertex_cache


def read(path):
    raw = path.read_bytes()
    end = 20 + struct.unpack_from("<I", raw, 12)[0]
    return raw[:end], json.loads(raw[20:end]), raw[end:]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("art", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    out = art / "dad-real"
    output = args.output or out
    _, reference, _ = read(output / "dad_L0.glb")
    os.environ["PEOPLE_SOURCES"] = str(art / "people-study/downloads")
    import coils
    import dad
    import expression
    import eyes
    import game
    import materials
    import model
    import notices
    import rig
    import strands
    import work

    sc = studio.new(1)
    notices.copy(art, out)
    body, H, L, _, R, joints, _, _, _, rest = model.build(
        dad, studio.simple("Clay", (0.28, 0.28, 0.28), 0.7)
    )
    _, growth, _ = work.prepare(sc, body, H, L, joints, out, 2048)
    arm, _ = rig.create(sc, out, joints, dad)
    eyes.lashes(sc, L, materials, body)
    strands.brows(sc, body, dad.brow_guides(L))
    groom = coils.build(
        body,
        L,
        out,
        0,
        beard=dad.BEARD,
        growth=growth,
        close=True,
        brow_width=dad.BROW_WIDTH,
    )
    rig.attach(groom, arm, "Head")
    face = next(m for m in reference["meshes"] if m["name"] == "Face")
    delta = {
        name: expression.displacement(name, H, R, rest)
        for name in face["extras"]["targetNames"]
    }
    facial = game.split_groom(groom, H, delta)
    game.fit_head([groom, facial], L[36:48].mean(0), dad.HEAD_SCALE)
    bpy.ops.object.select_all(action="DESELECT")
    for item in [groom, facial, arm]:
        item.select_set(True)
    bpy.context.view_layer.objects.active = arm
    with TemporaryDirectory(dir=output) as folder:
        path = Path(folder) / "dad_close_hair.glb"
        bpy.ops.export_scene.gltf(
            filepath=str(path),
            export_format="GLB",
            export_vertex_color="ACTIVE",
            use_selection=True,
            export_animations=False,
            export_morph_normal=False,
            export_try_sparse_sk=True,
            export_def_bones=False,
        )
        prefix, doc, tail = read(path)
        tail, _ = vertex_cache.optimise(doc, tail)
        path.write_bytes(prefix + tail)
        _, final, _ = read(path)

        def skeleton(d):
            return [d["nodes"][i]["name"] for i in d["skins"][0]["joints"]]

        assert skeleton(final) == skeleton(reference)
        assert {mesh["name"] for mesh in final["meshes"]} == {"Coils", "Whiskers"}
        triangles = 0
        for mesh in final["meshes"]:
            assert not any(mesh.get("weights", []))
            for primitive in mesh["primitives"]:
                triangles += final["accessors"][primitive["indices"]]["count"] // 3
                material = final["materials"][primitive["material"]]
                assert material["alphaMode"] == "MASK"
                assert "TEXCOORD_1" in primitive["attributes"]
                assert material["occlusionTexture"]["texCoord"] == 1
        assert triangles <= 60000
        print(path.name, triangles, "triangles", path.stat().st_size, "bytes")
        path.replace(output / path.name)


if __name__ == "__main__":
    main()
