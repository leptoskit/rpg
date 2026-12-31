"""The same tidal bed as the simulation plan, refined locally under bare feet."""

import math

import clods
import layout as plan
import numpy as np
import scene
import silt
from handover import BANK_RELIEF, CLAY_TINT
from kit import noise, smoothstep
from place import litter, materials, plants
from place.earth import press, tiles_mesh
from place.geometry import Batch, unit


def steps():
    rng = np.random.default_rng(117)
    for start, angle, count, stride in [
        ((0.401, 2.93), 1.467, 9, 0.366),
        ((3.41, 6.88), 2.21, 5, 0.35),
        ((3.52, 1.52), -0.24, 5, 0.37),
        ((-1.47, 1.57), -1.46, 7, 0.354),
        ((-4.01, 17.64), -0.92, 5, 0.353),
    ]:
        for i in range(count):
            side = (-1) ** i
            p = np.array(start) + unit(angle)[:2] * (stride * i + rng.normal(0, 0.028))
            p += unit(angle + np.pi / 2)[:2] * (side * 0.081 + rng.normal(0, 0.018))
            yield (
                *p,
                angle + side * rng.uniform(0.03, 0.25),
                side,
                rng.uniform(0.91, 1.04),
                (0.58 if p[1] > 14 else rng.uniform(0.97, 1.43)),
            )


PRINTS = list(steps()) + [(-0.984, 23.91, 1.85, 1, 1.32, 1.1), (-1.168, 24.42, 1.61, -1, 1.23, 1.12)]
# Depth below the unpressed bed, shared by the Cycles pools and the mask.
SHOAL_FILL = 0.0075
POOLS = (7.29, 8.1, 8.81, 10.1, 11.45, 13.4)


# Hollows in the trampled strip. Half-axes follow where a keel was hauled.
HOLLOWS = [
    (1.37, 3.85, 0.31, 0.137),
    (1.14, 4.0, 0.137, 0.094),
    (0.91, 4.67, 0.091, 0.043),
    (1.52, 5.08, 0.334, 0.124),
    (1.08, 5.32, 0.21, 0.077),
    (0.856, 5.83, 0.193, 0.123),
    (2.31, 4.62, 0.23, 0.085),
]


def footings():
    sites = [
        (x - plan.SKEW * (y - plan.FRONT[1]), y, r * 1.1, r * 1.1, None, 0.034)
        for y in plan.GABLES
        for x, _, r in plan.POSTS
    ]
    sites.extend(
        [
            (*plan.DAD, 0.22, 0.22, 0, 0.026),
            (-3.1, 6.99, 0.24, 0.24, 0, 0.014),
            (-2.62, 5.06, 0.19, 0.19, 0, 0.012),
            (-2.19, 4.81, 0.42, 0.086, 0.72, 0.018),
            (*plan.LOG[:2], 1.28, 0.108, math.radians(plan.LOG[2]), 0.019),
        ]
    )
    return sites


FOOTINGS = footings()


