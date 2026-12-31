"""Carry a captured take over to one of our bodies: turns for every bone and a path for the hips.

The source rigs rest in a T-pose facing +Z with +Y up, so a joint's world turn
is how far it has left that pose. Limbs follow the captured directions, and the
trunk follows how far the performer leaves their own way of standing.
"""

import numpy as np
from scipy.ndimage import gaussian_filter1d, uniform_filter1d
from scipy.optimize import least_squares
from scipy.spatial.transform import Rotation
from skeleton import FINGERS, SIDES, frame, smooth, unit

X, Y, Z = np.eye(3)
LONG = {"l": "Left", "r": "Right"}
# Our bone, the joints of the source it lies between, and how far along.
TRUNK = {
    "pelvis": ("Hips", "Hips", 0.0),
    "spine_01": ("Spine", "Spine1", 0.5),
    "spine_02": ("Spine1", "Spine2", 0.5),
    "spine_03": ("Spine3", "Spine3", 0.0),
    "neck_01": ("Neck", "Neck1", 0.5),
    "Head": ("Head", "Head", 0.0),
}


def yaw(turn):
    """Which way a world turn faces, in radians about +Y."""
    ahead = turn @ Z
    return np.arctan2(ahead[..., 0], ahead[..., 2])


def about_y(angle):
    c, s, o = np.cos(angle), np.sin(angle), np.zeros_like(angle)
    return np.stack(
        [
            np.stack([c, o, s], -1),
            np.stack([o, o + 1, o], -1),
            np.stack([-s, o, c], -1),
        ],
        -2,
    )


def mix(a, b, t):
    """Part of the way from turn `a` to turn `b`."""
    away = Rotation.from_matrix(np.swapaxes(a, -1, -2) @ b).as_rotvec()
    return a @ Rotation.from_rotvec(away * np.asarray(t)[..., None]).as_matrix()


def mean_turn(turns):
    return Rotation.from_matrix(turns).mean().as_matrix()


class Source:
    """The joints of a take we use, sampled at any time and moved as one."""

    def __init__(self, names, at, turn, step):
        self.names, self.at, self.turn, self.step = list(names), at, turn, step

    @classmethod
    def of(cls, take):
        # Optical markers jitter by about a millimetre. 12 ms takes that away
        # and leaves a heel strike sharp.
        at = gaussian_filter1d(take.at, 0.012 / take.step, axis=0)
        return cls(take.names, at, take.turn, take.step)

    def __getitem__(self, name):
        return self.at[:, self.names.index(name)]

    def turns(self, name):
        return self.turn[:, self.names.index(name)]

    def cut(self, times):
        """The take at `times`, in seconds. Before and after it, its ends hold still."""
        step = times[1] - times[0]
        times = np.clip(times, 0, (len(self.at) - 1) * self.step)
        clock = np.arange(len(self.at)) * self.step
        i = np.clip((times / self.step).astype(int), 0, len(clock) - 2)
        t = (times / self.step - i)[:, None]
        at = self.at[i] * (1 - t[..., None]) + self.at[i + 1] * t[..., None]
        turn = mix(self.turn[i], self.turn[i + 1], np.repeat(t, self.at.shape[1], 1))
        return Source(self.names, at, turn, step)

    def moved(self, turn, place):
        """Turned about +Y and shifted, frame by frame."""
        at = np.einsum("nij,nkj->nki", turn, self.at) + place[:, None]
        return Source(self.names, at, turn[:, None] @ self.turn, self.step)


