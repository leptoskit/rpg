"""All distances are metres. Atlas cells start at the top left."""

import math
from typing import NamedTuple


class Tree(NamedTuple):
    source: str
    centre: tuple[float, float, float]
    height: float
    width_px: int
    height_px: int
    left: int
    top: int
    columns: int
    count: int = 8

    @property
    def pitch(self):
        return self.height / self.height_px

    def cell(self, i):
        x = self.left + i % self.columns * self.width_px
        y = self.top + i // self.columns * self.height_px
        return x, y

    def offset(self, i):
        a = math.tau * i / 8
        x, y, z = self.centre
        return x * math.cos(a) + y * math.sin(a), z


SIZE = 2048
FAR = Tree("island_tree_01", (0.03, 0.175, 2.495), 5.25, 512, 448, 0, 0, 4)
BUSH = Tree("brush", (0, 0, 0.77), 1.86, 256, 256, 0, 896, 8)
SAPLING = Tree("sapling", (0, 0, 1.07), 2.34, 256, 448, 0, 1152, 4)
# Two closer views of the same crown use twice as many samples per metre.
NEAR = Tree("near", SAPLING.centre, SAPLING.height, 512, 896, 1024, 1152, 2, 2)
TREES = FAR, BUSH, SAPLING, NEAR