def layout(level):
    # A dyadic lattice. Split cells with a single finer neighbour into a fan
    # so even the boundaries of the footprint patches have shared vertices.
    x, y = np.meshgrid(np.arange(-18, 14, 0.5), np.arange(-5, 35, 0.5))
    cells = np.column_stack([x.ravel(), y.ravel()])
    corners = np.array([[0, 0], [1, 0], [1, 1], [0, 1]])
    tiles = []
    for depth in range(8):
        size = 0.5 / 2**depth
        x, y = (cells + size / 2).T
        dist = np.abs(x - plan.shore(y))
        near = np.maximum(abs(x) - 3.25, abs(y - 5.1) - 2.64)
        detail = np.minimum(near, np.maximum(abs(x - 3.67) - 1.0, abs(y - 7.35) - 1.1))
        step = np.where((dist < 1.0 + size * 2) | (detail < size * 2), 0.03125, 0.125)
        step = np.where((dist < 0.3 + size * 2) & (abs(y) < 10), 0.015625, step)
        # Resolve the churned strip between the two impressions and the painter.
        shoal = (abs(y - 24.15) < 1.03 + size) & (abs(plan.shore(y) - x - 0.27) < 0.51 + size)
        step = np.where(shoal, 0.0078125, step)
        for x0, y0, rx, ry in HOLLOWS:
            inside = (abs(x - x0) < rx + ry + size * 2) & (abs(y - y0) < ry + size * 2)
            step = np.where(inside, 0.015625, step)
        step = np.where((dist > 10) & (detail > size * 2), 0.25, step)
        for px, py, rx, _, angle, _ in FOOTINGS:
            # At L1 only the narrow post holes need the extra subdivision.
            # The existing 12.5 cm grid resolves the larger block and baskets.
            if rx < 0.3 and (level != 2 or angle is None):
                close = np.hypot(x - px, y - py) < rx + 0.135 + size
                step = np.where(close, np.minimum(step, 0.015625), step)
        track = (abs(x + 1.86) < 0.46 + size) & (y < 2.0) & (y > -4.9)
        step = np.where(track, 0.015625, step)
        for px, py, angle, *_ in PRINTS:
            ca, sa = math.cos(angle), math.sin(angle)
            u = (x - px) * ca + (y - py) * sa
            v = (y - py) * ca - (x - px) * sa
            step = np.where(
                (abs(u) < 0.128 + 2 * size) & (abs(v) < 0.066 + 2 * size),
                (0.001953125 if py > 23 else 0.0078125 if py < 2 else 0.015625 if py > 14 else 0.00390625),
                step,
            )
        if level >= 3:
            step = np.maximum(step, 0.0078125 if level == 3 else 0.015625)
        split = size > step * 2**level
        tiles.append((size, cells[~split]))
        if not split.any():
            break
        cells = (cells[split, None, :] + corners * size / 2).reshape(-1, 2)

    # Integer keys for exact shared corners. A half-cell is 1/512 m at LOD0.
    def key(p):
        q = np.rint((p + [18, 5]) * 512).astype(np.int64)
        return q[..., 0] * 32768 + q[..., 1]

    corners_by_size = [key(c[:, None, :] + corners * s) for s, c in tiles if len(c)]
    keys = np.unique(np.concatenate(corners_by_size))
    faces = []
    extra = []
    for q in corners_by_size:
        ends = np.roll(q, -1, axis=1)
        mids = (q + ends) // 2
        split = np.isin(mids, keys, kind="sort")
        regular = q[~split.any(1)]
        faces.extend([regular[:, [0, 1, 2]], regular[:, [0, 2, 3]]])
        border = split.any(1)
        centre = (q[:, 0] + q[:, 2]) // 2
        extra.append(centre[border])
        # A print can refine by more than one level across a shared edge.
        # Walk the dyadic subdivisions all the way to the neighbouring corners.
        a, b = q[border].ravel(), ends[border].ravel()
        hub = np.repeat(centre[border], 4)
        while len(a):
            mid = (a + b) // 2
            divide = np.isin(mid, keys, kind="sort") & (mid != a) & (mid != b)
            faces.append(np.column_stack([a[~divide], b[~divide], hub[~divide]]))
            a, b = np.r_[a[divide], mid[divide]], np.r_[mid[divide], b[divide]]
            hub = np.tile(hub[divide], 2)
    keys = np.unique(np.concatenate([keys, *extra]))
    xy = np.column_stack([keys // 32768, keys % 32768]) / 512 - [18, 5]
    triangles = np.searchsorted(keys, np.concatenate(faces))
    # Every open edge must lie on the outside rectangle, even where an
    # impression reaches the border of a tile.
    a = triangles.ravel()
    b = np.roll(triangles, 1, axis=1).ravel()
    pair = np.minimum(a, b) * len(keys) + np.maximum(a, b)
    edge, count = np.unique(pair, return_counts=True)
    first, last = np.divmod(edge[count == 1], len(keys))
    x, y = ((xy[first] + xy[last]) * 0.5).T
    if (count > 2).any() or ((x > -18) & (x < 14) & (y > -5) & (y < 35)).any():
        raise ValueError("Unmatched or non-manifold bank edge")
    return xy, triangles


def tile_name(i, j):
    return "landing_ground" if (i, j) == (4, 2) else f"landing_ground_{i}_{j}"


class Bank:
    def __init__(self, out, mud_key=materials.SILT, repeat_m=2.0, relief=BANK_RELIEF):
        materials.prepare(out, clay_tint=CLAY_TINT)
        if mud_key == materials.SILT:
            silt.prepare(out)
            clods.prepare(out, relief)
        self.mud_key = mud_key
        self.repeat_m = repeat_m
        self.dry = materials.relief(out, materials.CLAY)
        self.wet = materials.relief(out, mud_key)
        self.damp = materials.relief(out, materials.CRUMB) if mud_key == materials.SILT else self.wet
        self.hollows = [(*h, float(plan.ground(*h[:2])) - 0.009) for h in HOLLOWS]

    def coordinates(self, x, y):
        # Taper into the scan's 1.3 m pitch near the prints without a UV seam.
        if self.mud_key != materials.SILT:
            return x / self.repeat_m, y / self.repeat_m

        def offset(t):
            tail = np.maximum(0, np.abs(t) - 1.2)
            return (1 / 1.3 - 0.5) * (np.clip(t, -1.2, 1.2) + np.sign(t) * np.tanh(tail))

        return x / 2 + offset(x + 1), y / 2 + offset(y - 24)

    def surface(self, xy, prints=True):
        x, y = xy.T
        base = plan.ground(x, y)
        p = np.column_stack([xy, base])
        ragged = noise(p, 2.4, 915) * 0.035 + noise(p, 11, 91) * 0.014
        uv = np.column_stack(self.coordinates(x, y)) + np.column_stack([noise(p, 0.49, 70), noise(p, 0.55, 80)]) * 0.08

        def sample(height):
            i, j = ((uv % 1) * height.shape[0]).astype(int).T
            return height[-1 - j, i] - 0.5

        a, b = sample(self.dry), sample(self.damp)
        depth = press(x, y, base, PRINTS, soft_from=23) if prints else np.zeros_like(base)
        # Follow the bend into the path instead of ending the wash on a row of texels.
        meander = noise(p, 0.63, 417)
        tide = smoothstep(-0.35, 1.35, x + ragged * 6 + 0.15 * (y - 5) + meander * 0.46)
        tide *= smoothstep(1.12, 3.86, y - 0.29 * (x - 1.4) + 0.89 * meander + 5 * ragged)
        mud = np.maximum(tide * 0.87, smoothstep(plan.HIGH + 0.34, plan.HIGH, base + np.minimum(0, ragged)))
        grit = noise(p, 24, 84)
        wear = plan.trodden(x, y)
        z = (
            base
            + mud * (grit * 0.0015 + 0.003 * noise(p, 9.8, 103))
            + (0.014 * (a * (1 - mud) + b * mud) + 0.0026 * grit) * (1 - 0.79 * wear)
            + ragged * 0.082
            - depth
        )
        edge = plan.shore(y) - x
        patch = smoothstep(1.87, 1.13, abs(y - 24.21))
        z = base - depth + (z - base + depth) * (1 - 0.78 * patch)
        # Only break the outer lip of the shoal. The nearly flat shelf
        # preserves half-filled toe impressions just a handspan inland.
        lip = patch * smoothstep(0.16, 0.045, abs(edge + 0.035))
        z += lip * (0.085 * ragged + 0.00055 * grit - 0.0014)
        churn = tide * smoothstep(7.3, 5.55, y) * smoothstep(3.25, 2.68, x)
        lumps = noise(p, 8.1, 105)
        # A keel scours the soft swells flat. Small clods, toe impressions
        # and the hollows below survive on the levelled surface.
        swells = plan.swells(x, y)
        z += churn * (0.004 * grit + 0.0018 * lumps - 0.79 * swells + 0.004 * b)
        # The wash climbs over rough silt tongues at the main bend.
        wash = smoothstep(6.1, 7.6, y) * smoothstep(15, 11, y) * smoothstep(1.3, 0.29, abs(edge))
        z += wash * (0.017 * grit + 0.037 * lumps + 0.068 * noise(p, 3.8, 107))
        for x0, y0, rx, ry, h in self.hollows:
            bowl = ((x - x0 + 0.64 * (y - y0)) / rx) ** 2 + ((y - y0) / ry) ** 2
            sink = smoothstep(1.31, 0.37, bowl + grit * 0.73 + ragged * 19 + lumps * 0.84)
            z += (h - 0.015 - z + 0.006 * grit) * sink
            depth = np.maximum(depth, np.where(bowl < 1.43, h - z + 0.007, 0))
        # Keep the lip of the shoal. Feather its inland end along the shore,
        # independently of the flat patch supporting the toe impressions.
        shoal = np.hypot((y - 24.21) / 3.9, (edge - 0.35) / 2.35)
        patch = smoothstep(1.04, 0.31, shoal + 0.14 * meander + 1.6 * ragged)
        # A tongue of washed clay breaks into clods at each draw of the tide.
        # Let the clods move both the colour boundary and the wet glints.
        clumps = noise(p, 38, 410)
        reach = edge + 2.2 * ragged + 0.082 * lumps + 0.052 * grit + 0.036 * clumps
        # The same grain continues under the first handspan of water.
        drift = smoothstep(0.045, -0.38, edge + ragged)
        z += drift * (0.027 * sample(self.wet) - 0.012 * b - 0.002 * grit)
        ridge = smoothstep(-0.41, 0.058, edge) * smoothstep(0.91, 0.42, edge)
        # Keep the pressed islands between the toes. They are only a few
        # millimetres wide and must stand above the surrounding churn.
        for px, py, *_ in PRINTS[-2:]:
            ridge *= smoothstep(0.09, 0.16, np.hypot(x - px, 0.52 * (y - py)))
        # The retreating wash flattens small peaks at the lip. On this
        # shallow grade a millimetre of relief moves the edge by 14 mm.
        relief = 1 - 0.68 * lip
        z += patch * ridge * relief * (0.0031 * clumps + 0.0029 * grit + 0.0023 * lumps)
        if self.mud_key == materials.SILT:
            # Restore the clods on the flat shoal but leave the floor of the
            # pressed heel clear. The unscaled scan height spans 14 mm.
            z += patch * relief * (1 - drift) * (1 - smoothstep(0, 0.003, abs(depth))) * 0.031 * b
        for y0 in POOLS:
            x0 = float(plan.shore(y0)) - 0.68
            bowl = ((x - x0 + 0.63 * (y - y0)) / 0.23) ** 2 + ((y - y0) / 0.16) ** 2
            z -= 0.043 * smoothstep(1, 0.37, bowl)
        # Water collects where the press or a slow dragging keel left a hollow.
        wet = np.maximum(smoothstep(plan.HIGH, plan.WATER + 0.028, z + ragged), smoothstep(0.001, 0.010, depth) * 0.67)
        wet = np.maximum(wet, tide * np.clip(0.41 + ragged * 7 - grit * 0.38, 0, 1))
        # Mixed roughness is about 0.35 on damp mud. Only the last handspan
        # reaches the glossy endpoint shared by the engine and Cycles.
        # A thin film survives in hollows above the tide. A crown just
        # two millimetres higher has drained but the clay stays damp.
        drain = smoothstep(-0.0011, 0.0025, z - base + 0.0008 * clumps)
        sheen = (1 - 0.40 * drain) * smoothstep(0.65, 0.15, reach + 0.057 * clumps)
        sheen = np.maximum(sheen, smoothstep(plan.WATER + 0.003, plan.WATER, z))
        # The raised negative part of the print is wet from the same squeeze.
        rim = 0.68 * smoothstep(0.00025, 0.0036, abs(depth))
        wet = wet * (1 - patch) + patch * np.maximum(sheen, rim)
        wet *= 1 - 0.25 * patch * smoothstep(0.0006, 0.003, -depth)
        if self.mud_key == materials.SILT:
            # Red reaches the damp layer by high water, clearing all dry
            # fissures. Green then takes the bed from clods into fine silt.
            wet = np.maximum(wet, 0.51 * smoothstep(plan.HIGH + 0.31, plan.HIGH + 0.02, z))
            # The film extends inland where hulls are hauled out. Knobs of
            # clay pierce it, breaking up the reflection of the sky.
            fringe = noise(p * [1, 0.44, 1], 4.5, 239)
            fingers = x + 0.14 * (y - 4) + 0.31 * meander + 0.22 * fringe + 5 * ragged
            film = smoothstep(0.68, 1.24, fingers)
            film *= smoothstep(2.51, 3.39, y + 0.23 * fringe) * smoothstep(8.6, 6.25, y)
            # Measure the depression beneath the local grade in metres.
            # The highest clods stay matt, the hollows fill to the surface.
            hollow = base - churn * 0.79 * swells - z - 0.012 * b + 0.0021 * fringe
            pools = smoothstep(0.0006, 0.0031, hollow)
            damp = np.clip(0.45 + 12 * hollow - 0.16 * clumps, 0.31, 0.63)
            wet = np.maximum(wet, film * (damp + (1 - damp) * pools))
            mud = drift
        # Intermittent rainwater in the groove down the middle of the track.
        # Small ridges separate reflective pockets instead of one long ribbon.
        furrow = abs(x + 1.88 + 0.155 * np.sin(y * 1.6) + 0.17 * meander + 0.49 * ragged)
        path = smoothstep(-4.98, -3.88, y) * smoothstep(2.34, 1.5, y)
        rut = smoothstep(0.171, 0.034, furrow) * path
        water = rut * smoothstep(-0.39, 0.22, clumps + 0.32 * meander)
        z -= 0.018 * rut + 0.011 * water
        wet = np.maximum(wet, np.clip(0.3 * path * smoothstep(0.62, 0.09, furrow) + 0.89 * water, 0, 1))
        # Seepage settles below the lip of the prints and in the broken rut.
        wet = np.maximum(wet, path * smoothstep(0.0002, 0.007, depth))
        pockets = smoothstep(-0.11, 0.26, 0.17 * np.sin(6.8 * y) + 0.19 * np.sin(3.1 * y) + meander)
        depth = np.maximum(depth, 0.016 * pockets * water**2)
        return z, uv, wet, mud, depth

    def build(self, out, level):
        xy, faces = layout(level + 1)
        z, uv, wet, mud, depth = self.surface(xy)
        worn = np.maximum(plan.trodden(*xy.T), smoothstep(0.002, 0.014, depth))
        distance = plan.shore(xy[:, 1]) - xy[:, 0]
        shoal = smoothstep(2.2, 1.1, abs(xy[:, 1] - 24.15)) * smoothstep(1.2, 0.64, abs(distance))
        # Dry iron-rich clay, fresh broken walls and pockets of darker soil.
        # The shader alone darkens the ground when the tide comes in.
        wall = shoal * smoothstep(0.0004, 0.0034, -depth)
        iron = (1 - mud) * (1 - 0.95 * shoal)
        tint = (1 - iron[:, None] * [0.0, 0.085, 0.31]) * (1 - 0.31 * wall[:, None])
        # Feet grind the crust into pale dust. Keep the coarser clay at
        # the sides of the path, independent of the changing water film.
        coarse = (1 - worn) * smoothstep(0.84, 1.76, distance)
        tint *= 1 - coarse[:, None] * [0.1316, 0.1645, 0.2256]
        # Hauling the canoes up turns dark organic silt into the laterite.
        # This seam remains when the track dries out.
        x, y = xy.T
        worked = smoothstep(0.39, 1.19, x + 0.14 * (y - 4)) * smoothstep(8.6, 6.2, y) * smoothstep(1.8, 3.3, y)
        worked *= 1 - mud
        pockets = smoothstep(0.27, -0.52, noise(np.column_stack([xy, z]), 7.6, 171))
        tint *= 1 - worked[:, None] * ([0.62, 0.49, 0.31] + pockets[:, None] * [0.25, 0.37, 0.54])
        # A darker shoulder of broken earth above the washed toe of the bank.
        shoulder = shoal * smoothstep(0.23, 0.49, distance + 0.13 * pockets)
        tint *= 1 - (shoulder * (0.75 + 0.43 * pockets))[:, None] * [0.37, 0.36, 0.39]
        damp = materials.CRUMB if self.mud_key == materials.SILT else None
        mat = materials.material(
            "laterite and mud", out, materials.CLAY, lift_bounce=True, mud_key=self.mud_key, damp_key=damp
        )
        bedding(xy, z, tint)
        points = np.column_stack([xy, z])
        wetness = np.column_stack([wet, mud, worn])
        self.normals = tiles_mesh(points, faces, uv, tint, wetness, mat, tile_name, (-18, -5), (8, 10))
        self.tint = tint
        self.points = points
        self.land = litter.ground_height(points, faces)
        print("bank", len(faces), "triangles", flush=True)
        pools = Batch()
        x, y = np.meshgrid(np.linspace(-2.36, -1.4, 65), np.linspace(-4.98, 2.34, 390))
        floor, _, _, _, depth = self.surface(np.column_stack([x.ravel(), y.ravel()]), prints=False)
        pools.grid(np.dstack([x, y, (floor + depth - 0.007).reshape(x.shape)]), 1)
        for px, py, a, _, scale, force in PRINTS:
            if force < 0.61:
                continue
            # Submerge a continuous patch beneath the unpressed bank. The
            # impression alone exposes it. The raised toes stay above it.
            u, v = np.meshgrid(np.linspace(-0.129, 0.124, 57), np.linspace(-0.064, 0.064, 29))
            xy = np.array([px, py]) + scale * (u[..., None] * unit(a)[:2] + v[..., None] * unit(a + np.pi / 2)[:2])
            unpressed = self.surface(xy.reshape(-1, 2), prints=False)[0].reshape(u.shape)
            waterline = unpressed - 0.005 - 0.006 * smoothstep(-0.04, 0.062, u)
            if py > 23:
                # A dished meniscus on the pressed walls catches a strip of sky.
                floor = self.surface(xy.reshape(-1, 2))[0].reshape(u.shape)
                line = unpressed.mean() - SHOAL_FILL
                meniscus = 0.0017 * np.exp(-np.abs(floor - line) / 0.003)
                waterline = line + meniscus
            pools.grid(np.dstack([xy, waterline]), 1)
        for x0, y0, rx, ry, h in self.hollows:
            u, v = np.meshgrid(np.linspace(-1.36, 1.36, 17), np.linspace(-1.36, 1.36, 13))
            bed = h - 0.079 * smoothstep(1.04, 1.62, u * u + v * v)
            pools.grid(np.dstack([x0 + rx * u - 0.64 * ry * v, y0 + ry * v, bed]), 1)
        # Trapped pockets sit a little above the retreating tide.
        for y0 in POOLS:
            x0 = float(plan.shore(y0)) - 0.68
            u = np.linspace(-0.24, 0.24, 12)
            v = np.linspace(-0.2, 0.2, 13)
            rows = []
            for j in v:
                rows.append(
                    [
                        [
                            x0 + i - 0.63 * j,
                            y0 + j,
                            plan.WATER + 0.025 - 0.067 * smoothstep(0.7, 1, (i / 0.23) ** 2 + (j / 0.16) ** 2),
                        ]
                        for i in u
                    ]
                )
            pools.grid(rows, 1)
        silt = scene.flat("silt in prints", (0.59, 0.37, 0.164), 0.012)
        puddle = silt.node_tree.nodes["Principled BSDF"]
        puddle.inputs["IOR"].default_value = 1.333
        puddle.inputs["Transmission Weight"].default_value = 0.69
        puddle.inputs["Specular IOR Level"].default_value = 0.94
        puddle.inputs["Coat Weight"].default_value = 0.64
        puddle.inputs["Coat IOR"].default_value = 1.333
        puddle.inputs["Coat Roughness"].default_value = 0.024
        # Wind barely reaches a heel-sized pool. Small ripples break the
        # reflection where the water meets the raised walls.
        nodes, links = silt.node_tree.nodes, silt.node_tree.links
        ripple = nodes.new("ShaderNodeTexNoise")
        links.new(nodes.new("ShaderNodeNewGeometry").outputs["Position"], ripple.inputs["Vector"])
        ripple.inputs["Scale"].default_value = 61
        ripple.inputs["Detail"].default_value = 1.0
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = 0.00072
        links.new(ripple.outputs[0], bump.inputs["Height"])
        links.new(bump.outputs[0], puddle.inputs["Normal"])
        # A clear film must let the sun reach the bottom when refractive
        # caustics are disabled in the reference render.
        pools.make("cycles_pools", silt).visible_shadow = False

    def scatter(self, level):
        rng = np.random.default_rng(742)
        n = 1730
        xy = rng.uniform([-4, 2], [3, 10], (n, 2))
        y = rng.uniform(4.6, 20, n)
        edge = np.column_stack([plan.shore(y) - rng.normal(0.59, 0.50, n), y])
        xy = np.concatenate((xy, edge, rng.uniform([-1.75, 22.67], [-0.76, 25.16], (n // 12, 2))))
        y = rng.uniform(23.25, 25.12, 1420)
        tideline = np.column_stack([plan.shore(y) - rng.normal(0.29, 0.29, len(y)), y])
        strip = rng.uniform([0.89, 3.15], [2.8, 5.96], (n // 4, 2))
        # Gather fragments where a dragged keel has broken the clay. Vary
        # each group around a centre, leaving clear water between groups.
        fragments = np.random.default_rng(261)
        centres = fragments.uniform([1.08, 3.47], [2.63, 5.21], (94, 2))
        chips = np.repeat(centres, 8, axis=0)
        chips += fragments.normal(0, [0.062, 0.038], chips.shape)
        xy = np.vstack([xy, tideline, strip, chips])
        z, _, wet, _, depth = self.surface(xy)
        worn = plan.trodden(*xy.T)
        batch = Batch()
        for k, (x, y) in enumerate(xy):
            if abs(depth[k]) > 0.001 or rng.random() < (0.30 if wet[k] > 0.41 else 0.92) * worn[k]:
                continue
            r = rng.lognormal(-4.35, 0.58) * (0.51 if y > 22 else 0.79)
            r = np.clip(r, 0.003, 0.010 if y > 22 else 0.015)
            if r < 0.0078 and y < 22 and k < len(xy) - len(chips):
                continue
            a = rng.uniform(0, 6.28)
            d = unit(a) * r
            b = unit(a + 1.57) * r * rng.uniform(0.38, 0.91)
            center = np.array([x, y, z[k]])
            tint = np.array([0.095, 0.066, 0.043])
            tint *= rng.uniform(0.85, 1.25) * (1 - wet[k] * 0.52)
            ring = np.linspace(0, 2 * np.pi, 7, endpoint=False)
            base = np.cos(ring)[:, None] * d + np.sin(ring)[:, None] * b
            # A broken plateau slopes into the clay on three sides. Carry
            # the high side through the centre instead of forming a peak.
            first = len(batch.v)
            h = r * rng.uniform(0.18, 0.38)
            lip = np.array([0.45, 0.62, 0.25, -0.15, -0.35, -0.22, 0.48])
            ridge = base * rng.uniform(0.76, 1.12, (7, 1))
            ridge[:, 2] = lip * h
            batch.v.append(center - 0.14 * d + [0, 0, h])
            batch.v.extend(center + ridge)
            batch.f.extend((first, first + 1 + j, first + 1 + (j + 1) % 7) for j in range(7))
            batch.c.extend([tint * 1.05] + [tint * 0.72] * 7)
            batch.uv.extend([(0, 0)] * 8)
        broken_clay(batch, level, self.land)
        # Kicked out from under the stool and log, along the edges of the swept space.
        for i, path in enumerate(
            [
                [(-3.14, 4.09), (-2.23, 4.66), (-1.61, 4.76), (-0.86, 5.17)],
                [(-2.67, 3.15), (-1.96, 3.82), (-1.46, 4.05), (-0.90, 4.63)],
                [(-1.29, 3.01), (-0.96, 3.66), (-0.51, 4.22), (-0.38, 5.13)],
            ]
        ):
            rng = np.random.default_rng([679, i])
            points = litter.drift([812, i], 165, 0.21, path)
            for x, y in points[: len(points) // (level + 1)]:
                litter.crumb(batch, rng, x, y, self.land(x, y))
        batch.make("crumbs", materials.material("clods", rough=0.71))


def bedding(xy, z, tint):
    """Raise the actual bank around each post. The last 13 cm blend into undisturbed clay."""
    for x, y, rx, ry, angle, height in FOOTINGS:
        near = np.max(abs(xy - [x, y]), axis=1) < rx + 0.2
        dx, dy = (xy[near] - [x, y]).T
        if angle is None:
            u, v = dx + plan.SKEW * dy, dy
        else:
            u = dx * math.cos(angle) + dy * math.sin(angle)
            v = dy * math.cos(angle) - dx * math.sin(angle)
        # Rounded oblongs beneath the two logs, circular under the posts.
        gap = np.hypot(np.maximum(abs(u) - (rx - ry), 0), v) - ry
        ragged = 0.014 * np.sin(62 * dx + x) + 0.012 * np.sin(81 * dy + y)
        fade = smoothstep(0.137, 0, gap + ragged) * smoothstep(-0.082, -0.012, gap)
        z[near] += height * fade * (0.89 + ragged * 8)
        tint[near] *= 1 - fade[:, None] * [0.52, 0.54, 0.48]


def footing_crumbs(bank, level, clay):
    """Loose crumbs sit halfway in the bank, with the same scanned surface as the dry clay."""
    batch = Batch()
    sides = (8, 6, 5, 4)[level]
    phase = np.arange(sides) * math.tau / sides
    for index, (x, y, rx, ry, angle, _) in enumerate(FOOTINGS):
        rng = np.random.default_rng([1228, index])
        for _ in range((14, 9, 5, 3)[level]):
            a = rng.uniform(0, math.tau)
            spread = rng.uniform(0.009, 0.098)
            u, v = math.cos(a) * (rx + spread), math.sin(a) * (ry + spread)
            if angle is None:
                px, py = x + u - plan.SKEW * v, y + v
            else:
                px, py = x + u * math.cos(angle) - v * math.sin(angle), y + u * math.sin(angle) + v * math.cos(angle)
            centre = np.array([px, py, bank.land(px, py)])
            r = 0.003 + 0.009 * rng.random() ** 2
            offset = rng.uniform(0, math.tau)
            h = r * rng.uniform(0.32, 0.66)
            rim = np.outer(np.cos(phase), unit(offset)) + np.outer(
                np.sin(phase), unit(offset + math.pi / 2)
            ) * rng.uniform(0.59, 0.97)
            rim *= r * rng.uniform(0.85, 1.13, (sides, 1))
            first = len(batch.v)
            batch.v.extend(centre + rim - [0, 0, h * 0.52])
            lip = centre + 0.72 * rim
            lip[:, 2] += h * rng.uniform(0.52, 0.85, sides)
            batch.v.extend(lip)
            batch.v.append(centre + 0.13 * rim[0] + [0, 0, h])
            tone = np.array([0.88, 0.78, 0.56]) * rng.uniform(0.73, 1.03)
            batch.c.extend(np.repeat([0.36, 0.80, 1.0], [sides, sides, 1])[:, None] * tone)
            for j in range(sides):
                p, q = first + j, first + (j + 1) % sides
                batch.f.extend(
                    [(p, q, p + sides), (q, q + sides, p + sides), (p + sides, q + sides, first + 2 * sides)]
                )
    # Project the grain from the soil underneath, including the damp collar.
    points = np.asarray(batch.v)
    _, batch.uv, *_ = bank.surface(points[:, :2])
    batch.c = np.asarray(batch.c)
    bedding(points[:, :2], points[:, 2].copy(), batch.c)
    batch.make("footing clay", clay)


def broken_clay(batch, level, land, runs=None):
    """Skewed plates split along the haul track and slump into small piles."""
    runs = runs or [
        (73, 0.128, [(1.24, 3.11), (1.51, 4.08), (1.33, 5.29), (1.55, 6.55)]),
        (92, 0.19, [(2.44, 3.79), (2.09, 4.47), (2.36, 5.19), (2.13, 6.58)]),
        (48, 0.071, [(-1.22, 23.58), (-1.39, 24.01), (-1.28, 24.56), (-1.51, 24.84)]),
    ]
    for run, (count, spread, path) in enumerate(runs):
        rng = np.random.default_rng([277, run])
        points = litter.drift([162, run], count, spread, path)
        for x, y in points[: count // (level + 1)]:
            if any(abs(x - px) < 0.14 and abs(y - py) < 0.22 for px, py, *_ in PRINTS):
                continue
            a = rng.uniform(0, math.tau)
            size = rng.uniform(0.023, 0.068) * (0.39 if y > 22 else 1)
            u, v = size * unit(a), size * rng.uniform(0.36, 0.87) * unit(a + math.pi / 2)
            angles = np.arange(6) * math.pi / 3 + rng.uniform(-0.18, 0.18, 6)
            rim = np.outer(np.cos(angles), u) + np.outer(np.sin(angles), v)
            rim *= rng.uniform(0.80, 1.12, (6, 1))
            height = size * rng.uniform(0.06, 0.19) * (0.65 if y > 22 else 1)
            foot = rim + [x, y, 0]
            foot[:, 2] = [land(px, py) - size * 0.16 for px, py, _ in foot]
            centre = np.array([x, y, land(x, y)])
            lip = centre + rim * rng.uniform(0.50, 0.82, (6, 1)) + 0.12 * u
            lip[:, 2] += height * (rng.uniform(0.24, 0.68, 6) + 0.22 * np.cos(angles))
            tint = np.array([0.062, 0.043, 0.028]) * rng.uniform(0.85, 1.25)
            start = len(batch.v)
            batch.v.extend([*foot, *lip, centre + 0.12 * u + [0, 0, height]])
            batch.uv.extend([(0, 0)] * 13)
            batch.c.extend(tint * np.r_[[0.52] * 6, rng.uniform(0.68, 1.0, 6), 0.98][:, None])
            for j in range(6):
                p, q = start + j, start + (j + 1) % 6
                batch.f.extend([(p, q, p + 6), (q, q + 6, p + 6), (p + 6, q + 6, start + 12)])


def wrack(bank, out, level):
    from kit import srgb

    # Leaves collect in the bends and under the painter, never across open water.
    rng = np.random.default_rng(1171)
    y = rng.uniform(5.5, 19.4, 144)
    y = np.r_[y, rng.uniform(6.52, 7.68, 8)]
    # The flood strands small groups of blades and empty cases along one
    # contour. The gaps are where the next wash carries the lighter ones off.
    y = np.r_[
        y,
        [
            23.15,
            23.34,
            23.51,
            23.60,
            23.64,
            23.83,
            23.88,
            24.03,
            24.29,
            24.43,
            24.48,
            24.63,
            24.71,
            24.79,
            25.01,
            25.13,
        ],
    ]
    x = plan.shore(y) - rng.normal(0.126, 0.168, len(y))
    x[y > 22] = plan.shore(y[y > 22]) + rng.normal(-0.039, 0.027, (y > 22).sum())
    xy = np.column_stack([x, y])
    heights = bank.surface(xy)[0]
    leaves = Batch()
    twigs = Batch()
    worn = np.random.default_rng(2902)
    for index, ((x, y), z) in enumerate(zip(xy, heights)):
        if any(abs(x - px) < 0.113 and abs(y - py) < 0.185 for px, py, *_ in PRINTS):
            continue
        a = rng.uniform(0, 6.28)
        p = np.array([x, y, max(z + 0.004, plan.WATER + 0.002)])
        u = unit(a) * rng.uniform(0.047, 0.106)
        v = unit(a + 1.57) * rng.uniform(0.008, 0.024)
        rows = []
        curl = rng.uniform(0.003, 0.032)
        torn = worn.choice([-1, -1, 2, 4, 5])
        if y > 22:
            a = 1.79 + worn.normal(0, 0.57)
            u = unit(a) * worn.uniform(0.064, 0.131)
            v = unit(a + 1.57) * worn.uniform(0.015, 0.027)
            u[2] = worn.uniform(-0.008, 0.008)
            curl *= 0.49
        for j, t in enumerate(np.linspace(0, 1, 8)):
            w = 0.005 + math.sin(math.pi * t) ** 0.7
            q = p + (t - 0.5) * u + [0, 0, curl * (t * 2 - 1) ** 2]
            rows.append([q - v * w * (0.22 if j == torn else 1) + [0, 0, 0.006 * w], q, q + v * w + [0, 0, 0.008 * w]])
        leaves.grid(
            rows,
            srgb(rng.choice(["bb8729", "956227", "d5a037", "715c23", "b09334"]))
            * rng.uniform(0.94, 1.69)
            * worn.uniform(0.45, 1.23, (8, 3, 1)),
            plants.uv(plants.BLADE, 3, len(rows)),
        )
        twigs.tube([row[1] + [0, 0, 0.002] for row in rows], 0.0009, [0.44, 0.34, 0.11], 3, caps=False)
        if rng.random() < (0.45 if y > 22 else 0.19):
            twigs.tube([p - u * 0.6, p + v, p + u * 0.85], [0.0034, 0.004, 0.002], srgb("583b21"), 4)
    # A split husk and seed cases strand against sticks in the wrack.
    y = np.array([23.72, 24.14, 24.48, 24.65])
    spots = np.column_stack((plan.shore(y) - [0.036, 0.054, 0.022, 0.082], y))
    for (x, y), z in zip(spots, bank.surface(spots)[0]):
        p = np.array([x, y, max(plan.WATER, z) + 0.002])
        u = unit(worn.uniform(0, 6.28))
        v = np.array([-u[1], u[0], 0])
        t = np.linspace(0, 1, 10)
        a = np.linspace(-1.2, 1.2, 8)
        husk = []
        for s in t:
            radius = 0.017 * math.sin(np.pi * s) ** 0.55
            mid = p + u * 0.062 * (s - 0.5) + [0, 0, 0.005 * np.cos(5 * s)]
            husk.append([mid + v * radius * np.sin(r) + [0, 0, radius * (1 - np.cos(r))] for r in a])
        twigs.grid(husk, worn.uniform(0.58, 1.22, (len(t), 1, 1)) * srgb("804118"))
    p = np.array([plan.shore(23.61) - 0.043, 23.61, plan.WATER + 0.012])
    twigs.tube([p, p + [0.037, -0.041, 0.001], p + [0.118, -0.088, -0.003]], [0.003, 0.004, 0.002], srgb("82562d"), 5)
    # The log is swept on the sitting side. Spent leaves catch on the inland roots.
    drift = np.random.default_rng(5602)
    for centre, count, spread in [
        ((-6.61, 13.60), 173, 1.46),
        ((-8.62, 15.11), 205, 1.53),
        ((-9.89, 19.3), 163, 1.74),
        ((-7.04, 10.51), 128, 1.37),
        ((-6.72, 17.14), 80, 0.87),
        ((-3.41, 16.87), 42, 0.56),
        ((-5.28, 19.88), 68, 1.45),
        ((-2.19, 21.32), 51, 1.03),
        ((-9.26, 21.32), 131, 1.41),
        ((-9.56, 24.61), 154, 1.57),
        ((-9.02, 27.13), 141, 1.29),
        ((-8.76, 30.11), 158, 1.53),
        ((-5.87, 22.89), 67, 1.15),
    ]:
        for i in range(count // (level + 1)):
            p = np.array(centre) + drift.normal(0, spread, 2)
            if p[0] > -1.12 or not 9.75 < p[1] < 34.68 or p[0] > plan.shore(p[1]) - 0.27:
                continue
            litter.blade(leaves, drift, level, p, bank.land, scale=1.04, masked=True)
            if i % 6 == 0:
                a = unit(drift.uniform(0, math.tau))[:2]
                length = drift.uniform(0.046, 0.237)
                q = np.stack([p, p + length * (0.39 * a + 0.086 * a[::-1]), p + length * a])
                line = [[x, y, bank.land(x, y) + 0.004] for x, y in q]
                twigs.tube(line, [0.004, 0.003, 0.001], srgb("7c5338"), 3, caps=False)
    # Leaves blow across the swept clay and lodge against the foot of the forest. The drift is deepest in its
    # bays and thins out within two strides.
    drift = np.random.default_rng(3121)
    for _ in range([400, 200, 100, 50][level]):
        y = drift.uniform(6, 34.6)  # The ground ends at 35.
        front, bay = plan.forest_front(y)
        x = front + abs(drift.normal(0.2, 1.2 if bay else 0.7))
        if -17.5 < x < -5.5:
            litter.blade(leaves, drift, level, (x, y), bank.land, scale=1.04, masked=True)
    leaves.make("wrack", plants.foliage(out, "spent leaves", 0.46))
    twigs.make("twigs", materials.material("petioles"))
