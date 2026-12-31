"""Ageing features anchored to the neutral head and hand skeleton."""

import itertools
import tomllib
from pathlib import Path

import bpy
import numpy as np


def traced(name):
    """Creases read off a drawing, in mm from the middle of the eyes."""
    path = Path(__file__).with_name(name)
    return tomllib.loads(path.read_text())["crease"]


def along_path(x, z, path):
    """Distance from every point to a line, and how far along it that is."""
    path = np.array(path, float)
    length = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
    best = np.full(x.shape, np.inf)
    along = np.zeros(x.shape)
    for i, ((u, v), (dx, dz)) in enumerate(zip(path, np.diff(path, axis=0))):
        t = np.clip(((x - u) * dx + (z - v) * dz) / (dx * dx + dz * dz), 0, 1)
        distance = np.hypot(x - u - t * dx, z - v - t * dz)
        along = np.where(
            distance < best, length[i] + t * (length[i + 1] - length[i]), along
        )
        best = np.minimum(best, distance)
    return best, along / length[-1], length[-1]


def hands(mesh, joints):
    """Thin the finger shafts and carve the spaces between extensor tendons.

    Use the fitted joints before the nail plates are cast. All local distances
    below are in mm. The pads beyond the last joint keep their original shape.
    """
    from hands import FINGERS
    from model import swap
    from sculpt import smooth
    from strands import norm

    points = np.array([v.co for v in mesh.vertices]) * 1000
    normals = np.array([v.normal for v in mesh.vertices])
    wear = mesh.attributes["wear"].data
    stain = np.empty(len(points), "f")
    wear.foreach_get("value", stain)
    for side, sign in (("l", 1), ("r", -1)):

        def joint(name, side=side):
            return swap(joints[side + "_" + name][None])[0] * 1000

        wrist = joint("wrist")
        along = norm(joint("middle1") - wrist)
        across = norm(joint("index1") - joint("pinky1"))
        dorsal = sign * norm(np.cross(across, along))
        ids = np.flatnonzero(np.linalg.norm(points - wrist, axis=1) < 220)
        p, n = points[ids], normals[ids]
        a, b = (p - wrist) @ along, (p - wrist) @ across
        back = smooth(0.13, 0.81, n @ dorsal)
        hollows = np.zeros(len(p))
        bases = [joint(f + "1") - wrist for f in FINGERS[1:]]
        for u, v in itertools.pairwise(bases):
            mid = (u + v) / 2
            t = a / (mid @ along)
            centre = (mid @ across) * (0.53 + 0.47 * t)
            mask = back * smooth(0.08, 0.51, t) * smooth(1.12, 0.84, t)
            hollows += mask * np.exp(-(((b - centre) / 5.4) ** 2))

        # Two tributaries fork off the vein crossing the wrist.
        trunk = 6 + 7 * np.sin(0.083 * a + sign)
        branch = np.zeros(len(p))
        for start, slope in ((11, -0.57), (35, 0.54)):
            line = trunk + (a - start) * slope + 1.8 * np.sin(0.16 * (a - start))
            vein = smooth(start - 2, start + 8, a) * smooth(84, 59, a)
            branch += back * vein * np.exp(-(((b - line) / 3.1) ** 2))
        relief = 1.35 * branch - 1.95 * hollows
        stain[ids] += 0.16 * branch + 0.10 * hollows

        # Each vertex belongs to the closest bone. This prevents a thin
        # finger from inheriting the neighbouring finger's knuckle.
        best = np.full(len(p), np.inf)
        fingers = np.zeros_like(p)
        folds = np.zeros(len(p))
        for finger in FINGERS:
            chain = [joint(finger + k) for k in ("1", "2", "3", "_null")]
            for i, (base, end) in enumerate(itertools.pairwise(chain)):
                axis = norm(end - base)
                length = np.linalg.norm(end - base)
                t = (p - base) @ axis
                radial = p - base - np.clip(t, 0, length)[:, None] * axis
                dist = np.linalg.norm(radial, axis=1)
                keep = dist < best
                best[keep] = dist[keep]
                d = np.where(t < length / 2, t, t - length)
                width = (p - base) @ norm(np.cross(axis, dorsal))
                # Bony prominences with loose transverse folds on the back.
                pad = np.exp(-((d / 6.8) ** 2))
                crease = d + 0.035 * width**2 + 0.14 * width
                ripple = pad * back * np.cos(crease * 1.22)
                factor = smooth(17, 10, dist)
                if i == 0:
                    factor *= smooth(-10, 4, t)
                if i == 2:
                    factor *= smooth(6, 1, t)
                # Contract towards the bone, not along the skin normal.
                # Opposing normals at a web can be less than 1 mm apart.
                radius = np.maximum(9, dist)
                roll = 0.69 * pad - 0.99 * (1 - pad)
                delta = radial * (roll / radius)[:, None] - n * (0.49 * ripple)[:, None]
                fingers[keep] = (factor[:, None] * delta)[keep]
                folds[keep] = (factor * np.maximum(ripple, 0))[keep]
        points[ids] += n * relief[:, None] + fingers
        stain[ids] += 0.26 * folds
    mesh.vertices.foreach_set("co", (points * 0.001).astype("f").ravel())
    wear.foreach_set("value", np.clip(stain, 0, 1))
    mesh.update()


