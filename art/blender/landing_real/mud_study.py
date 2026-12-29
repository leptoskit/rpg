"""Render the three ungraded scans at their reported physical widths, with the same light and lens."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build
import sheets
from handover import EDGE_EYE, EDGE_FOV, EDGE_TARGET

CANDIDATES = [("brown_mud_03", 1.3), ("brown_mud", 1.3), ("mud_forest", 2.3)]


def study(out, gpu, relief=False):
    frames = [out / "target_mud.png"]
    reference = out.parent / "targets" / "target_02-waterline.png"
    sheets.magick(reference, "-crop", "900x700+0+236", "+repage", frames[0])
    sheets.label(frames[0], frames[0], "TARGET    /    WATERLINE", 900)
    candidates = CANDIDATES[:2] if relief else CANDIDATES
    for key, metres in candidates:
        if relief:
            build.build(out, 0, relief=key)
        else:
            build.build(out, 0, mud_key=key, repeat_m=metres)
        build.boats.caught_leaf()
        scene = build.frame.setup(gpu)
        scene.render.use_border = True
        scene.render.use_crop_to_border = True
        scene.render.border_max_x = 900.1 / 1664
        scene.render.border_max_y = 700.1 / 936
        frame = out / (f"cycles_relief_{key}.png" if relief else f"cycles_{key}.png")
        build.frame.shoot(scene, frame, 1664, 6, EDGE_EYE, EDGE_TARGET, EDGE_FOV)
        label = key.upper().replace("_", " ")
        if relief:
            label = "BROWN MUD   /   " + ("03 DETAIL" if key.endswith("03") else "RAISED")
        sheets.label(frame, frame, "CYCLES    /    " + label, 900)
        frames.append(frame)
    if relief:
        sheets.magick(*frames, "+append", out / "cycles_relief_study.png")
        return
    a, b, c, d = frames
    sheets.magick("(", a, b, "+append", ")", "(", c, d, "+append", ")", "-append", out / "cycles_mud_study.png")


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1 :]
    study(Path(args[0]), "--gpu" in args, "--relief" in args)