def cycle(source, start, end, frames, settle, upper):
    """One loop from `start` to `end` seconds along +Z, at one speed.

    The path is what is left when one whole stride is averaged away, so the
    sway stays in the body and the curve of the room goes. The last `settle`
    of the loop turns into the end of the stride before, which runs into the
    first frame without a seam. Trunk and arms take the last `upper` for it:
    they may change slowly, but a foot has to land where this stride puts it.
    """
    length = end - start
    width = max(3, round(length / source.step))
    hips = source["Hips"]
    path = uniform_filter1d(hips, width, axis=0, mode="nearest")
    way = np.gradient(gaussian_filter1d(path, 0.05 / source.step, axis=0), axis=0)
    heading = np.arctan2(way[:, 0], way[:, 2])
    level = path * [1, 0, 1]
    straight = source.moved(
        about_y(-heading), -np.einsum("nij,nj->ni", about_y(-heading), level)
    )
    a, b = round(start / source.step), round(end / source.step)
    travel = np.linalg.norm(np.diff(level[a : b + 1], axis=0), axis=1).sum()
    phase = np.arange(frames) / frames
    now = straight.cut(start + phase * length)
    before = straight.cut(start + (phase - 1) * length)
    low = ("Hips", "Leg", "Foot", "ToeBase", "Foot_end", "ToeBase_end")
    share = np.array([settle if n.endswith(low) else upper for n in source.names])
    w = smooth((phase[:, None] - 1 + share) / share)
    at = now.at + (before.at - now.at) * w[..., None]
    turn = mix(now.turn, before.turn, w)
    step = length / frames
    return Source(source.names, at, turn, step), travel


def again(source, start, end, frames, settle):
    """A loop on one spot, its end turned into what came before the start."""
    clock = np.arange(frames) / frames
    now = source.cut(start + clock * (end - start))
    before = source.cut(start + (clock - 1) * (end - start))
    w = np.repeat(smooth((clock[:, None] - 1 + settle) / settle), len(source.names), 1)
    at = now.at + (before.at - now.at) * w[..., None]
    loop = Source(source.names, at, mix(now.turn, before.turn, w), now.step)
    face = np.unwrap(yaw(loop.turns("Hips"))).mean()
    turn = np.repeat(about_y(np.array(-face))[None], frames, 0)
    place = -(turn[0] @ (loop["Hips"].mean(0) * [1, 0, 1]))
    return loop.moved(turn, np.repeat(place[None], frames, 0))


def stretch(source, start, end, frames, pad, ahead):
    """A piece of a take that is not a loop, set down at the origin.

    `ahead` says what points along +Z: "travel" is the way it goes from start
    to end, "mean" the way the hips look on average, and "face" the way they
    look at the start. A number is the heading in the room, in degrees. `pad`
    more frames on each side give the feet something to come from and go to.
    """
    step = (end - start) / frames
    piece = source.cut(start + (np.arange(frames + 2 * pad + 1) - pad) * step)
    hips = piece["Hips"]
    if ahead == "travel":
        way = hips[pad + frames] - hips[pad]
        heading = np.arctan2(way[0], way[2])
    elif not isinstance(ahead, str):
        heading = np.radians(ahead)
    else:
        face = np.unwrap(yaw(piece.turns("Hips")[pad : pad + frames]))
        heading = face.mean() if ahead == "mean" else face[0]
    turn = np.repeat(about_y(np.array(-heading))[None], len(hips), 0)
    place = -(turn[0] @ (hips[pad] * [1, 0, 1]))
    return piece.moved(turn, np.repeat(place[None], len(hips), 0))


def turned_to(piece, first, last, angle):
    """A turn on the spot brought to `angle` degrees, a little in every frame where it turns."""
    face = np.unwrap(yaw(piece.turns("Hips")))
    done = np.clip((face - face[first]) / (face[last] - face[first]), 0, 1)
    more = np.radians(angle) - (face[last] - face[first])
    turn = about_y(gaussian_filter1d(done, 0.05 / piece.step) * more)
    spot = piece["Hips"][first : last + 1].mean(0) * [1, 0, 1]
    return piece.moved(turn, spot - turn @ spot)


def mirrored(take):
    """The same take done with the other hand and foot."""
    other = [
        n.replace("Left", "?").replace("Right", "Left").replace("?", "Right")
        for n in take.names
    ]
    order = [take.names.index(n) for n in other]
    flip = np.diag([-1.0, 1.0, 1.0])
    return Source(
        take.names,
        take.at[:, order] @ flip,
        flip @ take.turn[:, order] @ flip,
        take.step,
    )


