"""Bind landmarks, skin weighting and acting controls for the village doe."""

from math import atan2, cos, radians, sin, tau

from mathutils import Matrix, Vector
from quadruped import Leg, Rig, about, rotate, translation

SPINE = [
    ("root", None, (0, 0, 0), (0, 0, 90)),
    ("pelvis", "root", (-164, 0, 344), (-49, 0, 336)),
    ("loin", "pelvis", (-49, 0, 336), (66, 0, 335)),
    ("chest", "loin", (66, 0, 335), (186, 0, 344)),
    ("neck", "chest", (186, 0, 344), (265, 0, 433)),
    ("poll", "neck", (265, 0, 433), (333, 0, 548)),
    ("head", "poll", (333, 0, 548), (513, 0, 520)),
    ("jaw", "head", (367, 0, 517), (492, 0, 486)),
    ("leaf", "jaw", (508, 0, 481), (508, 0, 493)),
    ("beard", "jaw", (466, 0, 473), (438, 0, 400)),
    ("tail", "pelvis", (-213, 0, 404), (-261, 0, 450)),
    ("tip", "tail", (-261, 0, 450), (-274, 0, 511)),
]
FORE = Leg("fore", "chest", 70, ((189, 332), (157, 236), (184, 138), (178, 51), (190, 26), (215, 1)))
HIND = Leg("hind", "pelvis", 76, ((-164, 344), (-134, 239), (-194, 166), (-172, 51), (-160, 26), (-135, 1)))
SIDES = ((1, ".L"), (-1, ".R"))


def orbit(s):
    # Back the centre into the skull. Lens, ocular rotation and both
    # lid hinges must all agree, even for the eye on the far side.
    centre = Vector((391.9, s * 56.14, 563))
    axis = Vector((0.81, s * 0.58643, 0)).normalized()
    hinge = Vector((axis.y * s, -axis.x * s, 0))
    return centre, axis, hinge


def skeleton():
    rig = Rig(SPINE, (FORE, HIND))
    for s, suffix in SIDES:
        rig.add("blade" + suffix, "chest", (184, s * 77, 330), (124, s * 65, 441))
        centre, axis, hinge = orbit(s)
        rig.add("eye" + suffix, "head", centre, centre + axis * 16)
        rig.add("ear" + suffix, "head", (342, s * 60, 585), (314, s * 177, 619))
        for name, height in (("upper_lid", 574), ("lower_lid", 552)):
            rig.add(name + suffix, "head", centre, centre + hinge * 8 + Vector((0, 0, height - 563)))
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
        amount = (0, 0, 0, 0.08, 0.42, 0.83, 1, 1, 1, 0.76, 0)[i]
        return between("head", lid + suffix, amount * abs(h) ** 0.85)
    if part == "jaw":
        return between("head", "jaw", (i - 1) / 3)
    if part == "mouth":
        return between("head", "jaw", 0.5 + 0.5 * cos(tau * u))
    if part == "tail":
        return between("tail", "tip", (i - 2) / 2)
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
    roof=0,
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
    # Project world up onto each cornea to keep the pupils horizontal
    # when the head inclines. The two eyes turn in opposite directions.
    head_frame = Matrix.Identity(4)
    for bone in ("pelvis", "loin", "chest", "neck", "poll", "head"):
        head_frame = head_frame @ turns[bone]
    up = head_frame.inverted().to_3x3() @ Vector((0, 0, 1))
    for k, (s, suffix) in enumerate(SIDES):
        # Slide the scapula with the upper leg. As the point of the
        # shoulder advances, the blade tips back against the ribs.
        offset, _ = (feet or {}).get(("fore", s), ((0, 0, 0), 0))
        reach = max(-125, min(125, offset[0] - body[0]))
        turns["blade" + suffix] = translation((reach * FORE.glide, 0, min(11, offset[2] * 0.15))) @ rotate(
            y=-reach * 0.12
        )
        turns["ear" + suffix] = rotate(s * lift[k], 0, -s * ears[k])
        _, axis, forward = orbit(s)
        roll = atan2(up.dot(forward), up.z)
        # A short counter-roll at rest, increasing as the poll drops.
        roll *= 0.60 + 0.4 * min(1.0, abs(roll) / 1.28) ** 2
        turns["eye" + suffix] = Matrix.Rotation(s * roll, 4, axis)
        for name, angle in (("upper_lid", -23), ("lower_lid", 14)):
            turns[name + suffix] = Matrix.Rotation(radians(s * angle * blink), 4, forward)
    rig.pose(turns, feet or {}, poles or {})
    if roof:
        # Right toes stand on the sloping side of the ridge pole, left
        # toes on top. Pivot at the sole after the ankle solver.
        for leg in rig.legs:
            name = leg.bones(-1)[-1]
            sole = leg.points(-1)[4]
            sole.z = 0
            rest = rig.rest[name]
            joint = rig.obj.pose.bones[name]
            joint.matrix_basis = joint.matrix_basis @ rest.inverted() @ about(sole, rotate(x=-17 * roof)) @ rest
