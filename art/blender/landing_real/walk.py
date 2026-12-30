"""Inspect the Landing from the boy's shoulder, including the opening frame."""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import gpu_textures
import track
from place.sheets import magick

FIRST = {
    "eye": [-5.095566, 1.1395717, -21.009926],
    "target": [-5.8278923, 0.8598003, -17.0875],
    "fov_degrees": 40.16735,
}
SPOTS = [
    ("log", -5.0000777, 18.25217),
    ("shelter", -1.83, 7.6),
    ("net", -1.91, 8.65),
    ("water", 1.23, 9.14),
    ("mooring", -0.44, 23.34),
    ("approach", -1.64, -3.0),
    ("bend", float(track.trail(-21)), -21),
    ("spring", float(track.trail(-29)), -29),
]


def grade(source):
    """Intersect the uncompressed model triangles, including the removable yard."""
    doc, b = gpu_textures.read(source / "landing_lod0.glb")

    def array(i, n):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        kind = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
        return np.frombuffer(b, kind, n * a["count"], v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, n)

    tiles = []
    for node in doc["nodes"]:
        if not node.get("name", "").startswith(("clay beyond ", "landing_ground")):
            continue
        prim = doc["meshes"][node["mesh"]]["primitives"][0]
        xyz = array(prim["attributes"]["POSITION"], 3)
        points = xyz[:, [0, 2, 1]] * [1, -1, 1]
        faces = array(prim["indices"], 1).reshape(-1, 3)
        tiles.append((points.min(0), points.max(0), points[faces]))

    def height(x, y):
        for lo, hi, faces in tiles:
            if not (lo[0] <= x <= hi[0] and lo[1] <= y <= hi[1]):
                continue
            a, b, c = faces.transpose(1, 0, 2)
            ux, uy, _ = (b - a).T
            vx, vy, _ = (c - a).T
            dx, dy = x - a[:, 0], y - a[:, 1]
            det = ux * vy - uy * vx
            det[abs(det) < 1e-10] = np.nan
            u, v = (dx * vy - dy * vx) / det, (ux * dy - uy * dx) / det
            ok = np.nonzero((u >= -1e-6) & (v >= -1e-6) & (u + v <= 1.000001))[0]
            if len(ok):
                i = ok[0]
                return a[i, 2] * (1 - u[i] - v[i]) + b[i, 2] * u[i] + c[i, 2] * v[i]
        raise ValueError(f"Outside the bank: {x}, {y}")

    return height


def cameras(source):
    return orbit(grade(source))


def orbit(height):
    """Fixed shoulder orbit with ground clearance. Solid prop collision belongs in game."""
    result = {}
    for i, (name, x, y) in enumerate(SPOTS):
        z = height(x, y)
        for j in range(6):
            angle = math.radians(60 * j) + (
                math.atan2(FIRST["target"][0] - FIRST["eye"][0], FIRST["eye"][2] - FIRST["target"][2]) if i == 0 else 0
            )
            forward = np.array([math.sin(angle), 0, -math.cos(angle)])
            side = np.array([math.cos(angle), 0, math.sin(angle)])
            eye = np.array([x, z + 1.15, -y]) + side * 0.60 - forward * 2.7 * math.cos(0.07)
            eye[1] = max(eye[1], height(eye[0], -eye[2]) + 0.22)
            target = eye + forward * math.cos(0.07) - [0, math.sin(0.07), 0]
            key = f"{i * 6 + j + 1:02d}_{name}_{60 * j:03d}"
            result[key] = (
                FIRST
                if i == j == 0
                else {"eye": eye.tolist(), "target": target.tolist(), "fov_degrees": FIRST["fov_degrees"]}
            )
    return result


def prepare(source, folder, views):
    folder.mkdir(parents=True)
    base = source.resolve() / "shared"
    for f in base.iterdir():
        if f.name != "look.json":
            shutil.copyfile(f, folder / f.name)
    look = json.loads((base / "look.json").read_text())
    look["cameras"] = views
    look["local_exposure"] = False
    (folder / "look.json").write_text(json.dumps(look, indent=2) + "\n")


def details(views):
    """Check both sides of the mango, both turns on the bank and the goat sight line."""
    selected = {k: views[k] for k in ("01_log_000", "03_log_120", "40_bend_180", "41_bend_240", "47_spring_240")}
    # Captured in play at tick 256, looking up from below the roof.
    selected["49_roof_256"] = {
        "eye": [4.219534, 1.4140842, 20.276928],
        "target": [4.2130823, 1.8363808, 21.183363],
        "fov_degrees": FIRST["fov_degrees"],
    }
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("bench", type=Path)
    parser.add_argument("--details", action="store_true", help="Inspect the log, rising bank and roof at 720p")
    args = parser.parse_args()
    folder = args.folder
    views = cameras(args.source)
    if args.details:
        views = details(views)
    prepare(args.source, folder, views)
    size, layout, name = (
        ("1280x720", "2x3", "engine_changes.png") if args.details else ("576x324", "6x8", "engine_walk.png")
    )
    subprocess.run(
        [args.bench, "sheet", folder, "--size", size, "--out", folder],
        timeout=1800,
        check=True,
        env={**os.environ, "RAYON_NUM_THREADS": "4"},
    )
    shots = [folder / f"engine_{key}.png" for key in views]
    magick("montage", *shots, "-tile", layout, "-geometry", "+3+3", "-background", "#111a18", folder / name)


if __name__ == "__main__":
    main()
