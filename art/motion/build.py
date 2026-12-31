"""Build the shared clips: `python art/motion/build.py child [name ...]`.

`clips.toml` says which stretch of which take becomes which clip.
"""

import argparse
import json
import tomllib
from functools import partial
from pathlib import Path

import numpy as np
from feet import contacts, flat_turn, floors, hinges, legs, levelled, plant, runs
from glb import RATE, dress, write
from hands import grips, held, loosened, stoop, touch
from kneel import Kneeling, bowed, lingering, over, tip_over
from layers import borne, laid, layer, tight
from loads import Load, crowned, poised, steady
from measure import RODS, gaps
from measure import clip as measured
from resting import EASE, Pose, armed, fidget, rested
from retarget import (
    LONG,
    Source,
    Standing,
    about_y,
    again,
    arms,
    assemble,
    breathe,
    curl,
    cycle,
    glance,
    level,
    look,
    mirrored,
    rest_hands,
    shortened,
    straighten,
    stretch,
    trunk,
    turned_to,
    yaw,
)
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.spatial.transform import Rotation
from sitting import closed, leaned, matched, sat, seated
from skeleton import SIDES, Body, open_glb, smooth
from sources import opened
from stances import struck, trodden
from things import Fruit, Spear, aimed
from turning import carried_over, followed, heading, stepped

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
        self.raw = raw
        take = self.take(spec["stand"])
        length = lambda a, b: np.linalg.norm(take[a] - take[b], axis=1).mean()
        self.leg = length("LeftUpLeg", "LeftLeg") + length("LeftLeg", "LeftFoot")
        self.standing = Standing(self.level(take), *spec["still"])
        if "hang" in spec:
            # They only stand with their arms up. Take the trunk from their walk.
            hang = Standing(self.take(spec["hang"]), *spec["hung"])
            # Which way they happened to look on that walk is not their posture.
            self.standing.turn = {
                k: about_y(np.array(-yaw(v))) @ v for k, v in hang.turn.items()
            }
            self.standing.collar = hang.collar
        if "collar" in spec:
            # Their rig has its joint in another place than the end of the collarbone.
            self.standing.drop = np.radians(-spec["collar"])

    def take(self, path):
        return opened(self.spec, path, self.raw)

    def level(self, take):
        """The floor under force plates is level already, and one spot shows no slope."""
        flat = "markers" in self.spec or "size" in self.spec or "flat" in self.spec
        return take if flat else levelled(take, self.leg)


def swing_out(body, turns, at_least, loop, bend, resting, tries=14):
    """Lift the arms away from the body and its cloth just as far as they need."""
    for _ in range(tries):
        turn = assemble(body, turns)
        curl(body, turn, bend)
        hips = np.repeat(body.at("pelvis")[None], len(turn), 0)
        world, at = body.world(body.local(turn), hips)
        gap = gaps(body, world, at, resting)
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


def lasting(source, frames, front):
    """`frames` more of the first or the last pose."""
    pad = lambda v: np.concatenate(
        [np.repeat(v[:1], frames, 0), v] if front else [v, np.repeat(v[-1:], frames, 0)]
    )
    return Source(source.names, pad(source.at), pad(source.turn), source.step)


def last_pose(spec, people):
    """The pose a clip ends in, for the clips that go on from there."""
    who = people[spec["who"]]
    frames = round((spec["end"] - spec["start"]) * RATE) * FINE
    whole = who.level(who.take(spec["take"]))
    piece = stretch(whole, spec["start"], spec["end"], frames, 0, "face")
    if "lean" in spec:
        return seated(piece, frames, who.standing)
    return Source(piece.names, piece.at[-1:], piece.turn[-1:], piece.step)


