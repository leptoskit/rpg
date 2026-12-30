"""Baked pigments and tight, directional relief for the two things carried home."""

import bpy
import kit
import numpy as np
import OpenImageIO as oiio
import texture_mips


def variation(shape, seed=19):
    rng = np.random.default_rng(seed)
    y, x = np.indices(shape, dtype=np.float32)

    def field(w, h=None):
        i, j = x / w, y / (h or w)
        a, b = i.astype(int), j.astype(int)
        i, j = i - a, j - b
        i, j = i * i * (3 - 2 * i), j * j * (3 - 2 * j)
        noise = rng.normal(size=(b.max() + 2, a.max() + 2))
        return ((1 - i) * noise[b, a] + i * noise[b, a + 1]) * (1 - j) + (
            (1 - i) * noise[b + 1, a] + i * noise[b + 1, a + 1]
        ) * j

    return field


def save(path, rgb, *, straight=False):
    """`straight` writes colour as given. Otherwise colour with alpha must come multiplied by it."""
    image = oiio.ImageBuf(np.ascontiguousarray(rgb[::-1].clip(0, 1), np.float32))
    if straight:
        image.specmod().attribute("oiio:UnassociatedAlpha", 1)
    if not image.write(str(path), oiio.UINT8):
        raise ValueError(image.geterror())


def occlusion(heights):
    # Horizon at eight azimuths on the dense relief. Each height unit is one texel.
    blocked = np.zeros_like(heights)
    for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1), (-1, -1), (-1, 1), (1, 1), (1, -1)):
        horizon = np.zeros_like(heights)
        for step in (1, 3, 8, 19):
            neighbour = np.roll(heights, (step * i, step * j), axis=(0, 1))
            horizon = np.maximum(horizon, (neighbour - heights) / (step * np.hypot(i, j)))
        blocked += horizon / np.sqrt(1 + horizon * horizon)
    return 1 - blocked * 0.105