def shortened(piece, share, heels, flats):
    """Someone in a long wrapper: a step `share` as long, and heels that lift less.

    Everything draws together along +Z, so what stood still on the floor still
    does. The hips fall less between two steps, as they do in a shorter one.
    `flats` are the turns of each foot and its toes when they stand flat.
    """
    at, turn = piece.at.copy(), piece.turn.copy()
    names = piece.names
    legs = [
        k for k, n in enumerate(names) if any(p in n for p in ("Leg", "Foot", "Toe"))
    ]
    legs = [k for k in legs if "UpLeg" not in names[k]]
    top = np.quantile(piece["Hips"][:, 1], 0.98)
    rise = (top - piece["Hips"][:, 1]) * (1 - share**2)
    above = [k for k in range(len(names)) if k not in legs]
    at[:, above, 1] += rise[:, None]
    at[:, :, 2] *= share
    for s in SIDES:
        for part in ("Foot", "ToeBase"):
            k = names.index(LONG[s] + part)
            low = np.quantile(at[:, k, 1], 0.1)
            at[:, k, 1] = low + (at[:, k, 1] - low) * np.where(
                at[:, k, 1] > low, heels, 1.0
            )
            flat = flats[LONG[s] + part]
            rolled = turn[:, k] @ flat.T
            level = about_y(yaw(rolled))
            turn[:, k] = mix(level, rolled, np.full(len(at), heels)) @ flat
    return Source(names, at, turn, piece.step)


class Standing:
    """How a performer stands when they stand: what their trunk calls upright."""

    def __init__(self, source, start, end):
        a, b = round(start / source.step), round(end / source.step)
        self.turn = {}
        heading = about_y(-yaw(source.turns("Hips")[a:b]))
        for joint in source.names:
            if joint.endswith("_end"):
                continue
            self.turn[joint] = mean_turn(heading @ source.turns(joint)[a:b])
        self.collar, self.drop = {}, None
        for s in SIDES:
            along = source[LONG[s] + "Arm"] - source[LONG[s] + "Shoulder"]
            self.collar[s] = unit(along[a:b])[:, 1].mean()
        hip = (source["LeftUpLeg"] + source["RightUpLeg"])[a:b, 1].mean() / 2
        self.hip = hip
        self.ankle = (source["LeftFoot"] + source["RightFoot"])[a:b, 1].mean() / 2


def trunk(source, body, standing, keep):
    """The world turns of the hips, back, neck and head, and of the collarbones.

    `keep` is how much of the performer's own way of standing to take off.
    """
    out = {}

    def away(joint):
        rest = standing.turn[joint]
        rest = mix(np.eye(3)[None], rest[None], np.array([keep]))[0]
        return source.turns(joint) @ rest.T

    for bone, (a, b, t) in TRUNK.items():
        frames = len(source.at)
        turn = mix(away(a), away(b), np.full(frames, t)) if t else away(a)
        out[bone] = turn @ body.rot(bone)
    chest = out["spine_03"] @ body.rot("spine_03").T
    for s in SIDES:
        name = "clavicle_" + s
        # A bind pose holds the arms half up and shrugs with them. Lower each
        # collarbone to the height the performer's has while their arms hang.
        still = unit(body.at("upperarm_" + s) - body.at(name))
        angle = np.arcsin(still[1]) - np.arcsin(standing.collar[s])
        angle = angle if standing.drop is None else standing.drop
        drop = Rotation.from_rotvec(Z * (-angle if s == "l" else angle)).as_matrix()
        lowered = chest @ drop @ np.swapaxes(chest, 1, 2)
        out[name] = lowered @ away(LONG[s] + "Shoulder") @ body.rot(name)
    return out


def straighten(body, turns, over):
    """Hips, chest and head of a loop that look along the path on average.

    The engine takes the average way the hips look as the way a loop goes, and
    a person who ran past a camera with their head turned would do it for ever.
    A lasting lean to one side goes too. Every sway about the average stays.
    """
    fix = {}
    for bone in ("pelvis", "spine_03", "Head"):
        mean = mean_turn((turns[bone] @ body.rot(bone).T)[over])
        level = about_y(np.array(-yaw(mean))) @ mean
        ahead = level @ Z
        still = frame(ahead, Y) @ frame(Z, Y).T
        fix[bone] = (
            about_y(np.array(-yaw(mean))) if bone == "pelvis" else still @ mean.T
        )
    between = lambda a, b, t: mix(fix[a][None], fix[b][None], np.array([t]))[0]
    fix["spine_01"] = between("pelvis", "spine_03", 0.33)
    fix["spine_02"] = between("pelvis", "spine_03", 0.67)
    fix["neck_01"] = between("spine_03", "Head", 0.5)
    for bone in turns:
        turns[bone] = fix.get(bone, fix["spine_03"]) @ turns[bone]


