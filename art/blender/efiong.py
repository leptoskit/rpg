"""Export the apprentice's head and both hands for the first in-engine review."""

import argparse
import os
import sys
from pathlib import Path

import bmesh
import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "people"))
sys.dont_write_bytecode = True


def study_cut(o, centre, joints):
    """Stop below the collar and above each wrist. No lower body in the study."""
    import model
    from strands import norm

    bm = bmesh.new()
    bm.from_mesh(o.data)
    p = np.array([v.co for v in bm.verts])
    keep = (p[:, 2] > centre[2] - 0.209) & (abs(p[:, 0]) < 0.139)
    for s in "lr":
        wrist, knuckle = model.swap(
            np.array([joints[s + "_wrist"], joints[s + "_middle1"]])
        )
        keep |= ((p - wrist) @ norm(knuckle - wrist) > -0.047) & (
            np.linalg.norm(p - wrist, axis=1) < 0.24
        )
    bmesh.ops.delete(
        bm, geom=[v for v in bm.verts if not keep[v.index]], context="VERTS"
    )
    bm.to_mesh(o.data)
    bm.free()
    o.data.update()


def neckline(arm, eye):
    """Short colour study of the two woven edges around the base of the neck."""
    import model
    import rig
    import studio

    n = 96
    a = np.arange(n) * 2 * np.pi / n
    s, c = np.sin(a), np.cos(a)
    rows = [-0.15, -0.04, 0, 0.022, 0.05, 0.068, 0.084, 0.11, 0.17, 0.30, 0.5, 0.72, 1]
    points, faces, slots = [], [], []
    for j, t in enumerate(rows):
        fold = np.sin(14 * a + 4 * t) * 0.0027 + 0.002 * np.sin(25 * a - 2 * t)
        x = s * (0.067 + 0.128 * np.sin(1.71 * t) + fold)
        y = -0.024 * (1 - t) - c * (0.067 + 0.056 * np.sin(1.64 * t) + fold)
        h = eye[2] - 0.123 - 0.059 * np.maximum(c, 0) ** 3 - 0.003 * s
        z = (1 - t * t) * h + t * t * (eye[2] - 0.245) + fold
        if t < 0:
            # Turn the cloth back inside at the neck.
            y *= 1 + 3.2 * t
            z += 0.12 * t
        points.extend(np.column_stack((x, y, z)))
        if j:
            for i in range(n):
                k = (j - 1) * n
                q = (i + 1) % n
                faces.append((k + i, k + n + i, k + n + q, k + q))
                slots.append(2 if j in (4, 7) and s[i] < 0 else int(s[i] > 0))
    faces.append(tuple(range(len(points) - 1, len(points) - n - 1, -1)))
    slots.append(0)
    o = model.mesh("Study neckline", points, faces, level=0)
    for name, col in [
        ("Indigo", (0.012, 0.016, 0.042)),
        ("Undercloth", (0.051, 0.089, 0.136)),
        ("Undyed", (0.39, 0.27, 0.14)),
    ]:
        o.data.materials.append(studio.simple(name, col, 0.89))
    o.data.polygons.foreach_set("material_index", np.array(slots, "i"))
    if arm is not None:
        rig.attach(o, arm, "spine_03")
    return o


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
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.level, args.stage = 0, "study"
    art = args.art.resolve()
    out = art / "efiong-real"
    out.mkdir(exist_ok=True, parents=True)
    os.environ["PEOPLE_SOURCES"] = str(art / "people-study/downloads")
    import bake
    import coils
    import efiong
    import efiong_hands
    import efiong_twists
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
    study_cut(o, eye, joints)
    if args.clay:
        import efiong_clay

        collar = neckline(None, eye)
        for i in range(len(collar.data.materials)):
            collar.data.materials[i] = clay
        efiong_clay.render(sc, args.output, H, R, cameras)
        return
    efiong_hands.shape(o, len(H), joints, indices, weights)
    nails = hands.build(sc, o, joints, omit_nails=efiong_hands.OMIT)
    if len(nails) != 8:
        raise ValueError("Expected eight nail plates")
    work.fit_rig(joints, joints.copy(), efiong.BODY)
    skin.masks(o.data, L, L[8, 2] - 0.060, efiong)
    p = np.array([v.co for v in o.data.vertices])
    efiong.bump_places(p, L)
    guides = efiong.brow_guides(L)
    brow = np.zeros(len(p))
    for arc in (guides[17:22], guides[22:27]):
        dz = p[:, 2] - np.interp(p[:, 0], arc[:, 0], arc[:, 2]) + 0.0028
        qty = smooth(0.009, 0.016, abs(p[:, 0])) * smooth(0.058, 0.039, abs(p[:, 0]))
        width = 0.0012 + 0.0035 * qty
        band = smooth(-width - 0.0009, -width + 0.001, dz) * smooth(
            width + 0.0022, width - 0.0019, dz
        )
        brow += band * qty * (p[:, 0] * arc[2, 0] > 0) * (p[:, 1] < eye[1] + 0.026)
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
    growth = coils.groom(
        skull, L, edge=edge, length=efiong_twists.lengths(skull[0], L, edge)
    )
    coils.undercoat(o, efiong.brow_guides(L), growth=growth, tufts=efiong_twists)
    mat = bake.maps(o, out, args.size, efiong)
    arm, walk = rig.create(sc, out, joints, efiong, retarget=False)
    bpy.context.view_layer.update()
    eyes.lashes(sc, L, materials, o)
    strands.brows(sc, o, efiong.brow_guides(L), density=0.96, swept=True)
    groom = coils.build(
        o,
        L,
        out,
        0,
        growth=growth,
        batch=True,
        tufts=efiong_twists,
        pigment=efiong_twists.PIGMENT,
        brow_width=0.70,
    )
    nodes = groom.data.materials[0].node_tree.nodes
    fibres = nodes["Principled BSDF"]
    fibres.inputs["Roughness"].default_value = 0.94
    fibres.inputs["Specular IOR Level"].default_value = 0.026
    nodes["Normal Map"].inputs["Strength"].default_value = 0.61
    collar = neckline(arm, eye)
    print(
        "Eye centre",
        eye,
        "chin",
        L[8],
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
        outfit=[collar],
        hem_motion=None,
        offset=len(H),
    )
    check_hands(args.output / "efiong_L0.glb")


if __name__ == "__main__":
    main()