def maps(out, name, base, relief, roughness, *, straight=False):
    y, x = np.gradient(relief)
    n = np.stack((-x, -y, np.ones_like(x)), axis=-1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    arm = np.stack((occlusion(relief), roughness, np.zeros_like(x)), axis=-1)
    for kind, rgb in [("colour", base), ("normal", n * 0.5 + 0.5), ("surface", arm)]:
        save(out / f"{name}_{kind}.png", rgb, straight=straight and kind == "colour")


def plant(out, landing):
    n = 1024
    y, x = np.indices((n, n), dtype=np.float32) / n
    noise = variation(x.shape)
    grain = noise(1)
    blotch = noise(33) + noise(12) * 0.52 + noise(4) * 0.26
    u = (x - 0.26) * 2.2
    mid = np.abs(u - 0.006 * np.sin(y * 16))
    vein = np.exp(-((mid / (0.018 - 0.011 * y)) ** 2))
    ribs = y * 10.6 - 1.8 * mid - 1.14 * mid**3 + 0.066 * blotch + 0.2 * (u > 0)
    branch = np.exp(-((np.sin(np.pi * ribs) / 0.134) ** 2)) * (1 - mid * 1.4).clip(0, 1)
    green = np.array([0.765, 0.896, 0.189]) + (0.023 * blotch + 0.022 * grain + 0.15 * vein + 0.087 * branch)[..., None]
    green += np.array([0.12, 0.03, 0.01]) * (y**3)[..., None]
    height = vein * 1.54 + branch * 0.56 + 0.133 * blotch + 0.028 * grain
    rough = 0.54 + 0.03 * blotch + 0.012 * grain
    fibres = noise(1, 46)
    stems = (x > 0.51) & (x < 0.63)
    green[stems] = np.array([0.92, 0.90, 0.77]) + (0.061 * fibres[stems])[:, None]
    height[stems] = 0.09 * fibres[stems]

    # Use a tight crop of wet forest mud. Match pore depth to the clod's diameter.
    def crop(channel):
        tile = f"mud_forest_{channel}_4k"
        return texture_mips.pixels(landing / "scans" / tile / (tile + ".jpg"))[1060 : 1060 + n, 1820 : 1820 + n]

    clay = crop("diff")
    pits = crop("disp")
    if pits.ndim == 3:
        pits = pits[..., 0]
    grit = noise(3.9) + noise(1.9) * 0.63
    use = x >= 0.63
    # Compacted crumbs grow out of a dense scan, separated by dark pores.
    chunks = noise(10) + 0.45 * noise(5) + 0.18 * grit
    pores = np.clip(1.8 * (-chunks - 0.96), 0, 1)
    soil = clay[:, :, :3] * 0.63 + np.array([0.40, 0.268, 0.171])
    soil += (0.027 * grain + 0.045 * blotch + 0.052 * grit - 0.19 * pores)[..., None]
    green[use] = soil[use]
    height[use] = (pits * 20 + grain * 0.31 + grit * 0.68 + blotch * 0.59 + chunks * 1.57 - pores * 2.69)[use]
    rough[use] = (0.736 + blotch * 0.067 - 0.52 * np.clip(grit - 1.72, 0, 1))[use].clip(0.135, 0.89)
    # The bronze blade shares the free rectangle above the clod.
    use = (x > 0.63) & (y > 0.47)
    t = (y - 0.51) / 0.46
    across = (x - 0.81) / 0.156
    centre = abs(across)
    rib = np.exp(-((centre / 0.033) ** 2))
    phase = 8.7 * t - 1.13 * centre + 0.53 * centre**3 + 0.03 * blotch
    side = np.exp(-((np.sin(np.pi * phase) / 0.139) ** 2))
    shade = noise(8) * 0.039 + 0.058 * blotch + 0.041 * grain
    spots = np.clip(1.6 * noise(5) + 0.45 * blotch - 1.96, 0, 1)
    amber = np.array([0.69, 0.343, 0.098]) + (shade - 0.16 * side + 0.14 * rib - 0.24 * spots)[..., None]
    green[use] = amber[use]
    height[use] = (0.24 * blotch + 0.095 * grain + 1.24 * side + 2.85 * rib - 0.4 * spots)[use]
    rough[use] = (0.24 + 0.056 * blotch)[use]
    maps(out, "shy", green, height, rough)


def meal(out):
    n = 1024
    y, x = np.indices((n, n), dtype=np.float32) / n
    noise = variation(x.shape, 8)
    fleck = noise(1)
    blot = noise(33) + 0.4 * noise(14) + 0.3 * noise(4)
    wax = noise(2, 20)
    # Veins turn away from a raised midrib. Margins dry before the heart.
    u = x - 0.342 + 0.012 * np.sin(y * 6)
    v = y - 0.74 * np.abs(u) - 0.68 * u * u + 0.002 * blot
    ribs = np.exp(-((np.sin(58 * v) / 0.13) ** 2))
    fine = np.sin(v * 546) + 0.42 * np.sin(v * 1334)
    mid = np.exp(-((u / 0.004) ** 2))
    edge = np.clip((np.abs(u) - 0.272 + 0.011 * blot) * 19, 0, 1)
    patch = np.clip(0.5 + noise(72) * 0.32 + blot * 0.18, 0, 1)
    base = (
        np.array([0.323, 0.385, 0.087])
        + (0.034 * blot + 0.014 * fleck + 0.009 * fine + 0.13 * ribs + 0.2 * mid)[..., None]
    )
    base += np.array([0.135, 0.044, 0.007]) * patch[..., None] + edge[..., None] * np.array([0.18, 0.077, 0.024])
    relief = 0.28 * blot + 0.121 * fleck + 0.074 * fine + 1.25 * ribs + 3.6 * mid
    hot = ((x - 0.34) / 0.111) ** 2 + ((y - 0.5) / 0.084) ** 2
    grease = np.clip(1.7 - hot + 0.3 * blot, 0, 1)
    base *= 1 - 0.33 * grease[..., None]
    steam = np.clip(1.48 - ((x - 0.235) / 0.090) ** 2 - ((y - 0.17) / 0.144) ** 2 + blot * 0.26, 0, 1)
    drops = np.clip((noise(5) + noise(2) * 0.44 - 0.26) * 1.47, 0, 1)
    base *= 1 - 0.51 * steam[..., None]
    gloss = np.maximum(grease, steam) * (0.76 + 0.24 * drops)
    rough = 0.388 - 0.261 * gloss + 0.02 * blot
    # Islands of pooled oil and a rounded meniscus on the leaf in contact with the fish.
    pool = np.clip((1.09 - hot + 0.38 * blot + 0.14 * noise(5)) * 3.4, 0, 1)
    relief = relief * (1 - 0.49 * pool) + pool * 1.96 + gloss * drops * 0.82
    rough = rough * (1 - pool) + pool * 0.138
    base += pool[..., None] * np.array([0.070, 0.039, 0.002])
    fibre = (x > 0.684) & (x < 0.737)
    base[fibre] = np.array([0.82, 0.66, 0.43]) + (wax[fibre] * 0.071 + 0.027 * fleck[fibre])[:, None]
    relief[fibre] = 0.14 * wax[fibre]
    flesh = x >= 0.737
    white = np.array([0.91, 0.789, 0.60]) + (0.044 * blot + 0.038 * wax + 0.018 * fleck)[..., None]
    base[flesh] = white[flesh]
    relief[flesh] = (0.19 * blot + 0.114 * fleck + 0.065 * wax)[flesh]
    rough[flesh] = 0.23 + 0.059 * blot[flesh]
    maps(out, "meal", base, relief, rough)


def material(out, name):
    images = {}
    for role, key in [("colour", "color"), ("normal", "normal"), ("surface", "orm")]:
        image = bpy.data.images.load(str(out / f"{name}_{role}.png"), check_existing=True)
        if role != "colour":
            image.colorspace_settings.name = "Non-Color"
        images[key] = image
    m = kit.pbr_material(name, images, cutout=name == "bark")
    m.use_backface_culling = False
    for node in m.node_tree.nodes:
        if node.type == "VERTEX_COLOR":
            node.layer_name = "tint"
    return m


def bark(out, landing):
    def sample(channel):
        tile = f"tree_bark_03_{channel}_2k"
        a = texture_mips.pixels(landing / "scans" / tile / (tile + ".jpg"))[::-1]
        return (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) * 0.25

    base = sample("diff")[:, :, :3]
    height = sample("disp")[:, :, 0]
    grain = variation(height.shape)
    lichens = np.clip((grain(21) + 0.43 * grain(6) + 0.21 * grain(2) - 1.47) * 2, 0, 1)
    base = base * 1.17 + lichens[..., None] * [0.14, 0.19, 0.092]
    y, x = (np.indices(height.shape, dtype=np.float32) + 0.5) / 1024
    grit = grain(2.4) + 0.55 * grain(1)
    # The moss thickens across the upper face of the root. Keep a clean
    # band of the original scan for the trunk and the roots in the shade.
    edge = 0.066 + 0.019 * grain(38) + 0.013 * grain(11) + 0.006 * grit
    depth = np.clip((edge - abs(y - 0.187) + 0.034 * grain(23) + 0.014 * grit) * 19, 0, 1)
    cushion = np.clip(0.47 + 0.14 * grain(16) + 0.16 * grit, 0, 1)
    moss = np.array([0.534, 0.553, 0.259]) * (0.72 + 0.45 * cushion[..., None])
    rgb = base * (1 - depth[..., None]) + moss * depth[..., None]
    relief = 16 * height + lichens * 2 + grit * 0.27 + depth * (1.8 + 3.7 * cushion)
    roughness = 0.70 - 0.12 * lichens + 0.06 * grain(9) + 0.09 * depth

    from buttress import arch, grain_uv

    # The toe pulls parallel fibres along the grain. The soft, dirty margin
    # narrows to the ends, while torn sapwood shows through the centre.
    u = (x - 0.257) / 1.04
    v = (y - 0.858) / 0.144
    along = u - 0.041 * v + 0.0032 * np.sin(8 * v)
    fibre = grain(1.44, 26) + 0.46 * grain(2, 6)
    split = grain(6, 46) + 0.64 * grain(3, 22)
    marks = np.minimum(
        np.hypot((along + 0.026) / 0.055, (v - 0.04) / 0.47), np.hypot((along - 0.045) / 0.037, (v + 0.08) / 0.33)
    )
    distance = marks + 0.14 * fibre + 0.15 * split + 0.067 * grit
    exposed = np.clip((0.84 - distance) * 5.4, 0, 1)
    sap = np.array([0.845, 0.66, 0.424]) * (0.94 + 0.093 * fibre[..., None])
    crushed = base * np.array([0.63, 0.57, 0.36]) + [0.076, 0.087, 0.009]
    scar = exposed[..., None] * sap + (1 - exposed[..., None]) * crushed
    patch = (y >= 0.70) & (x < 0.51)
    # Repeat the exact intact bark around the scraped fibres. A fading
    # edge keeps its grain continuous across the morph at every mip.
    angle = 2.46 - v[patch]
    uv = grain_uv(u[patch], angle, arch(u[patch], angle)[:, 2])
    col, row = ((uv * 1024).astype(int) % 1024).T
    pressure = np.clip((1.3 - distance[patch]) * 1.7, 0, 1)
    rgb[patch] = rgb[row, col] * (1 - pressure[:, None]) + scar[patch] * pressure[:, None]
    torn = 0.86 * fibre + 0.22 * grit + 0.79 * split - exposed * 3.7
    relief[patch] = relief[row, col] * (1 - 0.68 * pressure) + (0.68 * height[row, col] * 16 + torn[patch]) * pressure
    alpha = np.ones_like(height)
    alpha[patch] = (distance[patch] < 1.33).astype(float)

    # The remaining strip supplies individual moss tips along the silhouette.
    fuzz = (y >= 0.70) & ~patch
    tips = 0.855 + 0.034 * grain(9, 78) + 0.029 * grain(1.2, 39) + 0.009 * grit
    alpha[fuzz] = np.clip((tips[fuzz] - y[fuzz]) * 195, 0, 1)
    rgb[fuzz] = moss[fuzz]
    relief[fuzz] = cushion[fuzz] * 3
    maps(out, "bark", np.dstack((rgb * alpha[..., None], alpha)), relief, roughness)


def fillet(out):
    # Sculpt in unrolled coordinates. Crown and flanks share one continuous skin edge.
    n = 1024
    y, x = np.indices((n, n), dtype=np.float32) / n
    noise = variation(x.shape, 315)
    macro = noise(97, 69) + 0.43 * noise(28)
    grain = noise(1.4)
    crisp = noise(6) + 0.5 * noise(3) + 0.22 * grain
    broken = 0.016 * noise(23) + 0.009 * noise(9) + 0.003 * noise(2)
    crown = np.clip(112 * (0.136 - abs(y - 0.161 + broken * 0.49)), 0, 1)
    # Overlap successive rows of scales. Char obscures the pattern around the torn edges.
    rows = (y + 0.008 * macro + 0.0008 * crisp) * 43
    scallop = (x * 51 + 0.5 * np.floor(rows) + macro * 0.29 + 0.032 * crisp) % 1 - 0.5
    arc = rows % 1 - (0.81 - 1.58 * scallop**2)
    lip = np.exp(-((arc / 0.11) ** 2))
    # Swollen blisters, collapsed pits and thin ridges at their edges.
    swell = np.clip(crisp * 0.45 + 0.42, 0, 1)
    pits = np.maximum(0, -crisp - 1.31)
    edge = np.exp(-(((swell - 0.078) / 0.10) ** 2))
    blister = 1.62 * swell + 0.31 * edge - 1.18 * pits + 0.49 * noise(14) + 0.235 * grain
    silver = np.clip(1.98 * (x * 0.53 + 0.46 * noise(79) + 0.13 * crisp - 0.24), 0, 1)
    # One torn patch of skin wraps down the near flank of the last bite.
    patch = np.hypot((x - 0.323) / 0.095, (y - 0.216) / 0.084)
    silver = np.maximum(silver, np.clip(2.8 * (1.08 - patch) + crisp * 0.22, 0, 1))
    char = np.clip(0.266 - macro * 0.21 + 0.11 * crisp + 0.29 * (y < 0.162), 0, 1)
    # Grill marks break up the silver but leave the raised scale rims in the normal map.
    blister += silver * (1.48 * lip + 1.46 * arc)
    torn = np.clip((0.685 - patch + 0.069 * crisp + 0.024 * grain) * 42, 0, 1)
    visible = np.where(x < 0.44, torn, silver)
    char *= 1 - visible * 0.86
    amber = np.array([0.63, 0.351, 0.104]) - char[..., None] * [0.46, 0.28, 0.099]
    # A 3 mm scale spans 0.0216 in U. The two diagonal seams meet at its tip.
    u = x / 0.0216 + 0.103 * macro
    v = y / 0.016 + 0.085 * macro
    seam = np.minimum(abs((u + v) % 1 - 0.5), abs((u - v) % 1 - 0.5))
    rim = np.exp(-((seam / 0.078) ** 2))
    shine = np.array([0.827, 0.776, 0.663]) + (0.039 * grain + 0.055 * macro - 0.32 * rim)[..., None]
    skin = amber + (shine - amber) * visible[..., None]
    skin += (0.071 * crisp - 0.097 * pits - 0.032 * edge)[..., None]
    skin *= 1 - 0.87 * np.clip(1.56 * char - 0.53 + 0.08 * crisp, 0, 1)[..., None]
    # Clustered fibres bow around the muscle. Shadow the splits in the bake.
    drift = 0.018 * np.sin(6 * y + 12 * x) + 0.003 * macro + 0.00065 * crisp
    grainline = np.sin(166 * (x + drift))
    split = np.exp(-(((1 - grainline) / 0.23) ** 2))
    strands = noise(2, 23) + 0.5 * noise(0.95, 7)
    flesh = np.array([0.949, 0.812, 0.612]) + (0.028 * macro + 0.056 * strands - 0.14 * split)[..., None]
    relief = (1 - crown) * (0.32 * strands - 0.89 * split + 0.43 * macro + 0.14 * crisp) + crown * (blister + 1.82)
    colour = flesh + (skin - flesh) * crown[..., None]
    juice = np.clip((0.59 - y) * 23, 0, 1) * (1 - crown)
    juice *= np.clip(0.8 + 0.19 * macro + 0.24 * crisp, 0.15, 1)
    colour *= 1 - juice[..., None] * [0.29, 0.51, 0.78]
    rough = (0.205 - 0.051 * crown + 0.041 * crisp - 0.059 * lip * silver * crown).clip(0.074, 0.46)
    maps(out, "fish", colour, relief, rough)