def breathe(body, turns, clock, period):
    """Lift chest and shoulders with every breath. Markers on a suit hardly show it."""
    phase = 2 * np.pi * clock / period
    full = np.sin(phase + 0.4 * np.sin(phase))  # in is quicker than out
    chest = turns["spine_03"] @ body.rot("spine_03").T
    for bone, axis, degrees in (
        ("spine_02", -X, 0.4),
        ("spine_03", -X, 0.9),
        ("clavicle_l", Z, 1.3),
        ("clavicle_r", -Z, 1.3),
    ):
        angle = np.radians(degrees) * full[:, None]
        turns[bone] = (
            Rotation.from_rotvec((chest @ axis) * angle).as_matrix() @ turns[bone]
        )


def glance(body, turns, share, yaw, pitch):
    """Turn neck and head `yaw` degrees to his left and `pitch` up, by `share` of each frame."""
    head = turns["Head"] @ body.rot("Head").T
    level = unit(head[:, :, 0] * [1, 0, 1])
    for bone, part in (("neck_01", 0.5), ("Head", 1.0)):
        up = Rotation.from_rotvec(-level * (np.radians(pitch) * part * share)[:, None])
        aside = Rotation.from_rotvec(Y * (np.radians(yaw) * part * share)[:, None])
        turns[bone] = (aside * up).as_matrix() @ turns[bone]


def look(body, turns, pitch, over, nods=0.5):
    """Tip head and neck so that the head looks `pitch` degrees up on average.

    `nods` is how much of its nodding about that average stays.
    """
    head = turns["Head"] @ body.rot("Head").T
    now = np.degrees(np.arcsin(head[:, 1, 2]))
    more = np.radians((now - now[over].mean()) * (1 - nods) + now[over].mean() - pitch)
    for bone, share in (("neck_01", 0.5), ("Head", 1.0)):
        axis = head[:, :, 0] * more[:, None] * share
        turns[bone] = Rotation.from_rotvec(axis).as_matrix() @ turns[bone]


def level(body, turns, much):
    """Take `much` of the sideways tilt out of head and neck, from 0 to 1."""
    head = turns["Head"] @ body.rot("Head").T
    tilt = np.arcsin(np.clip(head[:, 1, 0], -1, 1)) * much
    ahead = unit(np.cross(head[:, :, 0] * [1, 0, 1], Y))
    for bone, share in (("neck_01", 0.5), ("Head", 1.0)):
        back = Rotation.from_rotvec(-ahead * tilt[:, None] * share)
        turns[bone] = back.as_matrix() @ turns[bone]


def arms(source, body):
    """Upper arm, forearm and hand along the captured directions, hinged at the captured elbow."""
    out = {}
    for s in SIDES:
        p = {k: source[LONG[s] + k] for k in ("Arm", "ForeArm", "Hand")}
        rest = {k: body.at(k + "_" + s) for k in ("upperarm", "lowerarm", "hand")}
        upper, lower = (
            rest["lowerarm"] - rest["upperarm"],
            rest["hand"] - rest["lowerarm"],
        )
        hinge = unit(np.cross(upper, lower))
        # In the T-pose, palms down, the elbow bends about the vertical.
        turned = -Y if s == "l" else Y
        for bone, joint, along, still in (
            ("upperarm", "Arm", p["ForeArm"] - p["Arm"], upper),
            ("lowerarm", "ForeArm", p["Hand"] - p["ForeArm"], lower),
        ):
            side = source.turns(LONG[s] + joint) @ turned
            name = f"{bone}_{s}"
            out[name] = frame(along, side) @ frame(still, hinge).T @ body.rot(name)
        name = "hand_" + s
        along = body.at("middle_01_" + s) - body.at(name)
        across = body.at("index_01_" + s) - body.at("pinky_01_" + s)
        flat = frame(X if s == "l" else -X, Z) @ frame(along, across).T
        out[name] = source.turns(LONG[s] + "Hand") @ flat @ body.rot(name)
    return out


