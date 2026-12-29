"""One person of a recorded handover, as the joints of a skeleton.

The recordings hold the upper bodies of two people who stand and hand a thing
over. We put legs under them that stand still, with feet a little apart.
"""

import csv

import numpy as np
from markers import axes
from retarget import LONG, X, Y, Z, about_y, mix, yaw
from scipy.ndimage import gaussian_filter1d
from skeleton import SIDES, unit


def table(path):
    """The columns of one recording by person, part, kind and axis, and its times."""
    with open(path, encoding="utf-8-sig") as file:
        rows = list(csv.reader(file))
    data = np.array([[float(v or "nan") for v in row[3:]] for row in rows[1:]])
    for column in data.T:
        seen = np.isfinite(column)
        if seen.any() and not seen.all():
            column[~seen] = np.interp(data[~seen, 0], data[seen, 0], column[seen])
    places = {}
    for i, name in enumerate(rows[0][4:], 1):
        kind, *rest = name.split(":")
        who, part = rest[:2] if kind.startswith("Bone") else (rest[0], "")
        places[who, part, rest[-2], rest[-1]] = i
    return data, places


class Handover:
    """One of the two, who is `size` metres tall. File names have the giver first."""

    def __init__(self, path, who, size):
        data, places = table(path)
        self.step = (data[-1, 0] - data[0, 0]) / (len(data) - 1)
        smoothed = gaussian_filter1d(data, 0.015 / self.step, axis=0)
        kinds = {
            part: kind for w, part, kind, _ in places if w == who and "Pos" in kind
        }
        m = {
            part: smoothed[:, [places[who, part, kind, k] for k in "XYZ"]]
            for part, kind in kinds.items()
        }
        middle = lambda *names: sum(m[n] for n in names) / len(names)
        at, turn = {}, {}
        front, back = middle("LASI", "RASI"), middle("LPSI", "RPSI")
        pelvis = axes(x=m["LASI"] - m["RASI"], z=front - back)
        top, low = middle("CLAV", "C7"), middle("STRN", "T10")
        chest = axes(y=top - low, x=m["LSHO"] - m["RSHO"])
        head = axes(
            x=middle("LFHD", "LBHD") - middle("RFHD", "RBHD"),
            z=middle("LFHD", "RFHD") - middle("LBHD", "RBHD"),
        )
        count = len(data)
        between = lambda a, b, t: mix(a, b, np.full(count, t))
        root = middle("LASI", "RASI", "LPSI", "RPSI")
        turn["Hips"] = pelvis
        for k, name in enumerate(("Spine", "Spine1", "Spine2", "Spine3")):
            turn[name] = between(pelvis, chest, (k + 1) / 4)
            at[name] = root + (low - root) * (k + 1) / 4
        skull = middle("LFHD", "RFHD", "LBHD", "RBHD")
        for k, name in enumerate(("Neck", "Neck1")):
            turn[name] = between(chest, head, (k + 1) / 3)
            at[name] = top + (skull - top) * 0.4 * k
        at["Head"], turn["Head"] = top + (skull - top) * 0.7, head

        for s in SIDES:
            n, long, sign = s.upper(), LONG[s], 1 if s == "l" else -1
            shoulder, elbow = m[n + "UArm"], m[n + "FArm"]
            wrist = middle(n + "WRA", n + "WRB")
            at[long + "Shoulder"] = m["CLAV"] + chest @ X * sign * 0.02
            at[long + "Arm"], at[long + "ForeArm"] = shoulder, elbow
            at[long + "Hand"] = wrist
            turn[long + "Shoulder"] = axes(
                x=(shoulder - at[long + "Shoulder"]) * sign, y=chest @ Y
            )
            # The elbow shows its hinge where it bends. A straight arm hangs.
            hinge = np.cross(unit(elbow - shoulder), unit(wrist - elbow))
            hinge = unit(hinge - chest @ X * 0.12)
            turn[long + "Arm"] = axes(x=(elbow - shoulder) * sign, y=-hinge * sign)
            turn[long + "ForeArm"] = axes(x=(wrist - elbow) * sign, y=-hinge * sign)
            # The thumb's side of the wrist has the first marker.
            turn[long + "Hand"] = axes(
                x=(m[n + "FIN"] - wrist) * sign, z=m[n + "WRA"] - m[n + "WRB"]
            )

        # Legs in the shares of a grown-up's height, straight at the usual height
        # of the hips: whoever sways on straight legs moves the hips on a bow.
        wide = np.linalg.norm(m["LASI"] - m["RASI"], axis=1).mean()
        leg = 0.48 * size
        ankle = np.median(root[:, 1]) - 0.05 - leg * 0.995
        heading = about_y(yaw(pelvis))
        still = heading[count // 2]
        spot = root.mean(0) * [1, 0, 1]
        for s in SIDES:
            long, sign = LONG[s], 1 if s == "l" else -1
            hip = root + pelvis @ np.array([sign * 0.33 * wide, -0.05, 0.0])
            foot = spot + still @ np.array([sign * 0.45 * wide, 0, -0.02])
            foot = np.repeat((foot + [0, ankle, 0])[None], count, 0)
            way = foot - hip
            far = np.minimum(np.linalg.norm(way, axis=1, keepdims=True), leg * 0.9995)
            out = unit(np.cross(unit(way), still @ X) * -1)
            bend = np.sqrt((leg / 2) ** 2 - (far / 2) ** 2)
            out = out * np.sign((out @ (still @ Z))[:, None])
            knee = hip + unit(way) * far / 2 + out * bend
            at[long + "UpLeg"], at[long + "Leg"], at[long + "Foot"] = hip, knee, foot
            left = np.repeat((still @ X)[None], count, 0)
            turn[long + "UpLeg"] = axes(y=hip - knee, x=left)
            turn[long + "Leg"] = axes(y=knee - foot, x=left)
            flat = still @ about_y(np.array(sign * 0.14))
            toe = np.array([0, -0.05, 0.13]) * size / 1.7
            at[long + "ToeBase"] = foot + flat @ toe
            for part in ("Foot", "ToeBase"):
                turn[long + part] = np.repeat(flat[None], count, 0)
        at["Hips"] = (at["LeftUpLeg"] + at["RightUpLeg"]) / 2
        # The thing itself, for whoever has to meet it.
        thing = [places["object", "", "Position", k] for k in "XYZ"]
        self.thing = smoothed[:, thing] - [0, ankle - 0.07, 0]
        self.names = list(turn)
        self.at = np.stack([at[n] for n in self.names], 1) - [0, ankle - 0.07, 0]
        self.turn = np.stack([turn[n] for n in self.names], 1)

    def __getitem__(self, name):
        return self.at[:, self.names.index(name)]

    def turns(self, name):
        return self.turn[:, self.names.index(name)]
