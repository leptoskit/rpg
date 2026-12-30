"""Compare the stool turn, both fixed cameras and the carver's workspace."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import turn
from place import local_exposure
from place.sheets import compare, label, magick

FILM = json.loads((HERE / "film-cameras.json").read_text())["cameras"]


def stool_views(out, bench, width):
    for key in [*(f"turn_{a:03}" for a in range(0, 360, 60)), "block", "post", "basket", "foliage", "behind", *FILM]:
        source = out / f"engine_{key}_plain.png"
        subprocess.run(
            [
                bench,
                "shot",
                out / "shared",
                "--camera",
                key,
                "--size",
                f"{width}x{width * 9 // 16}",
                "--plain",
                "--out",
                source,
            ],
            env={**os.environ, "RAYON_NUM_THREADS": "4"},
            check=True,
            timeout=240,
        )
    stool_sheets(out, width)
    detail_sheets(out, width)


def detail_sheets(out, width):
    """Use the original drawings for context where no detail drawing exists."""
    for key in ("block", "post", "basket", "foliage", "behind"):
        label(out / f"engine_{key}_plain.png", out / f"engine_{key}.png", f"ENGINE   /   {key.upper()}", width)
    film = []
    for key in FILM:
        frame = out / f"engine_{key}.png"
        time = key.removeprefix("film_v2_").replace("_", ".")
        label(out / f"engine_{key}_plain.png", frame, f"ENGINE   /   FILM 2   /   {time}   /   2810 m", width)
        film.append(frame)
    rows = []
    for name, suffix, first, second in (
        ("bank", "-right", "turn_060", "turn_120"),
        ("workshop", "", "block", "post"),
        ("undergrowth", "-inland", "foliage", "turn_240"),
        ("track", "-inland", "turn_180", "behind"),
    ):
        target = out.parent / "targets" / f"target_01-landing{suffix}.png"
        ref = out / f"target_{name}_context.png"
        label(target, ref, "TARGET   /   " + (suffix[1:] or "LANDING").upper(), width)
        panel = out / f"engine_{name}_context.png"
        magick(ref, out / f"engine_{first}.png", out / f"engine_{second}.png", "+append", panel)
        rows.append(panel)
    magick(*rows, "-append", out / "engine_turn_details.png")
    magick(
        "montage",
        out / "target_workshop_context.png",
        *film,
        "-tile",
        "2x3",
        "-geometry",
        "+1+1",
        "-background",
        "#181815",
        out / "engine_film_sheet.png",
    )


def stool_sheets(out, width):
    frames = []
    pairs = []
    for angle in range(0, 360, 60):
        key = f"turn_{angle:03}"
        source = out / f"engine_{key}_plain.png"
        frame = out / f"engine_{key}.png"
        label(source, frame, f"ENGINE   /   STOOL   /   {angle}°   /   VISIBILITY 2810 m", width)
        frames.append(frame)
        local_exposure.compare(out / f"cycles_{key}_plain.exr", out / "look.json", out)
        cycles = out / f"cycles_{key}_plain_after.png"
        caption = f"CYCLES   /   STOOL   /   {angle}°   /   LOCAL EXPOSURE"
        picture = out / f"cycles_{key}.png"
        if key in turn.TARGETS:
            ref = out.parent / "targets" / f"target_01-landing-{turn.TARGETS[key]}.png"
            compare(out, cycles, f"cycles_{key}", ref, caption)
        else:
            label(cycles, picture, caption, width)
        pair = out / f"engine_{key}_sheet.png"
        magick(picture, "-resize", str(width), frame, "-append", pair)
        pairs.append(pair)
    magick(
        "montage",
        *pairs,
        "-tile",
        "3x2",
        "-geometry",
        "+1+1",
        "-background",
        "#181815",
        out / "engine_turn_comparison.png",
    )
    magick(
        "montage", *frames, "-tile", "2x3", "-geometry", "+1+1", "-background", "#181815", out / "engine_turn_sheet.png"
    )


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
    stool_views(Path(folder), Path(executable), 1664)
    proof(Path(folder), Path(executable), note=" ".join(note))
