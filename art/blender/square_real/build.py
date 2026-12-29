"""One Blender process builds one square level or a review picture."""

import argparse
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import compounds
import noon
import plan
from place import sheets


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("action", choices=["sky", "grey", "bake", "bare", "meter", "tree", "render", "export", "pack"])
    p.add_argument("--gpu", action="store_true")
    p.add_argument("--no-bounce", action="store_true", help="Also render the wide camera under direct light alone")
    p.add_argument("--width", type=int, default=1664)
    p.add_argument("--samples", type=int, default=24)
    p.add_argument("--level", type=int, choices=range(4), default=0)
    p.add_argument("--views", nargs="+", default=["wide"], choices=list(noon.CAMERAS))
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    level = args.level
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if args.action == "sky":
        noon.sky(out)
        return
    if args.action == "grey":
        plan.grey()
        compounds.build(out, 2, bpy.data.materials["Block"])
    else:
        import yard

        if args.action == "bake":
            import bark

            bark.bake(out)
            yard.bake(out)
            import forest_bake

            forest_bake.atlas(out, grove=True)
            return
        import plants

        if args.action == "pack":
            import audit
            from place import package

            package.pack(out)
            package.build(out, "square", audit.inspect)
            return
        yard.build(out, level)
        if args.action != "bare":
            plants.great_tree(out, level)
        if args.action not in ("tree", "bare"):
            import belongings
            import hall

            hall.build(out, level)
            compounds.build(out, level)
            belongings.build(out, level)
            plants.village(out, level)
            if args.action == "export":
                import audit
                import occlusion
                from place.export import export

                occlusion.bake()
                export(out, level, "square", yard.GROUND, compact=True)
                occlusion.bind(out / f"square_lod{level}.glb")
                audit.inspect(out / f"square_lod{level}.glb")
                return
            if args.action == "meter":
                import meter

                meter.render(out, args.gpu, level)
                return
            plan.figures()
    scene = noon.setup(out, args.gpu)
    target = out.parent / "targets/target_03-square.png"
    # Reuse the same bakes and keep each level's reference pictures.
    if level:
        out = out / f"lod{level}"
        out.mkdir(exist_ok=True)
    for view in args.views:
        name = args.action if args.action in ("grey", "tree", "bare") and view == "wide" else view
        raw = out / f"cycles_{name}_plain.png"
        noon.shoot(scene, raw, args.width, args.samples, view)
        title = f"CYCLES    /    SQUARE L{level}    /    {name.upper()}    /    NOON"
        if name == "wide" and target.exists():
            sheets.compare(out, raw, "cycles_wide", target, title)
        else:
            sheets.label(raw, out / f"cycles_{name}.png", title, args.width)
        if name == "wide" and args.no_bounce:
            direct = out / "cycles_wide_nobounce_plain.png"
            bounces = scene.cycles.max_bounces
            scene.cycles.max_bounces = 0
            noon.shoot(scene, direct, args.width, args.samples, view)
            sheets.label(direct, out / "cycles_wide_nobounce.png", "CYCLES   /   SQUARE   /   NO BOUNCE", args.width)
            scene.cycles.max_bounces = bounces
        if name == "grey" and target.exists():
            overlay = out / "cycles_overlay.png"
            sheets.magick(
                target,
                "-resize",
                str(args.width),
                raw,
                "-compose",
                "blend",
                "-define",
                "compose:args=50,50",
                "-composite",
                overlay,
            )
            sheets.label(overlay, overlay, "CYCLES    /    TARGET    50%", args.width)


if __name__ == "__main__":
    main()
