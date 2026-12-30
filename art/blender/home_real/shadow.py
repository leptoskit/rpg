"""Measure solar bearing from the shadow, independently of the light metadata."""

import math
import subprocess
import sys
from pathlib import Path


def bearing(path):
    raw = subprocess.check_output(["magick", path, "-depth", "8", "rgb:-"], timeout=15)
    if len(raw) != 960 * 540 * 3:
        raise ValueError("Use the 960 by 540 stick camera")
    # Intersect each centre-line pixel with the ground, allowing for the camera tilt.
    f = 270 / math.tan(math.radians(14))
    hits = []
    for col in range(300, 681, 10):
        rows = []
        for row in range(60, 440):
            idx = 3 * (row * 960 + col)
            r, _g, b = raw[idx : idx + 3]
            if b > r + 4:
                rows.append(row)
        if not rows:
            raise ValueError(f"No shadow in column {col}")
        t = (270 - (min(rows) + max(rows) + 1) * 0.5) / f
        x = (col + 0.5 - 480) * math.hypot(10, 1.2) / (f * (1 - 0.12 * t))
        y = -1.2 + (1.2 + 10 * t) / (1 - 0.12 * t)
        hits.append((x, y))
    x = sum(x for x, y in hits) / len(hits)
    slope = sum((u - x) * v for u, v in hits) / sum((u - x) ** 2 for u, v in hits)
    azimuth = math.degrees(math.atan2(1, slope)) + 180
    print(f"{path.name} sun {azimuth:.2f} degrees")
    if abs(azimuth - 247) > 0.5:
        raise ValueError("Shadow misses bearing 67")


if __name__ == "__main__":
    for renderer in ("cycles", "engine"):
        bearing(Path(sys.argv[1]) / f"{renderer}_stick.png")
