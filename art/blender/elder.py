"""Build a game-resolution portrait before clothing and motion are authored.

blender -b -t 4 --factory-startup --python-exit-code 1 -P art/blender/elder.py -- out/art
"""

import argparse
import os
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "people"))
sys.dont_write_bytecode = True


def export(objects, path, profile):
    import game

    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.export_scene.gltf(
        filepath=str(path),
        export_format="GLB",
        export_vertex_color="ACTIVE",
        use_selection=True,
        export_animations=False,
        export_morph_normal=False,
        export_try_sparse_sk=True,
        export_yup=True,
    )
    game.serialize_pose(path, None, False, None, profile=profile)
    print(path.name, [(o.name, game.triangles(o)) for o in objects], flush=True)


def hands(body, nails):
    """Keep both hands to just behind the wrists, with the game nail UVs."""
    import bmesh
    import game

    me = body.data
    bm = bmesh.new()
    bm.from_mesh(me)
    plane = bm.verts.layers.float_vector["hand"]
    discard = [v for v in bm.verts if abs(v.co.x) < 0.4 or v[plane].x < -0.065]
    bmesh.ops.delete(bm, geom=discard, context="VERTS")
    bm.to_mesh(me)
    bm.free()
    body.name = me.name = "Hands"
    for nail in nails:
        game.nail_plate(nail, me.materials[0], 0)
    game.join_parts(body, nails)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("art", type=Path)
    parser.add_argument("--size", type=int, default=2048, choices=(1024, 2048))
    parser.add_argument("--label", default="portrait")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    os.environ["PEOPLE_SOURCES"] = str(art / "people-study/downloads")
    import bake
    import bases
    import coils
    import etebom
    import expression
    import eyes
    import game
    import materials
    import model
    import notices
    import skin
    import strands
    import studio
    import tufts

    profile = etebom
    out = art / (profile.NAME + "-real")
    dest = out / args.label
    dest.mkdir(parents=True, exist_ok=True)
    notices.copy(art, dest)
    sc = studio.new(1)
    sc.cycles.device = "CPU"
    o, H, L, f, R, joints, _, _, _, rest = model.build(
        profile, studio.simple("Clay", (0.28,) * 3, 0.7)
    )
    mat, growth, nails = profile.prepare(sc, o, H, L, joints, out, args.size)
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["IOR"].default_value = skin.IOR
    shader.inputs["Specular IOR Level"].default_value = skin.specular(profile)
    o.data.materials[0] = mat
    eyes.lashes(sc, L, materials, o)
    strands.brows(sc, o, L, 0.80, swept=True)
    groom = coils.build(
        o,
        L,
        out,
        0,
        beard=True,
        growth=growth,
        batch=True,
        brow_width=0.79,
        inner_brow=0.46,
        pigment=(0.84, 0.74, 0.62),
        tufts=tufts,
        silver=True,
    )
    parts = game.oral_parts(o, H, f, profile, 0)
    delta = {
        p.stem: expression.displacement(p.stem, H, R, rest, profile=profile)
        for p in sorted(bases.ICT.glob("*.obj"))
        if not p.stem.startswith(("generic_", "identity"))
    }
    whiskers = game.split_groom(groom, H, delta)
    ids = bake.source_indices(o.data)
    body, rows = game.split_face(o, ids)
    o.name = "Face"
    source = ids[rows]
    game.keys(
        o,
        {name: np.vstack([d, np.zeros(3)]) for name, d in delta.items()},
        np.where(source < 14062, source, -1),
    )
    for obj in parts:
        source = np.arange(len(obj.data.vertices)) + obj["start"]
        motion = game.reduce_shapes(obj, obj["budget"], delta, source)
        game.keys(obj, motion)
    game.mouth_shadows(o, parts)
    globes = [obj for obj, _ in game.eyes(H, 0, profile)]
    for obj in globes:
        game.pupil_target(obj)
    head = [o, groom, whiskers, *globes, *parts]
    mid = L[36:48].mean(0)
    game.fit_head(head, mid, profile.HEAD_SCALE)
    print(
        "eyes",
        mid,
        "bounds",
        np.array([v.co for v in o.data.vertices]).min(0),
        np.array([v.co for v in o.data.vertices]).max(0),
        flush=True,
    )
    export(head, dest / (profile.NAME + "_L0.glb"), profile)
    hands(body, nails)
    print(
        "Hand centre and axis",
        list(sc["hand_centre"]),
        list(sc["hand_axis"]),
        flush=True,
    )
    export([body], dest / (profile.NAME + "_hands.glb"), profile)


if __name__ == "__main__":
    main()
