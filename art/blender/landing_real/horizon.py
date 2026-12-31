"""The path uphill, the wooded spit and a closing bend beyond the floating traps."""

import math
import sys
from pathlib import Path

if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    sys.path[:0] = [str(here), str(here.parent), str(here.parents[1])]

import bpy
import handover
import layout
import numpy as np
import slope
import texture_mips
import track
import trees
from bank import broken_clay, footing_crumbs
from kit import smoothstep, srgb
from place import litter, materials, oilpalm, plants
from place.geometry import Batch, link, unit
from place.limbs import TILE
from place.plants import UP
from square_real import compounds
from track import trail
from woodland import atlas, cards
from woodland.views import BUSH, FAR, SAPLING


def grade(x, y):
    x, y = np.broadcast_arrays(x, y)
    z = layout.ground(x, y)
    rise = smoothstep(-4.9, -27, y)
    verge = smoothstep(1.05, 3.0, abs(x - trail(y)))
    # A shoulder camera can sit 2.75 m from the path centre, farther across a bend.
    verge *= 0.22 + 0.78 * smoothstep(3.9, 6.7, abs(x - trail(y)))
    hill = 1.65 + 0.60 * np.sin(x * 0.29 + y * 0.16) + 0.41 * np.cos(x * 0.56 - y * 0.27)
    dry = smoothstep(layout.WATER + 0.01, -0.1, z)
    return z + dry * (rise * (1.33 + verge * hill) + smoothstep(-18, -36, x) * 2.5)


def foot(x, y):
    return np.array([x, y, float(grade(x, y))])


def apron(bank, soil, level):
    points = bank.points
    # Stitch to each actual tile edge, down to the corners of the last triangle.
    # The four wings fan out together, so no overlap shows through at low tide.
    for dim, bound, sign in [(0, -18, -1), (1, -5, -1), (0, 14, 1), (1, 35, 1)]:
        ids = np.flatnonzero(points[:, dim] == bound)
        ids = ids[np.argsort(points[ids, 1 - dim])]
        if sign == (1 if dim == 0 else -1):
            ids = ids[::-1]
        edge = points[ids]
        rows = [edge]
        for gap in [0.45, 1, 1.75, 2.5, 3.5, 5, 7, 9, 12, 15, 19, 23, 29, 36, 46]:
            p = edge.copy()
            p[:, dim] += gap * sign
            centre = (-2, 15)[1 - dim]
            p[:, 1 - dim] += gap * (p[:, 1 - dim] - centre) / (16 if dim == 1 else 20)
            p[:, 2] = grade(*p[:, :2].T)
            rows.append(p)
        xyz = np.array(rows)
        if dim == 1 and sign < 0:
            land = slope.inland(bank, ids, xyz, soil, grade, level)
            continue
        x, y, z = xyz.transpose(2, 0, 1)
        wear = smoothstep(1.78, 0.78, abs(x - trail(y)))
        colour = (0.34 + 0.68 * wear[..., None]) * [1, 0.86, 0.65]
        colour *= 1 - 0.70 * smoothstep(-0.18, -0.71, z)[..., None]
        colour = np.minimum(colour, 1)  # As on the slope: this clay wears the ground's own colour sheet.
        batch = Batch()
        _, uv, *_ = bank.surface(xyz[:, :, :2].reshape(-1, 2), prints=False)
        batch.grid(xyz, colour, uv.reshape((*z.shape, 2)))
        batch.make("clay beyond the landing", soil)
    return land


def leaf_edges(out):
    """Keep grazing highlights from tracing a white line around each cutout."""
    colour = texture_mips.pixels(out / "woodland_colour.png")
    coverage = colour[..., 3]
    normal = texture_mips.pixels(out / "woodland_normal.png")[..., :3] * 2 - 1
    surface = texture_mips.pixels(out / "woodland_arm.png")[..., :3]
    # A texel covers several waxy blades, sometimes edge-on. Broaden the
    # reflection as the normal turns away and keep a front-facing component.
    grazing = smoothstep(0.54, 0.10, normal[..., 2])
    edge = np.maximum(grazing, smoothstep(0.99, 0.52, coverage))
    # Across a discontinuity bilinear sampling can create a grazing normal
    # even when both samples face the viewer. Cover the filter footprint.
    for axis in (0, 1):
        jumps = np.linalg.norm(np.diff(normal, axis=axis), axis=-1)
        rows = np.moveaxis(edge, axis, 0)
        split = np.moveaxis(smoothstep(0.47, 1.12, jumps), axis, 0)
        rows[1:] = np.maximum(rows[1:], split)
        rows[:-1] = np.maximum(rows[:-1], split)
    surface[..., 1] += (0.84 - surface[..., 1]) * edge
    # Bark has less green than the blade and stays brown through the
    # green tint of the whole crown. Near twigs use opaque geometry.
    wood = smoothstep(1.08, 0.95, colour[..., 1] / colour[..., 0].clip(0.01))
    colour[..., :3] *= 1 - wood[..., None] * [0.26, 0.44, 0.29]
    normal[..., 2] += (0.51 - normal[..., 2]) * grazing
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    for field in (colour[..., :3], surface, normal):
        texture_mips.bleed(field, coverage >= 0.5)
    atlas.png(out / "woodland_colour.png", colour)
    atlas.png(out / "woodland_normal.png", normal * 0.5 + 0.5)
    atlas.png(out / "woodland_arm.png", surface)


def creek_crowns(out, profiles):
    """A greener 512-pixel colour layer only for the trees across the water."""
    path = out / "creek_crowns.png"
    source = out / "woodland_colour.png"
    if not path.exists() or path.stat().st_mtime < max(source.stat().st_mtime, Path(__file__).stat().st_mtime):
        # Average covered texels, preserving the silhouette in the fourth channel.
        samples = texture_mips.pixels(source).reshape(512, 4, 512, 4, 4)
        coverage = samples[..., 3:].mean(axis=(1, 3))
        colour = (samples[..., :3] * samples[..., 3:]).mean(axis=(1, 3)) / coverage.clip(1e-6)
        colour *= [1.09, 1.36, 1.86]
        data = np.concatenate([colour.clip(0, 1), coverage], axis=-1)
        atlas.png(path, data)
    mat = profiles.copy()
    mat.name = "creek crowns"
    tex = next(n for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and Path(n.image.filepath) == source)
    tex.image = bpy.data.images.load(str(path), check_existing=True)
    return mat