def performed(spec, people, whole):
    """The captured piece a clip is made of, with its first and last frame and what a second holds."""
    start, end = spec["start"], spec["end"]
    stored = round((end - start) * RATE)
    frames = stored * FINE
    if spec.get("loop") and "rest" not in spec:
        settle = spec.get("settle", 0.5)
        if "over" in spec:
            # The upper body of someone who stands, on hips that sit.
            pose = last_pose(spec["base"], people)
            other = people[spec["over"]]
            one = again(other.take(spec["take"]), start, end, frames, settle)
            return tiled(sat(pose, one), 0.0), frames, 2 * frames
        one, travel = cycle(
            whole, start, end, frames, settle, spec.get("settle_upper", 0.5)
        )
        return tiled(one, travel), frames, 2 * frames
    pad = round(0.5 * RATE) * FINE
    first, last = pad, pad + frames
    piece = stretch(
        whole,
        start,
        end,
        frames,
        pad,
        spec.get("ahead", "mean" if "rest" in spec else "face"),
    )
    if "turn" in spec:
        piece = turned_to(piece, first, last, spec["turn"])
    more = round(spec.get("lean", 0.0) * RATE) * FINE
    if more:
        pose = last_pose(spec["base"], people)
        ends = spec["base"] is spec
        kept = slice(0, last + 1) if ends else slice(first, None)
        piece = Source(piece.names, piece.at[kept], piece.turn[kept], piece.step)
        if not ends:
            piece = matched(piece, 0, pose)
        piece = lasting(leaned(piece, pose, more, ends), pad, not ends)
        last += more
    return piece, first, last


