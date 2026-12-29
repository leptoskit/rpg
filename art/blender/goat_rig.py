"""Bind landmarks, skin weighting and acting controls for the village doe."""

from math import cos, radians, sin, tau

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
        rig.add("blade" + suffix, "chest", (184, s * 77, 330), (124, s * 65, 441))
        rig.add("eye" + suffix, "head", (398, s * 65, 563), (407, s * 81, 563))
        rig.add("ear" + suffix, "head", (342, s * 60, 585), (314, s * 177, 619))
        for name, height in (("upper_lid", 574), ("lower_lid", 552)):
            rig.add(name + suffix, "head", (396, s * 61, 563), (398, s * 66, height))
    rig.build("doe")
    return rig


def between(a, b, t):
    t = max(0, min(1, t))
    return {a: 1 - t, b: t}


def trunk_weights(i, u):
    # Ease the throat into both pivots. A hard handover at ring 16
    # produces a corner when the muzzle reaches grass.
    stations = (4, 9, 12, 16, 19, 21)
    joints = ("pelvis", "loin", "chest", "neck", "poll", "head")
    samples = ((i, 1),)
    if 11 <= i <= 17:
        throat = max(0, cos(tau * u))
        centre = i - 0.22 * throat * max(0, 1 - abs(i - 14) / 2)
        samples = ((centre - 1, 0.26), (centre, 0.48), (centre + 1, 0.26))
    skin = {}
    for rib, share in samples:
        j = next(k for k, stop in enumerate(stations[1:]) if rib <= stop)
        a, b = stations[j : j + 2]
        for bone, weight in between(joints[j], joints[j + 1], (rib - a) / (b - a)).items():
            skin[bone] = skin.get(bone, 0) + share * weight
    if 10 <= i <= 14:
        lateral = sin(tau * u)
        amount = 0.76 * (1 - ((i - 12) / 2.3) ** 2) * lateral**2
        skin = {bone: w * (1 - amount) for bone, w in skin.items()}
        skin["blade.L" if lateral > 0 else "blade.R"] = amount
    return skin


def weights(name, i, u):
    part, _, side = name.partition(".")
    suffix = "." + side
    if part == "body":
        return trunk_weights(i, u)
    if part in ("fore", "hind"):
        leg = FORE if part == "fore" else HIND
        bones = leg.bones(1 if side == "L" else -1)
        if i < 5:
            return between("blade" + suffix if part == "fore" else leg.parent, bones[0], (i - 1) / 4)
        if i < 8:
            return between(*bones[:2], (i - 5) / 2)
        if i < 13:
            return between(*bones[1:3], (i - 9) / 2)
        return between(*bones[2:4], (i - (13 if part == "fore" else 14)) / 2)
    if "Dew" in part:
        return {part[:4] + "_ankle" + suffix: 1}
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
    croup=0,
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
        "pelvis": rotate(lean, -croup),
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
        # Slide the scapula with the upper leg. As the point of the
        # shoulder advances, the blade tips back against the ribs.
        offset, _ = (feet or {}).get(("fore", s), ((0, 0, 0), 0))
        reach = max(-125, min(125, offset[0] - body[0]))
        turns["blade" + suffix] = translation((reach * FORE.glide, 0, min(11, offset[2] * 0.15))) @ rotate(
            y=-reach * 0.12
        )
        turns["ear" + suffix] = rotate(s * lift[k], 0, -s * ears[k])
        turns["eye" + suffix] = translation((-2.3 * blink, -5 * s * blink, 0))
        for name, angle in (("upper_lid", -60), ("lower_lid", 52)):
            axis = Vector((1, -0.46 * s, 0)).normalized()
            turns[name + suffix] = translation((0.9 * blink, 2 * s * blink, 0)) @ Matrix.Rotation(
                radians(s * angle * blink), 4, axis
            )
    rig.pose(turns, feet or {}, poles or {})
