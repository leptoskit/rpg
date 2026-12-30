"""Home at the end of the track. Run in Blender with -t 4."""

import argparse
import json
import sys
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE),
    str(HERE.parent),
    str(HERE.parents[1]),
    str(HERE.parent / "landing_real"),
]
# Load the Landing's props package before Square's standalone props.py.
import horizon

# horizon has bound props.shape. noon now needs Square’s distinct props module.
del sys.modules["props"]
sys.path.append(str(HERE.parent / "square_real"))
import grove
import household
import houses
import mural
import scene
import sunset
import yard
from place import blades, materials
from survey import CAMERAS, ORIGIN, gltf, placement


def grey(out):
    mat = scene.flat("ground", (0.31,) * 3)
    yard.build(out, 2, mat, True)
    clay = scene.flat("clay", (0.49,) * 3)
    houses.build(2, clay, scene.flat("posts", (0.19,) * 3), scene.flat("roof", (0.27,) * 3), clay, clay)
    scene.figure(0, 0, 1.27)
    for o in bpy.context.scene.objects:
        if o.data.materials[0].name == "figure":
            x, y, z = o.location
            o.location = (66.16 - y, 116.9 + x, 0.15 + z)
            o.rotation_euler.z = np.pi / 2


def dressed(out, args, track_file):
    from release import REFLECTION

    wood = materials.material("hewn wood", out, materials.WOOD)
    wood.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = REFLECTION["hewn wood"] / 2

    clay = horizon.soil(out)
    straw = blades.dried_palm(out, straw_only=True)
    ground = yard.build(out, args.level, clay, False, track_file)
    houses.build(args.level, clay, wood, straw, mural.material(out, "mural"), mural.material(out, args.state))
    household.build(args.level, wood, straw)
    grove.build(out, args.level, ground)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("action", choices=["grey", "bake", "render", "export", "pack", "approach", "stick", "ridge"])
    p.add_argument("--boy", type=Path, help="Shipping boy_L0.glb used for the handprints")
    p.add_argument("--landing", type=Path, required=True)
    p.add_argument("--views", nargs="+", choices=list(CAMERAS), default=list(CAMERAS))
    p.add_argument("--level", type=int, choices=range(4), default=0)
    p.add_argument("--width", type=int, default=1672)
    p.add_argument("--samples", type=int, default=16)
    p.add_argument("--gpu", action="store_true")
    p.add_argument("--review", action="store_true", help="Include the adjoining Landing for review only")
    p.add_argument("--state", choices=mural.STATES, default="wet")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if args.action == "ridge":
        import ridge

        return ridge.export(out)
    if args.action == "stick":
        return sunset.stick(out, args)
    if args.action == "approach":
        return sunset.approach(args.landing, out)
    if args.action == "bake":
        import imprint
        import rim

        rim.sample(args.landing, out)
        sunset.prepare(args.landing, out)

        mural.bake(out)
        imprint.bake(out, args.boy or args.landing.resolve().parents[1] / "boy-real/cotton01/shipping/boy/boy_L0.glb")
        yard.bake(out)
        return
    if args.action == "pack":
        import release

        release.pack(out)
        return
    if args.action == "grey":
        grey(out)
    else:
        dressed(out, args, args.landing / "landing_lod0.glb")
    for o in bpy.context.scene.objects:
        o.location = np.array(o.location) - ORIGIN
    bpy.context.view_layer.update()
    layout = placement()
    if args.action != "grey":
        layout["anchors"].update({name: gltf(at) for name, at in household.ROOM.items()})
        layout.update(
            movable_nodes=sorted(household.MOVABLE),
            default_state=args.state,
            thing_nodes={"paint_bowl": "white_bowl"},
            wall_materials={state: {key: f"{state}_{key}.ktx2" for key in mural.MAPS} for state in mural.STATES},
        )
    if args.action != "render":
        (out / "placement.json").write_text(json.dumps(layout, indent=2) + "\n")
    if args.action == "grey":
        bpy.ops.export_scene.gltf(filepath=str(out / "home_grey.glb"), export_format="GLB", export_animations=False)
        sunset.write(out, "home_grey.glb", args)
    elif args.action == "render":
        sunset.write(out, f"home_lod{args.level}.glb", args)
        sunset.render(out, args)
    else:
        from place import occlusion
        from place.export import export

        if args.review:
            import texture_mips

            texture_mips.encode(out / "home_mask.png", out / "home_mask.ktx2", "data")
        occlusion.bake(household.MOVABLE)
        export(out, args.level, "home", yard.GROUND, compact=True)
        model = f"home_lod{args.level}.glb"
        occlusion.bind(out / model, household.MOVABLE)
        from release import reflect

        reflect(out / model)
        if not args.review:
            from release import inspect

            inspect(out / model)
        sunset.write(out, model, args)


if __name__ == "__main__":
    main()