def palm_of(body, side):
    """Along the hand, out of the palm and toward the thumb, in the bind pose."""
    along = unit(body.at("middle_01_" + side) - body.at("hand_" + side))
    across = unit(body.at("index_01_" + side) - body.at("pinky_01_" + side))
    palm = unit(np.cross(along, across) * (1 if side == "l" else -1))
    return along, palm, unit(across - (across @ along) * along)


def rest_hands(body, turns, free, kept=0.35):
    """Hands that hang: the palm to the thigh, in line with the forearm.

    A capture of the body has two markers on a hand, and its roll drifts by
    tens of degrees. So a free hand takes its roll from how arms hang, and
    keeps `kept` of how the captured wrist moves about its own average.
    `free` is 1 for a hand with nothing to do, for each side and frame.
    """
    chest = turns["spine_03"] @ body.rot("spine_03").T
    for s in SIDES:
        name = "hand_" + s
        amount = np.broadcast_to(np.asarray(free[s], float), (len(chest),))
        if not amount.any():
            continue
        along, palm, _ = palm_of(body, s)
        elbow = turns["lowerarm_" + s] @ body.rot("lowerarm_" + s).T
        down = unit(elbow @ (body.at(name) - body.at("lowerarm_" + s)))
        # The palm looks at the thigh and a little back.
        thigh = chest @ unit(np.array([-1.0 if s == "l" else 1.0, 0, -0.3]))
        looks = unit(thigh - (thigh * down).sum(-1, keepdims=True) * down)
        # Fingers fall a few degrees toward the palm.
        along_now = unit(down + np.tan(np.radians(8)) * looks)
        calm = frame(along_now, looks) @ frame(along, palm).T @ body.rot(name)
        away = Rotation.from_matrix(np.swapaxes(calm, 1, 2) @ turns[name]).as_rotvec()
        away = (away - away.mean(0)) * kept
        size = np.linalg.norm(away, axis=1, keepdims=True)
        most = np.radians(12)
        away *= most * np.tanh(size / most) / np.maximum(size, 1e-9)
        calm = calm @ Rotation.from_rotvec(away).as_matrix()
        turns[name] = mix(turns[name], calm, amount)
    return turns


# How a hand hangs when nobody thinks of it, in degrees for each joint: every
# finger a little more closed than the one before, the tips hardly at all.
LOOSE = {
    "thumb": [4, 14, 18],
    "index": [13, 25, 10],
    "middle": [19, 30, 12],
    "ring": [25, 34, 14],
    "pinky": [30, 34, 15],
}
THUMB_IN = 16  # degrees the thumb of a loose hand lies back toward the first finger


# How far the joints of each finger bend in a tight fist, in degrees.
FIST = [92, 108, 70]


def aside_of(body, side):
    """How far each finger points aside in the bind pose, about the palm."""
    along, palm, _ = palm_of(body, side)
    fan = {}
    for finger in FINGERS:
        way = body.at(f"{finger}_03_{side}") - body.at(f"{finger}_01_{side}")
        fan[finger] = np.arctan2(way @ np.cross(palm, along), way @ along)
    return fan


def thumb_across(body, side, gather):
    """The bends of the thumb's three joints that lay it over the closed fingers.

    Solved on the bind pose, so it fits the length of each person's own thumb:
    its last joint rests on the index finger and its tip on the middle one.
    """
    along, palm, _ = palm_of(body, side)
    fan, axis = aside_of(body, side), np.cross(along, palm)

    def middle(finger):
        """The middle of a finger's second bone, once it is folded."""
        hinge = Rotation.from_rotvec(palm * fan[finger]).apply(axis)
        first, second = np.radians(FIST[:2])
        a, b, c = (body.at(f"{finger}_0{k}_{side}") for k in (1, 2, 3))
        in_line = Rotation.from_rotvec(palm * (fan["middle"] - fan[finger]) * gather)
        low = Rotation.from_rotvec(hinge * first) * in_line
        high = low * Rotation.from_rotvec(hinge * second)
        return a + low.apply(b - a) + high.apply(c - b) / 2

    root, knuckle, last = (body.at(f"thumb_0{k}_{side}") for k in (1, 2, 3))
    tip = last + unit(last - knuckle) * 0.8 * np.linalg.norm(last - knuckle)
    size = np.linalg.norm(last - knuckle)
    over = [middle(finger) + palm * 0.48 * size for finger in ("index", "middle")]
    hinge = unit(np.cross(last - root, palm))

    def bends(x):
        return x[:3], hinge * x[3], hinge * x[4]

    def far(x):
        one, two, three = (Rotation.from_rotvec(v) for v in bends(x))
        at_two = root + one.apply(knuckle - root)
        at_three = at_two + (one * two).apply(last - knuckle)
        at_tip = at_three + (one * two * three).apply(tip - last)
        miss = np.concatenate([at_three - over[0], at_tip - over[1]]) / size
        # Thumbs hardly bend backwards, and their first joint turns least.
        back = np.minimum(x[3:], 0) * 2
        return np.concatenate([miss, back, 0.1 * x])

    return bends(least_squares(far, [0.1, 0.1, 0.1, 0.4, 0.4]).x)