def relief(landmarks, strength, creases=()):
    """Stamp tapered furrows in eye-relative mm. R is height, G is the valley.

    Creases traced from a drawing take the place of the general ones on the
    forehead, beside and under the eyes, and beside the nose.
    """
    rng = np.random.default_rng(112)
    # Half a face at a time, with independent branches and crease depths.
    image = np.zeros((1536, 1024, 4), dtype="f")
    image[..., 3] = 1
    origin = landmarks[36:48].mean(0)
    marks = 1000 * (landmarks - origin)

    def fold(points, depth, width):
        path = np.array(points, float)
        lower = np.floor((path.min(0) - 5 + [80, 176]) * 6.4).astype(int)
        upper = np.ceil((path.max(0) + 5 + [80, 176]) * 6.4).astype(int)
        a, b = np.maximum(0, lower)
        c, d = np.minimum([1024, 1536], upper)
        z, x = np.mgrid[b:d, a:c] / 6.4
        x -= 80
        z -= 176
        best, along, length = along_path(x, z, path)
        pressure = np.sin(np.pi * np.clip(along, 0, 1)) ** 0.55
        cuts = max(3, int(length / 2))
        pressure *= np.interp(
            along, np.linspace(0, 1, cuts), rng.uniform(0.54, 1.14, cuts)
        )
        r = best / width
        cut = pressure * np.exp(-r * r)
        image[b:d, a:c, 0] += depth * (
            0.32 * pressure * np.exp(-(((r - 1.85) / 1.16) ** 2)) - cut
        )
        image[b:d, a:c, 1] += cut * min(1, depth / 0.3)

    for crease in creases:
        path = np.array(crease["points"])
        fold(path, crease["depth"], crease["width"])
        if crease.get("single"):
            continue
        # A finer line runs beside each one and leaves it part of the way.
        away = np.array([0.4, -2.1]) + rng.normal(0, 0.5, 2)
        fold(path[1:] + away, 0.34 * crease["depth"], 0.5)
    general = ((30, 32), (37, 44), (44, 39), (52, 26))
    for k, (height, span) in enumerate(() if creases else general):
        x = np.linspace(-span, span, 25) + [4, -2, 2, -6][k]
        z = (
            height
            + 1.45 * np.cos(0.13 * x - 0.68 * k)
            + 0.7 * np.sin(0.25 * x + k)
            + (k - 1) * 0.037 * x
            + rng.normal(0, 0.26, len(x))
        )
        path = np.stack([x, z], 1)
        depth = [0.29, 0.43, 0.33, 0.19][k]
        start = [9, 14, 7, 12][k]
        fold(path[:start], depth, 0.67)
        fold(path[start + 1 :], depth * 0.84, 0.57)
        fold(path[start - 4 : start + 6] + [1.3, -1.6], depth * 0.41, 0.42)
    for side, rim, ala, lip in ((-1, 36, 31, 48), (1, 45, 35, 54)):

        def line(points, depth, width, side=side):
            fold(
                [(side * x, z) for x, z in points], depth * rng.uniform(0.8, 1.1), width
            )

        u, h = abs(marks[rim, 0]), marks[rim, 2]
        fan = () if creases else (-0.84, -0.51, -0.25, 0.05, 0.41)
        for i, slope in enumerate(fan):
            start = u + rng.uniform(-2, 0.8)
            dx = np.linspace(0, rng.uniform(12, 20), 9)
            z = h - 2.9 + 1.20 * i + dx * slope + rng.normal(0, 0.21, len(dx))
            line(np.stack([start + dx, z], 1), (0.60, 0.84, 1.05, 0.80, 0.58)[i], 0.74)
            if i in (1, 3, 4):
                line(
                    [
                        (start + 4, z[3]),
                        (start + 7, z[5] + 1),
                        (start + 13, z[-1] + 2.3),
                    ],
                    0.15,
                    0.4,
                )
        # Loose skin folds over the lid plate, falls past the outer corner
        # and joins the first of those creases. A shallower fold follows it.
        lids = marks[36:42] if side < 0 else marks[[45, 44, 43, 42, 47, 46]]
        a, b = lids[:4, [0, 2]] * [side, 1], lids[[0, 5, 4, 3]][:, [0, 2]] * [side, 1]
        for rise, inner, reach, drop, depth, width in (
            (4.3, 1.6, 8.5, -4.2, 0.95, 0.66),
            (7.4, 3.6, 12.5, -1.6, 0.46, 0.62),
            (10.2, 6.8, 9.0, 3.2, 0.24, 0.55),
        ):
            x = np.linspace(a[3, 0] + 1, a[0, 0] + reach, 30)
            t = (x - a[3, 0]) / (a[0, 0] - a[3, 0])
            z = np.interp(x, a[::-1, 0], a[::-1, 1])
            z += inner + (rise - inner) * np.sin(np.pi * np.clip(t, 0, 1) * 0.72) ** 0.8
            past = np.clip((t - 0.86) / (t[-1] - 0.86), 0, 1)
            z += (a[0, 1] + drop - z) * past**1.3 + rng.normal(0, 0.10, len(x))
            line(np.stack([x, z], 1), depth, width)
        # The lower lid has a ledge, then a pouch closed by one long crease.
        for fall, depth, width in (
            (-3.0, 0.26, 0.55),
            (-9.8, 0.62, 0.86),
            (-13.4, 0.30, 0.66),
        ):
            x = np.linspace(b[3, 0] - 1, b[0, 0] + (2 if fall < -5 else -2), 26)
            t = np.clip((x - b[3, 0]) / (b[0, 0] - b[3, 0]), 0, 1)
            z = np.interp(x, b[::-1, 0], b[::-1, 1])
            z += fall * (0.42 + 0.58 * np.sin(np.pi * (0.12 + 0.72 * t)))
            line(np.stack([x, z + rng.normal(0, 0.14, len(x))], 1), depth, width)
        # Crepe skin between them, drawn out and down from the nose.
        for _ in range(34):
            x, z = rng.uniform(14, 45), rng.uniform(-24, -9)
            run = rng.uniform(3, 8)
            tilt = 0.030 * (x - 29) + rng.normal(0, 0.16)
            line(
                [
                    (x, z),
                    (x + 0.5 * run, z + tilt * run * 0.4),
                    (x + run, z + tilt * run),
                ],
                rng.uniform(0.09, 0.19),
                0.34,
            )
        w, m = abs(marks[ala, 0]), abs(marks[lip, 0])
        low = marks[lip, 2]
        # A curved nasolabial valley beside the larger cheek roll.
        t = np.linspace(0, 1, 18)
        x = w + 7 + (m - w - 1) * (1 - (1 - t) ** 2.4)
        if not creases:
            line(np.stack([x, -31 + (low + 23) * t], 1), 0.28, 1.67)
        line(
            [(m - 2, low), (m + 1, low - 2), (m + 2, low - 9), (m + 1, low - 14)],
            0.24,
            1.16,
        )
        for k in range(29):
            x = rng.uniform(32, 53)
            z = rng.uniform(-53, -23)
            run = rng.uniform(3.5, 9.0)
            rise = rng.uniform(3.2, 8.4) * (-0.48 if k % 3 == 0 else 1)
            line(
                [(x, z), (x + run * 0.44, z + rise * 0.57), (x + run, z + rise)],
                0.105,
                0.31,
            )
        for k in range(18):
            x = rng.uniform(5, 36)
            z = rng.uniform(-165, -118)
            drift = rng.uniform(-4.8, 5.6)
            line([(x, z), (x + 0.43 * drift, z + 3.5), (x + drift, z + 10)], 0.11, 0.39)
    rings = zip(
        (-112, -118, -121, -126, -132, -139, -142, -147, -153, -160, -167),
        (0.55, 0.40, 0.32, 0.62, 0.42, 0.60, 0.34, 0.58, 0.44, 0.66, 0.50),
    )
    for i, (h, depth) in enumerate(rings):
        x = np.linspace(-38, 38, 26) + rng.uniform(-9, 9)
        z = (
            h
            + 0.009 * x**2
            + 1.7 * np.sin(0.16 * x + i * 0.7)
            + rng.normal(0, 0.35, len(x))
        )
        fold(np.stack([x, z], 1), depth, 0.94)
    image[:, :, :2] *= strength
    return image