def bend(profiles, inland, plant):
    rng = np.random.default_rng(9365)
    # Two lines of trees turn behind the creek mouth. The intertidal
    # shelf stays below the taller line so the roots show against water.
    mud = materials.material("creek shelf")
    for segment in range(5):
        a = np.radians(np.linspace(46 + segment * 53, 99 + segment * 53, 39))
        direction = np.column_stack((np.sin(a), np.cos(a), np.zeros_like(a)))
        radius = 71 + 10 * np.sin(4 * a) + 3 * np.cos(9 * a) + 1.4 * np.sin(21 * a)
        bank, screen = Batch(), Batch()
        rows = []
        for offset, z in [(-6, -1.68), (-1, -0.48), (3, 0.22), (10, 1.05), (22, 1.53), (32, 1.71)]:
            rows.append(
                direction * (radius + offset)[:, None]
                + (z + 0.28 * np.sin(19 * a) + max(0, z) * 0.47 * np.cos(a * 6))[:, None] * UP
            )
        bank.grid(rows, srgb("423722"))
        if segment < 2:
            roots = Batch()
            for j, base in enumerate(rows[1][:-1]):
                if rng.random() < 0.24:
                    continue
                p = base - direction[j] * rng.uniform(-0.85, 2.3) + unit(-a[j]) * rng.uniform(-0.81, 0.81)
                for k in range(rng.integers(3, 7)):
                    radial = unit(1.37 * k + j * 0.81)
                    rise = rng.uniform(0.44, 1.32)
                    start = p + rise * UP
                    knee = p + radial * rng.uniform(0.53, 1.31) + rise * 0.76 * UP
                    toe = knee - UP * (rise + 1.05) + radial * 0.42
                    roots.tube([start, knee, toe], [0.096, 0.065, 0.032], srgb("281f12"), 3, caps=False)
            roots.make("tidal fringe", mud, rows[1][19])
        # A continuous inner slope behind the overlapping crowns stops the sky
        # leaking through at eye height. Keep a broken, low top against the sun.
        crest = 3.1 + 0.65 * np.sin(11 * a) + 0.41 * np.sin(37 * a)
        bank.grid([rows[1], direction * (radius + 6)[:, None] + crest[:, None] * UP], srgb("475024"))
        bank.make("turning bank", mud, rows[1][19])
        for j in (1, 2, 3, 4):
            for i, p in enumerate(rows[j][:-1]):
                if j == 4 and i % 2:
                    continue
                heights = (0, 1.58, 0.91, 0.88, 0.94) if segment < 2 else (0, 1.7, 1.8, 2.5, 3.1)
                scale = rng.uniform(0.81, 1.24) * heights[j]
                base = p + direction[i] * rng.uniform(-2.1, 0.6) - UP * (0.57 if j < 3 else 0.39)
                if j == 1:
                    cards.plant(
                        screen, BUSH, base + unit(-a[i]) * 0.83, 0.43, i, 1.31, [0.62, 0.82, 0.42], eye=(0, 4, 1)
                    )
                cards.plant(
                    screen,
                    BUSH if j == 1 else FAR,
                    base,
                    rng.uniform(-0.69, 0.69),
                    i + j,
                    scale,
                    [0.97, 1.26, 0.79],
                    eye=(0, 4, 1),
                )
        screen.make("crowns on the bend", profiles if segment < 2 else inland, rows[2][19])
    for x, y, s, lean in [
        (48, 41, 0.48, 0.15),
        (67, 32, 0.84, -0.21),
        (70, 29, 0.69, 0.11),
        (76, 9, 0.93, -0.08),
        (68, -10, 0.82, 0.18),
    ]:
        plant(x, y, s, 3, True, lean=lean)
    for x, y, s in [(21, -9, 1.13), (19, -6.7, 0.77), (17.3, -5.8, 0.64), (23, -8.6, 0.95), (15.1, -4.3, 0.76)]:
        plant(x, y, s, 2)


