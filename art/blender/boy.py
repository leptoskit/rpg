"""Build the dressed boy and render a turnaround or export the shared skeleton."""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent / "people"))


def photograph(sc, out, views, height):
    import studio

    target = Vector((0.0, 0.0, 0.68))
    studio.area(sc, (-1.9, -2.8, 3.45), 198, 2.85, target, (1, 0.955, 0.895))
    studio.area(sc, (1.8, 0.86, 2.0), 82, 1.6, target, (0.93, 0.955, 1))
    sc.view_settings.exposure = 1.15
    sc.cycles.adaptive_threshold = 0.022
    bpy.ops.mesh.primitive_plane_add(size=20, location=(0, 0, -0.0004))
    floor = bpy.context.object
    floor.data.materials.append(studio.simple("Ground", (0.34, 0.34, 0.35), 0.88))
    camera = bpy.data.cameras.new("Turnaround")
    cam = bpy.data.objects.new("Turnaround", camera)
    sc.collection.objects.link(cam)
    sc.camera = cam
    camera.sensor_fit = "VERTICAL"
    camera.sensor_height = 36
    paths = []
    for view in views:
        angle, look, span, aspect = {
            "front": (0, 0.642, 1.39, 0.73),
            "three": (-40, 0.642, 1.39, 0.72),
            "side": (-90, 0.642, 1.39, 0.60),
            "back": (180, 0.642, 1.39, 0.73),
            "knot": (20, 1.06, 0.462, 1.05),
            "nape": (156, 1.06, 0.462, 1.05),
            "feet": (-38, 0.113, 0.276, 1.45),
            "hand": (45, 0.557, 0.265, 1.05),
        }[view]
        a = np.radians(angle)
        aim = Vector((0.17 if view == "hand" else 0, 0, look))
        distance = 2.6 if span > 1 else 1.13
        cam.location = aim + Vector((np.sin(a) * distance, -np.cos(a) * distance, 0.06))
        studio.aim(cam, aim)
        camera.lens = distance * 36 / span
        sc.render.resolution_y = height
        sc.render.resolution_x = round(height * aspect)
        sc.render.resolution_percentage = 100
        path = out / f"cycles_dressed_{view}.png"
        sc.render.filepath = str(path)
        start = time.perf_counter()
        bpy.ops.render.render(write_still=True)
        print(
            "Cycles",
            view,
            sc.cycles.device,
            round(time.perf_counter() - start, 2),
            "s",
            flush=True,
        )
        subprocess.run(
            [
                "magick",
                str(path),
                "-font",
                "DejaVu-Sans",
                "-pointsize",
                "13",
                "-gravity",
                "NorthWest",
                "-fill",
                "white",
                "-undercolor",
                "#191c20d0",
                "-annotate",
                "+3+4",
                " cycles / " + view + " ",
                str(path),
            ],
            check=True,
            timeout=15,
        )
        paths.append(path)
    if len(paths) > 1:
        subprocess.run(
            [
                "magick",
                *map(str, paths),
                "+append",
                str(out / f"cycles_dressed_{views[0]}_sheet.png"),
            ],
            check=True,
            timeout=30,
        )


