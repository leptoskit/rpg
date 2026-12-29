"""What a clip does on the skin, read back from the file that ships."""

import numpy as np
from feet import Sole, runs
from glb import read
from skeleton import FINGERS, SIDES, unit


def held(labels, name, times):
    on = np.zeros(len(times), bool)
    for label in labels:
        if label["name"] == name:
            on |= (times >= label["start"] - 1e-6) & (times <= label["end"] + 1e-6)
    return on


def angle(a, b):
    return np.degrees(np.arccos(np.clip((unit(a) * unit(b)).sum(-1), -1, 1)))


def clip(doc, data, name, body, loop):
    times, local, hips, labels = read(doc, data, name, body, rate=120)
    turn, at = body.world(local, hips)
    out = {"seconds": times[-1], "travel": hips[-1, 2] - hips[0, 2]}
    out["aside"] = hips[-1, 0] - hips[0, 0]
    slides, deep, knees = [], [], []
    for s in SIDES:
        sole = Sole(body, s)
        points = body.skin("Body", turn, at, sole.rows)
        heel, ball = (held(labels, f"{k}_{s}", times) for k in ("heel", "ball"))
        for a, b in runs(heel & ball):
            level = points[a : b + 1][:, sole.heel | sole.pad][:, :, [0, 2]]
            slides.append(np.linalg.norm(level - level.mean(0), axis=2).max(0))
        deep.append(-points[:, :, 1].min(1))
        i = [body.index[b + "_" + s] for b in ("thigh", "calf", "foot")]
        knee = angle(at[:, i[1]] - at[:, i[0]], at[:, i[2]] - at[:, i[1]])
        knees.append(knee)
    out["slide"] = float(np.max([v.max() for v in slides])) * 1000 if slides else 0.0
    out["slide_median"] = (
        float(np.median(np.concatenate(slides))) * 1000 if slides else 0.0
    )
    out["deepest"] = float(np.max(deep)) * 1000
    step = times[1] - times[0]
    speed = np.abs(np.diff(np.array(knees), axis=1)) / step
    pop = np.abs(np.diff(np.array(knees), 2, axis=1)[:, 4:-4:4]) / step
    out["knee_speed"] = float(speed.max())
    out["knee_jerk"] = float(pop.max()) if pop.size else 0.0
    out["knee_least"] = float(np.min(knees))
    # Half a second on either side a hand is on its way to the leg.
    near = [
        {**one, "start": one["start"] - 0.6, "end": one["end"] + 0.5} for one in labels
    ]
    resting = np.stack([held(near, f"hand_{s}", times) for s in SIDES], 1)
    out["arms"] = clearance(body, turn[::4], at[::4], resting[::4])
    if loop:
        away = np.swapaxes(local[0], 1, 2) @ local[-1]
        cos = (np.trace(away, axis1=1, axis2=2) - 1) / 2
        out["seam"] = float(np.degrees(np.arccos(np.clip(cos, -1, 1))).max())
    return out


def shell(body):
    """The skin of forearms and hands."""
    _, bones, weights, _ = body.parts["Body"]
    lead = np.array(body.names)[bones[np.arange(len(bones)), weights.argmax(1)]]
    limbs = ("lowerarm", "hand", *FINGERS)
    arm = np.array([name.startswith(limbs) for name in lead])
    left = np.array([name.endswith("_l") for name in lead])
    rows = {"l": np.flatnonzero(arm & left)[::4], "r": np.flatnonzero(arm & ~left)[::4]}
    return rows


# Trunk and thighs as rounded rods, in shares of the hips' height: from a bone,
# to a bone, the two radii, and how far each end sits to the side. The skin under clothes is cut away
# and the clothes move by themselves, so neither can say where the body is.
RODS = (
    ("thigh", "calf", 0.105, 0.075),
    ("pelvis", "spine_02", 0.125, 0.115),
    ("spine_02", "spine_03", 0.125, 0.135),
)


def rods(body):
    size = body.at("pelvis")[1]
    for a, b, wide, narrow in RODS:
        for s in SIDES:
            if a == "thigh":
                yield s, f"{a}_{s}", f"{b}_{s}", wide * size, narrow * size, 0.0
            else:
                out = 0.055 * size * (1 if s == "l" else -1)
                yield s, a, b, wide * size, narrow * size, out


def gaps(body, turn, at, resting=None):
    """How far forearm and hand stay outside the body: frames x sides, in metres.

    A hand that is `resting`, for frames x sides, may touch a thigh.
    """
    rows = shell(body)
    out = np.full((len(turn), 2), np.inf)
    for k, s in enumerate(SIDES):
        arm = body.skin("Body", turn, at, rows[s])
        for _, a, b, wide, narrow, aside in rods(body):
            i, j = body.index[a], body.index[b]
            shift = (turn[:, i] @ body.rest[i].T)[:, :, 0] * aside
            start, end = at[:, i] + shift, at[:, j] + shift
            along = end - start
            t = np.einsum("fnk,fk->fn", arm - start[:, None], along)
            t = np.clip(t / (along**2).sum(1)[:, None], 0, 1)
            near = start[:, None] + along[:, None] * t[..., None]
            gap = np.linalg.norm(arm - near, axis=2) - (wide + (narrow - wide) * t)
            if resting is not None and a.startswith("thigh"):
                gap[resting[:, k]] = np.inf
            out[:, k] = np.minimum(out[:, k], gap.min(1))
    return out


def clearance(body, turn, at, resting):
    return float(gaps(body, turn, at, resting).min()) * 1000