def carve(mesh, landmarks, *, strength=1.0, creases=()):
    """Cut the same fine folds into the subdivided clay in physical millimetres."""
    from sculpt import smooth

    points = np.empty((len(mesh.vertices), 3), "f")
    normals = np.empty_like(points)
    mesh.vertices.foreach_get("co", points.ravel())
    mesh.vertices.foreach_get("normal", normals.ravel())
    x, y, z = (1000 * (points - landmarks[36:48].mean(0))).T
    u = (x + 80) * 6.4
    v = (z + 176) * 6.4
    visible = (u >= 0) & (u < 1023) & (v >= 0) & (v < 1535) & (y < 120)
    a, b = u[visible], v[visible]
    i, j = a.astype(int), b.astype(int)
    data = relief(landmarks, strength, creases)[:, :, 0]
    lower = data[j, i] * (1 - a + i) + data[j, i + 1] * (a - i)
    upper = data[j + 1, i] * (1 - a + i) + data[j + 1, i + 1] * (a - i)
    front = smooth(68, 25, y - 52 * smooth(-85, -135, z)) * smooth(69, 56, abs(x))
    cut = front[visible] * (lower * (1 - b + j) + upper * (b - j))
    points[visible] += normals[visible] * cut[:, None] * 0.001
    mesh.vertices.foreach_set("co", points.ravel())
    mesh.update()


