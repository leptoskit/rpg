"""Build the shared clips: `python art/motion/build.py child [name ...]`.

`clips.toml` says which stretch of which take becomes which clip.
"""

import argparse
import json
import tomllib
from pathlib import Path

import numpy as np
from bvh import Take
from feet import contacts, flat_turn, floors, legs, plant, runs
from glb import RATE, dress, write
from measure import clip as measured
from measure import gaps
from retarget import (
    Source,
    Standing,
    arms,
    assemble,
    curl,
    cycle,
    stretch,
    trunk,
)
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.spatial.transform import Rotation
from skeleton import SIDES, Body, open_glb

HERE = Path(__file__).parent
FINE = 4  # frames worked on for every one that is stored


def tiled(one, travel, times=3):
    """A loop laid end to end."""
    at = np.concatenate([one.at + [0, 0, travel * k] for k in range(times)])
    ahead = np.arange(len(at)) / len(one.at) * travel
    at[:, :, 2] += (ahead - np.repeat(np.arange(times) * travel, len(one.at)))[:, None]
    turn = np.concatenate([one.turn] * times)
    return Source(one.names, at, turn, one.step)


class Performer:
    """One person of a source: their proportions and how they stand."""

    def __init__(self, spec, raw):
        self.spec = spec
        take = Take(raw / spec["stand"])
        still = Source.of(take)
        self.standing = Standing(still, *spec["still"])
        if "hang" in spec:
            # They only stand with their arms up. Take the trunk from their walk.
            hang = Standing(Source.of(Take(raw / spec["hang"])), *spec["hung"])
            self.standing.turn, self.standing.collar = hang.turn, hang.collar
        length = lambda a, b: np.linalg.norm(take[a] - take[b], axis=1).mean()
        self.leg = length("LeftUpLeg", "LeftLeg") + length("LeftLeg", "LeftFoot")


def swing_out(body, turns, at_least, loop, bend):
    """Lift the arms away from the body and its cloth just as far as they need."""
    for _ in range(14):
        turn = assemble(body, turns)
        curl(body, turn, bend)
        hips = np.repeat(body.at("pelvis")[None], len(turn), 0)
        world, at = body.world(body.local(turn), hips)
        gap = gaps(body, world, at)
        short = np.maximum(at_least - gap, 0)
        if short.max() < 0.0005:
            break
        for k, s in enumerate(SIDES):
            if short[:, k].max() == 0:
                continue
            # About half an arm from the shoulder to where they touch.
            reach = (
                np.linalg.norm(body.at("hand_" + s) - body.at("upperarm_" + s)) * 0.8
            )
            angle = short[:, k] / reach
            wide = 2.0
            many = (
                np.r_[angle, angle, angle]
                if loop
                else np.pad(angle, len(angle), "edge")
            )
            angle = gaussian_filter1d(maximum_filter1d(many, 5), wide)[
                len(angle) : 2 * len(angle)
            ]
            chest = turns["spine_03"] @ body.rot("spine_03").T
            axis = chest @ np.array([0, 0, 1.0 if s == "l" else -1.0])
            lift = Rotation.from_rotvec(axis * angle[:, None]).as_matrix()
            for bone in ("upperarm", "lowerarm", "hand"):
                turns[f"{bone}_{s}"] = lift @ turns[f"{bone}_{s}"]
    return turns


