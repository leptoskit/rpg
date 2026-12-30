"""Use the current look bench for the same 30 cm fixtures and label all three sources."""

import json
import math
import os
import subprocess

from place.sheets import label, magick

CROPS = {
    "clod": "735x455+2+45",
    "shy": "735x455+2+45",
    "meal": "791x455+743+45",
    "open": "499x515+1+504",
    "last": "499x515+1+504",
    "root": "510x515+503+504",
    "scrape": "510x515+503+504",
    "boat": "516x515+1019+504",
    "goat": "516x515+1019+504",
}


def capture(folder, bench, width, camera="detail"):
    out = folder / f"engine_{camera}.png"
    subprocess.run(
        [
            bench,
            "shot",
            folder,
            "--camera",
            camera,
            "--size",
            f"{width}x{round(width * 9 / 16)}",
            "--plain",
            "--out",
            out,
        ],
        check=True,
        timeout=160,
        env={**os.environ, "RAYON_NUM_THREADS": "4"},
    )


def distance_sheet(base, target, bench):
    """Pair an unscaled 1440p crop with the 30 cm detail and its drawing."""
    rows = []
    for name, subject, scale in (
        ("last", "LAST PIECE", 0.92),
        ("clod", "CLOD", 0.53),
        ("scrape", "TOE SCRAPE", 0.84),
        ("boat", "LEAF BOAT", 0.56),
        ("meal", "PARCEL", 0.78),
        ("shy", "SHY LEAF", 0.96),
    ):
        folder = base / (name + "_free")
        path = folder / "look.json"
        config = json.loads(path.read_text())
        shot = config["cameras"]["detail"]
        centre = shot["target"]
        # Preserve the direction to each prop and back the lens out to the chase distance.
        length = math.dist(shot["eye"], centre)
        eye = [c + (e - c) * 2.7 / length for c, e in zip(centre, shot["eye"], strict=True)]
        config["cameras"]["orbit"] = {"eye": eye, "target": centre, "fov_degrees": 40.16735}
        path.write_text(json.dumps(config, indent=2) + "\n")
        capture(folder, bench, 2560, "orbit")
        light = "Q1 AFTERNOON" if name in ("clod", "boat", "shy") else "Q2 GOLDEN HOUR"
        columns = []
        for key, caption, source, options in [
            ("target", f"TARGET   /   {subject}", target, ["-crop", CROPS[name], "+repage", "-resize", "720x400"]),
            ("orbit", "ENGINE   /   2.7 m   /   1440p crop", folder / "engine_orbit.png", []),
            (
                "close",
                f"ENGINE   /   30 cm   /   {light}",
                folder / "engine_detail.png",
                ["-resize", f"{scale * 100}%"],
            ),
        ]:
            image = folder / f"{key}_panel.png"
            magick(source, *options, "-background", "#142017", "-gravity", "center", "-extent", "720x440", image)
            label(image, image, caption, 720)
            columns.append(image)
        row = folder / "engine_distance.png"
        magick(*columns, "+append", row)
        rows.append(row)
    magick(*rows[:3], "-append", base / "engine_distance.png")
    magick(*rows[3:], "-append", base / "engine_carried.png")


def sheets(root, target, width=960):
    rows = []
    for name, holder in [
        ("shy", "free"),
        ("shy", "boy"),
        ("meal", "free"),
        ("meal", "boy"),
        ("open", "free"),
        ("meal", "mum"),
        ("meal", "dad"),
        ("last", "free"),
        ("root", "free"),
        ("scrape", "free"),
        ("boat", "free"),
        ("goat", "free"),
        ("clod", "free"),
    ]:
        folder = root / f"{name}_{holder}"
        lighting = "Q1   /   AFTERNOON" if name in ("shy", "boat", "goat", "clod") else "Q2   /   GOLDEN HOUR"
        ref = folder / "target_crop.png"
        magick(
            target,
            "-crop",
            CROPS[name],
            "+repage",
            "-resize",
            f"{width}x{round(width * 9 / 16)}",
            "-background",
            "#172016",
            "-gravity",
            "center",
            "-extent",
            f"{width}x{round(width * 9 / 16)}",
            ref,
        )
        caption = "30 cm" if holder == "free" else f"{holder.upper()}   /   30 cm"
        caption = {
            "clod": "SOIL AND ROOTS   /   30 cm",
            "root": "PATH SIDE",
            "scrape": "TOE SCRAPE",
            "goat": "JAW SOCKET",
            "last": "LAST PIECE",
            "open": "OPEN",
            "boat": "WHOLE",
        }.get(name, caption)
        columns = []
        for source, file in [
            ("target", ref),
            ("cycles", folder / "cycles_detail.png"),
            ("engine", folder / "engine_detail.png"),
        ]:
            dest = folder / f"{source}_label.png"
            label(file, dest, f"{source.upper()}    /    {lighting}    /    {caption}", width)
            columns.append(dest)
        row = root / f"engine_{name}_{holder}.png"
        magick(*columns, "+append", row)
        rows.append(row)
    for key, group in [
        ("pair", rows[:4]),
        ("hands", rows[4:8]),
        ("path", rows[8:12]),
        ("detail", [rows[7], rows[12], rows[9]]),
    ]:
        if not group:
            continue
        path = root / f"engine_{key}.png"
        magick(*group, "-append", path)
        magick(path, "-resize", "1536", "-quality", "94", path.with_suffix(".jpg"))
