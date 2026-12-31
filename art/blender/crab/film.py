"""The crab in the game's renderer, on the Landing's wet silt: from where the game's camera stands, and from a crouch.

Every picture is the engine's, at the size the crab has in a frame of 2560 by 1440: it is drawn through a lens that
sees only the middle of that frame, which gives the same picture as cutting the frame down (42 dB and more, when
it was tried). The hole and the finger are stand-ins. The game moves from one clip to the next by blending, and
this film cuts.
"""

import argparse
import json
import math
import os
import queue
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parent / "quest_things"), str(HERE.parents[1])]
import body
import build
import kit
import motion
import proof
import shore_views
from mathutils import Vector
from place.geometry import Batch
from place.sheets import magick

LANDING = "landing-real/terms-11"
FULL = (2560, 1440)
PANEL = (800, 450)
FOV = 40.16735
# The lens that sees one panel's share of the whole frame.
NARROW = math.degrees(2 * math.atan(math.tan(math.radians(FOV) / 2) * PANEL[1] / FULL[1]))
# How far away each view stands, how high it looks down from in degrees, and how far round to the crab's left.
VIEWS = {"game": (2.7, 22, 0), "crouch": (0.8, 27, -16)}
# The Landing's low sun, turned to come from in front of the crab and to its left.
SUN_FROM = (0.80, -0.60)
MOUTH, DEPTH = 0.027, 0.085
# Where the claws are filmed, and how high he lifts the crab.
STAND, LIFT = 0.06, 0.20
# How many pictures are drawn at once. Each starts the engine twice.
AT_ONCE = 3
NAMES = {
    "idle": "IDLE",
    "walk_left": "WALK LEFT, 0.12 m/s",
    "run_right": "RUN RIGHT, 0.72 m/s",
    "dive_right": "DIVE RIGHT",
    "claws_up": "CLAWS UP",
    "threat": "THREAT",
    "pinch": "PINCH",
    "hang": "HANG",
}


# A moment of each move, for the sheet: the clip, and the first key of it to show.
MOMENTS = (
    ("idle", 64),
    ("walk_left", 12),
    ("run_right", 4),
    ("dive_right", 6),
    ("dive_right", 10),
    ("dive_right", 20),
    ("claws_up", 24),
    ("threat", 20),
    ("pinch", 18),
    ("hang", 30),
)


@dataclass
class Shot:
    clip: str
    key: int
    x: float
    lift: float
    note: str
    # How far his finger still has to come, from 1 to 0, or None when he is not there.
    finger: float | None


def timeline():
    """Every picture of the film, and where the hole has to be for the crab to go down it."""
    shots = []
    x = 0.16

    def play(clip, count, note="", every=2, lift=0.0):
        nonlocal x
        last, loops, speed, _ = motion.CLIPS[clip]
        for k in range(0, count, every):
            key = k % last if loops else min(k, last)
            finger = None
            if motion.finger(clip, key) is not None:
                finger = 0.0
            elif clip == "threat" and k >= 44:
                finger = 1 - motion.ease((k - 44) / 28)
            shots.append(Shot(clip, key, x + speed * k / motion.FPS, lift, note, finger))
        x += speed * count / motion.FPS

    play("idle", 80)
    play("walk_left", 72)
    play("run_right", 40)
    hole = x - motion.HOLE * body.CM
    play("dive_right", 40)
    x += motion.RUN[1] * body.CM
    play("run_right", 10, "HALF SPEED", every=1)
    play("dive_right", 26, "HALF SPEED", every=1)
    x = STAND
    play("claws_up", 24)
    play("threat", 72)
    play("pinch", 36)
    play("hang", 90, lift=LIFT)
    return shots, hole


def lines(low, high, coarse, fine, a, b):
    """Where a sheet is cut: coarsely all over, and finely between `a` and `b`."""
    return np.unique(np.concatenate([np.arange(low, high + coarse / 2, coarse), np.arange(a, b + fine / 2, fine)]))