def build(spec, body, people, group, poses=None):
    """One clip. `poses` has the last one of each clip that this one starts or ends in."""
    poses = poses or {}
    named = spec.get("rest") or spec.get("leaves") or spec.get("joins")
    pose = poses.get(named)
    rest = pose if "rest" in spec else None
    who = people[spec["who"]]
    leg = sum(
        np.linalg.norm(body.at(a) - body.at(b))
        for a, b in (("thigh_l", "calf_l"), ("calf_l", "foot_l"))
    )
    scale = leg / who.leg
    # Who sits still has the feet of the one who sat down.
    base = spec["base"] if "over" in spec else spec
    whole = who.level(who.take(base["take"]))
    if spec.get("mirror"):
        whole = mirrored(whole)
    if "pace" in spec:
        # A smaller turn takes less time than the one recorded.
        whole = Source(whole.names, whole.at, whole.turn, whole.step * spec["pace"])
        spec = {**spec, **{k: spec[k] * spec["pace"] for k in ("start", "end")}}
    if "lingers" in spec:
        # A held touch lasts longer than the one recorded.
        whole = lingering(whole, spec["lingers"])
        spec = {**spec, "end": spec["end"] + spec["lingers"]["more"]}
    loop = spec.get("loop", False)
    piece, first, last = performed(spec, people, whole)
    treads = piece  # when a foot is down shows best before anything is changed
    if "stride" in spec:
        flats = {
            LONG[s] + part: flat_turn(whole, s, part)
            for s in SIDES
            for part in ("Foot", "ToeBase")
        }
        piece = shortened(piece, spec["stride"], spec.get("heels", 1.0), flats)
    if "closed" in spec:
        # Cloth round both legs holds them together.
        piece = closed(piece, spec["closed"]["feet"])
    stored = (last - first) // FINE
    step = piece.step * FINE

    feet, stay = {}, spec.get("stay", {"l": 0.0, "r": 0.0})
    for s in SIDES:
        floor = floors(whole, s, who.leg)
        slack = spec.get("slack", who.spec.get("slack", 1.0))
        quick = spec.get("quick", 1.0)
        down = contacts(treads, s, who.leg, floor, slack, quick)
        if "over" in spec or spec.get("planted"):
            down = [np.ones(len(piece.at), bool) for _ in down]
        if spec.get("flat"):
            # A stiff grown-up squats on their toes. A child keeps the heels down.
            down[0] |= down[1]
        flats = flat_turn(whole, s, "Foot"), flat_turn(whole, s, "ToeBase")
        feet[s] = plant(piece, body, s, scale, flats, down, who.standing.ankle, stay[s])
    turns = trunk(piece, body, who.standing, spec.get("posture", 1.0))
    turns |= arms(piece, body)
    if loop and "over" not in spec and rest is None:
        straighten(body, turns, slice(first, last))
    if "look" in spec:
        look(body, turns, spec["look"], slice(first, last))
    if "level" in spec:
        level(body, turns, spec["level"])
    clock = (np.arange(len(piece.at)) - first) * piece.step
    for s in SIDES:
        # Marker suits and wide shoulders hold a performer's arms out.
        near = spec.get("arms_in", who.spec.get("arms_in", 0.0))
        upper, lower = np.radians(np.broadcast_to(near, 2))
        chest = turns["spine_03"] @ body.rot("spine_03").T
        axis = chest @ np.array([0, 0, -1.0 if s == "l" else 1.0])
        for bone, angle in (("upperarm", upper), ("lowerarm", lower), ("hand", lower)):
            inward = Rotation.from_rotvec(axis * angle).as_matrix()
            turns[f"{bone}_{s}"] = inward @ turns[f"{bone}_{s}"]
    turns = rest_hands(body, turns, {s: spec.get("free", 1.0) for s in SIDES})
    middle = (piece["LeftUpLeg"] + piece["RightUpLeg"]) / 2 * scale
    mid = (body.at("thigh_l") + body.at("thigh_r")) / 2
    middle[:, 1] += mid[1] - who.standing.hip * scale - spec.get("sink", 0.0)
    for hold in spec.get("hold", []):
        if "stoop" in hold:
            middle[:, 1] -= hold["sink"] * stoop(body, turns, hold, clock)
    if "lean" in spec.get("base", {}):
        # Come down to the seat of this world, not to that of the room.
        seated = last_pose(spec["base"], people)
        low = (seated["LeftUpLeg"] + seated["RightUpLeg"])[0, 1] / 2
        now = (piece["LeftUpLeg"] + piece["RightUpLeg"])[:, 1] / 2
        down = np.clip((who.standing.hip - now) / (who.standing.hip - low), 0, 1)
        flesh = RODS[0][2] * body.at("pelvis")[1]
        there = mid[1] - (who.standing.hip - low) * scale
        middle[:, 1] += (group["seat"] + flesh - there) * down
    knees = hinges(piece)
    if "closed" in spec:
        apart = np.radians(spec["closed"]["knees"])
        for s in SIDES:
            knees[s] = knees[s] @ about_y(np.array(apart if s == "l" else -apart)).T
    if "steps" in spec:
        angle, seconds = np.radians(spec["angle"]), stored * step
        way, round_ = heading(body, turns, first, last, piece.step)
        share = spec.get("share", 0.6)
        followed(rest, body, turns, way, round_, angle, share, clock, seconds)
        weight = stepped(
            rest, body, feet, knees, spec["steps"], angle, angle * round_, clock
        )
        face = about_y(angle * round_)
        middle = carried_over(rest, feet, weight, face, spec.get("over_foot", 0.5))
    elif spec.get("kneel", {}).get("way") in ("down", "up"):
        plan, seconds = spec["kneel"], stored * step
        ends = (poses[plan[k]] for k in ("start", "end"))
        over(body, turns, clock, seconds, plan, *ends)
    elif rest:
        seconds = stored * step
        middle = rested(
            rest,
            body,
            turns,
            middle,
            feet,
            knees,
            clock,
            seconds,
            spec.get("own", False),
            spec.get("much", 1.0),
        )
    elif "between" in spec:
        ease, (come, go) = spec.get("ease", EASE), spec["between"]
        ends = [(come, (True, True))]
        if come != go:
            ends = [(come, (True, False)), (go, (False, True))]
            ends = [(name, both) for name, both in ends if name]
        for name, both in ends:
            still = poses[name]
            middle = rested(
                still,
                body,
                turns,
                middle,
                feet,
                knees,
                clock,
                stored * step,
                True,
                ease=ease,
                tread=partial(trodden, still, body, first=first, last=last, ends=both),
                ends=both,
            )
    for sight in spec.get("glance", []):
        rise, fall = (sight.get(k, 0.4) for k in ("into", "off"))
        share = smooth((clock - (sight["start"] - rise)) / rise)
        share *= smooth((sight["end"] + fall - clock) / fall)
        glance(body, turns, share, sight.get("yaw", 0.0), sight.get("pitch", 0.0))
    if "struck" in spec:
        middle = struck(body, turns, middle, spec["struck"], clock)
    if "steady" in spec:
        steady(body, turns, spec["steady"])
    if any(key["on"] == "head" for key in spec.get("load", {}).get("keys", [])):
        crowned(body, turns, spec["load"]["keys"], clock)
    if "poise" in spec:
        middle = poised(body, turns, middle, spec["poise"], slice(first, last))
    if "breaths" in spec:
        breathe(body, turns, clock, stored * step / spec["breaths"])
    fidget(feet, spec.get("fidget", []), clock)
    downs = []
    if "kneel" in spec:
        plan, hip = spec["kneel"], turns["pelvis"]
        kneeling = Kneeling(body, poses[group["kneel"]["stand"]], group["kneel"])
        if plan["way"] == "stay":
            # Hips recorded on straight legs move more than those that sit on the heels.
            middle = rest.middle + (middle - rest.middle) * plan.get("sway", 0.0)
            low = bowed(clock, plan["bow"]) if "bow" in plan else 0.0 * clock
            tip_over(turns, low * plan.get("tip", 0.0))
            middle = middle + low[:, None] * [0, plan.get("rise", 0.0), 0]
            hip = turns["pelvis"]
            hip, middle, feet, knees = kneeling.stay(hip, middle, rest)
            downs = [(s, 0.0, stored * step) for s in SIDES]
        else:
            up = plan["way"] == "up"
            ticks = stored * step - clock if up else clock
            hip, middle, feet, knees, lands = kneeling.down(ticks, hip, plan)
            for s in SIDES:
                span = (0.0, lands[s]) if up else (lands[s], stored * step)
                downs.append((s, *span))
        turns["pelvis"] = hip
    ride = not rest and "kneel" not in spec and "between" not in spec
    limbs, hips, drop = legs(
        piece.step, body, turns["pelvis"], middle, feet, knees, ride=ride
    )
    turns |= limbs

    keep = slice(first, last + 1, FINE)
    turns = {k: v[keep] for k, v in turns.items()}
    times = np.arange(stored + 1) * step
    if pose and ("leaves" in spec or "joins" in spec):
        ends = "leaves" in spec, "joins" in spec
        turns = armed(pose, body, turns, times, *ends, spec.get("home"))
    holds = spec.get("hold", [])
    bend = grips(holds, times, spec.get("curl", 0.38))
    loosened(body, turns, bend, spec.get("loose", {}), times)
    resting = np.zeros((len(times), 2), bool)
    for k, s in enumerate(SIDES):
        for _, share in held(holds, s, times):
            resting[:, k] |= share > 0.05
    if "spear" in spec:
        turns = aimed(body, turns, spec["spear"], times)
    # A guard folds the arms close, so a fighter's need more small steps.
    tries = 40 if "between" in spec else 14
    turns = swing_out(body, turns, spec.get("clear", 0.003), loop, bend, resting, tries)
    load = None
    if "load" in spec:
        spots = body.world(body.local(assemble(body, turns)), hips[keep])
        load = Load(body, *spots, times, spec["load"], group["carry"])
        for s in SIDES:
            for hold, share in held(holds, s, times):
                if hold["on"] == "load":
                    load.fingers(bend, s, share)
    turns = touch(body, turns, hips[keep], holds, times, bend, load)
    if "spear" in spec:
        opened_at = smooth((times - spec["spear"]["end"] + 0.03) / 0.1)
        again_at = smooth((times - times[-1] + 0.5) / 0.4)
        bend[spec["spear"]["hand"]] *= 1 - 0.8 * opened_at * (1 - again_at)
    turn = assemble(body, turns)
    curl(body, turn, bend)
    local = body.local(turn)
    if "fruit" in spec:
        load = Fruit(body, *body.world(local, hips[keep]), times, spec["fruit"])
    if "spear" in spec:
        load = Spear(body, *body.world(local, hips[keep]), times, spec["spear"])
    hips = hips[keep].copy()
    if loop:
        local[-1] = local[0]
    on_path = loop and rest is None
    start = [hips[:, 0].mean(), hips[0, 2]] if on_path else hips[0, [0, 2]].copy()
    hips[:, [0, 2]] -= start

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
    for hold in holds:
        for s in hold["hands"]:
            a, b = (
                max(hold.get("start", 0.0), 0.0),
                min(hold.get("end", 1e9), times[-1]),
            )
            labels.append({"name": f"hand_{s}", "start": a, "end": round(b, 4)})
    for s, a, b in downs:
        labels.append({"name": f"knee_{s}", "start": round(a, 4), "end": round(b, 4)})
    labels += spec.get("labels", [])
    labels.sort(key=lambda label: label["start"])
    print(
        f"{spec['name']}: scale {scale:.3f}, hips lowered up to {drop[first:last].max() * 1000:.1f} mm at {drop[first:last].argmax() / FINE * step:.2f} s"
    )
    out = {
        "name": spec["name"],
        "local": local,
        "hips": hips,
        "step": step,
        "labels": labels,
    }
    if load:
        load.at[:, [0, 2]] -= start
        out["load"] = load
    return out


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
    # A set of its own may begin and end in the clips of the one it goes with.
    around = (group.get("with"), args.set)
    named = {c["name"]: c for k in around for c in plan["clip"] if c["set"] == k}
    for c in named.values():
        if "base" in c:
            c["base"] = named[c["base"]]
    used = [c for c in specs] + [c["base"] for c in specs if "base" in c]
    people = {c[k]: None for c in used for k in ("who", "over") if k in c}
    people = {k: Performer(plan["who"][k], raw) for k in people}
    clips, rests = [], {}

    def needs(spec):
        """The poses a clip starts or ends in, built from the clips that end in them."""
        need = {spec[k] for k in ("rest", "leaves", "joins") if k in spec}
        if "kneel" in spec:
            need |= {spec["kneel"][k] for k in ("start", "end") if k in spec["kneel"]}
            need.add(group["kneel"]["stand"])
        need |= {name for name in spec.get("between", []) if name}
        for name in sorted(need - rests.keys()):
            who = [named[name][k] for k in ("who", "over") if k in named[name]]
            other = {k: Performer(plan["who"][k], raw) for k in who}
            before = needs(named[name])
            rests[name] = Pose(body, build(named[name], body, other, group, before))
        return {k: rests[k] for k in need}

    specs = [c for c in specs if not c.get("hidden")]
    for c in specs:
        clips.append(build(c, body, people, group, needs(c)))
    made, shown = {c["name"]: c for c in clips}, []
    for spec in plan.get("layer", []):
        if spec["set"] != args.set or spec["over"] not in made:
            continue
        below = made[spec["over"]]
        times = np.arange(len(below["hips"])) * below["step"]
        if "load" in spec:
            above = borne(
                body, spec, made[spec.get("pose", spec["over"])], group["carry"]
            )
        else:
            above = layer(body, spec, below)
        gap = {
            n: min(tight(body, laid(body, c, above), s) for s in spec["hand"])
            for n, c in made.items()
        }
        worst = sorted(gap, key=gap.get)[:4]
        print(spec["name"], ", ".join(f"{n} {gap[n]:.0f} mm" for n in worst))
        clips.append(above)
        for name in [spec["over"], *(n for n in spec.get("also", []) if n in made)]:
            both = laid(body, made[name], above)
            spots = body.world(both["local"], both["hips"])
            times = np.arange(len(both["hips"])) * both["step"]
            if "load" in spec:
                both["load"] = Load(body, *spots, times, spec["load"], group["carry"])
            else:
                both["load"] = Fruit(body, *spots, times, spec)
            shown.append(both)
    credits = "; ".join(sorted({plan["who"][k]["credit"] for k in people}))
    path = args.out / f"{args.set}.glb"
    sizes = write(path, body, clips, credits)
    dress(
        args.out / f"{args.set}_dressed.glb",
        body,
        [c for c in clips if "only" not in c] + shown,
    )
    things = {c["name"]: c["load"].film() for c in clips + shown if "load" in c}
    (args.out / f"{args.set}_things.json").write_text(json.dumps(things))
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
