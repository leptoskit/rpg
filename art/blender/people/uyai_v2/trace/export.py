"""Write the fit file from the snapped traces: outlines, lid loops, soft lines and marks.

python export.py <work>
"""

import json
import sys
from pathlib import Path

import numpy as np
import snap

work = Path(sys.argv[1]).resolve()
T = {
    k: np.array(v)[:, :2]
    for k, v in json.loads((work / "trace/traces.json").read_text()).items()
}


def arc(*names, spacing=3.0, closed=False):
    p = np.vstack([T[n] for n in names])
    return snap.thin(p, spacing, closed).round(1).tolist()


def ring(upper, lower):
    """Upper margin, then the lower one back to the start."""
    loop = np.vstack((T[upper], T[lower][::-1]))
    return snap.thin(loop, 2.5, True).round(1).tolist()


def rows(points, per=6):
    out = []
    for i in range(0, len(points), per):
        out.append(
            "    " + ", ".join(f"[{x}, {y}]" for x, y in points[i : i + per]) + ","
        )
    return "\n".join(out)


def entry(name, points):
    return f"{name} = [\n{rows(points)}\n]\n"


MARKS = {
    "front": {
        17: (215, 296.7),
        18: (238.3, 275.7),
        19: (263, 271.8),
        20: (288.3, 276.7),
        21: (318.3, 290),
        22: (391.7, 291.7),
        23: (421.7, 279),
        24: (447, 275.7),
        25: (471.7, 279),
        26: (501.7, 300),
        27: (358, 322),
        33: (360, 430.5),
        36: (232, 333.7),
        39: (314, 343.5),
        42: (404, 344.1),
        45: (481.5, 341.1),
        48: (301.7, 481.5),
        50: (348, 455.8),
        51: (360.5, 458.2),
        52: (372.5, 455.6),
        54: (421.7, 479.3),
        57: (361, 501.8),
        62: (360, 478.5),
        66: (360, 479),
        73: (150, 321),
        74: (560, 324),
        75: (185, 448),
        76: (522, 449),
        77: (138.5, 350),
        78: (573, 350),
    },
    "three": {
        17: (962.8, 285.6),
        19: (1015.6, 268.3),
        21: (1082.2, 285.6),
        22: (1140.6, 288.3),
        24: (1179.4, 273.9),
        33: (1118, 424.8),
        36: (988, 333.9),
        39: (1061, 341.1),
        42: (1141, 340.2),
        45: (1200, 333.1),
        48: (1051.1, 478.8),
        50: (1113, 451.6),
        51: (1125.5, 453.2),
        52: (1134.5, 451.4),
        54: (1159.5, 474.3),
        57: (1114, 499.6),
        62: (1121, 474),
        73: (821, 322),
        75: (862, 447),
        77: (798.5, 352),
    },
    "side": {
        30: (1915.2, 399),
        33: (1895, 425),
        36: (1817.5, 333.5),
        48: (1860, 478.3),
        51: (1908.3, 452),
        57: (1900.6, 488),
        62: (1897.5, 472.7),
        73: (1590, 320.5),
        75: (1634, 452),
        77: (1558.5, 352),
    },
}

