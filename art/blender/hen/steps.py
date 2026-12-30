"""Clip timing at 30 Hz. The game supplies travel along the bird's forward axis."""

from math import pi, sin

# Frames per stride, forward travel in mm, planted frames and toe clearance.
GAITS = {"walk": (24, 304, 15, 39), "run": (14, 490, 6, 58)}
FRAMES = {"look": 36, "peck": 30, **{key: g[0] for key, g in GAITS.items()}, "flap_up": 30, "settle": 36}
LAND = 24


def ease(t):
    t = min(1, max(0, t))
    return t * t * (3 - 2 * t)


def stroke(start, end, frame):
    return ease((frame - start) / (end - start))


def travel(clip, frame):
    if clip not in GAITS:
        return 0
    frames, stride, _, _ = GAITS[clip]
    return frame * stride / frames


def step(clip, frame, sign):
    """Offsets are in mm relative to the travelling root. Return pitch in degrees."""
    if clip in GAITS:
        frames, stride, planted, lift = GAITS[clip]
        phase = (frame + (0 if sign == 1 else frames // 2)) % frames
        swing = max(0, (phase - planted) / (frames - planted))
        x = (0.5 * planted - phase) * stride / frames + stride * ease(swing)
        return (10 + x, 14 + lift * sin(pi * swing) ** 2, 28 * sin(2 * pi * swing) * sin(pi * swing))
    if clip in ("flap_up", "settle"):
        tuck = stroke(3, 10, frame) * (1 - stroke(15, LAND, frame)) if clip == "flap_up" else 0
        return 9 + sign * 25 - 60 * tuck, 14 + 65 * tuck, 47 * tuck
    return 10 + 95 * sign, 14, 0


def gaze(clip, frame):
    """Hold the eye in space through the first part of each step, then dart ahead."""
    frames, stride, _, _ = GAITS[clip]
    half = frames // 2
    phase = frame % half
    stop = 8 if clip == "walk" else 4
    return stride / frames * (stop / 2 - phase + half * stroke(stop, half, phase))


def approach(frame):
    """Final approach from above the eastern eave, in metres relative to touchdown."""
    t = min(frame / LAND, 1)
    return 1.32 * (1 - t), -0.49 * (1 - t) + 0.365 * sin(pi * t), 168 - 78 * ease(t)