def fold_image(landmarks, strength, creases):
    image = relief(landmarks, strength, creases)
    result = bpy.data.images.new(
        "Rest folds", 1024, 1536, float_buffer=True, is_data=True
    )
    result.pixels.foreach_set(image.ravel())
    return result


def skin(g, v, L, colour, height, roughness, *, strength, creases=()):
    """Fine relief goes into the normal bake. Keep sky and sunlight out of pigment."""
    from skin_detail import grain, pores

    colour, height, roughness = pores(g, v, colour, height, roughness)
    colour, height, roughness = grain(g, v, colour, height, roughness, strength=0.72)
    centre = L[36:48].mean(0)
    x, y, z = (
        g.add(g.n("SeparateXYZ", i, Vector=v), -float(centre[i])) for i in range(3)
    )
    uv = g.n(
        "CombineXYZ",
        X=g.add(0.5, g.mul(x, 1 / 0.16)),
        Y=g.add(176 / 240, g.mul(z, 1 / 0.24)),
    )
    uv = g.n(
        "VectorMath",
        set={"operation": "ADD"},
        _0=uv,
        _1=g.stretch(g.n("TexNoise", 1, Vector=v, Scale=480), 0.003, 0.003, 0),
    )
    data = g.n(
        "TexImage",
        0,
        {"image": fold_image(L, strength, creases), "extension": "EXTEND"},
        Vector=uv,
    )
    # The throat recedes behind the plane of the eyes.
    depth = g.add(y, g.mul(-0.052, g.step(-0.085, -0.135, z)))
    front = g.mul(
        g.step(0.068, 0.025, depth), g.step(0.069, 0.056, g.ma("ABSOLUTE", x))
    )
    cut = g.mul(front, g.n("SeparateColor", 1, Color=data))
    height = g.add(height, g.mul(front, g.n("SeparateColor", 0, Color=data)))
    colour = g.mix(g.mul(cut, 0.55), colour, g.stretch(colour, 0.35, 0.26, 0.22))
    # Down the side of the neck the loose skin hangs in long folds, which lean
    # forward as they fall. The stamped picture reaches only the front.
    lean = g.add(y, g.mul(z, 0.22), g.mul(g.noise(v, 0.045), 0.016))
    wave = g.ma("SINE", g.mul(lean, 2 * np.pi / 0.0095))
    hang = g.mul(g.step(0.55, 1.0, wave), g.step(0.38, 0.62, g.noise(v, 0.030)))
    beside = g.mul(g.step(0.030, 0.046, g.ma("ABSOLUTE", x)), g.step(-0.058, -0.078, z))
    hang = g.mul(g.mul(hang, beside), g.mul(g.step(-0.170, -0.145, z), strength))
    height = g.add(height, g.mul(hang, -0.75))
    colour = g.mix(g.mul(hang, 0.30), colour, g.stretch(colour, 0.35, 0.26, 0.22))
    # Small scattered lentigines and larger pale patches, also on the hands.
    worn = g.ma(
        "MAXIMUM", g.step(-0.19, -0.10, z), g.step(0.42, 0.57, g.ma("ABSOLUTE", x))
    )
    speckle = g.mul(
        g.step(0.18, 0.055, g.vor(v, 0.009)), g.step(0.47, 0.62, g.noise(v, 0.017))
    )
    spots = g.mul(g.mul(worn, speckle), strength)
    colour = g.mix(g.mul(spots, 0.82), colour, (0.026, 0.010, 0.006))
    pale = g.mul(worn, g.step(0.51, 0.73, g.noise(v, 0.015, 3.2)))
    colour = g.mix(g.mul(pale, 0.39), colour, g.stretch(colour, 1.52, 1.58, 1.47))
    return (
        colour,
        g.add(height, g.mul(spots, 0.135)),
        g.add(roughness, g.mul(cut, 0.11), g.mul(worn, 0.033)),
    )