out = [
    """# Uyai's head, second version. Everything is in pixels of target_uyai_turnaround.png
# (1983 x 793), traced on crops four to ten times the size and snapped to the
# drawing's own edges. The jaw is the upper edge of the shadow it throws on the
# neck. A lid is the lower edge of its lash band, read by hand at ten times.
[views]
front = [0, 0, 690, 793]
three = [680, 0, 650, 793]
side = [1330, 0, 653, 793]
# Pixels per millimetre at the eyes. At 3.05 the outer corners of the eyes are
# 82 mm apart and the mouth 39 mm wide, the top of the ranges for a girl of four.
scale = 3.05
# What the fit starts from. It finds the angles itself.
cameras = [[0, 0, 0, 3.05, 358, 337], [28, 0, 0, 3.05, 1101, 335], [88, 0, 0, 3.05, 1836, 334]]

[outlines]
controls = 190
bend = 5.0
# The middle of each iris in the front view, her left eye first.
pupils = [[438.2, 333.9], [278.3, 330.5]]
"""
]
out.append("\n[outlines.front]\n")
out.append(entry("jaw_right", arc("front jaw_right", "front chin_right")))
out.append(entry("jaw_left", arc("front chin_left", "front jaw_left")))
out.append(entry("wing_right", arc("front wing_right", spacing=2)))
out.append(entry("wing_left", arc("front wing_left", spacing=2)))
out.append(entry("tip", arc("front tip", spacing=2)))
out.append("\n[outlines.three]\n")
out.append(entry("cheek_far", arc("three cheek_far")))
# The near jaw alone. The edge under the ear belongs to the neck, which the
# drawing turns less than the head, so it is only shown.
out.append(entry("jaw_near", arc("three chin_near")))
out.append(entry("wing_near", arc("three wing_near", spacing=2)))
out.append(entry("wing_far", arc("three wing_far", spacing=2)))
out.append(entry("tip", arc("three tip", spacing=2)))
out.append("\n[outlines.side]\n")
out.append(entry("forehead", arc("side forehead")))
out.append(entry("nose", arc("side nose", spacing=2.5)))
out.append(entry("upper", arc("side upper", spacing=2)))
out.append(entry("lower", arc("side lower", spacing=2)))
out.append(entry("chin", arc("side chin")))
out.append("""
# The scalp, where the drawing lets it be seen or guessed: the parting in the
# front view, and the hair less about 4 mm above the forehead in profile.
[outlines.scalp]
front = [[332, 41], [346, 39.5], [360, 39], [374, 39.5], [388, 41]]
side = [[1851, 128], [1841, 107], [1826, 90], [1810, 79], [1781, 63], [1751, 54], [1721, 42], [1691, 36]]

# Each lid margin is one closed loop of the mesh, named by two neighbours on it.
[outlines.lids.front]
""")
out.append(
    f"right = [[1963, 609], [\n{rows(ring('front lid_right_upper', 'front lid_right_lower'))}\n]]\n"
)
out.append(
    f"left = [[4163, 2850], [\n{rows(ring('front lid_left_upper', 'front lid_left_lower'))}\n]]\n"
)
out.append("""
[soft]
reach = 4.0
steps = 4

[[soft.line]]
name = "lid right"
lid = "right"
""")
out.append(entry("three", ring("three lid_near_upper", "three lid_near_lower")))
out.append("""
[[soft.line]]
name = "lid left"
lid = "left"
""")
out.append(entry("three", ring("three lid_far_upper", "three lid_far_lower")))
out.append("""
# Where the colour of the lips ends, and the line where they meet.
[[soft.line]]
name = "lip edge"
marks = [48, 49, 50, 51, 52, 53, 54, 55, 56, 57, 58, 59]
closed = true
reach = 6.0
""")
out.append(
    entry(
        "front",
        snap.thin(
            np.vstack((T["front lip_upper"], T["front lip_lower"][::-1])), 3, True
        )
        .round(1)
        .tolist(),
    )
)
out.append(
    entry(
        "three",
        snap.thin(
            np.vstack((T["three lip_upper"], T["three lip_lower"][::-1])), 3, True
        )
        .round(1)
        .tolist(),
    )
)
out.append("""
[[soft.line]]
name = "lips meet"
marks = [60, 61, 62, 63, 64, 65, 66, 67]
reach = 6.0
""")
out.append(entry("front", arc("front lips_meet")))
out.append(entry("three", arc("three lips_meet")))
for view, marks in MARKS.items():
    out.append(f"\n[marks.{view}]\n")
    out.extend(f"{k} = [{x}, {y}]\n" for k, (x, y) in marks.items())
out.append(
    "\n# For drawing over the clay only. The fit does not read these.\n[shown]\n"
)
for name in (
    "front brow_right",
    "front brow_left",
    "three jaw_near",
    "three brow_near",
    "three brow_far",
    "side brow",
    "side wing",
    "side lip_upper",
    "side lip_lower",
    "side lips_meet",
    "side lid_upper",
    "side lid_lower",
):
    out.append(entry('"' + name + '"', arc(name)))
out.append(
    "\n# The outer edge of each ear. The ears are laid on these after the head is fitted.\n[ears]\n"
)
for key, name in (
    ("front_right", "front ear_right"),
    ("front_left", "front ear_left"),
    ("three", "three ear"),
    ("side", "side ear"),
):
    out.append(entry(key, arc(name)))
out.append(
    "\n# Where the hair begins on the forehead and the temple. The fit does not read it.\n[hairline]\n"
)
for view in ("front", "three", "side"):
    out.append(entry(view, arc(view + " hairline", spacing=6.0)))
(Path(__file__).resolve().parents[1] / "fit.toml").write_text("".join(out))
print("written", sum(len(v) for v in MARKS.values()), "marks")
