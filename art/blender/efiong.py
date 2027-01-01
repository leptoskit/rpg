"""Build Efiong, dressed, on the shared skeleton, for one distance from the camera."""

import argparse
import os
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "people"))
sys.dont_write_bytecode = True


def check_hands(path):
    import efiong_hands
    from close_hair import read
    from lap_shape import accessor

    _, doc, tail = read(path)
    bones = [doc["nodes"][i]["name"] for i in doc["skins"][0]["joints"]]
    skin = next(m for m in doc["meshes"] if m["name"] == "Body")
    used = set()
    for part in skin["primitives"]:
        a = part["attributes"]
        weights = accessor(doc, tail[8:], a["WEIGHTS_0"])
        br = accessor(doc, tail[8:], a["JOINTS_0"])
        if not np.allclose(weights.sum(1), 1, atol=1e-5):
            raise ValueError("Unnormalised hand influences")
        used.update(bones[i] for i in np.unique(br[weights > 0]))
    if used & efiong_hands.UNUSED:
        raise ValueError("Unused left fingertips influence the exported skin")
    for side in "lr":
        for finger in ("thumb", "index", "middle", "ring", "pinky"):
            for k in (1, 2, 3):
                key = f"{finger}_0{k}_{side}"
                if key not in used | efiong_hands.UNUSED:
                    raise ValueError(f"Missing weight for {key}")
    print("All 26 active finger joints weighted, 4 unused joints clear")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("art", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--size", type=int, default=2048, choices=(512, 1024, 2048))
    parser.add_argument("--clay", action="store_true")
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument("--level", type=int, default=0, choices=(0, 1, 2, 3))
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.stage = "stand"
    art = args.art.resolve()
    out = art / "efiong-real"
    out.mkdir(exist_ok=True, parents=True)
    os.environ["PEOPLE_SOURCES"] = str(art / "people-study/downloads")
    import bake
    import coils
    import efiong
    import efiong_body
    import efiong_brows
    import efiong_hands
    import efiong_twists
    import efiong_wrap
    import eyes
    import game
    import hands
    import materials
    import model
    import notices
    import rig
    import skin
    import strands
    import studio
    import work
    from sculpt import smooth

    notices.copy(art, out)
    sc = studio.new(args.samples if args.clay else 1)
    clay = studio.simple("Clay", (0.34,) * 3, 0.72)
    o, H, L, f, R, joints, indices, weights, cameras, rest = model.build(efiong, clay)
    eye = L[36:48].mean(0)
    bind = efiong.reach(o, joints)
    efiong_hands.shape(o, len(H), joints, indices, weights)
    if args.clay:
        import efiong_clay

        # He is never built without his cloth, whatever the picture is for.
        work.fit_rig(joints, bind, efiong.FRAME)
        arm, _ = rig.create(sc, out, joints, efiong, retarget=False)
        worn = (len(H), joints, indices, weights)
        for piece in efiong_wrap.outfit(sc, arm, o, out, 0, worn):
            piece.data.materials[0] = clay
        efiong_clay.render(sc, args.output, H, R, cameras)
        return
    nails = hands.build(sc, o, joints, omit_nails=efiong_hands.OMIT)
    if len(nails) != 8:
        raise ValueError("Expected eight nail plates")
    work.fit_rig(joints, bind, efiong.FRAME)
    skin.masks(o.data, L, L[8, 2] - 0.060, efiong)
    p = np.array([v.co for v in o.data.vertices])
    efiong.bump_places(p, L)
    brow = efiong_brows.mask(p, L, cameras[0], R)
    # The lashes meet in a dark line along the edge of each upper lid.
    for edge in efiong.lash_lines(H, f):
        away = np.linalg.norm(p[:, None] - H[edge], axis=2).min(1)
        brow = np.maximum(brow, 1.25 * smooth(0.0021, 0.0006, away))
    o.data.attributes.new("brow", "FLOAT", "POINT").data.foreach_set(
        "value", brow.astype("f")
    )
    o.data.materials[0] = skin.skin(L, efiong)
    bake.unwrap(o, len(H))
    o.modifiers.clear()
    bpy.context.view_layer.update()
    skull = strands.surface(o)
    edge = efiong_twists.hairline(skull[1], R, cameras)
    growth = efiong_twists.groom(skull, L, edge)
    scalp = efiong_twists.follicles(growth, edge(skull[0], L))
    coils.undercoat(o, L, growth=scalp, tufts=efiong_twists)
    mat = bake.maps(o, out, args.size, efiong)
    arm, walk = rig.create(sc, out, joints, efiong, retarget=False)
    bpy.context.view_layer.update()
    eyes.lashes(sc, L, materials, o)
    groom = efiong_twists.build(o, L, out, args.level, growth, edge, cameras[0], R)
    worn = (len(H), joints, indices, weights)
    outfit = efiong_wrap.outfit(sc, arm, o, out, args.level, worn)
    walk = efiong_body.stand(sc, arm)
    # Past the near level his face, ears and hands share the reduction.
    efiong.preserve_face = efiong.preserve_caps if args.level else efiong.preserve_near
    print(
        "Eye centre",
        eye,
        "chin",
        L[8],
        "cameras",
        np.round(cameras, 5).tolist(),
        "palm",
        sc["hand_centre"][:],
        sc["hand_axis"][:],
        flush=True,
    )
    game.build(
        args,
        sc,
        out,
        arm,
        walk,
        o,
        H,
        L,
        f,
        R,
        joints,
        indices,
        weights,
        rest,
        mat,
        nails,
        groom,
        profile=efiong,
        outfit=outfit,
        hem_motion=None,
        offset=len(H),
    )
    if args.level < 2:
        check_hands(args.output / f"efiong_L{args.level}.glb")


if __name__ == "__main__":
    main()
