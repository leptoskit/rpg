"""Feet that stay where they are put: contacts from the capture, soles from the skin, legs solved to reach."""

from itertools import pairwise

import numpy as np
from retarget import LONG, X, Y, Z, about_y, mean_turn, mix, yaw
from scipy.ndimage import gaussian_filter1d, maximum_filter1d
from scipy.spatial.transform import Rotation
from skeleton import SIDES, frame, smooth, unit


class Sole:
    """The skin under one foot, by the bone that carries it, in the bind pose."""

    def __init__(self, body, side):
        points, bones, weights, _ = body.parts["Body"]
        self.foot, self.ball = (body.index[b + "_" + side] for b in ("foot", "ball"))
        lead = bones[np.arange(len(bones)), weights.argmax(1)]
        low = points[:, 1] < 0.03 * body.head[body.index["pelvis"], 1]
        self.rows = np.flatnonzero(low & np.isin(lead, [self.foot, self.ball]))
        self.points = points[self.rows]
        share = np.where(bones[self.rows] == self.ball, weights[self.rows], 0).sum(1)
        self.toes = np.clip(share, 0, 1)[:, None]
        ankle, joint = body.head[self.foot], body.head[self.ball]
        self.ankle, self.joint = ankle, joint
        self.along = unit((joint - ankle) * [1, 0, 1])
        ahead = (self.points - ankle) @ self.along
        under = self.points[:, 1] < 0.006
        self.heel = under & (ahead < np.quantile(ahead[under], 0.25))
        reach = (joint - ankle) @ self.along
        self.pad = under & (abs(ahead - reach) < 0.18 * reach)
        self.rest = body.rest[self.foot], body.rest[self.ball]

    def place(self, ankle, foot, toes, rows=slice(None)):
        """Sole points in the world. `foot` and `toes` are turns away from flat."""
        p, share = self.points[rows], self.toes[rows]
        a = np.einsum("fij,nj->fni", foot, p - self.ankle)
        joint = np.einsum("fij,j->fi", foot, self.joint - self.ankle)
        b = np.einsum("fij,nj->fni", toes, p - self.joint) + joint[:, None]
        return ankle[:, None] + a * (1 - share) + b * share


def runs(on):
    """First and last frame of every stretch that is on."""
    edge = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
    return list(zip(edge[::2], edge[1::2] - 1))


def clean(on, step, gap=0.05, least=0.06):
    on = on.copy()
    for a, b in runs(~on):
        if (b - a + 1) * step < gap and a > 0 and b < len(on) - 1:
            on[a : b + 1] = True
    for a, b in runs(on):
        if (b - a + 1) * step < least and a > 0 and b < len(on) - 1:
            on[a : b + 1] = False
    return on


def flat_turn(source, side, joint):
    """How the source holds a foot, or its toes, when it stands on it, heading taken off."""
    foot = source[LONG[side] + "Foot"]
    speed = np.linalg.norm(np.gradient(foot, source.step, axis=0), axis=1)
    height = foot[:, 1]
    turn = source.turns(LONG[side] + joint)
    toe = source[LONG[side] + "ToeBase"]
    toe_speed = np.linalg.norm(np.gradient(toe, source.step, axis=0), axis=1)
    still = (speed < 0.12) & (toe_speed < 0.12) & (height < np.quantile(height, 0.5))
    if still.sum() < 5:
        still = speed < np.quantile(speed, 0.08)
    free = about_y(-yaw(turn[still])) @ turn[still]
    return mean_turn(free)


def contacts(
    source, side, leg, floor, fast=(0.85, 1.25), high=((0.01, 0.0115), (0.014, 0.018))
):
    """When the heel and the ball are down, from speed and height with some slack to leave."""
    out = []
    ankle, toe = source[LONG[side] + "Foot"], source[LONG[side] + "ToeBase"]
    turn = source.turns(LONG[side] + "Foot")
    heel = ankle + turn @ np.array([0, -0.045, -0.035]) * leg / 0.6
    for point, ground, near in (
        (heel, floor["heel"], high[0]),
        (toe, floor["toe"], high[1]),
    ):
        v = np.linalg.norm(np.gradient(point, source.step, axis=0), axis=1) / leg
        h = (point[:, 1] - ground) / leg
        on, down = np.zeros(len(v), bool), False
        for i in range(len(v)):
            down = v[i] < fast[int(down)] and h[i] < near[int(down)]
            on[i] = down
        out.append(clean(on, source.step))
    return out