def clear_profiles(batch, clearance, preview):
    # Keep the entire masked quad away from the lens, including the
    # transparent corners: these are not billboards that follow the eye.
    quads = np.asarray(batch.v).reshape(-1, 4, 3)
    # Widen the single distant views into spreading crowns and bury the
    # transparent skirt. A card viewed lengthwise otherwise looks like a spire.
    mid = quads.mean(axis=1)
    # Face the neighbouring bend. From the spring the original projections
    # faced downriver, turning the whole stand edge-on at once.
    uphill = mid[:, 1] < -8
    dx, dy = (quads[:, 1] - quads[:, 0])[:, :2].T
    angle = 0.21 * np.sin(mid[:, 0] * 5.28 + mid[:, 1] * 1.79)
    yaw = np.arctan2(dy, dx)
    desired = np.where(mid[:, 0] > trail(mid[:, 1]), math.pi / 2, -math.pi / 2)
    # Preserve the handedness of the original projections.
    # The crest also has a view lengthwise along the trail. Turn the far
    # silhouettes towards the bend so their narrow edges stay out of view.
    desired += np.where(mid[:, 1] < -19, np.sign(mid[:, 0] - trail(mid[:, 1])) * 0.65, 0)
    desired += np.where(np.cos(yaw - desired) < 0, math.pi, 0)
    across = np.stack([np.cos(desired + angle), np.sin(desired + angle)], axis=-1)
    offsets = np.hypot(dx, dy)[:, None, None] * across[:, None, :] * np.array([-0.5, 0.5, -0.5, 0.5])[None, :, None]
    quads[uphill, :, :2] = mid[uphill, None, :2] + offsets[uphill]
    crowns = np.ptp(quads[:, :, 2], axis=1) > 2.15
    quads[crowns, :, :2] = mid[crowns, None, :2] + 1.48 * (quads[crowns, :, :2] - mid[crowns, None, :2])
    quads[crowns, :, 2] = mid[crowns, None, 2] + 0.88 * (quads[crowns, :, 2] - mid[crowns, None, 2]) - 0.62
    dx = track.setback(quads, clearance)
    mid = quads.mean(axis=1)
    dx[mid[:, 1] > -4] = 0
    x, y = mid[:, :2].T
    quads[:, :, 2] += (grade(x + dx, y) - grade(x, y))[:, None]
    quads[:, :, 0] += dx[:, None]
    mid = quads.mean(axis=1)
    x, y = mid[:, :2].T
    east, north = track.village(mid[:, :2]).T
    yard = (east > track.CUT) & (north > track.SOUTH) & (north < track.NORTH)
    uv = np.asarray(batch.uv).reshape(-1, 2, 2, 2)
    colours = np.asarray(batch.c).reshape(-1, 2, 2, 3)
    for i in np.flatnonzero(yard):
        quad = quads[i].reshape(2, 2, 3)
        if y[i] < -19:
            # Beyond the yard cut the path turns through a right angle. Face
            # the inside of that turn to avoid a line of edge-on profiles.
            across = np.array([y[i] + 21.5, 4.1 - x[i]])
            extent = quad[0, 1, :2] - quad[0, 0, :2]
            if across @ extent < 0:
                across *= -1
            across *= 0.5 * np.linalg.norm(extent) / max(0.01, np.linalg.norm(across))
            quad[:, 0, :2] = mid[i, :2] - across
            quad[:, 1, :2] = mid[i, :2] + across
        preview.grid(quad, colours[i], uv[i])
    batch.v = quads[~yard].reshape(-1, 3)
    batch.uv = uv[~yard].reshape(-1, 2)
    batch.c = colours[~yard].reshape(-1, 3)
    batch.f = batch.f[: len(batch.v) // 2]


def undergrowth(wood, blades, ferns, level, land, side, preview):
    """Solid leaves nearest the walk. The twigs share the opaque trunk material."""
    # Suckers emerge together on shelves in the bank. Keep gaps between
    # groups and vary their distance from the trail independently.
    for i in range(23):
        rng = np.random.default_rng([1218 + side, i])
        clump = np.random.default_rng([317 + side, i // 3])
        y = -7.1 - 3.14 * (i // 3) + clump.uniform(-0.94, 0.94) + rng.normal(0, 0.65)
        x = trail(y) + side * (clump.uniform(4.15, 5.85) + rng.uniform(-0.39, 0.64))
        east, north = track.village((x, y))
        if math.hypot(east - 60.2, north - 109.2) < 1.05:
            continue
        stems, leaves = (wood, blades) if east < track.CUT else (preview["roots"], preview["grass"])
        p = np.array([x, y, land(x, y)])
        height = rng.uniform(0.42, 1.46) * (0.57 if i % 3 == 1 else 1)
        fork = p + unit(i) * 0.105 + UP * height * 0.34
        stems.tube([p - UP * 0.1, fork], [0.047, 0.02], [0.54, 0.38, 0.26], 5, caps=False)
        for j in range(4):
            axis = unit(i + j * 2.4)
            tip = fork + axis * rng.uniform(0.2, 0.42) + UP * height * rng.uniform(0.17, 0.79)
            elbow = (tip + fork) * 0.5 + unit(i + j) * 0.065
            stems.tube([fork, elbow, tip], [0.021, 0.013, 0.004], [0.65, 0.42, 0.22], 4, caps=False)
            leaves_rng = np.random.default_rng([127 + side, i, j])
            for node in (tip, elbow):
                trees.spray(leaves, node, i + j, 1.22, level, leaves_rng, count=[4, 3, 3, 2][level], veined=True)
            # A washed root arches out of the bank before disappearing back into it.
            if j < 2:
                q = p + axis * 0.59
                q[2] = land(*q[:2]) - 0.054
                mid = (p + q) * 0.5
                mid[2] = land(*mid[:2]) + 0.025
                stems.tube([p + UP * 0.12, mid, q], [0.052, 0.029, 0.009], [0.44, 0.4, 0.27], 5, caps=False)

    # Recess the bases of short ferns into the actual triangles on the slope.
    # Use the existing masked frond batch, leaving the camera corridor open.
    for group in range(21):
        rng = np.random.default_rng([612 + side, group])
        centre = rng.uniform(-32, -12.5)
        offset = rng.uniform(3.45, 6.1)
        for j in range((7, 5, 4, 3)[level]):
            y = centre + rng.normal(0, 0.58)
            x = trail(y) + side * max(3.12, offset + rng.normal(0, 0.55))
            east, north = track.village((x, y))
            if track.SOUTH <= north <= track.NORTH and east > track.CUT:
                # Only the inside bank belongs to the preview forest. Leave
                # the far shoulder open instead of spanning the road with its bounds.
                if side > 0:
                    continue
                size = 0.19 + 0.27 * (0.5 + 0.5 * math.sin(2.2 * x + 1.6 * y + j))
                toe = np.array([x, y, land(x, y) - 0.18 * size])
                cards.plant(
                    preview["trees"],
                    BUSH,
                    toe,
                    0.23 * math.sin(j + group),
                    group + j,
                    size,
                    [0.81, 0.93, 0.61],
                    # Split the angle between the bend and the spring.
                    eye=(8.5, -21.8, 1.4),
                )
                continue
            root = np.array([x, y, land(x, y) - 0.033])
            size = rng.uniform(0.19, 0.58) * (1 if j else 1.43)
            plants.rosette(ferns, root, size, group * 17 + j, min(3, level + 2))


def hill_trees(stems, fronds, land, side, level):
    """Two uneven rows of low forks, with the mango's clusters above the turn."""
    for row in range(2):
        for i in range(5):
            rng = np.random.default_rng([740 + side, row, i])
            y = -16.8 - 3.59 * i + 1.81 * row + rng.uniform(-0.45, 0.45)
            x = trail(y) + side * (5.17 + 3.38 * row + rng.uniform(-0.58, 0.48))
            east, north = track.village((x, y))
            if track.SOUTH < north < track.NORTH and east > track.CUT:
                continue
            base = np.array([x, y, land(x, y)])
            rise = rng.uniform(1.28, 2.13)
            fork = base + UP * rise + unit(i) * 0.39
            bark = [0.47, 0.37, 0.27]
            stems.tube([base - UP * 0.37, base + UP * 0.49, fork], [0.38, 0.24, 0.16], bark, 8, rough=0.11, caps=False)
            for j in range(4):
                a = j * 2.4 + i
                tip = fork + unit(a) * rng.uniform(0.92, 2.29) + UP * rng.uniform(0.48, 2.14)
                bend = fork * 0.53 + tip * 0.47 + unit(a + 1.3) * 0.21
                stems.tube([fork - UP * 0.12, bend, tip], [0.156, 0.092, 0.016], bark, 6, rough=0.09, caps=False)
                plants.crown(
                    stems,
                    fronds,
                    tip,
                    1.65,
                    np.random.default_rng([83 + i, j]),
                    min(3, level + 2),
                    forest=True,
                    twigs=False,
                    mango=True,
                )


LEE = -math.radians(90 + handover.SUN)  # The side of a stem that this afternoon's sun never reaches.
# Leaves of four kinds, as the profile sheet's own green is turned: the common one, a yellow one in the sun,
# a blue-green one, and an olive. The last is a kind of the understory, whose leaves are dark and thick.
GREENS = np.array([[0.67, 0.84, 0.48], [0.80, 0.88, 0.45], [0.46, 0.64, 0.42], [0.58, 0.70, 0.36]])
DEEP = np.array([0.36, 0.50, 0.30])
MARGIN = -15.7, -6.4, 33.2, 41.6  # Where the forest turns to the water behind the last land tree: x, then y.
CROWNED = 0.8  # A forest stem is in the round this far up. Above that it is in the picture of its crown.


def forest_stand():
    """Every stem of the forest behind the work area and the log, from its edge to eight metres in, and of
    its margin where it turns to the water: where each stands, how tall and how thick it is, how it leans,
    and whether it stands in a bay. Most are thin."""
    rng = np.random.default_rng(3122)
    stand = []

    def stem(x, y, back, bay):
        r = 0.028 + 0.13 * rng.random() ** 2.4
        # A thin stem is a young one, and short. None stands clear of the crowns behind it.
        h = min(rng.uniform(2.3, 3.6) + 22 * r, 3.2 + 0.36 * back)
        lean = unit(rng.uniform(0, math.tau)) * rng.uniform(0, 0.16) * h
        stand.append((foot(x, y), h, r, lean, bay))

    for i in range(49):
        y = -4 + i * 0.83
        front, bay = layout.forest_front(y)
        for _ in range(2):
            back = rng.uniform(0.8, 8)
            stem(front - back + rng.uniform(-0.6, 0.6), y + rng.uniform(-0.5, 0.5), back, bay)
    for _ in range(14):
        # By the water the stems are of the mangroves' kind, which is what a bay's are.
        x, y = rng.uniform(MARGIN[0] + 0.5, MARGIN[1] - 2), rng.uniform(MARGIN[2] + 1.5, MARGIN[3])
        stem(x, y, MARGIN[1] - x, True)
    return stand


def forest_edge(screen, level):
    """The leaves of the forest behind the work area and the log, from its edge back to its skyline. A thicket
    is brush of every height, with gaps, and it comes out onto the clay as low regrowth. In a bay one sees in
    between the stems (`forest_stems`), to the dark kinds of the understory and the tall crowns behind them.
    Every stem carries its own leaves."""
    rng = np.random.default_rng(3120)

    def card(species, p, scale, tint):
        cards.plant(
            screen, species, p - 0.32 * UP, rng.uniform(-0.6, 0.6), int(rng.integers(64)), scale, tint, eye=(0, 6, 1.2)
        )

    for i in range(49):
        y = -4 + i * 0.83
        front, bay = layout.forest_front(y)

        def at(back, wide=0.9, front=front, y=y):
            return foot(front - back + rng.uniform(-wide, wide), y + rng.uniform(-0.5, 0.5))

        if not bay:
            # Brush of every height, some of it well back, and one station in four has none.
            for _ in range(rng.integers(0, 3) if rng.random() < 0.75 else 0):
                card(
                    BUSH,
                    at(rng.uniform(-0.2, 1.8)),
                    rng.uniform(0.45, 1.6),
                    GREENS[rng.integers(4)] * rng.uniform(0.8, 1.1),
                )
            if rng.random() < 0.6:
                card(SAPLING, at(1.5), rng.uniform(0.9, 1.9), GREENS[rng.integers(4)])
        if rng.random() < (0.3 if bay else 0.55):
            # Regrowth creeps out over the swept clay, knee high.
            card(BUSH, at(-rng.uniform(0.5, 1.7), 0.5), rng.uniform(0.2, 0.42), GREENS[rng.integers(4)])
        # The understory is no wall: it stands at every depth and height, and one place in four has none, so
        # that the eye goes on to the trees behind.
        if rng.random() < 0.75:
            dark = DEEP if rng.random() < 0.7 else GREENS[rng.integers(4)] * 0.8
            card(SAPLING, at(rng.uniform(3, 6), 1.3), rng.uniform(0.8, 2.3), dark * rng.uniform(0.8, 1.1))
        card(FAR, at(6.5, 1.3), rng.uniform(0.8, 1.35), DEEP * rng.uniform(0.9, 1.25))
        card(FAR, at(11, 1.4), rng.uniform(1.2, 1.8), GREENS[rng.integers(4)] * rng.uniform(0.8, 1.0))
    for p, h, _, lean, _ in forest_stand():
        # The picture of a tree stands on each stem and is as tall as it is, so the stem ends among leaves.
        kind = FAR if h > 4.2 else SAPLING
        tint = (DEEP if rng.random() < 0.4 else GREENS[rng.integers(4)]) * rng.uniform(0.8, 1.05)
        card(kind, p + lean * 0.6, 1.22 * h / kind.height, tint)


def forest_stems(stems, level):
    """The stems of that forest, in the round. In its bays a few are of the mangroves' kind, and have walked
    this far up the clay on their roots."""
    rng = np.random.default_rng(3123)
    for p, h, r, lean, bay in forest_stand():
        # Pale where lichen has it and dark where it is wet, as the stems of a wet forest are.
        bark = np.array([0.74, 0.68, 0.58]) * rng.uniform(0.5, 1.0)
        stilted = bay and r > 0.05 and rng.random() < 0.7
        roots = [
            (unit(k * 2.4 + rng.uniform(-0.4, 0.4)), rng.uniform(0.5, 1.3), rng.uniform(0.4, 1.1))
            for k in range(rng.integers(3, 6) if stilted else 0)
        ]
        if level == 3 and r < 0.07:
            continue  # Too thin to see from where this level is drawn.
        top = CROWNED * h
        stems.tube(
            [p - UP * 0.2, p + UP * top * 0.5 + lean * 0.3, p + UP * top + lean * CROWNED],
            [r, r * 0.8, r * 0.5],
            bark,
            (4 if r < 0.07 else 5) if level < 2 else 3,
            scale=1 / TILE,
            caps=False,
        )
        for out, rise, reach in roots if level < 2 else ():
            toe = foot(*(p + out * reach)[:2]) - UP * 0.1
            stems.tube(
                [p + UP * rise, p + out * reach * 0.6 + UP * rise * 0.8, toe],
                [r * 0.4, r * 0.33, r * 0.22],
                bark * 0.85,
                3,
                scale=1 / TILE,
                caps=False,
            )


def orchard(out, grove, profiles, level, leafy, land, preview, ferns):
    rng = np.random.default_rng(640)
    heel = Batch()
    ringed = materials.material("oil palm trunk", out, materials.PALM)
    # The walk passes within five metres of the first five. Two are old and three are young, and each of those
    # is a palm of its own: stem, leaf bases, roots and leaves (place/oilpalm.py). The rest are seen from afar.
    walk = np.array([foot(x, y) + UP * track.EYE for x, y in track.route()])
    for index, (x, y, h, detail, habit) in enumerate(
        [
            (3.9, -5, 1, 0, oilpalm.TALL),
            (6.25, -13, 0.95, 0, oilpalm.YOUNG),
            (-4.56, -14, 1, 1, oilpalm.YOUNG),
            (-1.68, -19, 1.06, 0, oilpalm.YOUNG),
            (7.8, -15, 1.03, 0, oilpalm.TALL),
            (11, -13, 0.82, 3, None),
            (-10, -8, 0.98, 3, None),
            (-13, 1, 0.93, 3, None),
            (14, -15, 1.24, 3, None),
            (-22, 17, 1.06, 3, None),
        ]
    ):
        base = foot(x, y)
        turn = rng.uniform(-math.pi, math.pi)
        species = plants.palm
        if habit:
            # Each knows where the walk passes it, and which side of it the afternoon sun never reaches.
            c, s = math.cos(turn), math.sin(turn)
            eyes = (walk - base) @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) / h
            species = oilpalm.Palm(habit, f"{habit.name} {index}", eyes, LEE - turn)
        grove.put(species, "path palm", base, 41, h, turn, detail, bark=ringed)
        if y > -15:
            r = h * rng.uniform(0.142, 0.215)
            if species is not plants.palm:
                continue  # It stands on its own roots.
            heel.tube(
                [base - UP * 0.17, base + UP * 0.11, base + UP * 0.57],
                [r * 2.47, r * 1.49, r * 0.61],
                [0.51, 0.47, 0.34],
                7,
                rough=0.16,
            )
            for k in range(6):
                axis = unit(k * 2.4 + turn)
                heel.tube(
                    [base + UP * 0.32, base + axis * r * 1.46 + UP * 0.09, base + axis * r * 3.3 - UP * 0.13],
                    [r * 0.56, r * 0.47, r * 0.21],
                    [0.46, 0.4, 0.34],
                    4,
                    caps=False,
                )
    heel.make("oil palm roots", ringed)
    # Trunks and understory stand on the rise. Use the Square's directional
    # profiles among the solid palms, facing the playable part of this bank.
    stems = Batch()
    screen = Batch()
    for side in [-1, 1]:
        for i in range(79):
            y = rng.uniform(-39, 2.2)
            x = trail(y) + side * rng.uniform(3.5, 33)
            if y > -18 and abs(x) < 9:
                continue
            p = foot(x, y)
            if p[2] < -0.2:
                continue
            h = rng.uniform(3.9, 9.5)
            cards.plant(
                screen,
                FAR,
                p - UP * 0.32,
                rng.uniform(-0.4, 0.4),
                i,
                (h + 1.67) / 5.25,
                [0.62, 0.83, 0.51],
                eye=(0, 4, 1),
            )
            cards.plant(
                screen, SAPLING, p - UP * 0.19, 0.29, i, rng.uniform(0.68, 1.57), [0.52, 0.77, 0.48], eye=(0, 4, 1)
            )
        # Keep the uphill foliage together. Extending the west bank mesh
        # across the turn makes its bounds overlap the entire approach.
        hill_trees(stems, ferns[1], land, side, level)
        undergrowth(stems, leafy[side], ferns[side], level, land, side, preview)
    clear_profiles(screen, 9.7, preview["trees"])
    screen.make("forest behind the path", profiles)
    stems.make("forest trunks", grove.bark)
    for side in [-1, 1]:
        verge(profiles, level, side, preview, ferns[side])
    # A broken line of saplings hides the uphill ends of the two tracks.
    screen = Batch()
    for x, y in [
        (8, -6),
        (9, -3),
        (11, -5),
        (12, -9),
        (11, -8),
        (14, -5),
        (14, -3),
        (13, -10),
        (15, -8),
        (-9, 6),
        (-11, 9),
        (-11, 10),
        (-13, 11),
        (-14, 14),
        (-12, 7),
        (-9, 3),
        (-8, 2),
        (-9, 1),
        (-12, 4),
        (-12, -1),
        (-8, -2),
        (1, -16),
        (-2, -21),
        (1, -18),
        (8, -20),
        (9, -19),
        (8, -15),
    ]:
        for k in range(4):
            root = foot(x + rng.normal(0, 0.86), y + rng.normal(0, 0.57))
            if root[2] < -0.47:
                continue
            cards.plant(
                screen, BUSH, root - 0.13 * UP, 0.25, k, rng.uniform(0.64, 1.47), [0.67, 0.89, 0.62], eye=(0, 4, 1)
            )
    for x, y in [(-8, 1.5), (-7, 0.4), (-7.64, 2.3), (-9, 4), (5, -2), (4, -1.2), (7, -2), (-6.9, -3.8)]:
        for j in range(21):
            root = foot(x + rng.normal(0, 0.72), y + rng.normal(0, 0.44))
            cards.plant(
                screen, BUSH, root - 0.13 * UP, j, j, rng.uniform(0.24, 0.64), [0.38, 0.49, 0.22], eye=(0, 4, 1)
            )
    # Seedlings stand out on the clay past the log, each where a seed fell: few, small, and no two alike.
    seeds = np.random.default_rng(943)
    for _ in range(38):
        x, y = seeds.uniform(-13.5, -9.6), seeds.uniform(13.6, 35.0)
        cards.plant(
            screen,
            BUSH,
            foot(x, y) - UP * 0.23,
            seeds.uniform(-0.64, 0.72),
            int(seeds.integers(64)),
            seeds.uniform(0.22, 0.7) * (0.6 + 0.4 * smoothstep(-9.6, -12.5, x)),
            GREENS[seeds.integers(4)] * seeds.uniform(0.9, 1.1),
            eye=(-5, 18, 1.4),
        )
    margin = np.random.default_rng(942)
    margin.random(95 * 4)  # A band of 95 seedlings drew these before. What follows stands where it stood.
    # The edge turns towards the water behind the last land tree. From the log the rising bank beyond it is
    # visible between the trunks. It is the same forest: knee-high regrowth in front, brush of every height
    # and kind behind it with gaps between, and the forest's own crowns at the back, so no line runs along
    # its top. Its stems are in `forest_stand`.
    for i in range(142):
        x = margin.uniform(MARGIN[0], MARGIN[1])
        y = margin.uniform(MARGIN[2], MARGIN[3])
        back = smoothstep(MARGIN[1] - 1, MARGIN[0] + 1.5, x)
        tall, kind, size, dark = margin.random(4)
        if tall < 0.2:
            continue
        species = FAR if kind < 0.5 * back else SAPLING if kind < 0.35 + 0.45 * back else BUSH
        reach = {FAR: (0.55, 1.25), SAPLING: (0.5, 2.0), BUSH: (0.25, 1.5)}[species]
        cards.plant(
            screen,
            species,
            foot(x, y) - UP * 0.29,
            margin.uniform(-0.54, 0.57),
            i,
            reach[0] + (reach[1] - reach[0]) * size * (0.35 + 0.65 * back),
            (DEEP if dark < 0.35 else GREENS[i % 4]) * (0.8 + 0.3 * tall),
            eye=(-5, 18, 1.4),
        )
    # Brush has come up in the shelter of the trees behind the log: a few of each height, and gaps between.
    brush = np.random.default_rng(944)
    for i in range(26):
        x, y = brush.normal([(-9.1, 28.9), (-8.7, 25.4), (-8.1, 32.8)][i % 3], (0.75, 1.1))
        cards.plant(
            screen,
            SAPLING if i % 5 == 0 else BUSH,
            foot(x, y) - UP * 0.19,
            brush.uniform(-0.73, 0.84),
            int(brush.integers(64)),
            brush.uniform(0.3, 1.1),
            GREENS[brush.integers(4)] * brush.uniform(0.85, 1.05),
            eye=(-5, 18, 1.4),
        )
    # From the water side the work shelter frames a gap west of the path, and from the log one looks
    # between the mangroves' knees. The forest stands behind both.
    forest_edge(screen, level)
    rng.random(49 * 3 * 4)  # Three straight rows drew these before. What follows stands where it stood.
    # The inland crest is above the horizon from the stool. Seat the
    # understory on that crest, behind the side path but in front of the sky.
    for i in range(42):
        p = foot(-3.3 - 0.51 * i, rng.uniform(-17, -11))
        cards.plant(screen, FAR, p - 0.74 * UP, 0.17, i, rng.uniform(0.84, 1.56), [0.49, 0.74, 0.35], eye=(0, 4, 1))
        cards.plant(screen, BUSH, p - 0.52 * UP, 0.49, i, 1.75, [0.56, 0.81, 0.41], eye=(0, 4, 1))
    # The floor under the back screen is flat until the rise beyond X=-18.
    # Grade only the mask there; its old theoretical slope left fringes floating above the tiles.
    q = np.asarray(screen.v).reshape(-1, 4, 3)
    mid = q.mean(axis=1)
    west = (mid[:, 0] < -8) & (mid[:, 1] > 4)
    q[west, :, 2] -= np.maximum(0, q[west, :, 2].min(axis=1) + 0.37)[:, None]
    screen.v = q.reshape(-1, 3)
    clear_profiles(screen, 4.35, preview["trees"])
    screen.make("bushes behind the work area", profiles)


STOOD = 2.6  # A profile this close to his eye is stood up as two folded views.


def verge(profiles, level, side, preview, edge):
    rng = np.random.default_rng(868 + side)
    brush = Batch()

    def branch(x, y):
        # Worn cut across the right verge, lost behind the mango.
        return x < -2.28 and abs(y - (0.83 * x + 2.34)) < 0.74 and x > -7.5

    for i in range(35):
        y = rng.uniform(-24, 0.53)
        x = trail(y) + side * rng.uniform(2.38, 7.5)
        if side > 0 and y > -4 and x < 2:
            continue
        for k in range(rng.integers(2, 6)):
            u, v = x + rng.normal(0, 0.6), y + rng.normal(0, 0.68)
            if abs(u - trail(v)) < 1.98 or branch(u, v) or (side > 0 and v > -3.4 and u < 1.61):
                continue
            p = foot(u, v) - UP * 0.182
            height = rng.uniform(0.38, 1.04)
            axis = UP + unit(i + k * 2.4) * rng.uniform(0.11, 0.53)
            cards.plant(
                brush,
                BUSH if i % 4 else SAPLING,
                p,
                rng.uniform(-0.6, 0.6),
                i + k,
                height,
                [0.73, 0.87, 0.64],
                axis,
                eye=(0, 4, 1),
            )
            # Stems, overlapping low leaves and leaf mould hide the bottom
            # of the taller profile without a second continuous hedge.
            if v > -6:
                for j in range(3):
                    toe = p + unit(j * 2.4 + i) * height * 0.52 + UP * 0.097
                    cards.plant(brush, BUSH, toe, j, k + j, height * 0.44, [0.36, 0.51, 0.25], eye=(0, 4, 1))
    for i in range(165):
        y = rng.uniform(-12, 1.0)
        x = trail(y) + side * (1.57 + rng.uniform(0, 2.1) + 0.17 * math.sin(2 * y))
        if branch(x, y) or (x > -0.3 and y > -0.6 and x < 1.2):
            continue
        p = foot(x, y) - UP * 0.046
        h = rng.uniform(0.13, 0.34) * (0.94 + 0.31 * math.sin(y * 2.5))
        if i % 15 == 0 or (i % 5 == 0 and abs(x - trail(y)) > 3):
            plants.rosette(edge, p, h * 1.11, 11 + i, min(3, level + 2))
        else:
            cards.plant(brush, BUSH, p, rng.uniform(-1, 1), i, h, [0.97, 1, 0.69], eye=(0, 4, 1))
    clear_profiles(brush, 4.35, preview["trees"])
    cards.cross(brush, [foot(x, y) + UP * track.EYE for x, y in track.route()], STOOD)
    brush.make("verge thickets", profiles)


def rack():
    # The working rack and basket keep their interaction pivots. Spare gear
    # on the way home shares their meshes and sits clear of the playable path.
    from mathutils import Vector

    for label in ("rack_b", "rack_b_nets", "basket_path"):
        source = bpy.data.objects[label]
        obj = link("verge_" + label, source.data)
        obj["extension"] = True
        if label == "basket_path":
            obj.location = foot(0.54, -0.93)
        else:
            obj.rotation_euler.z = 0.35
            obj.scale = (0.91, 0.91, 0.91)
            obj.location = Vector(foot(0.39, -1.89)) - obj.rotation_euler.to_matrix() @ Vector((-2.47, 10.11, 0)) * 0.91


def grass(grove, land, green, level, leafy, slope_height, preview, fern_banks):
    # Keep the span below 15 cm, including the curl on a full 17.9 cm blade.
    litter_scale = 0.79
    # Leave a break for the shortcut and work around the rack's feet.
    rng = np.random.default_rng(179)
    for side in (-1, 1):
        grass, ferns, fallen = leafy[side], fern_banks[side], Batch()
        for i in range([196, 148, 112, 90][level]):
            y = rng.uniform(-8, 2.04 if side < 0 else 0.64)
            x = trail(y) + side * (1.66 + rng.uniform(-0.42, 0.89) + 0.18 * math.sin(3.8 * y))
            if i % 11 == 2 and y < 1.1:
                x = trail(y) + side * (1.08 + 0.19 * math.sin(7 * y + i))
            if (side < 0 and abs(y - (0.83 * x + 2.34)) < 0.66) or (side > 0 and y > -3 and x < 1.03):
                continue
            root = foot(x, y)
            if y > -4.6:
                root[2] = land(x, y)
            h = rng.uniform(0.38, 1.13) * (0.84 + 0.27 * math.sin(y * 3.12)) * min(1, abs(x - trail(y)) - 0.69)
            if i % 15 == 0 and abs(x - trail(y)) > 1.76 and y < -3:
                plants.rosette(ferns, root - UP * 0.026, h * 0.39, i, level)
            # The outer blades turn over sooner and keep their dry tips.
            for j in range([16, 9, 6, 4][level]):
                a = j * 2.4 + i
                length = h * rng.uniform(0.64, 1.48)
                t = np.linspace(0, 1, [5, 5, 4, 3][level])[:, None]
                base = root + unit(a) * rng.uniform(0, 0.087) - UP * 0.03
                path = (
                    base
                    + unit(a) * length * (0.09 * t + 0.53 * t * t)
                    + UP * length * t * (1.45 - rng.uniform(0.32, 1.36) * t)
                )
                across = unit(a + 1.57) + t * UP * rng.uniform(-1, 1)
                edge = 0.0075 * (1 - t**2 * 0.989) * across
                tint = srgb(rng.choice(["55631f", "81812c", "51561c", "898038", "766123"]))
                grass.grid(np.stack([path - edge, path + edge], axis=1), ((0.43 + 0.93 * t) * tint)[:, None, :])
        for i in range([144, 88, 59, 34][level]):
            y = rng.uniform(-4.59, 1.95)
            x = trail(y) + side * rng.normal(1.43, 0.39)
            litter.blade(fallen, rng, level, (x, y), land, masked=True, scale=litter_scale)
        for i in range([66, 36, 22, 11][level]):
            x, y = rng.normal(-5.88 if side < 0 else 3.51, 0.86), rng.normal(1.27 if side < 0 else -0.6, 0.56)
            litter.blade(fallen, rng, level, (x, y), land, masked=True, scale=litter_scale)
        # Small groups leave bare patches on the bends. Keep these in the
        # same material batches as the lower bank.
        for i in range([295, 170, 102, 60][level]):
            seed = np.random.default_rng([i, 557 + side])
            patch = np.random.default_rng([i // 4, 233 + side])
            y = patch.uniform(-33, -6.5) + seed.normal(0, 0.34)
            x = trail(y) + side * max(1.36, patch.uniform(1.42, 3.1) + seed.normal(0, 0.16))
            east, north = track.village((x, y))
            if math.hypot(east - 60.2, north - 109.2) < 0.72:
                continue
            blades = preview["grass"] if east > track.CUT + 0.45 else grass
            root = np.array([x, y, slope_height(x, y) - 0.036])
            height = seed.uniform(0.13, 0.61) * (1 + 0.29 * math.sin(3.6 * y))
            height *= 1 - 0.77 * smoothstep(1.61, 2.38, abs(x - trail(y)))
            # Grazed strip below the roof. A blade reaches sideways as it
            # arches, so fade to its usual height beyond the clear shoulder.
            radius = math.hypot(x - 4.219534, y + 20.276928)
            height = min(height, 0.144 + 0.71 * smoothstep(2.83, 3.72, radius))
            for j in range([6, 5, 4, 3][level]):
                axis = unit(i + j * 2.4)
                length = height * seed.uniform(0.7, 1.35)
                t = np.array([0, 0.39, 0.71, 1])[:, None]
                blade = root + length * (axis * (0.016 + 0.51 * t**2) + UP * t * (1.5 - seed.uniform(0.3, 1.14) * t))
                across = unit(i + j * 2.4 + 1.57) + UP * t * seed.uniform(-1.0, 1.0)
                edge = seed.uniform(0.004, 0.009) * (1 - 0.98 * t**2) * across
                tint = srgb(seed.choice(["495827", "667537", "474f1d", "8f7432"]))
                uv = np.stack(np.meshgrid([0.69, 0.72], t.ravel()), axis=-1)
                blades.grid(np.stack([blade - edge, blade + edge], axis=1), ((0.27 + 0.91 * t) * tint)[:, None, :], uv)
            if i % 3 == 0:
                deposit = fallen if east < track.CUT + 0.45 else blades
                for _ in range(2):
                    xy = trail(y) + side * seed.uniform(0.74, 1.61), y + seed.normal(0, 0.23)
                    litter.blade(
                        deposit,
                        seed,
                        max(1, level),
                        xy,
                        slope_height,
                        masked=deposit is fallen,
                        close=deposit is not fallen,
                        scale=litter_scale,
                    )
        grass.make("tussocks", green)
        if ferns.v:
            ferns.make("path ferns", grove.green)
        fallen.make("path litter", bpy.data.materials["spent leaves"])


def point(grove, level, green, land):
    """A bank-side mangrove bows over the creek. Keep each toe on the bed."""
    rng = np.random.default_rng(7615)
    # It stands twelve metres from the path across the shelf, as far as the trees over the creek, and is
    # drawn as they are: one level down.
    wood, leaves = trees.tree(694, min(3, level + 1), veined=True)
    tidal = bpy.data.materials["tidal bark"]
    root = np.array([10.98, 0.66, layout.WATER - 0.18])
    for batch, mat, label in [
        (wood, tidal, "spit mangrove"),
        (leaves, green, "spit crown"),
    ]:
        points = np.asarray(batch.v)
        points += np.maximum(points[:, 2:3] - 0.8, 0) * [0.14, 0.76, -0.07]
        batch.v = points + root
        batch.make(label, mat, root)
    knees, shoots, fallen = Batch(), Batch(), Batch()
    for i in range(8):
        a = math.tau * i / 8 + rng.normal(0, 0.14)
        h = rng.uniform(1.58, 2.96)
        start = root + [0.14 * (h - 0.8), 0.76 * (h - 0.8), h * 0.93]
        end = root + unit(a) * rng.uniform(1.93, 3.61)
        end[2] = land(*end[:2]) - 0.22 if end[0] < 13.92 else layout.WATER - 0.68
        # The root stays high to the knee, then turns down almost vertically.
        shoulder = start + unit(a + 0.35) * 0.81 + UP * rng.uniform(0.06, 0.45)
        bend = end + UP * (start[2] - end[2] + rng.uniform(-0.43, 0.13)) + unit(a + 1.4) * 0.29
        t = np.linspace(0, 1, 11 - level * 2)[:, None]
        path = start * (1 - t) ** 3 + 3 * shoulder * t * (1 - t) ** 2 + 3 * bend * t * t * (1 - t) + end * t**3
        knees.tube(path, np.linspace(0.126, 0.037, len(t)), [0.52, 0.46, 0.37], 8 - level, rough=0.074)
    for i in range(44):
        x, y = rng.uniform(3.2, 9.8), rng.uniform(-0.52, 2.87)
        if x > layout.shore(y) - 0.3 or 1.07 < y < 1.81:
            continue
        p = np.array([x, y, land(x, y)])
        q = p + UP * rng.uniform(0.07, 0.39) + unit(i) * 0.064
        knees.tube([p - UP * 0.08, q], [0.02, 0.005], [0.57, 0.52, 0.33], 5)
        trees.spray(shoots, q, i, 0.71, level, rng, veined=True)
        if i % 2:
            toe = p + unit(i + 1.8) * rng.uniform(0.49, 1.08)
            toe[2] = land(*toe[:2])
            knees.tube(
                [
                    p - UP * 0.05,
                    0.73 * p + 0.27 * toe + UP * 0.044,
                    0.41 * p + 0.59 * toe + UP * 0.062,
                    toe - UP * 0.09,
                ],
                [0.036, 0.031, 0.023, 0.011],
                [0.41, 0.35, 0.32],
                6,
            )
    for i in range([197, 114, 78, 41][level]):
        x, y = rng.uniform(2.21, 8.63), rng.uniform(-0.79, 2.72)
        if x < layout.shore(y) - 0.34:
            litter.blade(fallen, rng, level, (x, y), land, masked=True)
    for i in range(11):
        a = rng.uniform(-1.25, 1.25)
        start = root + UP * rng.uniform(2.1, 3.2) + [0.24, 1.41, 0]
        end = start + unit(a + 2.59) * rng.uniform(0.8, 2.33) + UP * rng.uniform(0.19, 0.97)
        mid = (start + end) * 0.5 + UP * 0.23
        knees.tube([start, mid, end], [0.064, 0.042, 0.019], [0.47, 0.44, 0.31], 6)
        for j in range(6 - level):
            tip = end + unit(j * 2.4 + i) * rng.uniform(0.19, 0.44) + UP * rng.uniform(-0.28, 0.48)
            knees.tube([end, tip], [0.011, 0.005], [0.47, 0.44, 0.31], 4)
            trees.spray(shoots, tip, a, 1.81, level, rng, veined=True)
    knees.make("low prop roots", tidal)
    shoots.make("creek seedlings", green)
    fallen.make("tide litter", bpy.data.materials["spent leaves"])


def tracks(level, land):
    runs = [
        (49, 0.13, [(-1.11, 1.95), (-1.24, 0.72), (-1.01, -0.7), (-1.23, -3.7)]),
        (53, 0.14, [(-2.39, 1.59), (-2.35, -0.72), (-2.37, -2.67), (-2.29, -3.9)]),
        (149, 0.22, [(1.52, 3.03), (2.19, 2.73), (3.47, 1.92), (4.74, 1.39)]),
    ]
    for group in (runs[:2], runs[2:]):
        debris = Batch()
        broken_clay(debris, level, land, group)
        for i, (count, spread, line) in enumerate(group):
            rng = np.random.default_rng(195 + i)
            for x, y in litter.drift([162, i], count * 7 // (level + 1), spread * 1.71, line):
                litter.crumb(debris, rng, x, y, land(x, y))
        debris.make("crumbled track", bpy.data.materials["clods"])


def soil(out):
    # The inland slope continues the dry layer beyond the playable wetness mask.
    mat = materials.material("inland clay", rough=0.88)
    tree = mat.node_tree
    images = []
    for name in ["compacted_diff", "compacted_nor_gl", "dry_clay_arm"]:
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(out / (name + ".png")), check_existing=True)
        if images:
            tex.image.colorspace_settings.name = "Non-Color"
        images.append(tex.outputs[0])
    shader = tree.nodes["Principled BSDF"]
    base = materials.mix(tree, images[0], materials.attribute(tree, "tint"), 1, "MULTIPLY")
    tree.links.new(base, shader.inputs["Base Color"])
    normal = tree.nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.39
    tree.links.new(images[1], normal.inputs["Color"])
    tree.links.new(normal.outputs[0], shader.inputs["Normal"])
    tree.links.new(materials.channels(tree, images[2])[1], shader.inputs["Roughness"])
    shader.inputs["Specular IOR Level"].default_value = 0.017
    return mat


def build(out, level, bank, plant, grove, green):
    profiles = cards.material(out)
    clay = soil(out)
    land = apron(bank, clay, level)
    track.publish(out)
    footing_crumbs(bank, level, clay)
    bend(creek_crowns(out, profiles), profiles, plant)
    leafy = {-1: Batch(), 1: Batch()}
    preview = {key: Batch() for key in ("trees", "roots", "grass")}
    ferns = {-1: Batch(), 1: Batch()}
    orchard(out, grove, profiles, level, leafy, land, preview, ferns)
    grass(grove, bank.land, green, level, leafy, land, preview, ferns)
    for name, label, mat in [
        ("grass", "tussocks", green),
        ("trees", "forest behind", profiles),
        ("roots", "forest trunks", grove.bark),
    ]:
        preview[name].make(label + " home preview", mat)["home_preview"] = True
    point(grove, level, green, bank.land)
    tracks(level, bank.land)
    before = set(bpy.context.scene.objects)
    compounds.houses(out, 3, [(foot(6.5, -36), 0.37, 3.3), (foot(-3.5, -40), 0.32, 2.91)], small=True)
    for obj in set(bpy.context.scene.objects) - before:
        obj["home_preview"] = True


if __name__ == "__main__":
    import forest_bake
    from woodland import card_bake

    folder = Path(sys.argv[sys.argv.index("--") + 1])
    forest_bake.atlas(folder, mango=True)
    card_bake.bake(folder)
    leaf_edges(folder)