def build(spec, body, people, raw):
    who = people[spec["who"]]
    leg = sum(
        np.linalg.norm(body.at(a) - body.at(b))
        for a, b in (("thigh_l", "calf_l"), ("calf_l", "foot_l"))
    )
    scale = leg / who.leg
    whole = Source.of(Take(raw / spec["take"]))
    start, end = spec["start"], spec["end"]
    loop = spec.get("loop", False)
    stored = round((end - start) * RATE)
    if loop:
        one, travel = cycle(whole, start, end, stored * FINE, spec.get("settle", 0.5))
        piece = tiled(one, travel)
        first, last = stored * FINE, 2 * stored * FINE
    else:
        piece = stretch(whole, start, end, stored * FINE + 1, spec.get("heading"))
        first, last = 0, stored * FINE

    feet = {}
    for s in SIDES:
        floor = floors(whole, s, who.leg)
        down = contacts(piece, s, who.leg, floor)
        flats = flat_turn(whole, s, "Foot"), flat_turn(whole, s, "ToeBase")
        feet[s] = plant(piece, body, s, scale, flats, down, who.standing.ankle)
    if spec.get("debug"):
        for s in SIDES:
            f, src = feet[s], piece[{"l": "LeftFoot", "r": "RightFoot"}[s]] * scale
            hip = piece[{"l": "LeftUpLeg", "r": "RightUpLeg"}[s]] * scale
            hip[:, 1] += body.at("thigh_l")[1] - who.standing.hip * scale
            i = slice(first, last, 6)
            d = np.linalg.norm(hip - f["ankle"], axis=1) / leg
            d0 = (
                np.linalg.norm(
                    piece[{"l": "LeftUpLeg", "r": "RightUpLeg"}[s]] - src / scale,
                    axis=1,
                )
                / who.leg
            )
            np.set_printoptions(linewidth=220, precision=3, suppress=True)
            print(
                s,
                "heel",
                f["heel_on"][i].astype(int),
                "\n  ball",
                f["ball_on"][i].astype(int),
            )
            print(
                "  reach ",
                d[i],
                "\n  source",
                d0[i],
                "\n  y",
                f["ankle"][i, 1],
                "\n sy",
                src[i, 1],
                "\n  dz",
                (f["ankle"] - src)[i, 2] * 1000,
            )
    turns = trunk(piece, body, who.standing, spec.get("posture", 1.0))
    turns |= arms(piece, body)
    for s in SIDES:
        # Marker suits and wide shoulders hold a performer's arms out.
        near = np.radians(spec.get("arms_in", who.spec.get("arms_in", 0.0)))
        chest = turns["spine_03"] @ body.rot("spine_03").T
        axis = chest @ np.array([0, 0, -near if s == "l" else near])
        inward = Rotation.from_rotvec(axis).as_matrix()
        for bone in ("upperarm", "lowerarm", "hand"):
            turns[f"{bone}_{s}"] = inward @ turns[f"{bone}_{s}"]
    middle = (piece["LeftUpLeg"] + piece["RightUpLeg"]) / 2 * scale
    mid = (body.at("thigh_l") + body.at("thigh_r")) / 2
    middle[:, 1] += mid[1] - who.standing.hip * scale - spec.get("sink", 0.0)
    limbs, hips, drop = legs(piece, body, turns["pelvis"], middle, feet)
    turns |= limbs

    keep = slice(first, last + 1, FINE)
    turns = {k: v[keep] for k, v in turns.items()}
    bend = spec.get("curl", 0.36)
    turns = swing_out(body, turns, spec.get("clear", 0.003), loop, bend)
    turn = assemble(body, turns)
    curl(body, turn, bend)
    local = body.local(turn)
    hips = hips[keep].copy()
    if loop:
        local[-1] = local[0]
    hips[:, [0, 2]] -= [hips[:, 0].mean(), hips[0, 2]] if loop else hips[0, [0, 2]]

    step = (end - start) / stored
    labels = []
    for s in SIDES:
        for part in ("heel", "ball"):
            for a, b in runs(feet[s][part + "_on"]):
                a, b = max(a, first), min(b, last)
                if b - a >= FINE:
                    labels.append(
                        {
                            "name": f"{part}_{s}",
                            "start": round((a - first) / FINE * step, 4),
                            "end": round((b - first) / FINE * step, 4),
                        }
                    )
    labels += spec.get("labels", [])
    labels.sort(key=lambda label: label["start"])
    print(
        f"{spec['name']}: scale {scale:.3f}, hips lowered up to {drop[first:last].max() * 1000:.1f} mm"
    )
    return {
        "name": spec["name"],
        "local": local,
        "hips": hips,
        "step": step,
        "labels": labels,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("set")
    parser.add_argument("names", nargs="*")
    parser.add_argument("--art", type=Path, default=Path("out/art/people"))
    parser.add_argument("--out", type=Path, default=Path("out/motion"))
    parser.add_argument("--spec", type=Path, default=HERE / "clips.toml")
    args = parser.parse_args()
    plan = tomllib.loads(args.spec.read_text())
    group = plan["set"][args.set]
    body = Body(args.art / group["body"])
    raw = args.out / "raw"
    specs = [
        c
        for c in plan["clip"]
        if c["set"] == args.set and (not args.names or c["name"] in args.names)
    ]
    people = {c["who"]: None for c in specs}
    people = {k: Performer(plan["who"][k], raw) for k in people}
    clips = [build(c, body, people, raw) for c in specs]
    credits = "; ".join(sorted({plan["who"][c["who"]]["credit"] for c in specs}))
    path = args.out / f"{args.set}.glb"
    sizes = write(path, body, clips, credits)
    dress(args.out / f"{args.set}_dressed.glb", body, clips)
    doc, data = open_glb(path)
    report = {}
    for c in specs:
        m = measured(doc, data, c["name"], body, c.get("loop", False))
        m["bytes"] = sizes[c["name"]]
        report[c["name"]] = {k: round(float(v), 3) for k, v in m.items()}
        print(c["name"], json.dumps(report[c["name"]]))
    path.with_suffix(".json").write_text(json.dumps(report, indent=1) + "\n")
    print(path, path.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