def curl(body, turn, amounts, gather=0.9):
    """Fingers bent toward the palm and drawn together.

    `amounts` is 0 for the bind pose, 1 for a closed hand and 2 for a tight
    fist with the thumb across it, for each hand and frame.
    `thumb_l` and `thumb_r` can give the thumbs their own. Below 0 they open.
    `loose_l` and `loose_r` are for a hand at rest instead: 1 for `LOOSE`, more
    for a hand that closes a little further, with one column for each finger.
    """
    most, tight = np.radians([74, 88, 52]), np.radians(FIST)
    for s in SIDES:
        amount, thumb = amounts[s], amounts.get("thumb_" + s, amounts[s])
        loose = amounts.get("loose_" + s)
        hand = body.index["hand_" + s]
        along, palm, across = palm_of(body, s)
        axis, fan = np.cross(along, palm), aside_of(body, s)
        fist, over = np.clip(amount - 1, 0, 1), np.clip(thumb - 1, 0, 1)
        laid = thumb_across(body, s, gather) if over.any() else None

        for n, finger in enumerate(FINGERS):
            above = hand
            for k in range(1, 4):
                i = body.index[f"{finger}_0{k}_{s}"]
                # The little finger closes most, as in any relaxed hand.
                angle = most[k - 1] * np.minimum(amount, 1) * (0.82 + 0.09 * n)
                about = axis
                if fist.any():
                    # In a fist each finger folds about its own hinge.
                    angle += (tight[k - 1] - angle) * fist
                    own = Rotation.from_rotvec(palm * fan[finger]).apply(axis)
                    about = axis + (own - axis) * fist[:, None]
                if finger == "thumb":
                    angle = np.radians([52, 48, 60])[k - 1] * np.minimum(thumb, 1)
                    about = unit(
                        np.cross(
                            body.at("thumb_03_" + s) - body.at("thumb_01_" + s),
                            palm - 0.8 * across,
                        )
                    )
                if loose is not None:
                    angle = np.radians(LOOSE[finger][k - 1]) * loose[:, n]
                bend = about * angle[:, None]
                if finger == "thumb" and laid is not None:
                    bend += (laid[k - 1] - bend) * over[:, None]
                bend = Rotation.from_rotvec(bend).as_matrix()
                if k == 1:
                    aside = (fan["middle"] - fan[finger]) * gather
                    if finger == "thumb":
                        near = 0.4 if loose is None else 0.8
                        aside = aside * near * (1 - over[:, None])
                    bend = bend @ Rotation.from_rotvec(palm * aside).as_matrix()
                    if finger == "thumb" and loose is not None:
                        back = Rotation.from_rotvec(-axis * np.radians(THUMB_IN))
                        bend = back.as_matrix() @ bend
                rest = body.rest[above].T @ bend @ body.rest[i]
                turn[:, i] = turn[:, above] @ rest
                above = i


def assemble(body, turns):
    """Every bone's world turn, with those no one names at rest inside their parents."""
    frames = len(next(iter(turns.values())))
    turn = np.empty((frames, len(body.names), 3, 3))
    for i, (name, p) in enumerate(zip(body.names, body.parents)):
        if name in turns:
            turn[:, i] = turns[name]
        elif p < 0:
            turn[:, i] = body.rest[i]
        else:
            turn[:, i] = turn[:, p] @ (body.rest[p].T @ body.rest[i])
    return turn
