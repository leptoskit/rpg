"""The Landing in village metres. Home takes over on the east side of the last turn."""

import json
import math

import numpy as np

ORIGIN = np.array([45.6, 97.7])
ANGLE = math.radians(238.5)
C, S = math.cos(ANGLE), math.sin(ANGLE)
ROTATION = np.array([[C, S], [-S, C]])
CUT = 62.0
SOUTH, NORTH = 104.0, 130.0
STATIONS = [-40, -29, -22, -15, -10, -6, -3, 0, 4.3]


def trail(y):
    return np.interp(y, STATIONS, [9, 7.6, 2.6, 4.1, 1.1, -0.51, -1.64, -1.58, -2.13])


def village(xy):
    return np.asarray(xy) @ ROTATION.T + ORIGIN


def local(xy):
    return (np.asarray(xy) - ORIGIN) @ ROTATION


def profile():
    """Soft shoulders run out onto the swept yard. The tangent east is horizontal."""
    y = np.arange(SOUTH, NORTH + 0.25, 0.5)
    t = y - 111.25
    h = 1.30 + (0.42 + 0.11 * np.sin(t * 0.78)) * (1 - np.exp(-0.16 * t**2))
    normal = np.column_stack([np.zeros_like(y), -np.gradient(h, y), np.ones_like(y)])
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    return np.column_stack([np.full_like(y, CUT), y, h]), normal


def publish(folder):
    points, normals = profile()
    data = {"space": "village metres, Z up", "vertices": points.tolist(), "normals": normals.tolist()}
    (folder / "home_join.json").write_text(json.dumps(data, separators=(",", ":")) + "\n")


def setback(quads, clearance):
    """Move whole tree profiles clear, including where the trail bends inside a quad."""
    x, y = quads[..., 0], quads[..., 1]
    left, right = x.min(axis=1), x.max(axis=1)
    lo, hi = y.min(axis=1), y.max(axis=1)
    bends = np.clip(STATIONS, lo[:, None], hi[:, None])
    centre = trail(bends)
    west = centre.min(axis=1) - right - clearance
    east = centre.max(axis=1) - left + clearance
    side = x.mean(axis=1) < trail(y.mean(axis=1))
    return np.where(side, np.minimum(0, west), np.maximum(0, east))
