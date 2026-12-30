"""Comb short tapered hairs on each UV island and project them into a game atlas."""

import bpy
import numpy as np
from kit import smoothstep as ramp
from people.strands import curves


def leather(x, a, z):
    return ramp(506, 515, x + 0.26 * a) * ramp(530, 525, z) * ramp(495, 500, z) * ramp(25, 18, a)


def comb(name, p, u, v):
    """Growth in chart coordinates. U circles a rib. V runs towards the nose or hoof."""
    part = name.split(".")[0]
    x, y, z = p.transpose(2, 0, 1)
    side = np.sin(2 * np.pi * u)
    dx = 0.06 * np.sin(x * 0.19 + z * 0.13)
    dy = np.ones_like(x)
    coverage = np.ones_like(x)
    if part == "face":
        # A part between the horns. The bridge runs forward to the nostrils
        # and opens into two fans over the cheekbones.
        fan = ramp(0.075, 0.27, abs(u - 0.5))
        r = np.hypot((x - 400) / 22, (z - 562) / 16)
        dx -= side * (0.61 + 0.54 * fan + 0.44 * np.exp(-(((r - 1.3) / 0.81) ** 2)))
        dy -= 1.95 * fan
        coverage = (1 - leather(x, abs(y), z)) * ramp(0.78, 1.06, r)
        dy -= 1.34 * ramp(485, 507, x) * ramp(535, 510, z)
    elif part == "ear":
        inside = -side * (1 if name.endswith(".L") else -1)
        coverage = ramp(0.88, 0.73, inside) + 0 * x
        dx -= 0.43 * np.sin(4 * np.pi * u)
    elif part == "rim":
        dx += 0.41 * np.sin(2 * np.pi * u)
        coverage = ramp(0.63, 0.44, v) + 0 * x
    elif part == "body":
        throat = ramp(0.63, 0.83, v) * ramp(0.49, 0.24, np.minimum(u, 1 - u))
        dx -= (0.78 + 1.2 * throat) * side
        dy = -1 + 0.58 * throat + 0 * x
    elif part == "jaw":
        dy *= -1
    return dx, dy, coverage