def ground(landing, hole):
    """The Landing's silt, level where the crab goes, with a hole in it and the sand that came out of the hole."""
    proof.support(landing, True, 0)
    shore_views.silt(landing)
    wet = json.loads((landing / "ground.json").read_text())
    old = bpy.data.objects["proof_support"]
    silt = old.active_material
    bpy.data.objects.remove(old, do_unlink=True)
    x, y = np.meshgrid(
        lines(-4, 4, 0.05, 0.004, hole - 0.10, hole + 0.10), lines(-3, 6, 0.05, 0.004, -0.10, 0.16), indexing="xy"
    )
    # Soft pools and rises a hand wide, as on a bank, but none where the crab has to stand on it.
    z = 0.0030 * np.sin(9 * x + 3 * np.sin(5 * y)) * np.cos(11 * y + 2 * np.sin(4 * x)) - 0.0022
    off = np.hypot(x - np.clip(x, -0.55, 0.65), y)
    z *= kit.smoothstep(0.12, 0.40, off)
    z -= 0.05 * np.clip(y - 0.8, 0, 4)
    r = np.hypot(x - hole, y)
    down = DEPTH * kit.smoothstep(MOUTH, MOUTH - 0.017, r)
    # What it dug out lies behind the hole, in a low fan.
    at = np.stack([x, y, 0 * x], -1).reshape(-1, 3)
    lumps = (1 + 1.6 * kit.fbm(at, 55, 3, 7)).reshape(x.shape)
    fan = 0.009 * np.exp(-(((x - hole - 0.012) / 0.05) ** 2) - ((y - 0.075) / 0.04) ** 2) * np.clip(lumps, 0.2, 2)
    lip = 0.003 * np.exp(-(((r - MOUTH - 0.005) / 0.006) ** 2))
    tint = np.array(wet["wet_colour"]) * (1 - 0.9 * kit.smoothstep(0.003, 0.04, down))[..., None]
    # Dug sand is drier and paler than the mud it lies on.
    tint = tint * (1 + 0.5 * kit.smoothstep(0.001, 0.006, fan))[..., None]
    sheet = Batch()
    sheet.grid(np.stack([x, y, z - down + (fan + lip) * (down < 0.001)], 2), tint, np.stack([x, y], 2) * 0.5)
    sheet.make("proof_support", silt)


def stand_ins(folder):
    """His finger as each clip needs it, lying the way the clip has it, with its tip at the model's origin."""
    for clip in ("pinch", "hang"):
        _, lies = motion.finger(clip, 0)
        finger = build.stand_in()
        finger.rotation_euler = Vector(lies * [1, -1, 1]).to_track_quat("Z", "Y").to_euler()
        for other in bpy.data.objects:
            other.select_set(other == finger)
        bpy.context.view_layer.objects.active = finger
        bpy.ops.object.transform_apply(rotation=True)
        bpy.ops.export_scene.gltf(
            filepath=str(folder / f"stand_in_{clip}.glb"),
            export_format="GLB",
            use_selection=True,
            export_animations=False,
        )
        bpy.data.objects.remove(finger, do_unlink=True)


def game(point):
    """A place in Blender, as the engine has it."""
    x, y, z = point
    return [float(x), float(z), float(-y)]


def scene(base, shot):
    """`look.json` for one picture."""
    last = motion.CLIPS[shot.clip][0]
    crab = np.array([shot.x, 0, shot.lift])
    figures = [
        {
            "model": "../../ghost_crab.glb",
            "at": "proof_support",
            "offset": game(crab),
            # The last key is the end of the clip, and a moment after the end is refused.
            "hold": {"clip": shot.clip, "seconds": min(shot.key, last - 0.01) / motion.FPS},
        }
    ]
    if shot.finger is not None:
        clip = "hang" if shot.clip == "hang" else "pinch"
        tip, lies = motion.finger(clip, shot.key)
        above = (tip - [0, 0, motion.GROUND] + 9.0 * shot.finger * lies) * [1, -1, 1] * body.CM
        figures.append({"model": f"../stand_in_{clip}.glb", "at": "proof_support", "offset": game(crab + above)})
    cameras = {}
    for name, (away, up, round_) in VIEWS.items():
        e, a = math.radians(up), math.radians(round_)
        # What hangs from his finger hangs below it, and a little to its own left.
        aim = np.array([shot.x + 0.2 * shot.lift, 0, 0.025 + max(0.0, shot.lift - 0.065)])
        if name == "game":
            aim = np.array([0.05, 0, 0.025 + 0.5 * shot.lift])
        eye = aim + away * np.array([math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)])
        cameras[name] = {"eye": game(eye), "target": game(aim), "fov_degrees": NARROW}
    return {**base, "figures": figures, "cameras": cameras}


