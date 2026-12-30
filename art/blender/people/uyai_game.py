"""Build and check one dressed Uyai GLB at a time in Blender."""

import argparse
import sys
from copy import deepcopy
from pathlib import Path

import bmesh
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_proof
import cotton
import crown
import game
import notices
import studio
import surface_map
import uyai
import uyai_hair
import uyai_head
import uyai_rig
import uyai_wrap
import weave
from close_hair import read
from lap_shape import accessor
from sculpt import smooth


def neckline(doc, data):
    """Keep the shading continuous between the two skinned neck rims."""
    pieces = {}
    for mesh in doc["meshes"]:
        if mesh["name"] not in ("Body", "Face"):
            continue
        attrs = mesh["primitives"][0]["attributes"]
        p, n, uv, joints, weights = (
            accessor(doc, data, attrs[key])
            for key in ("POSITION", "NORMAL", "TEXCOORD_0", "JOINTS_0", "WEIGHTS_0")
        )
        band = (p[:, 1] > 0.742) & (p[:, 1] < 0.807)
        # The bridge is only millimetres wide. Sampling the whole atlas
        # strip on its narrow triangles pulls black padding into the mips.
        strip = band & (uv[:, 1] > 0.963) & (uv[:, 1] < 0.992)
        uv[strip] = (uv[strip] - (0.5, 0.9775)) * (0.28, 0.11) + (0.5, 0.9775)
        for i in np.flatnonzero(band):
            point = tuple(p[i])
            if point in pieces:
                normal, bones, blend = pieces[point]
                if not np.array_equal(bones, joints[i]) or not np.allclose(
                    blend, weights[i]
                ):
                    raise ValueError("Diverging skin weights on the neck")
                n[i] = normal
            else:
                pieces[point] = n[i], joints[i], weights[i]


def finish(path, level, marks):
    """Light the crown separately from the brows and shade the iris with the lid."""
    _, doc, tail = read(path)
    data = bytearray(tail[8:])
    neckline(doc, data)
    for mesh in doc["meshes"]:
        if mesh["name"].startswith("Eye"):
            for primitive in mesh["primitives"]:
                attrs = primitive["attributes"]
                xyz = accessor(doc, data, attrs["POSITION"])
                centre = np.where(
                    xyz[:, 0] > 0, marks[42:48, 2].mean(), marks[36:42, 2].mean()
                )
                sky = 1 - 0.78 * smooth(-0.003, 0.0041, xyz[:, 1] - centre)
                accessor(doc, data, attrs["TEXCOORD_1"])[:, 0] = (0.5 + 31 * sky) / 32
        if mesh["name"] == "Shoulder wrapper":
            (panel,) = mesh["primitives"]
            mat = doc["materials"][panel["material"]]
            if level < 2:
                slot = mat["pbrMetallicRoughness"]["baseColorTexture"]
                sampler = doc["textures"][slot["index"]]["sampler"]
                thread = surface_map.embed(
                    doc,
                    data,
                    "Cotton weave",
                    weave.normal(1536, 266, 320)[::-1],
                    sampler,
                )
                mat["normalTexture"] = {"index": thread, "scale": 0.67}
            if level:
                cotton.limit_maps(doc, mat, level)
            sheen = "KHR_materials_sheen"
            mat.setdefault("extensions", {})[sheen] = {
                "sheenColorFactor": [0.014, 0.008, 0.003],
                "sheenRoughnessFactor": 0.72,
            }
            if sheen not in doc["extensionsUsed"]:
                doc["extensionsUsed"].append(sheen)
        if mesh["name"] == "Coils":
            (part,) = mesh["primitives"]
            mat = deepcopy(doc["materials"][part["material"]])
            part["material"] = len(doc["materials"])
            doc["materials"].append(mat)
            mat["name"] = "Crown coils"
            mat["extensions"]["KHR_materials_specular"]["specularFactor"] = 0.052
            crown.map_cards(doc, data, part, False)
            sampler = doc["textures"][mat["occlusionTexture"]["index"]]["sampler"]
            mat["occlusionTexture"] = {
                "index": surface_map.embed(
                    doc, data, "Crown visibility", crown.visibility(1), sampler
                ),
                "texCoord": 1,
            }
    clip_proof.write(path, doc, data)
    checked = game.inspect(path, expected_clips=uyai.CLIPS["walk"], profile=uyai)
    draws = sum(len(m["primitives"]) for m in checked["meshes"])
    if draws > (6 if level else 12):
        raise ValueError(f"Child L{level} exceeds draw budget with {draws} draws")


def distant_puffs(groom):
    """The shared far groom omits all cards. Keep the puff silhouettes in its draw."""
    bm = bmesh.new()
    bm.from_mesh(groom.data)
    try:
        tint = bm.verts.layers.float_color["Growth"]
        normal = bm.verts.layers.float_vector["FibreNormal"]
        atlas, sky = bm.loops.layers.uv.values()
        for side in (-1, 1):
            points, normals, triangles = uyai_hair.puff(side, 3)
            verts = []
            for p, n in zip(points, normals, strict=True):
                v = bm.verts.new(p)
                v[tint] = (0.32, 0.32, 0.32, 2.0)
                v[normal] = n
                verts.append(v)
            for tri in triangles:
                face = bm.faces.new([verts[i] for i in tri])
                face.smooth = True
                for loop, i in zip(face.loops, tri, strict=True):
                    loop[atlas].uv = (
                        0.5 + 0.22 * normals[i, 0],
                        0.36 + 0.19 * normals[i, 2],
                    )
                    loop[sky].uv = (0.65, 0.5)
        bm.to_mesh(groom.data)
    finally:
        bm.free()
    groom.data.normals_split_custom_set_from_vertices(
        [v.vector[:] for v in groom.data.attributes["FibreNormal"].data]
    )


def build(args):
    out = args.art / "uyai-real"
    out.mkdir(exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)
    notices.copy(args.art, args.output)
    sc = studio.new(4)
    sc.cycles.device = "CPU"
    items = uyai_head.build(sc, out, args.size, args.level, clean=args.clean)
    _, _, marks, _, _, joints, *_ = items
    if args.level == 3:
        distant_puffs(items[-1])
    arm = uyai_rig.skeleton(sc, args.art.parent / "motion/ready/child_6.glb", joints)
    fabric = uyai_wrap.dress(out, arm, args.level)
    clothes = [fabric]
    stand = uyai_rig.stand(sc, arm)
    args.stage = "walk"
    game.build(
        args,
        sc,
        out,
        arm,
        stand,
        *items,
        profile=uyai,
        outfit=clothes,
        hem_motion=None,
        offset=14062,
    )
    path = args.output / f"uyai_L{args.level}.glb"
    finish(path, args.level, marks)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("art", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--clean", action="store_true", help="Bake a clean nose for another day"
    )
    parser.add_argument("--level", type=int, choices=range(4), default=0)
    parser.add_argument("--size", type=int, choices=(1024, 2048), default=2048)
    build(parser.parse_args(sys.argv[sys.argv.index("--") + 1 :]))