def groom(name, p, rgb, length, rng, high):
    """Draw the same curved shafts in surface space and in the high model."""
    h, w = rgb.shape[:2]
    dx, dy, cover = comb(name, p, (np.arange(w)[None, :] + 0.5) / w, (np.arange(h)[:, None] + 0.5) / h)
    count = int(3.5 * h * w / length)
    i, j = rng.integers(0, w, count), rng.integers(0, h, count)
    take = rng.random(count) < cover[j, i]
    i, j = i[take], j[take]
    n = len(i)
    angle = np.arctan2(dy[j, i], dx[j, i]) + rng.normal(0, 0.12, n)
    arc = rng.normal(0, 0.32, n)
    reach = length * rng.uniform(0.64, 1.38, n)
    x = i + rng.uniform(-0.5, 0.5, n)
    y = j + rng.uniform(-0.5, 0.5, n)
    vx, vy = reach * np.cos(angle), reach * np.sin(angle)
    lift = rng.uniform(0.17, 0.52, n)
    # Dark shafts interleaved with light tips. Keep the cream belt
    # within its old range and let the streaks follow the comb.
    dark = (rgb[j, i, 0] < 90) & (name.split(".")[0] in ("body", "fore", "hind", "tail", "face"))
    tone = rng.lognormal(-0.045, np.where(dark, 0.47, 0.315))
    # Group the darker shafts into locks by their root. Vary the whole
    # lock together so the longer streaks survive the mip chain.
    locks = np.random.default_rng(810).lognormal(-0.06, 0.23, (h // 4 + 1, w // 4 + 1))
    tone[dark] *= locks[j[dark] // 4, i[dark] // 4]
    tone[dark] = np.minimum(tone[dark], 2.5)
    pigment = rgb[j, i] * tone[:, None]
    radius = rng.uniform(0.22, 0.41, n)
    radius[dark] *= 1.22
    if name in ("face", "jaw"):
        grizzle = (p[j, i, 0] > 464) & (p[j, i, 2] < 532) & (rng.random(n) < 0.23)
        pigment[grizzle] *= 0.33
        radius[grizzle] *= 1.42

    def path(t):
        bend = arc * t * (1 - t)
        return (x + t * vx - bend * vy) % w, np.clip(y + t * vy + bend * vx, 0, h - 1), lift * np.sin(t * np.pi) ** 0.74

    if high is not None:
        high(name, np.stack([np.stack(path(t), axis=1) for t in np.linspace(0, 1, 6)], axis=1), pigment, radius)
    # Project a tapered round cross-section at twice the atlas resolution.
    # Each sample keeps the foremost hair, so roots occlude underlying tips.
    relief = np.zeros((2 * h, 2 * w), dtype="f")
    color = np.repeat(np.repeat(rgb.astype("f"), 2, axis=0), 2, axis=1)
    for t in np.linspace(0, 1, int(2.5 * length)):
        a, b, c = path(t)
        rad = radius * (1 - t**2)
        col = pigment * (0.85 + 0.31 * t)
        for s in (-0.68, 0.0, 0.68):
            xx = (2 * (a - rad * s * np.sin(angle)) + 0.5).astype(int) % (2 * w)
            yy = np.clip((2 * (b + rad * s * np.cos(angle)) + 0.5).astype(int), 0, 2 * h - 1)
            z = c + rad * (1 - 0.55 * s * s)
            above = z > relief[yy, xx]
            index = yy[above], xx[above]
            relief[index] = z[above]
            color[index] = col[above]
    rgb[:] = color.reshape(h, 2, w, 2, 3).mean(axis=(1, 3))
    height = relief.reshape(h, 2, w, 2).mean(axis=(1, 3))
    # Short-range horizon occlusion along both chart axes.
    occlusion = sum(np.maximum(0, np.roll(height, d, k) - height) for d in (-1, 1) for k in (0, 1))
    return height, np.exp(-0.19 * occlusion)


def strand_model(doe, obj):
    """Return a projector for an optional full strand proof on the posed mesh."""
    surface = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
    coords = np.empty((len(surface.vertices), 3), dtype="f")
    surface.vertices.foreach_get("co", coords.ravel())
    mat = bpy.data.materials.new("Underfur")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    color = nodes.new("ShaderNodeAttribute")
    color.attribute_name = "pigment"
    bsdf = nodes["Principled BSDF"]
    mat.node_tree.links.new(color.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.69
    bsdf.inputs["Specular IOR Level"].default_value = 0.17

    def project(name, path, pigment, radius):
        _, (_, _, w, h), _, rings = next(c for c in doe.charts if c[0] == name)
        rows = {}
        for k, (part, i, u) in enumerate(doe.parts):
            if part == name:
                rows.setdefault(i, []).append(k)
        values = np.array(list(rows))
        sides = len(rows[1])
        grid = coords[[row if len(row) == sides else row * sides for row in rows.values()]]
        a, b, lift = path.transpose(2, 0, 1)
        a = (a - 4.5) / (w - 10) * sides
        b = np.clip((b - 4.5) / (h - 10) * (rings - 1), 0, rings - 1)
        i = np.floor(a).astype(int)
        j = np.clip(np.searchsorted(values, b) - 1, 0, len(values) - 2)
        fa = (a - i)[..., None]
        fb = ((b - values[j]) / (values[j + 1] - values[j]))[..., None]
        left, right = i % sides, (i + 1) % sides
        q, r = grid[j, left], grid[j, right]
        s, t = grid[j + 1, left], grid[j + 1, right]
        pos = (1 - fb) * ((1 - fa) * q + fa * r) + fb * ((1 - fa) * s + fa * t)
        normal = np.cross(r - q + t - s, s - q + t - r)
        normal /= np.linalg.norm(normal, axis=2, keepdims=True).clip(1e-10)
        pos += normal * (lift[..., None] * 0.0021 - 0.00008)
        obj = curves(bpy.context.scene, name + " underfur", pos, 0.000082, mat, taper=0.11)
        obj.data.attributes["radius"].data.foreach_set(
            "value", (0.00024 * radius[:, None] * np.linspace(1, 0.12, pos.shape[1])).astype("f").ravel()
        )
        rgba = np.ones((len(pigment), 4), dtype="f")
        rgba[:, :3] = np.clip((pigment / 255) ** 2.2, 0, 1)
        obj.data.attributes.new("pigment", "FLOAT_COLOR", "CURVE").data.foreach_set("color", rgba.ravel())

    return project
