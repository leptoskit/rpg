"""Pack the crab and its holes for the game, write the guide that goes with them, and seal the pack.

Each model is written twice: with PNG maps, for Blender and for tools, and with BC7 maps, for the game. The two
hold the same shapes, joints and clips, byte for byte. See README.md.
"""

import argparse
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent), str(HERE.parents[1])]
import body
import build
import burrow
import gpu_textures
import motion
from place import sources

# The share of the picture's height at which the village changes level, and the lens it is seen through.
SHARE, LENS = 0.075, 40.16735
# How far off the far level takes over.
FROM = 4.0


def game(point, scale=body.CM):
    """A place in (left, forward, up) centimetres, as the game has it: metres, with +Y up and the front at +Z."""
    left, forward, up = (round(float(k) * scale, 4) for k in point)
    return [left, up, forward]


def follows(name):
    """What a clip may give way to.

    A `cut` is exact: at the key named, this clip's pose is the first pose of the next, so the game needs no blend.
    Anything under `blend` wants about a tenth of a second.
    """
    kind, _, side = name.rpartition("_")
    other = {"left": "right", "right": "left"}.get(side, "")
    moves = [f"{move}_{way}" for move in ("turn", "walk", "run") for way in ("left", "right")]
    if name == "idle":
        return {"blend": [*moves, "claws_up"]}
    if name == "claws_up":
        return {"cut": [{"to": "threat", "at_key": "last"}], "blend": ["idle"]}
    if name == "threat":
        return {"cut": [{"to": "pinch", "at_key": [0, 36]}], "blend": ["claws_up, played backwards"]}
    if name == "pinch":
        return {"blend": ["hang"], "note": "Move the model so that what it holds stays where it is."}
    if name == "hang":
        return {"blend": ["idle"], "note": "When he puts it down."}
    return {
        "turn": {"blend": ["idle", *(move for move in moves if move != name)]},
        "walk": {"blend": ["idle", "turn_left", "turn_right", f"walk_{other}", f"run_{side}"]},
        "run": {"cut": [{"to": f"dive_{side}", "at_key": 0}], "blend": ["idle", f"walk_{side}", f"run_{other}"]},
        "dive": {"cut": [{"to": f"emerge_{other}", "at_key": "last"}]},
        "emerge": {"cut": [{"to": "idle", "at_key": "last"}], "blend": [m for m in moves if not m.startswith("run")]},
    }[kind]


def guide(out, files):
    """What the game has to know, as data: the levels, the clips, the hole and his finger."""
    built = json.loads((out / "clips.json").read_text())
    size = round(SHARE * 2 * FROM * math.tan(math.radians(LENS) / 2), 2)
    ground = [0, 0, motion.GROUND]
    held = motion.FINGER + motion.NIP * motion.KNUCKLE
    hang_tip, hang_lies = motion.finger("hang", 0)
    return {
        "space": "glTF metres. +Y is up. The crab faces +Z and its left is +X. Its origin is on the ground under it.",
        "files": files,
        "keys_a_second": motion.FPS,
        "detail": {
            "rule": "size / (2 * distance * tan(fov / 2)), against the share of the picture's height",
            "size": size,
            "max_level": 1,
            "far_from_m": FROM,
            "levels": {
                name: {**built["levels"][name], "map_pixels": body.MAPS[level][2]}
                for name, (level, _) in build.LEVELS.items()
            },
        },
        "clips": {name: {**found, "then": follows(name)} for name, found in built["clips"].items()},
        "hole": {
            "stop_short_m": motion.HOLE * body.CM,
            "down_m": 0.09,
            "rule": "Stop the run with the crab's origin this far short of the hole's middle and play `dive_` to that "
            "side. Leave the model there. `emerge_` to the other side brings it back to stand on that spot.",
            "watch_keys": [motion.RISE, motion.WATCH],
            "watch_rule": "In `emerge_` its eyes are over the rim by the first of these keys and it climbs out after "
            "the second. The two are the same pose: play from one to the other again to make it wait.",
            "burrows": json.loads((out / "burrows.json").read_text()),
            "burrow_rule": "Lay a burrow with its origin on level ground. Its floor is 2 mm above its origin, so the "
            "ground under its mouth must not rise above that. Turn it any way about +Y.",
        },
        "finger": {
            "waits_for": "the boy's real hand. `pinch` and `hang` were posed on a plain rod.",
            "pinch": {
                "tip_m": game(motion.FINGER),
                "lies_from_its_tip": game(motion.KNUCKLE, 1),
                "held_m": game(held),
                "held_from_tip_m": motion.NIP * body.CM,
            },
            "hang": {
                "origin": "what it holds",
                "tip_m": game(hang_tip - ground),
                "lies_from_its_tip": game(hang_lies, 1),
            },
        },
    }


