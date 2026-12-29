"""Compare the two camera frames and a matching crop of the carver's workspace."""

import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from place import local_exposure
from place.sheets import compare, label, magick


def proof(out, bench, *, note=""):
    targets = out.parent / "targets"
    revision = re.fullmatch(r"rpg-look-([a-f0-9]{7,40})", bench.resolve().name)
    wide = targets / "target_01-landing.png"
    local_exposure.compare(out / "cycles_draft.exr", out / "look.json", out)
    after = out / "cycles_draft_after.png"
    compare(out, after, "cycles_wide_after", wide, "CYCLES    /    WIDE WITH LOCAL EXPOSURE")
    for view in ("wide", "waterline"):
        subprocess.run(
            [
                bench,
                "shot",
                out / "shared",
                "--camera",
                view,
                "--size",
                "1664x936",
                "--plain",
                "--out",
                out / f"engine_{view}_plain.png",
            ],
            env={**os.environ, "RAYON_NUM_THREADS": "4"},
            check=True,
            timeout=240,
        )

    # The drawing has no third camera. Keep the vanishing point and the
    # scale of the shavings by cutting exactly the same rectangle from each.
    for kind, source in (("target", wide), ("cycles", after), ("engine", out / "engine_wide_plain.png")):
        magick(source, "-crop", "704x396+87+375", "+repage", out / f"{kind}_carver_plain.png")
        if kind != "engine":
            label(
                out / f"{kind}_carver_plain.png", out / f"{kind}_carver.png", kind.upper() + "    /    CARVER CROP", 704
            )

    for view, target, cycles in (
        ("wide", "01-landing", "wide_after"),
        ("waterline", "02-waterline", "waterline"),
        ("carver", "carver", "carver"),
    ):
        frame = f"engine_{view}"
        caption = "ENGINE    /    " + view.upper() + (" CROP" if view == "carver" else "")
        if revision:
            caption += "    /    " + revision[1][:9]
        if note:
            caption += "    /    " + note
        compare(out, out / f"{frame}_plain.png", frame, out / f"cycles_{cycles}.png", caption, engine=True)
        magick(out / f"target_{target}.png", out / f"{frame}.png", "+append", out / f"{frame}_drawing.png")


if __name__ == "__main__":
    folder, executable, *note = sys.argv[sys.argv.index("--") + 1 :]
    proof(Path(folder), Path(executable), note=" ".join(note))
