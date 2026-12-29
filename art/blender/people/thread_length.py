"""Measure changes in the yarn lengths on a rectangular cloth grid."""

import subprocess

import numpy as np


def edge_strain(points, uv, flat, edges):
    """Yield edge indices and signed strain on each yarn axis of a cut mesh.

    UVs identify rows and columns. Flat coordinates give the actual resting
    lengths in metres, including the bias of a sloping cut. Ignore diagonals.
    """
    a, b = edges.T
    pitch = np.linalg.norm(flat[b] - flat[a], axis=1)
    length = np.linalg.norm(points[b] - points[a], axis=1)
    for axis in range(2):
        mask = (abs(uv[b, axis] - uv[a, axis]) < 1e-5) & (pitch > 1e-6)
        yield edges[mask], length[mask] / pitch[mask] - 1


def strain(points, flat):
    """Measure every edge of a grid against its corresponding flat cut in metres."""
    for axis in range(2):
        pitch = np.linalg.norm(np.diff(flat, axis=axis), axis=2)
        if np.any(pitch <= 1e-8):
            raise ValueError("Collapsed thread in flat pattern")
        yield np.linalg.norm(np.diff(points, axis=axis), axis=2) / pitch - 1


def warp_deviation(points):
    """Maximum perpendicular distance in metres from each warp's end-to-end line."""
    line = points[-1] - points[0]
    length = np.linalg.norm(line, axis=-1)
    if np.any(length < 1e-6):
        raise ValueError("Collapsed warp")
    area = np.linalg.norm(np.cross(points - points[0], line), axis=-1)
    return float(np.max(area / length))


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


def chart(path, stages, flat):
    """Show both axes of the flat cut, with the waist at the top."""
    h, w = flat.shape[:2]
    repeat = max(1, round(155 / w) * 3)
    tiles = []
    for label, points in stages:
        for axis, field in zip(("Warp", "Weft"), strain(points, flat)):
            faults = np.count_nonzero(abs(field) > 0.03)
            caption = f"{label}  /  {axis}   {field.min():+.1%} to {field.max():+.1%}"
            print("Thread strain", caption, faults, "over 3%", flush=True)
            # Categorical scale. Red and blue only appear outside tolerance.
            rgb = np.full((*field.shape, 3), [203, 210, 196], dtype=np.uint8)
            rgb[field > 0.03] = (205, 53, 27)
            rgb[field < -0.03] = (39, 93, 165)
            pixels = rgb.repeat(repeat, axis=0).repeat(repeat, axis=1)
            tiles.append((caption, pixels))
    w, h = repeat * w + 4, repeat * h + 34
    canvas = np.full((32 + h * len(stages), w * 2, 3), [28, 31, 35], dtype=np.uint8)
    cmd = [
        "magick",
        "-size",
        f"{canvas.shape[1]}x{canvas.shape[0]}",
        "-depth",
        "8",
        "rgb:-",
        "-font",
        "DejaVu-Sans",
        "-pointsize",
        "16",
        "-gravity",
        "NorthWest",
        "-fill",
        "white",
        "-annotate",
        "+8+5",
        "Cycles cloth grid   /   Blue below -3%    Grey within 3%    Red above +3%",
    ]
    for index, (caption, pixels) in enumerate(tiles):
        y, x = 32 + (index // 2) * h, (index % 2) * w
        canvas[y + 30 : y + 30 + pixels.shape[0], x : x + pixels.shape[1]] = pixels
        cmd.extend(["-annotate", f"+{x + 5}+{y + 5}", caption])
    subprocess.run([*cmd, str(path)], input=canvas.tobytes(), timeout=30, check=True)