def draw(bench, folder, base, slots, index, shot):
    """Both views of one picture, side by side. Several are drawn at once, each in a folder of its own."""
    slot = slots.get()
    try:
        return drawn(bench, folder, folder / f"slot{slot}", base, index, shot)
    finally:
        slots.put(slot)


def drawn(bench, folder, own, base, index, shot):
    own.mkdir(exist_ok=True)
    (own / "look.json").write_text(json.dumps(scene(base, shot), indent=2) + "\n")
    panels = []
    jobs = []
    for view in VIEWS:
        panels.append(own / f"engine_view_{view}.png")
        size = "{}x{}".format(*PANEL)
        with (own / f"engine_{view}.log").open("w") as log:
            jobs.append(
                subprocess.Popen(
                    [bench, "shot", own, "--camera", view, "--size", size, "--plain", "--out", panels[-1]],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    env={**os.environ, "RAYON_NUM_THREADS": "2"},
                )
            )
    for job in jobs:
        if job.wait(timeout=240):
            raise RuntimeError(f"the engine refused picture {index}: see {own}/engine_*.log")
    path = folder / f"engine_{index:04d}.png"
    title = NAMES[shot.clip]
    notes = [shot.note] if shot.note else []
    if shot.finger is not None:
        notes.append("THE FINGER IS A STAND-IN")
    if shot.clip.startswith("dive"):
        notes.append("THE HOLE IS A STAND-IN")
    note = "   /   ".join(notes)
    words = []
    for i, (away, _, _) in enumerate(VIEWS.values()):
        words += [
            "-annotate",
            f"+{10 + i * PANEL[0]}+10",
            f"  ENGINE   /   {title}   /   {away:g} m, as large as at 1440p  ",
        ]
        if note:
            words += ["-annotate", f"+{10 + i * PANEL[0]}+{PANEL[1] - 30}", f"  {note}  "]
    magick(
        *panels,
        "+append",
        "+repage",
        *("-gravity", "NorthWest", "-font", "DejaVu-Sans", "-pointsize", "14"),
        *("-fill", "#fff6dc", "-undercolor", "#121712de"),
        *words,
        path,
    )
    return path


def contact(folder, out, shots):
    """One moment of each move from the crouch, as the film has it, on one sheet."""
    rows = []
    for pair in zip(MOMENTS[::2], MOMENTS[1::2], strict=True):
        found = []
        for clip, key in pair:
            index = next(i for i, shot in enumerate(shots) if shot.clip == clip and shot.key >= key and not shot.note)
            found += [
                "(",
                folder / f"engine_{index:04d}.png",
                "-crop",
                "{}x{}+{}+0".format(*PANEL, PANEL[0]),
                "+repage",
                ")",
            ]
        rows += ["(", *found, "+append", ")"]
    magick(*rows, "-append", "-quality", "93", out / "engine_crab_moves.jpg")


