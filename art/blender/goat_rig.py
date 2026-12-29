"""Bind landmarks, skin weighting and acting controls for the village doe."""

from math import cos, radians, tau

from mathutils import Matrix, Vector
from quadruped import Leg, Rig, rotate, translation

SPINE = [
    ("root", None, (0, 0, 0), (0, 0, 90)),
    ("pelvis", "root", (-212, 0, 344), (-83, 0, 336)),
    ("loin", "pelvis", (-83, 0, 336), (57, 0, 335)),
    ("chest", "loin", (57, 0, 335), (186, 0, 344)),
    ("neck", "chest", (186, 0, 344), (265, 0, 433)),
    ("poll", "neck", (265, 0, 433), (333, 0, 548)),
    ("head", "poll", (333, 0, 548), (513, 0, 520)),
    ("jaw", "head", (367, 0, 517), (492, 0, 486)),
    ("beard", "jaw", (466, 0, 473), (438, 0, 400)),
    ("tail", "pelvis", (-261, 0, 404), (-309, 0, 450)),
    ("tip", "tail", (-309, 0, 450), (-322, 0, 511)),
]
FORE = Leg("fore", "chest", 70, ((189, 332), (157, 236), (184, 138), (178, 51), (190, 26), (215, 1)))
HIND = Leg("hind", "pelvis", 76, ((-212, 344), (-171, 239), (-240, 151), (-220, 51), (-208, 26), (-183, 1)))
SIDES = ((1, ".L"), (-1, ".R"))


def skeleton():
    rig = Rig(SPINE, (FORE, HIND))
    for s, suffix in SIDES:
        rig.add("eye" + suffix, "head", (398, s * 65, 563), (407, s * 81, 563))
        rig.add("ear" + suffix, "head", (342, s * 60, 585), (314, s * 177, 619))
        for name, height in (("upper_lid", 574), ("lower_lid", 552)):
            rig.add(name + suffix, "head", (396, s * 61, 563), (398, s * 66, height))
    rig.build("doe")
    return rig


def between(a, b, t):
    t = max(0, min(1, t))
    return {a: 1 - t, b: t}


def weights(name, i, u):
    part, _, side = name.partition(".")
    suffix = "." + side
    if part == "body":
        names = ["pelvis", "loin", "chest", "neck", "poll", "head"]
        for j, (a, b) in enumerate(((4, 9), (9, 12), (12, 16), (16, 19), (19, 21))):
            if i <= b:
                return between(names[j], names[j + 1], (i - a) / (b - a))
    if part in ("fore", "hind"):
        leg = FORE if part == "fore" else HIND
        bones = leg.bones(1 if side == "L" else -1)
        if i < 5:
            return between(leg.parent, bones[0], (i - 1) / 4)
        if i < 8:
            return between(*bones[:2], (i - 5) / 2)
        if i < 13:
            return between(*bones[1:3], (i - 9) / 2)
        return between(*bones[2:4], (i - (13 if part == "fore" else 14)) / 2)
    if "Hoof" in part:
        return {part[:4] + "_foot" + suffix: 1}
    if part == "ear":
        return between("head", name, i * 0.73)
    if part == "eye":
        return {name: 1}
    if part == "rim":
        h = -cos(tau * u)
        lid = "upper_lid" if h > 0 else "lower_lid"
        amount = (0, 0, 0, 0.25, 0.85, 1, 1, 0.4, 0)[i]
        return between("head", lid + suffix, amount * abs(h) ** 0.79)
    if part == "jaw":
        return between("head", "jaw", (i - 1) / 3)
    if part == "mouth":
        return between("head", "jaw", 0.5 + 0.5 * cos(tau * u))
    if part == "beard":
        return between("jaw", "beard", i / 2)
    if part == "tuft":
        return {"beard": 1}
    if part == "tail":
        return between("tail", "tip", (i - 2) / 2)
    if part == "brush":
        return between("tail", "tip", i)
    return {"head": 1}


def pose(
    rig,
    *,
    body=(0, 0, 0),
    lean=0,
    spine=0,
    neck=0,
    poll=0,
    head=0,
    turn=0,
    tilt=0,
    ears=(0, 0),
    lift=(0, 0),
    blink=0,
    jaw=0,
    grind=0,
    beard=0,
    tail=0,
    wag=0,
    feet=None,
    poles=None,
):
    """Angles in degrees. Positive neck, poll and head raise the nose."""
    turns = {
        "root": translation(body),
        "pelvis": rotate(lean),
        "loin": rotate(y=-spine * 0.42),
        "chest": rotate(y=-spine * 0.58),
        "neck": rotate(y=-neck, z=turn * 0.30),
        "poll": rotate(y=-poll, z=turn * 0.30),
        "head": rotate(tilt, -head, turn * 0.40),
        "jaw": translation((0, grind, 0)) @ rotate(y=jaw),
        "beard": rotate(y=beard),
        "tail": rotate(y=tail, z=wag),
        "tip": rotate(y=tail * 0.36, z=wag * 0.38),
    }
    for k, (s, suffix) in enumerate(SIDES):
        turns["ear" + suffix] = rotate(s * lift[k], 0, -s * ears[k])
        turns["eye" + suffix] = translation((-2.3 * blink, -5 * s * blink, 0))
        for name, angle in (("upper_lid", -60), ("lower_lid", 52)):
            axis = Vector((1, -0.46 * s, 0)).normalized()
            turns[name + suffix] = translation((0.9 * blink, 2 * s * blink, 0)) @ Matrix.Rotation(
                radians(s * angle * blink), 4, axis
            )
    rig.pose(turns, feet or {}, poles or {})
