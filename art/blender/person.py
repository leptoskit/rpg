"""Build a character portrait from a local art pack in background Blender."""

import argparse
import importlib
import os
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "people"))
sys.dont_write_bytecode = True

STAGES = (
    "hands",
    "fit",
    "warp",
    "eyes",
    "teeth",
    "skin",
    "hair",
    "laugh_clay",
    "laugh",
    "expressions",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("art", type=Path)
    parser.add_argument("--person", default="dad", help="Module in art/blender/people")
    parser.add_argument("--label")
    parser.add_argument("--project-skin", action="store_true")
    parser.add_argument("--pose", default="neutral")
    parser.add_argument("--stage", choices=STAGES, default="warp")
    parser.add_argument("--views", nargs="+")
    parser.add_argument("--width", type=int, default=260)
    parser.add_argument("--samples", type=int, default=8)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    os.environ["PEOPLE_SOURCES"] = str(art / "people-study/downloads")
    profile = importlib.import_module(args.person)
    if args.stage == "hands" and not hasattr(profile, "BODY"):
        parser.error(
            f"{profile.NAME} has a head-only portrait. Use the dressed model for hands."
        )
    d = art / (profile.NAME + "-real")
    d.mkdir(parents=True, exist_ok=True)
    import notices
    import studio

    notices.copy(art, d)
    poses = {
        "laugh_clay": ["laugh"],
        "laugh": ["neutral", "laugh"],
        "expressions": ["neutral", "smile", "surprise", "anger", "grief"],
    }.get(args.stage, [args.pose])
    views = args.views or {
        "laugh": ["front", "landing"],
        "expressions": ["front"],
        "teeth": ["mouth"],
        "hands": ["hand", "palm"],
        "laugh_clay": ["front", "three"],
    }.get(args.stage, ["front", "three", "side"])
    label = args.label or args.stage
    for pose in poses:
        render(
            profile,
            args,
            d,
            views,
            pose,
            label + "_" + pose if len(poses) > 1 else label,
        )
    if len(poses) > 1:
        studio.compare(profile, d, label, poses, views, args.width)


def render(profile, args, d, views, pose, label):
    import expression
    import eyes
    import model
    import skin
    import strands
    import studio

    stage = args.stage
    sc = studio.new(args.samples)
    clay = studio.simple("Unpainted clay", (0.28, 0.28, 0.28), 0.62)
    o, H, L, f, R, joints, _indices, _weights, cameras, rest = model.build(
        profile, clay, stage == "fit"
    )
    eye = L[36:48].mean(0)
    studio.portrait_cameras(sc, cameras, R, getattr(profile, "CAMERAS", {}))
    sc["fixation"] = (eye + np.array(sc["front_axes"])[:, 2] * 1.32).tolist()
    if pose == "neutral" and hasattr(profile, "FIXATION_OFFSET"):
        sc["fixation"] = (np.array(sc["fixation"]) + profile.FIXATION_OFFSET).tolist()
    if pose == "smile":
        sc["fixation"] = [0.02, -0.64, 1.22]
    neutral = L
    if stage == "laugh_clay":
        positions = np.empty(3 * len(o.data.vertices), "f")
        o.data.vertices.foreach_get("co", positions)
        for percent in (25, 50, 75):
            posed, _ = expression.pose(
                o, H, R, rest, pose, percent / 100, profile=profile
            )
            pieces = expression.mouth(posed, f, profile, clay)
            studio.shoot(
                profile, sc, eye, "mouth", 312, d / f"cycles_step{percent}_mouth.png"
            )
            for piece in pieces:
                bpy.data.objects.remove(piece, do_unlink=True)
            o.data.vertices.foreach_set("co", positions)
            o.data.update()
        studio.progression(profile, d)
    if stage == "hands":
        import hands

        hands.build(sc, o, joints)
    elif stage not in ("fit", "warp") and (stage != "eyes" or pose != "neutral"):
        H, L = expression.pose(o, H, R, rest, pose, profile=profile)
        if stage != "eyes":
            expression.mouth(H, f, profile, clay if stage == "laugh_clay" else None)
    if stage not in ("hands", "fit", "warp", "laugh_clay") or (
        stage == "laugh_clay" and getattr(profile, "CLAY_EYES", False)
    ):
        eyes.portrait(sc, H, L, f, o, profile)
    elif stage != "hands":
        for a, b, start, end in [
            (21451, 22221, 21496, 22296),
            (23021, 23791, 23094, 23894),
        ]:
            model.mesh(
                "Globe", H[a:b], [[i - a for i in q] for q in f[start:end]], clay
            )
    if stage in ("fit", "warp"):
        for view in views:
            studio.shoot(
                profile,
                sc,
                eye,
                view,
                args.width,
                d / f"cycles_{label}_{view}.png",
                "key",
            )
            studio.shoot(
                profile,
                sc,
                eye,
                view,
                args.width,
                d / f"cycles_{label}_rake_{view}.png",
                "rake",
            )
        studio.sheet(profile, d.parent, label, views, args.width, True)
        studio.sheet(profile, d.parent, label + "_rake", views, args.width)
        return
    if stage not in ("eyes", "laugh_clay"):
        skin.masks(o.data, neutral, neutral[8, 2] - 0.060, profile)
        if stage != "teeth":
            projection = ()
            if args.project_skin:
                import skin_from_target

                projection = skin_from_target.bind(o.data, neutral, d / "projection")
            o.data.materials[0] = skin.skin(neutral, profile, projection)
        o.data.materials.append(skin.mouth())
        part = np.zeros(len(o.data.polygons), np.int32)
        o.data.attributes["part"].data.foreach_get("value", part)
        o.data.polygons.foreach_set("material_index", part)
        bpy.context.view_layer.update()
        if stage not in ("hands", "teeth"):
            strands.sweat(sc, o)
        if stage not in ("hands", "skin", "teeth"):
            guides = profile.brow_guides(L) if hasattr(profile, "brow_guides") else L
            strands.brows(sc, o, guides, getattr(profile, "BROW_DENSITY", 1.0))
            if profile.BEARD:
                strands.beard(sc, o, L)
            if profile.HAIR == "tight_coils":
                getattr(profile, "crown", strands.crown)(sc, o, L)
            elif profile.HAIR is not None:
                raise ValueError(profile.HAIR)
    if stage == "hands":
        import bmesh

        section = bmesh.new()
        section.from_mesh(o.data)
        bmesh.ops.delete(
            section, geom=[v for v in section.verts if v.co.x < 0.38], context="VERTS"
        )
        section.to_mesh(o.data)
        section.free()
    for view in views:
        studio.shoot(
            profile, sc, eye, view, args.width, d / f"cycles_{label}_{view}.png"
        )
    studio.sheet(profile, d.parent, label, views, args.width)


main()