def levels(bench, folder, base, out):
    """Both levels at four metres, where the game changes from one to the other."""
    panels = []
    for name, (_, most) in build.LEVELS.items():
        config = scene(base, Shot("idle", 0, STAND, 0.0, "", None))
        config["figures"][0]["model"] = f"../../{name}.glb"
        aim = np.array([STAND, 0, 0.025])
        e = math.radians(VIEWS["game"][1])
        eye = aim + 4.0 * np.array([0, -math.cos(e), math.sin(e)])
        config["cameras"] = {"far": {"eye": game(eye), "target": game(aim), "fov_degrees": FOV}}
        own = folder / "slot0"
        own.mkdir(exist_ok=True)
        (own / "look.json").write_text(json.dumps(config, indent=2) + "\n")
        whole = folder / f"engine_whole_{name}.png"
        with (folder / "engine_far.log").open("w") as log:
            subprocess.run(
                [bench, "shot", own, "--camera", "far", "--size", "{}x{}".format(*FULL), "--plain", "--out", whole],
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=120,
                check=True,
            )
        count = json.loads((out / "clips.json").read_text())["levels"][name]["triangles"]
        panels.append(folder / f"engine_far_{name}.png")
        magick(
            *(whole, "-gravity", "center", "-crop", "200x112+0+0", "+repage", "-filter", "point", "-resize", "400%"),
            *("-gravity", "NorthWest", "-font", "DejaVu-Sans", "-pointsize", "14"),
            *("-fill", "#fff6dc", "-undercolor", "#121712de"),
            *(
                "-annotate",
                "+10+10",
                f"  ENGINE   /   {count:,} triangles of {most:,}   /   4 m, cut from 1440p, 4 times as large  ",
            ),
            panels[-1],
        )
    magick(*panels, "+append", out / "engine_crab_levels.png")
    print("FILM", "engine_crab_levels.png", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--bench", type=Path, required=True)
    p.add_argument("--only", type=int, nargs="*", help="draw these pictures alone, and encode nothing")
    p.add_argument("--encode", action="store_true", help="only encode the pictures that are there")
    p.add_argument("--resume", action="store_true", help="leave the pictures that are there, and draw the rest")
    p.add_argument("--levels", action="store_true", help="only draw both levels from four metres")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    out = args.out.resolve()
    landing = args.art.resolve() / LANDING
    folder = out / "film"
    folder.mkdir(parents=True, exist_ok=True)
    shots, hole = timeline()
    if not args.encode:
        if not (args.resume and (folder / "proof.glb").exists()):
            bpy.ops.wm.read_factory_settings(use_empty=True)
            ground(landing, hole)
            # The silt's maps as JPEG: every picture loads them again, and PNG is slow to open.
            bpy.ops.export_scene.gltf(
                filepath=str(folder / "proof.glb"),
                export_format="GLB",
                export_tangents=True,
                export_animations=False,
                export_vertex_color="NAME",
                export_vertex_color_name="tint",
                export_all_vertex_colors=False,
                export_image_format="JPEG",
                export_image_quality=93,
            )
            stand_ins(folder)
            shutil.copyfile(landing / "cycles_sky.exr", folder / "cycles_sky.exr")
        ref = json.loads((landing / "look.json").read_text())
        base = {k: ref[k] for k in ("sky", "sun", "look", "view_transform", "exposure_ev")}
        base.update(model="../proof.glb", local_exposure=False)
        base["sky"]["file"] = "../cycles_sky.exr"
        high = base["sun"]["direction_to_sun"][1]
        flat = math.sqrt(1 - high * high) / math.hypot(*SUN_FROM)
        base["sun"]["direction_to_sun"] = game((SUN_FROM[0] * flat, SUN_FROM[1] * flat, high))
        if args.levels:
            return levels(args.bench, folder, base, out)
        todo = [
            (index, shot)
            for index, shot in enumerate(shots)
            if (args.only is None or index in args.only)
            and not (args.resume and (folder / f"engine_{index:04d}.png").exists())
        ]
        slots = queue.Queue()
        for slot in range(AT_ONCE):
            slots.put(slot)
        with ThreadPoolExecutor(AT_ONCE) as pool:
            jobs = pool.map(lambda job: draw(args.bench, folder, base, slots, *job), todo)
            for done, path in enumerate(jobs):
                if done % 20 == 0:
                    print("FILM", done, "of", len(todo), path.name, flush=True)
    if args.only is not None:
        return
    film = out / "engine_crab_film.mp4"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-threads", "2", "-framerate", "30"]
        + ["-i", folder / "engine_%04d.png", "-frames:v", str(len(shots)), "-an", "-c:v", "libx264", "-threads", "4"]
        + ["-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", film],
        timeout=280,
        check=True,
    )
    contact(folder, out, shots)
    print(f"FILM {film.name} | {len(shots)} pictures at 30 a second | {len(shots) / 30:.1f} s | hole at {hole:.3f} m")


if __name__ == "__main__":
    main()
