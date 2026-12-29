"""Read a BVH take as joint positions and turns in metres, +Y up."""

import re
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation


class Take:
    """One take. `at` is frames x joints x 3 and `turn` is frames x joints x 3 x 3, both in the world."""

    def __init__(self, path, scale=0.01, first=0, last=None):
        text = Path(path).read_text()
        head, body = text.split("MOTION", 1)
        self.names, self.parents, offsets, channels = [], [], [], []
        stack = []
        for line in head.splitlines():
            word = line.split()
            if not word:
                continue
            if word[0] in ("ROOT", "JOINT", "End"):
                # Exporters put the performer in front of the joint: drop that.
                name = re.split(r"[:]", word[-1])[-1]
                if word[0] == "End":
                    name = self.names[stack[-1]] + "_end"
                self.names.append(name)
                self.parents.append(stack[-1] if stack else -1)
                offsets.append(None)
                channels.append([])
                stack.append(len(self.names) - 1)
            elif word[0] == "OFFSET":
                offsets[stack[-1]] = [float(v) for v in word[1:4]]
            elif word[0] == "CHANNELS":
                channels[stack[-1]] = word[2:]
            elif word[0] == "}":
                stack.pop()
        self.offsets = np.array(offsets) * scale
        rows = body.strip().splitlines()
        count = int(rows[0].split(":")[1])
        self.step = float(rows[1].split(":")[1])
        data = np.array(
            [row.split() for row in rows[2 : 2 + count][first:last]], dtype=float
        )
        frames, joints = len(data), len(self.names)
        self.at = np.zeros((frames, joints, 3))
        self.turn = np.zeros((frames, joints, 3, 3))
        column = 0
        for j, kinds in enumerate(channels):
            offset = np.repeat(self.offsets[j][None], frames, 0)
            turn = np.repeat(np.eye(3)[None], frames, 0)
            order, angles = "", []
            moved = [k for k in kinds if k.endswith("position")]
            if moved:
                offset = np.zeros((frames, 3))
            for kind in kinds:
                value = data[:, column]
                column += 1
                axis = "XYZ".index(kind[0])
                if kind.endswith("position"):
                    offset[:, axis] = value * scale
                else:
                    order += kind[0]
                    angles.append(value)
            if order:
                turn = Rotation.from_euler(
                    order, np.stack(angles, 1), degrees=True
                ).as_matrix()
            p = self.parents[j]
            if p < 0:
                self.at[:, j], self.turn[:, j] = offset, turn
            else:
                self.at[:, j] = self.at[:, p] + np.einsum(
                    "nij,nj->ni", self.turn[:, p], offset
                )
                self.turn[:, j] = self.turn[:, p] @ turn

        # Some exports of one session are +Z up and the rest +Y up. A person is
        # upright for most of a take, whichever way that is.
        tall = np.median(abs(self["Head"] - self["Hips"]), axis=0)
        if tall[2] > tall[1]:
            upright = np.array([[1.0, 0, 0], [0, 0, 1], [0, -1, 0]])
            self.at = self.at @ upright.T
            self.turn = upright @ self.turn

    def __getitem__(self, name):
        return self.at[:, self.names.index(name)]

    def turns(self, name):
        return self.turn[:, self.names.index(name)]
