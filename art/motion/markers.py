"""Read a C3D take of skin markers as the joints of a skeleton.

The names are those of the Biomech 57 set, or the ones `OTHER` brings to them.
A still take has every marker. The others lack some at knees, ankles, elbows and
wrists, which come from there.
"""

import re

import ezc3d
import numpy as np
from retarget import LONG, X, Y, Z, mix
from scipy.ndimage import gaussian_filter1d
from skeleton import SIDES, unit

# The markers that move as one with a bone, and the one they carry along.
CARRIED = {
    "FME": ("TH", "FTC", "FLE"),
    "TAM": ("TTC", "FAX", "SK", "FAL"),
    "HME": ("HGT", "UA", "HLE"),
}

# The names of the throwing set, after the letter for the side.
OTHER = {
    "FHD": "AH",
    "BHD": "PH",
    "SHO": "CAJ",
    "ELL": "HLE",
    "ELM": "HME",
    "WRL": "RSP",
    "WRM": "USP",
    "3MC": "HM2",
    "ASI": "IAS",
    "PSI": "IPS",
    "HEL": "FCC",
    "FM2": "FM1",
}
SPINE = {"C7": "CV7", "T8": "TV7", "STRN": "SJN", "XIPH": "SXS"}
PLATES = {
    "FLE": "TH",
    "FME": "TH",
    "FAL": "SK",
    "TAM": "SK",
    "HLE": "UP",
    "HME": "UP",
    "RSP": "FR",
    "USP": "FR",
}  # four markers on a plate that moves as one with the bone


def renamed(name):
    if name in SPINE:
        return SPINE[name]
    plate = re.fullmatch(r"([LR])(TH|SK|UP|FR)I?([1-4])", name)
    if plate:
        return "".join(plate.groups())
    return name[0] + OTHER.get(name[1:], name[1:])


def filled(path):
    along = np.arange(len(path))
    known = np.isfinite(path).all(1)
    return np.stack([np.interp(along, along[known], v[known]) for v in path.T], 1)


def points(path):
    """Every marker of a take in metres, +Y up, and seconds a frame."""
    take = ezc3d.c3d(str(path))
    about = take["parameters"]["POINT"]
    names = about["LABELS"]["value"]
    xyz = take["data"]["points"][:3].transpose(1, 2, 0)
    if about["UNITS"]["value"][0] == "mm":
        xyz = xyz / 1000
    step = 1 / about["RATE"]["value"][0]
    if "XIPH" in names:
        # What is thrown, two on the hips and those with no name are not used.
        idle = {"Ball", "LILC", "RILC"}
        use = [i for i, n in enumerate(names) if n not in idle and n[0] != "*"]
        names = [renamed(names[i]) for i in use]
        xyz = xyz[use]
        gone = ~np.isfinite(xyz).all(2)
        if gone.mean(1).max() > 0.05:
            raise ValueError(f"{path} has gaps")
        for i in np.flatnonzero(gone.any(1)):
            xyz[i] = filled(xyz[i])
    if np.isnan(xyz).any():
        raise ValueError(f"{path} has gaps")
    xyz = gaussian_filter1d(xyz, 0.012 / step, axis=1)
    return {n: xyz[i][:, [0, 2, 1]] * [1, 1, -1] for i, n in enumerate(names)}, step


def floor(paths):
    """The turn that makes the floor of a room level, from where someone stood in it.

    The axes of this room lean by more than two degrees. Each marker on a foot
    is as high over the floor in every take, wherever the person stood.
    """
    names = [s + k for s in "LR" for k in ("FCC", "FM1", "FM5")]
    rows, high = [], []
    for path in paths:
        m, _ = points(path)
        for k, name in enumerate(names):
            x, y, z = np.median(m[name], axis=0)
            rows.append([x, z, *np.eye(len(names))[k]])
            high.append(y)
    rows, high = np.array(rows), np.array(high)
    calm = np.diag([1e-3, 1e-3] + [0.0] * len(names)) * len(rows)
    fit = np.linalg.solve(rows.T @ rows + calm, rows.T @ high)
    normal = unit(np.array([-fit[0], 1.0, -fit[1]]))
    left = unit(np.cross(normal, Z))
    return np.stack([left, normal, np.cross(left, normal)])


def carried(still, moved, name):
    """Where a marker of the still take would be in another, from those around it."""
    if name[0] + "TH1" in moved:
        around = [f"{name[0]}{PLATES[name[1:]]}{k}" for k in range(1, 5)]
    else:
        around = [name[0] + k for k in CARRIED[name[1:]]]
    a = np.stack([still[k].mean(0) for k in around])
    b = np.stack([moved[k] for k in around], 1)
    middle = b.mean(1, keepdims=True)
    u, _, vt = np.linalg.svd(np.einsum("nki,kj->nij", b - middle, a - a.mean(0)))
    flip = np.ones((len(b), 3))
    flip[:, 2] = np.sign(np.linalg.det(u @ vt))
    turn = (u * flip[:, None]) @ vt
    return turn @ (still[name].mean(0) - a.mean(0)) + middle[:, 0]


def axes(**given):
    """World turns from two directions: the first is kept, the second squared to it."""
    (a, one), (b, two) = given.items()
    one = unit(one)
    two = unit(two - (two * one).sum(-1, keepdims=True) * one)
    have = {a: one, b: two}
    (c,) = {"x", "y", "z"} - {a, b}
    before = {"x": ("y", "z"), "y": ("z", "x"), "z": ("x", "y")}[c]
    have[c] = np.cross(have[before[0]], have[before[1]])
    return np.stack([have["x"], have["y"], have["z"]], -1)


