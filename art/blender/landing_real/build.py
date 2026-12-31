"""Build one level of the Landing with Blender's embedded Python."""

import argparse
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import audit
import boats
import deliver
import frame
import handover
import horizon
import layout
import shelter
import trees
import trunks
import turn
import workshop
from bank import Bank, wrack


def build(out, level, *, bake=False, **ground):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bank = Bank(out, **ground)
    bank.build(out, level)
    bank.scatter(level)
    wrack(bank, out, level)
    shelter.roof(out, level, bake=bake)
    shelter.sweepings(bank, level)
    trees.forest(out, level, bank)
    trees.overhang(out, level)
    boats.build(out, level)
    workshop.build(out, level)
    horizon.rack()
    layout.nodes(bank)


def pictures(out, args):
    dad = args.dad
    if dad and args.export:
        dad = deliver.paddle_copy(dad, out / "dad_with_paddle.glb")
    original = set(bpy.context.scene.objects)
    frame.figures(dad, args.boy)
    boats.caught_leaf()
    figures = [obj for obj in set(bpy.context.scene.objects) - original if not obj.hide_render]
    s = frame.setup(args.gpu)
    s.cycles.transparent_max_bounces = 32
    if args.honest_only:
        frame.honest_wide(s, out / "cycles_wide_honest.png", args.width, args.samples)
        return

    def shoot(name, *camera):
        frame.shoot(s, out / ("cycles_" + name + ".png"), args.width, args.samples, *camera)

    if args.shadow:
        shoot(f"shadow_l{args.level}")
        return
    if not args.edge:
        shoot("draft")
    shoot("edge", handover.EDGE_EYE, handover.EDGE_TARGET, handover.EDGE_FOV)
    if args.details:
        if args.turn:
            # The turn is a place-only comparison against the exported GLB.
            for obj in figures:
                obj.hide_render = True
            stool = handover.gltf(bpy.data.objects["stool"].location)
            for name, view in turn.cameras(stool):
                eye, target = (turn.blender(view[k]) for k in ("eye", "target"))
                shoot(name + "_plain", eye, target, view["fov_degrees"])
            for obj in figures:
                obj.hide_render = False
        shoot("spray", (0.41, 5.88, 1.88), (0.91, 7.27, 2.38), 29)
        shoot("clue", (-0.78, 7.36, 0.91), (-1.83, 8.65, 0.48), 39)
        frame.honest_wide(s, out / "cycles_wide_honest.png", args.width, args.samples)
        s.world = bpy.data.worlds.new("neutral")
        s.world.use_nodes = True
        s.world.node_tree.nodes["Background"].inputs[0].default_value = (0.83, 0.83, 0.83, 1)
        for obj in s.objects:
            if obj.type == "LIGHT":
                obj.data.color = (1, 1, 1)
                obj.data.energy = 2.4
                obj.rotation_euler = frame.direction(155, 32).to_track_quat("Z", "Y").to_euler()
        s.view_settings.exposure = 0
        frame.shoot(s, out / "cycles_neutral.png", args.width, 8)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("--width", type=int, default=1664)
    p.add_argument("--samples", type=int, default=24)
    p.add_argument("--level", type=int, choices=range(4), default=0)
    p.add_argument("--edge", action="store_true")
    p.add_argument("--shadow", action="store_true", help="Render just the wide frame for the shadow comparison")
    p.add_argument("--honest-only", action="store_true", help="Render just the unassisted clay bounce reference")
    p.add_argument("--dad", type=Path, help="Use the seated Dad GLB in Cycles only")
    p.add_argument("--boy", type=Path, help="Use the boy's Walk clip in Cycles only")
    p.add_argument("--details", action="store_true")
    p.add_argument("--turn", action="store_true")
    p.add_argument("--export", action="store_true")
    p.add_argument("--only-model", action="store_true")
    p.add_argument("--gpu", action="store_true")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    build(out, args.level, bake=args.export or args.only_model)
    if args.export or args.only_model:
        deliver.export(out, args.level)
        model = out / f"landing_lod{args.level}.glb"
        audit.inspect(model)
        if args.level == 0:
            # The guide goes out with the model it describes. Measuring trunks takes NumPy, which Blender has.
            handover.write(out, trunks.measure(model))
    if not args.only_model:
        pictures(out, args)


if __name__ == "__main__":
    main()
