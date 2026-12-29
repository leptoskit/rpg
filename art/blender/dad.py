"""Build the clothed character and portable variants from Dad's portrait."""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "people"))
sys.dont_write_bytecode = True


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("art", type=Path)
    parser.add_argument(
        "--stage",
        choices=[
            "bake",
            "sit",
            "sit1",
            "sit2",
            "sit3",
            "walk",
            "walk1",
            "walk2",
            "walk3",
        ],
        default="sit",
    )
    parser.add_argument("--size", default=2048, type=int, choices=(512, 1024, 2048))
    parser.add_argument("--output", type=Path, help="Stage GLBs outside the live scene")
    parser.add_argument("--samples", default=12, type=int)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    out = art / "dad-real"
    out.mkdir(exist_ok=True, parents=True)
    os.environ["PEOPLE_SOURCES"] = str(art / "people-study/downloads")
    import coils
    import dad
    import model
    import notices
    import strands
    import studio

    notices.copy(art, out)
    sc = studio.new(args.samples)
    o, H, L, f, R, joints, indices, weights, _cameras, rest = model.build(
        dad, studio.simple("Clay", (0.28, 0.28, 0.28), 0.7)
    )
    import work

    mat, growth, nails = work.prepare(sc, o, H, L, joints, out, args.size)
    if args.stage == "bake":
        return
    import rig

    arm, walk = rig.create(sc, out, joints, dad)
    import eyes

    sc["fixation"] = [0.0, -1.26, 1.607]
    eyes.portrait(sc, H, L, f, o)
    strands.brows(sc, o, dad.brow_guides(L))
    args.level = int(args.stage[-1]) if args.stage[-1].isdigit() else 0
    groom = coils.build(
        o,
        L,
        out,
        args.level,
        beard=dad.BEARD,
        growth=growth,
        brow_width=dad.BROW_WIDTH,
        curl_clearance=0.003 / dad.HEAD_SCALE,
        batch=True,
    )
    import game
    import wrap

    outfit, hem_motion = wrap.outfit(
        sc,
        arm,
        walk,
        o,
        len(H),
        joints,
        indices,
        weights,
        out,
        args.level,
        args.stage.startswith("sit"),
        dad,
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
        profile=dad,
        outfit=outfit,
        hem_motion=hem_motion,
        offset=len(H),
    )


main()