def floors(source, side, leg):
    """The height of heel and toe over the floor when they stand."""
    ankle, toe = source[LONG[side] + "Foot"], source[LONG[side] + "ToeBase"]
    turn = source.turns(LONG[side] + "Foot")
    heel = ankle + turn @ np.array([0, -0.045, -0.035]) * leg / 0.6
    return {"heel": np.quantile(heel[:, 1], 0.12), "toe": np.quantile(toe[:, 1], 0.12)}


def bridge(value, held, step, quick=0.13):
    """A correction known while `held`, carried across the gaps with matching slopes."""
    out = value.copy()
    spans = runs(held)
    if not spans:
        return np.zeros_like(value)
    for (_, b), (c, _) in pairwise(spans):
        n = c - b
        t = (np.arange(b, c + 1) - b)[:, None] / n
        out[b : c + 1] = value[b] + (value[c] - value[b]) * smooth(t)
        # Height goes back to the capture's own as soon as the foot is free.
        away = min(quick, 0.5 * n * step)
        clock = np.arange(n + 1) * step
        out[b : c + 1, 1] = value[b, 1] * (1 - smooth(clock / away)) + value[
            c, 1
        ] * smooth(1 - (n * step - clock) / away)
    out[: spans[0][0]] = value[spans[0][0]]
    out[spans[-1][1] :] = value[spans[-1][1]]
    return out