class Markers:
    """A take of markers with the interface of `bvh.Take`: `names`, `at`, `turn` and `step`."""

    def __init__(self, path, still, level):
        m, self.step = points(path)
        m = {k: v @ level.T for k, v in m.items()}
        fixed, _ = points(still)
        for s in "LR":
            for name in PLATES if "LTH1" in m else CARRIED:
                if s + name not in m:
                    m[s + name] = carried(fixed, m, s + name)
        heels = (np.median(m[k][:, 1]) for k in ("LFCC", "RFCC"))
        sole = min(heels) - 0.03  # the marker sits this far over the floor
        m = {k: v - [0, sole, 0] for k, v in m.items()}
        middle = lambda *names: sum(m[n] for n in names) / len(names)
        at, turn = {}, {}

        front, back = middle("LIAS", "RIAS"), middle("LIPS", "RIPS")
        pelvis = axes(x=m["LIAS"] - m["RIAS"], z=front - back)
        wide = np.linalg.norm(m["LIAS"] - m["RIAS"], axis=1).mean()
        deep = np.linalg.norm(front - back, axis=1).mean()
        # Harrington and others, 2007: hip joints from the bones of the pelvis.
        for s, sign in (("l", 1), ("r", -1)):
            into = [
                sign * (0.33 * wide + 0.0073),
                -0.30 * wide - 0.0109,
                -0.24 * deep - 0.0099,
            ]
            at[LONG[s] + "UpLeg"] = front + pelvis @ np.array(into)
        at["Hips"], turn["Hips"] = (at["LeftUpLeg"] + at["RightUpLeg"]) / 2, pelvis

        top, low = middle("SJN", "CV7"), middle("SXS", "TV7")
        chest = axes(y=top - low, x=m["LCAJ"] - m["RCAJ"])
        head = axes(
            x=middle("LAH", "LPH") - middle("RAH", "RPH"),
            z=middle("LAH", "RAH") - middle("LPH", "RPH"),
        )
        count = len(front)
        between = lambda a, b, t: mix(a, b, np.full(count, t))
        root = middle("LIPS", "RIPS", "LIAS", "RIAS")
        for k, name in enumerate(("Spine", "Spine1", "Spine2", "Spine3")):
            turn[name] = between(pelvis, chest, (k + 1) / 4)
            at[name] = root + (low - root) * (k + 1) / 4
        for k, name in enumerate(("Neck", "Neck1")):
            turn[name] = between(chest, head, (k + 1) / 3)
        skull = middle("LAH", "RAH", "LPH", "RPH")
        at["Neck"], at["Neck1"] = top, top + (skull - top) * 0.4
        at["Head"], turn["Head"] = top + (skull - top) * 0.7, head

        across = np.linalg.norm(m["LCAJ"] - m["RCAJ"], axis=1).mean()
        for s in SIDES:
            n, long, sign = s.upper(), LONG[s], 1 if s == "l" else -1
            m_ = {k[1:]: v for k, v in m.items() if k[0] == n}
            shoulder = m_["CAJ"] - chest @ Y * 0.17 * across
            elbow = (m_["HLE"] + m_["HME"]) / 2
            wrist = (m_["RSP"] + m_["USP"]) / 2
            at[long + "Shoulder"] = m["SJN"] + chest @ X * sign * 0.02
            at[long + "Arm"], at[long + "ForeArm"], at[long + "Hand"] = (
                shoulder,
                elbow,
                wrist,
            )
            turn[long + "Shoulder"] = axes(
                x=(shoulder - at[long + "Shoulder"]) * sign, y=chest @ Y
            )
            # At rest arms point aside, palms down, with the outer elbow up.
            up = m_["HLE"] - m_["HME"]
            turn[long + "Arm"] = axes(x=(elbow - shoulder) * sign, y=up)
            turn[long + "ForeArm"] = axes(x=(wrist - elbow) * sign, y=up)
            turn[long + "Hand"] = axes(
                x=(m_["HM2"] - wrist) * sign, z=m_["RSP"] - m_["USP"]
            )
            knee = (m_["FLE"] + m_["FME"]) / 2
            ankle = (m_["FAL"] + m_["TAM"]) / 2
            at[long + "Leg"], at[long + "Foot"] = knee, ankle
            turn[long + "UpLeg"] = axes(
                y=at[long + "UpLeg"] - knee, x=(m_["FLE"] - m_["FME"]) * sign
            )
            turn[long + "Leg"] = axes(y=knee - ankle, x=(m_["FAL"] - m_["TAM"]) * sign)
            ball = (m_["FM1"] + m_["FM5"]) / 2
            foot = axes(z=ball - m_["FCC"], x=(m_["FM5"] - m_["FM1"]) * sign)
            at[long + "ToeBase"] = m_["FM1"] * 0.6 + m_["FM5"] * 0.4
            turn[long + "Foot"] = foot
            toes = m_["DP1"] - m_["FM1"] if "DP1" in m_ else ball - m_["FCC"]
            turn[long + "ToeBase"] = axes(z=toes, x=(m_["FM5"] - m_["FM1"]) * sign)
        self.names = list(turn)
        self.at = np.stack([at[n] for n in self.names], 1)
        self.turn = np.stack([turn[n] for n in self.names], 1)
        self.markers = m

    def __getitem__(self, name):
        return self.at[:, self.names.index(name)]

    def turns(self, name):
        return self.turn[:, self.names.index(name)]