def build(args, out):
    import boy
    import boy_body
    import boy_cloth
    import expression
    import eyes
    import hands
    import model
    import skin
    import skin_from_target
    import strands
    import studio

    sc = studio.new(args.samples)
    if args.cpu:
        sc.cycles.device = "CPU"
    clay = studio.simple("Fitting", (0.24, 0.24, 0.24), 0.60)
    o, H, L, f, R, _, _, _, _, rest = model.build(boy, clay)
    finish = None
    if args.stage in ("bake", "export"):
        import boy_game
        import face

        H += boy_game.alert()
        L = H[face.L]
        finish = boy_game.complexion
    H, L = boy_body.head_size(H), boy_body.head_size(L)
    joints, indices, weights = boy_body.join(o, H)
    clothes = boy_cloth.dress(o, out)
    nails = hands.build(sc, o, joints, scale=0.72)
    skin.masks(o.data, L, L[8, 2] - 0.06, boy)
    boy_body.dust(o.data, joints)
    projection = skin_from_target.bind(o.data, L, out / "projection")
    o.data.materials[0] = skin.skin(L, boy, projection, finish=finish)
    if args.stage in ("export", "bake"):
        import bake
        import coils
        import tufts

        o.modifiers.clear()
        bpy.context.view_layer.update()
        growth = boy_game.curls(strands.surface(o), L)
        inner_brow = 0.42
        brow = L.copy()
        # Sweep the fine outer ends past the short portrait guide and
        # use the same arch for the shadow baked into the skin.
        brow[17:27, 0] += np.array([-6, -4, -2, 1, 2, -2, -1, 2, 4, 6]) * 0.001
        brow[17:27, 2] += np.array([-1, 1, 0, 0, 2, 2, 0, 0, 1, -1]) * 0.001
        coils.undercoat(o, brow, growth=growth, inner_brow=inner_brow, tufts=tufts)
        bake.unwrap(o, 14062)
        o.data.materials[0] = bake.maps(o, out, args.size, boy)
        if args.stage == "bake":
            return
    sc["fixation"] = (0, -1.6, 1.16)
    if args.stage == "export":
        import game
        import rig

        arm, _ = rig.create(sc, out, joints, boy, retarget=False)
        eyes.portrait(sc, H, L, f, o, boy)
        strands.brows(sc, o, brow, boy.BROW_DENSITY, swept=True)
        groom = coils.build(
            o,
            L,
            out,
            args.level,
            growth=growth,
            batch=True,
            brow_width=0.60,
            inner_brow=inner_brow,
            tufts=tufts,
            pigment=(0.230, 0.209, 0.207),
        )
        arm.scale = (1.27 / max(v.co.z for v in groom.data.vertices),) * 3
        motion = args.motion or out.parent.parent / "motion" / "child.glb"
        stand = boy_game.standing_clip(sc, arm)
        game.build(
            args,
            sc,
            out,
            arm,
            stand,
            o,
            H,
            L,
            f,
            R,
            joints,
            indices,
            weights,
            rest,
            o.data.materials[0],
            nails,
            groom,
            profile=boy,
            outfit=boy_game.outfit(clothes, arm, args.level),
            hem_motion=None,
            motion_path=motion,
            offset=14062,
        )
        if args.level == 0:
            boy_game.clips(args.output or out, motion)
        return
    o.data.materials.append(skin.mouth())
    for poly, part in zip(o.data.polygons, o.data.attributes["part"].data):
        poly.material_index = part.value
    expression.mouth(H, f, boy)
    eyes.portrait(sc, H, L, f, o, boy)
    bpy.context.view_layer.update()
    strands.brows(sc, o, L, boy.BROW_DENSITY)
    boy.crown(sc, o, L)
    if args.stage == "portrait":
        import boy_game

        boy_game.stand(sc, out, o, joints, indices, weights, nails, clothes)
    photograph(sc, out, args.views, args.height)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("art", type=Path)
    ap.add_argument(
        "--stage", choices=("fit", "portrait", "bake", "export"), default="portrait"
    )
    ap.add_argument("--samples", type=int, default=12)
    ap.add_argument("--cpu", action="store_true")
    ap.add_argument("--height", type=int, default=496)
    ap.add_argument("--views", nargs="+", default=["front", "three", "side", "back"])
    ap.add_argument("--level", type=int, choices=(0, 1, 2, 3), default=0)
    ap.add_argument("--output", type=Path)
    ap.add_argument(
        "--motion",
        type=Path,
        help="Child clip library, by default out/motion/child.glb",
    )
    ap.add_argument("--size", type=int, default=1024)
    args = ap.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    os.environ["PEOPLE_SOURCES"] = str(art / "people-study/downloads")
    out = art / "boy-real"
    out.mkdir(parents=True, exist_ok=True)
    import notices

    notices.copy(art, out)
    build(args, out)


main()