def plant(source, body, side, scale, flats, down, floor_ankle):
    """The path of the ankle and the turns of foot and toes, with every contact fixed to the floor.

    `down` is when heel and ball touch. Returns world turns and the ankle.
    """
    sole = Sole(body, side)
    step = source.step
    names = LONG[side] + "Foot", LONG[side] + "ToeBase"
    foot = source.turns(names[0]) @ flats[0].T
    toes = source.turns(names[1]) @ flats[1].T
    # The source points its foot along +Z at rest, and ours turns out a little.
    out = about_y(np.arctan2(sole.along[0], sole.along[2]))
    foot, toes = foot @ out.T, toes @ out.T
    ankle = source[names[0]] * scale
    ankle[:, 1] = (source[names[0]][:, 1] - floor_ankle) * scale + sole.ankle[1]
    heel_on, ball_on = down
    both = heel_on & ball_on

    # A foot that is flat is level and keeps one heading. Come to that
    # gently, and hold the toes level for as long as the ball is down.
    level = about_y(yaw(foot))
    hold = level.copy()
    for a, b in runs(both):
        hold[a : b + 1] = about_y(yaw(mean_turn(foot[a : b + 1])[None]))
    ease = lambda on, wide: smooth(gaussian_filter1d(on.astype(float), wide / step))
    ground = level.copy()
    spans = runs(both)
    for (_, b), (c, _) in pairwise(spans):
        t = smooth(np.linspace(0, 1, c - b + 1))
        ground[b : c + 1] = mix(
            np.repeat(hold[b : b + 1], len(t), 0),
            np.repeat(hold[c : c + 1], len(t), 0),
            t,
        )
    for a, b in spans:
        ground[a : b + 1] = hold[a : b + 1]
    if spans:
        ground[: spans[0][0]] = hold[spans[0][0]]
        ground[spans[-1][1] :] = hold[spans[-1][1]]
    # Heading locks for the whole stance, pitch and roll only while flat.
    stance = heel_on | ball_on
    change = np.swapaxes(level, 1, 2) @ foot
    turned = mix(level, ground, ease(stance, 0.03))
    foot = turned @ mix(
        change, np.repeat(np.eye(3)[None], len(foot), 0), ease(both, 0.022)
    )
    toe_level = about_y(yaw(toes))
    toe_change = np.swapaxes(toe_level, 1, 2) @ toes
    toes = mix(toe_level, ground, ease(stance, 0.03)) @ mix(
        toe_change, np.repeat(np.eye(3)[None], len(foot), 0), ease(ball_on, 0.02)
    )
    # The captured foot is longer, so it lifts its ankle further for the same
    # turn. Roll ours up until the ankle is as high as it should be.
    side_axis = np.cross(sole.along, Y)
    back = foot @ (sole.ankle - sole.joint)
    level_axis = foot @ side_axis
    rise = ankle[:, 1] - sole.joint[1]
    size = np.hypot(back[:, 1], np.linalg.norm(back[:, [0, 2]], axis=1))
    rolling = ball_on & ~heel_on
    # Past that it stands on its toes alone, and the ball has left the floor.
    tip = rise - size * np.sin(
        np.arcsin(np.clip(back[:, 1] / size, -1, 1)) + np.radians(22)
    )
    for a, b in runs(rolling):
        gone = np.flatnonzero(
            (rise[a : b + 1] > 0.97 * size[a : b + 1]) | (tip[a : b + 1] > 0.004)
        )
        if len(gone) and gone[0] > 0.04 / step:
            ball_on[a + gone[0] : b + 1] = False
    rolling, stance = ball_on & ~heel_on, heel_on | ball_on
    more = np.zeros(len(ankle))
    for a, b in runs(ball_on):
        # From where the captured ankle is lowest, follow it up.
        ahead = np.flatnonzero(rolling[a : b + 1])
        if not len(ahead) or not both[a : b + 1].any():
            continue
        low = a + int(ankle[a : a + ahead[0] + 1, 1].argmin())
        base = min(sole.ankle[1], ankle[low, 1])
        need = np.arcsin(np.clip((rise + sole.ankle[1] - base) / size, -1, 0.94))
        flat = np.arcsin(np.clip(back[:, 1] / size, -1, 1))
        more[low : b + 1] = np.clip(need - flat, 0, np.radians(22))[low : b + 1]
    lead = round(0.07 / step)
    keep = np.zeros(len(more), bool)
    for a, b in runs(rolling):
        n = min(lead, len(more) - 1 - b)
        more[b + 1 : b + 1 + n] = more[b] * (1 - smooth(np.arange(1, n + 1) / lead))
    # It builds up while the heel still touches, or the knee would jump.
    more = gaussian_filter1d(more, 0.022 / step)
    for a, b in runs(rolling):
        early = np.flatnonzero(more[max(a - 3 * lead, 0) : a] > np.radians(2))
        if len(early):
            heel_on[max(a - 3 * lead, 0) + early[0] : a] = False
        later = min(b + 1 + 2 * lead, len(more))
        before = max(a - 3 * lead, 0)
        keep[before:later] = True
    more = more * keep
    foot = Rotation.from_rotvec(-level_axis * more[:, None]).as_matrix() @ foot

    # Toes never bend down past the sole, or further up than skin allows.
    bend = np.arcsin(
        np.clip(
            (np.swapaxes(foot, 1, 2) @ (toes @ sole.along[:, None]))[:, 1, 0], -1, 1
        )
    )
    limit = np.clip(bend, np.radians(-12), np.radians(58))
    toes = toes @ Rotation.from_rotvec(side_axis * (limit - bend)[:, None]).as_matrix()

    # Where the anchor of each contact is, and where the capture has it.
    spots = {
        "heel": sole.points[sole.heel].mean(0),
        "ball": sole.joint,
    }
    offset = np.zeros_like(ankle)
    held = np.zeros(len(ankle), bool)
    for a, b in runs(stance):
        flat = both[a : b + 1]
        middle = a + int(np.flatnonzero(flat).mean()) if flat.any() else (a + b) // 2
        base = ankle[middle] * [1, 0, 1] + [0, sole.ankle[1], 0]
        for i in range(a, b + 1):
            spot = spots["heel"] if heel_on[i] and not ball_on[i] else spots["ball"]
            still = base + ground[middle] @ (spot - sole.ankle)
            offset[i] = still - foot[i] @ (spot - sole.ankle) - ankle[i]
            held[i] = True
    offset = bridge(offset, held, step)
    ankle = ankle + offset

    # Nothing goes under the floor, and what carries weight touches it.
    low = sole.place(ankle, foot, toes)[:, :, 1].min(1)
    lift = np.maximum(-low, 0)
    lift = np.where(stance, -low, lift)
    lift = np.maximum(
        gaussian_filter1d(lift, 0.012 / step), np.where(stance, -low, -low.clip(max=0))
    )
    ankle[:, 1] += lift
    return {
        "ankle": ankle,
        "foot": foot @ sole.rest[0],
        "ball": toes @ sole.rest[1],
        "heel_on": heel_on,
        "ball_on": ball_on,
        "sole": sole,
    }


