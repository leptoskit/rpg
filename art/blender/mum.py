"""Build Mum from the three approved views, then photograph the reimported file."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent / "people"))
sys.dont_write_bytecode = True


def references(art, out):
    """Join the two face targets at half size and the profile at its original size."""
    inputs = art / "targets"
    subprocess.run(
        [
            "magick",
            "(",
            str(inputs / "target_mum_face_front.png"),
            "-resize",
            "512x768",
            ")",
            "(",
            str(inputs / "target_mum_face_three.png"),
            "-resize",
            "512x768",
            ")",
            "(",
            str(inputs / "target_05-mum-turnaround.png"),
            "-crop",
            "240x280+900+0",
            "+repage",
            ")",
            "-gravity",
            "NorthWest",
            "+append",
            str(out / "target_fit.png"),
        ],
        check=True,
        timeout=30,
    )


def model_pass(args, out):
    import bake
    import hands
    import model
    import mum
    import mum_body
    import mum_braids
    import mum_face
    import mum_motion
    import mum_wrap
    import rig
    import skin
    import skin_from_target
    import studio
    import work

    sc = studio.new(args.samples)
    sc.cycles.device = "CPU"
    o, H, L, f, R, joints, indices, weights, cameras, rest = model.build(
        mum, studio.simple("Form", (0.26, 0.26, 0.26), 0.6)
    )
    eye = L[36:48].mean(0)
    mum.neck(o.data, eye)
    mum_body.compression(o.data)
    work.sculpt(o, joints, L)
    nails = hands.build(sc, o, joints)
    skin.masks(o.data, L, L[8, 2] - 0.06, mum)
    fields = skin_from_target.bind(o.data, L, out / "projection")
    o.data.materials[0] = skin.skin(L, mum, fields)
    work.colour(o.data.materials[0])
    o.modifiers.clear()
    bpy.context.view_layer.update()
    paths = list(mum_braids.rows(o, L))
    mum_braids.scalp(o.data, L, paths)
    bake.unwrap(o, len(H))
    mat = bake.maps(o, out, args.size, mum)
    if args.stage == "bake":
        return
    import eyes
    import game

    sc["fixation"] = (eye + [0, -1.32, 0.02]).tolist()
    eyes.portrait(sc, H, L, f, o, mum)
    groom = mum_braids.build(o, L, out, args.level, paths)
    joints = mum_body.fit(o, nails, groom, H, L, mum)
    mum_face.fit(o, H, L, groom)
    for side, sign in (("l", 1), ("r", -1)):
        joints[side + "_eye"][0] += sign * mum.HEAD_SCALE * mum_face.OUTWARD
    eye = L[36:48].mean(0)
    np.savez(out / "views.npz", eye=eye, cameras=cameras, R=R)
    arm, take = rig.create(sc, out, joints, mum)
    mum_body.heel_strike(arm, take)
    mum_motion.hands(arm, take)
    outfit, motion = mum_wrap.outfit(sc, out, arm, take, args.level, args.spacing)
    if args.level == 0:
        pin = mum_braids.stud(H)
        game.fit_head([pin], eye, mum.HEAD_SCALE)
        rig.attach(pin, arm, "Head")
        outfit.append(pin)
    game.build(
        args,
        sc,
        out,
        arm,
        take,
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
        profile=mum,
        outfit=outfit,
        hem_motion=motion,
        offset=len(H),
        finish_clips=mum_motion.finish_clips,
    )
    if args.level < 2:
        # Use the inspected channels, since L1 carries a smaller face rig.
        folder = args.output or out
        report = folder / f"mum_L{args.level}.json"
        names = json.loads(report.read_text())["shapes"]["Face"]
        weights = {k: v for k, v in mum.LAUGH_WEIGHTS.items() if k in names}
        (folder / f"laugh_L{args.level}.json").write_text(json.dumps(weights, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("art", type=Path)
    parser.add_argument(
        "--stage",
        choices=[
            "targets",
            "clay",
            "bake",
            "export",
            "portrait",
            "likeness",
            "expressions",
            "mouth",
            "check",
            "walk",
            "stand",
            "grey",
            "cloth",
        ],
        default="export",
    )
    parser.add_argument("--size", default=1024, type=int, choices=[512, 1024, 2048])
    parser.add_argument("--level", default=0, type=int, choices=range(4))
    parser.add_argument("--samples", default=8, type=int)
    parser.add_argument("--spacing", default=0.015, type=float)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--label", default="game")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    out = art / "mum-real"
    out.mkdir(exist_ok=True, parents=True)
    os.environ["PEOPLE_SOURCES"] = str(art / "people-study/downloads")
    if args.stage == "targets":
        references(art, out)
        return
    if args.stage == "clay":
        import mum_proof

        mum_proof.clay(args, out)
        return
    if args.stage == "cloth":
        import mum_wrap
        import studio

        mum_wrap.settle(studio.new(args.samples), out, args.spacing)
        return
    if args.stage in (
        "portrait",
        "likeness",
        "expressions",
        "mouth",
        "check",
        "walk",
        "stand",
        "grey",
    ):
        import mum_proof

        mum_proof.render(args, out)
        return
    import notices

    notices.copy(art, out)
    model_pass(args, out)


main()
