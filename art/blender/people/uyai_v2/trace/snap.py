"""Snap rough guide lines on to the edges of the drawing.

A guide is a few points read off an enlarged crop. Each sample of the guide may
slide along its normal by up to ``reach`` pixels. Dynamic programming picks the
smoothest path through the strongest edge. The normal is the left of travel
turned as in outline.resample: (dy, -dx).
"""

import cv2
import numpy as np
from PIL import Image

BACKGROUND = np.array([193.5, 186.7, 183.2])


def channels(drawing, sigma=1.2):
    rgb = np.asarray(Image.open(drawing).convert("RGB"), np.float32)
    lab = cv2.cvtColor(rgb / 255, cv2.COLOR_RGB2Lab)
    blur = lambda a, s=sigma: cv2.GaussianBlur(a, (0, 0), s)
    out = {
        "lum": blur(lab[:, :, 0]),
        "a": blur(lab[:, :, 1]),
        "b": blur(lab[:, :, 2]),
        "bg": blur(np.linalg.norm(rgb - BACKGROUND, axis=2)),
        # Lips are pinker than the skin round them: more red, less yellow.
        "lip": blur(lab[:, :, 1] - 0.55 * lab[:, :, 2], 1.6),
        "soft": blur(lab[:, :, 0], 2.5),
    }
    return out


def sample(image, points):
    x, y = points[..., 0], points[..., 1]
    h, w = image.shape
    x0 = np.clip(np.floor(x).astype(int), 0, w - 2)
    y0 = np.clip(np.floor(y).astype(int), 0, h - 2)
    fx, fy = np.clip(x - x0, 0, 1), np.clip(y - y0, 0, 1)
    top = image[y0, x0] * (1 - fx) + image[y0, x0 + 1] * fx
    low = image[y0 + 1, x0] * (1 - fx) + image[y0 + 1, x0 + 1] * fx
    return top * (1 - fy) + low * fy


def resample(points, spacing, closed=False):
    p = np.asarray(points, float)
    if closed:
        p = np.vstack((p, p[:1]))
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    count = max(2, round(s[-1] / spacing) + 1)
    t = np.linspace(0, s[-1], count)
    if closed:
        t = t[:-1]
    q = np.column_stack([np.interp(t, s, p[:, k]) for k in (0, 1)])

    def at(u):
        if closed:
            u = np.mod(u, s[-1])
        return np.column_stack([np.interp(u, s, p[:, k]) for k in (0, 1)])

    d = at(t + 3) - at(t - 3)
    n = np.column_stack((d[:, 1], -d[:, 0]))
    return q, n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)


def snap(
    image,
    guide,
    *,
    kind,
    reach=8.0,
    spacing=2.0,
    stiff=1.5,
    closed=False,
    step=0.5,
    keep=0.0,
):
    """kind: 'rise' (value grows along the normal), 'fall', 'dark' or 'bright' line.

    ``keep`` pulls towards the guide, per pixel of offset, for weak edges.
    """
    q, n = resample(guide, spacing, closed)
    offsets = np.arange(-reach, reach + step / 2, step)
    grid = q[:, None] + offsets[None, :, None] * n[:, None]
    value = sample(image, grid)
    if kind in ("rise", "fall"):
        ahead = sample(image, grid + n[:, None])
        behind = sample(image, grid - n[:, None])
        score = (ahead - behind) / 2
        if kind == "fall":
            score = -score
    elif kind == "edge":
        ahead = sample(image, grid + n[:, None])
        behind = sample(image, grid - n[:, None])
        score = np.abs(ahead - behind) / 2
    elif kind == "dark":
        ahead = sample(image, grid + 2 * n[:, None])
        behind = sample(image, grid - 2 * n[:, None])
        score = (ahead + behind) / 2 - value
    else:
        ahead = sample(image, grid + 2 * n[:, None])
        behind = sample(image, grid - 2 * n[:, None])
        score = value - (ahead + behind) / 2
    score = score / (np.percentile(np.abs(score), 95) + 1e-6)
    score = score - keep * np.abs(offsets)[None]
    m, k = score.shape
    jump = stiff * (offsets[:, None] - offsets[None, :]) ** 2
    best = np.zeros((m, k))
    back = np.zeros((m, k), int)
    best[0] = score[0]
    for i in range(1, m):
        total = best[i - 1][None, :] - jump
        back[i] = total.argmax(1)
        best[i] = score[i] + total.max(1)
    path = np.zeros(m, int)
    path[-1] = best[-1].argmax()
    for i in range(m - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    # Finer than the step, from the three scores round the choice.
    j = np.clip(path, 1, k - 2)
    rows = np.arange(m)
    a, b, c = score[rows, j - 1], score[rows, j], score[rows, j + 1]
    bend = a - 2 * b + c
    fine = np.where(bend < -1e-6, 0.5 * (a - c) / np.where(bend < -1e-6, bend, -1), 0)
    off = offsets[j] + np.clip(fine, -0.5, 0.5) * step
    strength = score[rows, j]
    return q + off[:, None] * n, strength, off


def thin(points, spacing=4.0, closed=False):
    """Fewer points, evenly spaced, for the fit file."""
    q, _ = resample(points, spacing, closed)
    return q