def legs(source, body, pelvis, middle, feet, reach=0.9985, ride=True):
    """Both legs from hip to planted ankle. Lowers the hips where a leg would not reach."""
    index = body.index
    step = source.step
    mid = (body.at("thigh_l") + body.at("thigh_r")) / 2
    turned = pelvis @ body.rot("pelvis").T
    lengths = {
        s: (
            np.linalg.norm(body.at("calf_" + s) - body.at("thigh_" + s)),
            np.linalg.norm(body.at("foot_" + s) - body.at("calf_" + s)),
        )
        for s in SIDES
    }

    # Our heel is short, so a step lands a little far. Carry the hips just
    # far enough forward that neither leg has to stretch more than the other.
    def short(ahead):
        most = 0.0
        for s in SIDES:
            d = (
                middle
                + [0, 0, ahead]
                + turned @ (body.at("thigh_" + s) - mid)
                - feet[s]["ankle"]
            )
            most = max(most, (np.linalg.norm(d, axis=1) / sum(lengths[s])).max())
        return most

    middle = middle + [
        0,
        0,
        min(np.arange(-0.01, 0.0101, 0.002), key=short) if ride else 0,
    ]
    hips = {s: middle + turned @ (body.at("thigh_" + s) - mid) for s in SIDES}
    drop = np.zeros(len(middle))
    for s in SIDES:
        d = hips[s] - feet[s]["ankle"]
        most = sum(lengths[s]) * reach
        across = d[:, 0] ** 2 + d[:, 2] ** 2
        drop = np.maximum(drop, d[:, 1] - np.sqrt(np.maximum(most**2 - across, 1e-6)))
    wide = max(1, round(0.05 / step))
    eased = gaussian_filter1d(maximum_filter1d(drop, 2 * wide + 1), wide / 2)
    middle = middle - eased[:, None] * Y
    out = {}
    for s in SIDES:
        a, b = lengths[s]
        hip = middle + turned @ (body.at("thigh_" + s) - mid)
        ankle = feet[s]["ankle"]
        d = ankle - hip
        far = np.clip(np.linalg.norm(d, axis=1), 0.05, (a + b) * 0.9995)
        axis = unit(d)
        # The knee hinges about the captured thigh's own side.
        side = source.turns(LONG[s] + "UpLeg") @ X * 0.5
        side = side + source.turns(LONG[s] + "Leg") @ X * 0.5
        ahead = unit(np.cross(axis, side))
        ahead = np.where((ahead @ Z)[:, None] < -0.9, -ahead, ahead)
        along = (a * a - b * b + far * far) / (2 * far)
        out_of = np.sqrt(np.maximum(a * a - along * along, 0))
        knee = hip + axis * along[:, None] + ahead * out_of[:, None]
        still = {k: body.at(k + "_" + s) for k in ("thigh", "calf", "foot")}
        for bone, v, rest in (
            ("thigh", knee - hip, still["calf"] - still["thigh"]),
            ("calf", ankle - knee, still["foot"] - still["calf"]),
        ):
            name = f"{bone}_{s}"
            out[name] = frame(v, side) @ frame(rest, X).T @ body.rot(name)
        out["foot_" + s] = feet[s]["foot"]
        out["ball_" + s] = feet[s]["ball"]
    root = middle - turned @ (mid - body.at("pelvis"))
    assert index["pelvis"] >= 0
    return out, root, eased