def plain_surface(material):
    """A material without the clearness of its colour, which the GPU tool lowers a shade on a cut-out."""
    surface = dict(material.get("pbrMetallicRoughness", {}))
    surface.pop("baseColorFactor", None)
    return {**material, "pbrMetallicRoughness": surface}


def same(plain, packed):
    """Whether two files hold the same shapes, joints and clips, byte for byte, and the second only GPU pictures."""
    first, second = gpu_textures.read(plain), gpu_textures.read(packed)
    for key in ("nodes", "meshes", "skins", "animations", "accessors"):
        if first[0].get(key) != second[0].get(key):
            raise ValueError(f"{packed.name}: its {key} are not those of {plain.name}")
    if [plain_surface(m) for m in first[0]["materials"]] != [plain_surface(m) for m in second[0]["materials"]]:
        raise ValueError(f"{packed.name}: its materials are not those of {plain.name}")
    for accessor in first[0]["accessors"]:
        held = []
        for doc, data in (first, second):
            view = doc["bufferViews"][accessor["bufferView"]]
            held.append(data[view.get("byteOffset", 0) :][: view["byteLength"]])
        if held[0] != held[1]:
            raise ValueError(f"{packed.name}: its data is not that of {plain.name}")
    return all(image["mimeType"] == "image/ktx2" for image in second[0]["images"])


def pack(out, dest):
    if shutil.which("ktx") is None:
        raise RuntimeError("`ktx` from KTX-Software has to be on PATH")
    dest.mkdir(parents=True)
    names = [*build.LEVELS, *(spec.name + far for spec in burrow.BURROWS for far in ("", "_far"))]
    files = {}
    for name in names:
        plain, packed = dest / f"{name}.glb", dest / f"{name}.bc7.glb"
        shutil.copyfile(out / plain.name, plain)
        subprocess.run(
            [bpy.app.binary_path, "-b", "--factory-startup", "-t", "4", "--python-exit-code", "1"]
            + ["-P", str(HERE.parents[1] / "gpu_textures.py"), "--", str(plain), str(packed)],
            check=True,
            timeout=600,
            stdout=subprocess.DEVNULL,
        )
        if not same(plain, packed):
            raise ValueError(f"{packed.name} still holds a picture that is not for the GPU")
        files[name] = {"tools": plain.name, "game": packed.name, "game_bytes": packed.stat().st_size}
        print("PACK", packed.name, packed.stat().st_size, flush=True)
    (dest / "crab.json").write_text(json.dumps(guide(out, files), indent=2) + "\n")
    print(
        "PACK", dest.name, sum(f.stat().st_size for f in dest.iterdir()), "bytes in", len(list(dest.iterdir())), "files"
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("art", type=Path)
    p.add_argument("out", type=Path, help="where build.py and burrow.py wrote")
    p.add_argument("--bench", type=Path)
    p.add_argument("--pack", type=Path, required=True, help="the pack's folder: a new one, unless it is being sealed")
    p.add_argument("--seal", action="store_true", help="write the checksums. Nothing changes after that.")
    args = p.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    dest = args.pack.resolve()
    if args.seal:
        if (dest / "locked.sha256").exists():
            raise FileExistsError("The pack is sealed already")
        return sources.seal(dest, sorted(dest.iterdir()), shared=False, web=False)
    pack(args.out.resolve(), dest)


if __name__ == "__main__":
    main()
