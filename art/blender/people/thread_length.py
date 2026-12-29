"""Measure changes in the yarn lengths on a rectangular cloth grid."""

import numpy as np


def strain(points, flat):
    """Measure every edge of a grid against its corresponding flat cut in metres."""
    for axis in range(2):
        pitch = np.linalg.norm(np.diff(flat, axis=axis), axis=2)
        if np.any(pitch <= 1e-8):
            raise ValueError("Collapsed thread in flat pattern")
        yield np.linalg.norm(np.diff(points, axis=axis), axis=2) / pitch - 1


def constrain(points, flat):
    """Resolve the residual stretch after contact, keeping all UVs fixed.

    Adjacent edges share their endpoints. Alternate even and odd pairs so
    that every correction moves both ends equally, with no privileged edge.
    """
    pairs = []
    for axis in range(2):
        rows = np.swapaxes(points, 0, axis)
        pitch = np.linalg.norm(np.diff(np.swapaxes(flat, 0, axis), axis=0), axis=2)
        for start in (0, 1):
            pairs.append((rows[start:-1:2], rows[start + 1 :: 2], pitch[start::2]))
    for iteration in range(900):
        for a, b, pitch in pairs:
            delta = b - a
            lengths = np.linalg.norm(delta, axis=2)
            if np.any(lengths < 1e-8):
                raise ValueError("Collapsed thread on the wrap")
            change = delta * (0.78 * (1 - pitch / lengths))[:, :, None]
            a += change
            b -= change
        if iteration % 8 == 7:
            peak = max(np.max(abs(s)) for s in strain(points, flat))
            if peak < 0.019:
                return
    raise ValueError(f"Unresolved thread strain {peak:.2%}")
