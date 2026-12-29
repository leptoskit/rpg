"""Turns a sculpted body and its clothes into a game character.

A design module (see `boy.py`) says what the person looks like. This module
does what is the same for everyone: skin weights, face shapes, reduction, two
UV sets, textures and four levels of detail.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial

import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

import drape
import face
import glb
import human
import mesh
import paint
import skeleton
import wrap
from human import BODY_VERTICES
from kit import smoothstep, srgb
from mesh import Part, join
from skeleton import INDEX, NAMES

SKIN_HEAD, EYE, TEETH, MOUTH, LASH, SKIN_BODY, CLOTH, CORD = range(8)
IN_HEAD = (SKIN_HEAD, EYE, TEETH, MOUTH, LASH)
CLOSE_ONLY = (TEETH, MOUTH, LASH)  # gone from the third level on
GRIDS = (EYE, TEETH, CLOTH, CORD)  # made of rows and columns, so whole rows can go
MASKS = ("upper_lip", "lower_lip", "palm", "knuckle", "nail", "palm_x", "palm_y", "finger")

BUDGET = (18000, 9000, 4500, 2000)


@dataclass
class Sources:
    makehuman: str  # MPFB's `data` folder
    faceunits: str
    visemes: str


def nearest(points, to):
    tree = KDTree(len(to))
    for i, p in enumerate(to):
        tree.insert(p, i)
    tree.balance()
    return np.array([tree.find(p)[1] for p in points])


class Person:
    def __init__(self, design, sources):
        self.design = design
        base = self.base = human.Base(sources.makehuman)
        canon = self.canon = base.positions * 10  # centimetres on the untouched base
        points = design.shape(base)

        weights = skeleton.dense_weights(base)
        helpers = nearest(base.positions[BODY_VERTICES:], base.positions[:BODY_VERTICES])
        weights[BODY_VERTICES:] = weights[helpers]
        at, _ = skeleton.joints(base, points)
        points = skeleton.stand(points, weights, at, design.LEGS_IN)
        points[:, 1] -= points[:BODY_VERTICES, 1].min()
        self.points = points
        self.at, tips = skeleton.joints(base, points)
        self.skeleton = skeleton.Skeleton(self.at, tips)
        self.skeleton.stand_on(points[:BODY_VERTICES], weights[:BODY_VERTICES])

        head = points[:BODY_VERTICES][canon[:BODY_VERTICES, 1] > 70]
        plain = (base.positions * human.SCALE)[:BODY_VERTICES][canon[:BODY_VERTICES, 1] > 70]
        self.head_scale = np.ptp(head[:, 0]) / np.ptp(plain[:, 0])
        self.shapes = face.shapes(base, points, sources.faceunits, sources.visemes, self.head_scale)
        # Only the head mesh has face shapes, so they end before it meets the body.
        for offset in self.shapes.values():
            offset *= smoothstep(0.004, 0.030, self.over_cord(points))[:, None]

        # The jaw takes what the open-mouth shape moves, as a share of a rigid turn.
        lower = base.vertices["helper-lower-teeth"]
        self.jaw_degrees = {}
        for name, offset in self.shapes.items():
            here, there = points[lower].mean(0) - self.at["jaw"], (points + offset)[lower].mean(0) - self.at["jaw"]
            self.jaw_degrees[name] = float(np.degrees(np.arctan2(here[1], here[2]) - np.arctan2(there[1], there[2])))
        rigid = face.turned(points, self.at["jaw"], self.jaw_degrees["jaw_open"])
        share = (self.shapes["jaw_open"] * rigid).sum(1) / np.maximum((rigid * rigid).sum(1), 1e-8)
        share = np.clip(share, 0, 1) * (canon[:, 2] > 4.5) * (canon[:, 1] < 69) * (canon[:, 1] > 57)
        weights = weights * (1 - share[:, None])
        weights[:, INDEX["jaw"]] += share
        self.weights = weights

    # --- Parts -----------------------------------------------------------

    def skin(self, waist, hem):
        """The visible skin. Everything the wrap covers is left out for good."""
        base, points, canon = self.base, self.points, self.canon
        quads = base.groups["body"]
        middle, at = canon[quads[:, :, 0]].mean(1), points[quads[:, :, 0]].mean(1)
        arm = (np.abs(middle[:, 0]) > 22) & (middle[:, 1] > 0)
        keep = arm | (at[:, 1] > waist - 0.024) | ((at[:, 1] < hem + 0.13) & (middle[:, 1] < 0))
        # Behind the eyes there is nothing to see.
        for center, radius in face.eyeballs(base, points):
            away = points[quads[:, :, 0]] - center
            inside = (np.linalg.norm(away, axis=2) < radius * 1.30).all(1) & (away[:, :, 2] < radius * 0.45).all(1)
            keep &= ~inside
        quads = quads[keep]
        middle = middle[keep]
        corner = human.triangulate(quads)
        uv = base.uvs[corner[:, :, 1]]
        triangles = corner[:, :, 0]
        middle = canon[triangles].mean(1)

        inner = (np.abs(middle[:, 0]) < 3.7) & (middle[:, 1] > 62) & (middle[:, 1] < 70) & (uv[:, :, 1].mean(1) < 0.14) & (uv[:, :, 0].mean(1) > 0.75)
        kind = np.where(inner, MOUTH, np.where((self.over_cord(points[triangles].mean(1)) > 0) & (middle[:, 1] > 50), SKIN_HEAD, SKIN_BODY))

        normals = human.vertex_normals(points, triangles)
        hair = smoothstep(-0.2, 1.6, paint.hairline(canon)) * self.design.HAIR(canon)
        sculpted = points + normals * hair[:, None]
        # Under the wrap the thighs slim away, so no stride can push them through it.
        hidden = smoothstep(hem + 0.03, hem + 0.12, points[:, 1]) * (canon[:, 1] < 0) * (np.abs(canon[:, 0]) < 30)
        sculpted -= normals * 0.022 * hidden[:, None]
        whole = Part(sculpted, triangles, uv, kind=kind)
        whole.carried = {"canon": canon, "weights": self.weights, "masks": self.masks(), "canon_normal": self.canon_normals()}
        for name, offset in self.shapes.items():
            whole.shapes[name] = offset
            whole.shape_normals[name] = human.vertex_normals(sculpted + offset, triangles) - whole.normals
        return whole.select(np.ones(len(triangles), dtype=bool))

    def canon_normals(self):
        return human.vertex_normals(self.canon, human.triangulate(self.base.groups["body"][:, :, 0]))

    def masks(self):
        """Where lips, palms, soles, knuckles and nails are: one column for each of `MASKS`.

        `palm_x` and `palm_y` measure across the palm (towards the thumb) and
        along it (wrist 0, knuckles 1). `finger` counts joints along a finger,
        and runs below zero along the thumb.
        """
        base, canon = self.base, self.canon
        lips = self.design.masks(base)
        n = self.canon_normals()
        palm, knuckle, nail = (np.zeros(len(canon)) for _ in range(3))
        palm_x, palm_y, finger = np.full(len(canon), 9.0), np.full(len(canon), 9.0), np.full(len(canon), -0.5)
        cube = lambda name: canon[base.vertices["joint-" + name]].mean(0)
        for s in "lr":
            wrist, index, pinky, middle = (cube(f"{s}-{j}") for j in ("hand", "finger-2-1", "finger-5-1", "finger-3-1"))
            along, across = skeleton.unit(middle - wrist), index - pinky
            down = skeleton.unit(np.cross(along, across) if s == "l" else np.cross(across, along))
            hand = self.weights[:, [INDEX[b] for b in NAMES if b.endswith("_" + s) and (b.startswith("hand") or b[:-5] in skeleton.FINGERS)]].sum(1)
            facing_palm = n @ down
            palm = np.maximum(palm, hand * smoothstep(-0.25, 0.45, facing_palm) * smoothstep(-1.8, 2.0, (canon - wrist) @ along))
            arm = (np.sign(canon[:, 0]) == (1 if s == "l" else -1)) & (np.abs(canon[:, 0]) > 30) & (canon[:, 1] > 0)
            palm_x[arm] = ((canon - middle) @ across / (across @ across))[arm]
            palm_y[arm] = ((canon - wrist) @ along / np.linalg.norm(middle - wrist))[arm]
            nearest_finger = np.full(len(canon), np.inf)
            for f in range(1, 6):
                chain = [cube(f"{s}-finger-{f}-{k}") for k in (1, 2, 3, 4)]
                for k in (0, 1, 2):
                    near = np.exp(-((np.linalg.norm(canon - chain[k], axis=1) / 0.95) ** 2) * 1.5)
                    knuckle = np.maximum(knuckle, hand * near * smoothstep(0.1, 0.7, -facing_palm) * (0.9 if k else 1.0))
                share = np.stack([(canon - a) @ (b - a) / ((b - a) @ (b - a)) for a, b in zip(chain, chain[1:])], 1)
                gap = np.min([np.linalg.norm(canon - a - np.clip(t, 0, 1)[:, None] * (b - a), axis=1) for a, b, t in zip(chain, chain[1:], share.T)], axis=0)
                joint = np.where(share[:, 2] > 0, 2 + share[:, 2], np.where(share[:, 1] > 0, 1 + np.minimum(share[:, 1], 1), np.minimum(share[:, 0], 1)))
                joint = np.maximum(joint, -0.5) if f > 1 else -0.6 - np.maximum(joint, 0)
                mine = arm & (gap < nearest_finger)
                finger[mine], nearest_finger[mine] = joint[mine], gap[mine]
                run = skeleton.unit(chain[3] - chain[2])
                spot = chain[3] - run * 0.45
                back = -down if f > 1 else skeleton.unit(np.cross(run, np.cross(-down, run)) + 0.8 * skeleton.unit(np.cross(run, down)) * (1 if s == "l" else -1))
                offset = canon - spot
                lengthwise = offset @ run
                near = (np.abs(lengthwise) < 0.75) & (np.linalg.norm(offset, axis=1) < 1.3)
                nail = np.maximum(nail, near * hand * smoothstep(0.62, 0.86, n @ back))
        foot = self.weights[:, [INDEX[f"{b}_{s}"] for b in ("foot", "ball") for s in "lr"]].sum(1)
        palm = np.maximum(palm, foot * smoothstep(0.15, 0.75, -n[:, 1]))
        toe = foot * (canon[:, 2] > 15.5) * smoothstep(0.55, 0.85, n[:, 1] * 0.8 + n[:, 2] * 0.35)
        nail = np.maximum(nail, toe * (canon[:, 2] > 16.6) * 0.8)
        for joint, reach in (("knee", 5.0), ("elbow", 4.0)):
            for s in "lr":
                offset = canon - cube(f"{s}-{joint}")
                away = n[:, 2] if joint == "knee" else -n[:, 2]
                knuckle = np.maximum(knuckle, 0.75 * np.exp(-1.6 * (np.linalg.norm(offset, axis=1) / reach) ** 2) * smoothstep(0.0, 0.7, away))
        return np.stack([lips["upper_lip"], lips["lower_lip"], palm, knuckle, nail, palm_x, palm_y, finger], 1)

    def over_cord(self, points):
        """How far above the join of head and body, in metres."""
        up, drop = self.design.CORD_SPLIT
        return points[:, 1] - (self.at["neck_01"][1] + up - drop * points[:, 2])

    def cord(self, skin, radius=0.0024, length=0.315, columns=4, rows=40):
        """A plain cord, resting where the neck meets the shoulders."""
        tree = mesh.BVHTree.FromPolygons([Vector(p) for p in skin.points], skin.triangles.tolist())
        around = np.linspace(0, 2 * np.pi, rows + 1)
        ring = np.stack([np.sin(around), np.full(rows + 1, 0.35), np.cos(around)], 1)[:-1]
        path = self.at["neck_01"] + (0, 0.004, 0.012) + ring * (0.085, 0.05, 0.085)
        # A loop of string, dropped on him and left to settle.
        for step in range(400):
            link = length / rows * (1 + 0.7 * max(0, 1 - step / 200))
            path = path - (0, 0.0006, 0)
            for _ in range(6):
                for start in (0, 1):
                    i = np.arange(start, rows, 2)
                    j = (i + 1) % rows
                    gap = path[j] - path[i]
                    far = np.linalg.norm(gap, axis=1, keepdims=True)
                    fix = 0.5 * gap * (1 - link / far)
                    path[i] += fix
                    path[j] -= fix
            path += 0.12 * ((np.roll(path, 1, 0) + np.roll(path, -1, 0)) / 2 - path)
            for i, p in enumerate(path):
                at, normal, _, _ = tree.find_nearest(Vector(p))
                depth = (p - np.array(at)) @ np.array(normal)
                if depth < radius * 0.8:
                    path[i] += np.array(normal) * (radius * 0.8 - depth)
        path = np.concatenate([path, path[:1]])
        out = skeleton.unit(np.stack([np.sin(around), np.zeros(rows + 1), np.cos(around)], 1))
        up = np.array([0.0, 1.0, 0.0])
        turn = np.linspace(0, 2 * np.pi, columns + 1)
        points = path[:, None] + radius * (np.cos(turn)[None, :, None] * out[:, None] + np.sin(turn)[None, :, None] * up)
        flat, triangles, uv = face.grid(points)
        part = Part(flat, triangles, uv)
        outward = np.repeat(path, columns + 1, 0)
        if ((part.points[part.triangles].mean(1) - outward[part.triangles].mean(1)) * np.cross(
                flat[triangles[:, 1]] - flat[triangles[:, 0]], flat[triangles[:, 2]] - flat[triangles[:, 0]])).sum() < 0:
            part = Part(flat, triangles[:, ::-1], uv[:, ::-1])
        part.normals = skeleton.unit(part.points - outward)
        run = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
        part.carried["cloth"] = np.stack([np.repeat(run, columns + 1), np.tile(turn / (2 * np.pi), rows + 1), np.zeros(len(flat))], 1)
        mesh.number_grid(part, points.shape)
        part.kind[:] = CORD
        host = nearest(part.points, skin.points)
        part.carried["weights"] = skin.carried["weights"][host]
        return part

    def cloth(self, sheets, waist, hem, center):
        """The wrap, hung on the bones of its eight strips."""
        reach = []
        outer = sheets[0].points
        for k in range(len(skeleton.CLOTH)):
            a = 2 * np.pi * k / len(skeleton.CLOTH)
            row = outer[7]
            angle = np.arctan2(row[:, 0] - center[0], row[:, 2] - center[1])
            near = np.argmin(np.abs(np.angle(np.exp(1j * (angle - a)))))
            reach.append(np.hypot(row[near, 0] - center[0], row[near, 2] - center[1]))
        self.skeleton.wrap(center, waist - 0.02, reach, waist - 0.02 - hem)
        parts = []
        for sheet in sheets:
            flat, triangles, uv = face.grid(sheet.points)
            corner = flat[triangles]
            normal = np.cross(corner[:, 1] - corner[:, 0], corner[:, 2] - corner[:, 0])
            if sheet.name == "outer":
                want = corner.mean(1) - np.array([center[0], 0, center[1]]) * (1, 0, 1)
                want[:, 1] = 0
            elif sheet.name == "inner":
                want = np.array([center[0], hem + 0.02, center[1]]) - corner.mean(1)
                want[:, 1] -= 0.05
            else:
                rows, columns = sheet.points.shape[:2]
                spine = np.repeat(sheet.points[:, :-1].mean(1), columns, 0)
                want = corner.mean(1) - spine[triangles].mean(1)
            if (normal * want).sum() < 0:
                triangles, uv = triangles[:, ::-1], uv[:, ::-1]
            part = Part(flat, triangles, uv)
            mesh.number_grid(part, sheet.points.shape)
            part.kind[:] = CLOTH
            inside = np.full(len(flat), 1.0 if sheet.name == "inner" else 0.0)
            part.carried["cloth"] = np.column_stack([sheet.cloth.reshape(-1, 2), inside])
            part.carried["weights"] = self.hang(flat, waist, hem, center, sheet.name)
            # The rest shape of UVs is the cloth itself, so stripes keep their width.
            own = sheet.cloth.reshape(-1, 2)
            part.uv = np.stack([own[:, 0], -own[:, 1]], 1)[part.triangles] if sheet.name in ("outer", "inner") else part.uv
            if sheet.name == "inner":
                part.uv = np.stack([own[:, 0], own[:, 1]], 1)[part.triangles]
            parts.append(part)
        return parts

    def hang(self, points, waist, hem, center, name):
        """Weights from the waist, which is still, to the hem, which swings."""
        weights = np.zeros((len(points), len(NAMES)))
        angle = np.arctan2(points[:, 0] - center[0], points[:, 2] - center[1])
        if name in ("knot", "long", "short"):
            angle[:] = self.design.KNOT
        down = np.clip((waist - 0.02 - points[:, 1]) / (waist - 0.02 - hem), 0, 1)
        swing = smoothstep(0.0, 0.24, down)
        if name == "knot":
            swing = swing * 0
        count = len(skeleton.CLOTH)
        share = drape.weights((angle / (2 * np.pi) * count) % count, down)
        for k, strip in enumerate(skeleton.CLOTH):
            for part in (0, 1):
                weights[:, INDEX[f"cloth_{strip}_0{part + 1}"]] = swing * share[:, k, part]
        weights[:, INDEX["pelvis"]] += (1 - swing) * 0.65
        weights[:, INDEX["spine_01"]] += (1 - swing) * 0.35
        return weights

    def mouth_parts(self):
        """Teeth, tongue and lashes, with the shapes that move them."""
        base, points = self.base, self.points
        hinge = self.at["jaw"]
        parts = []
        for name, upper in (("helper-upper-teeth", True), ("helper-lower-teeth", False)):
            part = face.teeth(points[base.vertices[name]], upper)
            part.kind[:] = TEETH
            weights = np.zeros((len(part.points), len(NAMES)))
            weights[:, INDEX["Head" if upper else "jaw"]] = 1
            part.carried["weights"] = weights
            if not upper:
                self.follow_jaw(part, hinge)
            parts.append(part)
        corner = human.triangulate(base.groups["helper-tongue"])
        tongue = Part(points, corner[:, :, 0], base.uvs[corner[:, :, 1]])
        tongue.kind[:] = MOUTH
        weights = np.zeros((len(points), len(NAMES)))
        weights[:, INDEX["jaw"]] = 1
        tongue.carried = {"weights": weights, "canon": self.canon, "tongue": np.ones((len(points), 1))}
        tongue.shapes = dict(self.shapes)
        tongue = tongue.select(np.ones(len(corner), dtype=bool))
        for name in tongue.shapes:
            tongue.shape_normals[name] = np.zeros_like(tongue.points)
        parts.append(mesh.reduce(tongue, 110, np.ones(len(tongue.points))))
        for side, (center, radius) in zip("lr", face.eyeballs(base, points)):
            lash, source = face.lashes(points, face.lid_edge(base, side), center, side)
            lash.kind[:] = LASH
            lash.carried["weights"] = self.weights[source]
            for name, offset in self.shapes.items():
                lash.shapes[name] = offset[source].copy()
                lash.shape_normals[name] = np.zeros_like(lash.points)
                # A closed lid points its lashes down.
                if name == f"blink_{side}":
                    tip = lash.points - points[source]
                    lash.shapes[name][:, 1] -= np.maximum(tip[:, 1], 0) * 1.7
            parts.append(lash)
            ball = face.eye(center, radius)
            ball.kind[:] = EYE
            ball.carried["weights"] = np.zeros((len(ball.points), len(NAMES)))
            ball.carried["weights"][:, INDEX[f"eye_{side}"]] = 1
            parts.append(ball)
        return parts

    def follow_jaw(self, part, hinge):
        for name, degrees in self.jaw_degrees.items():
            part.shapes[name] = face.turned(part.points, hinge, degrees)
            if name == "grin":  # it shows the upper row, and one stray lower tooth would look like a fault
                part.shapes[name][:, 1] -= 0.004
            part.shape_normals[name] = np.zeros_like(part.points)

    # --- The whole person ------------------------------------------------

    def assemble(self):
        """Every part at its first level of detail."""
        waist, hem = self.design.waist_and_hem(self.base, self.points)
        torso = ~((np.abs(self.canon[:BODY_VERTICES, 0]) > 20) & (self.canon[:BODY_VERTICES, 1] > 0))
        body = self.points[:BODY_VERTICES][torso]
        band = body[np.abs(body[:, 1] - waist) < 0.03]
        center = (band[:, [0, 2]].max(0) + band[:, [0, 2]].min(0)) / 2
        sheets, self.girth = wrap.drape(body, waist, hem, self.design.KNOT)
        cloth = self.cloth(sheets, waist, hem, center)
        skin = self.skin(waist, hem)
        cord = self.cord(skin)
        small = self.mouth_parts()

        skin.carried["open"] = mesh.occlusion(skin, [cloth[0], cloth[1]])[:, None]
        for part in cloth + [cord]:
            part.carried["open"] = mesh.occlusion(part, [skin] + [c for c in cloth if c is not part])[:, None]
        for part in small:
            part.carried["open"] = np.full((len(part.points), 1), 1.0 if part.kind[0] in (EYE, LASH) else 0.55)

        rest = sum(len(p.triangles) for p in cloth + [cord] + small)
        x, y, z = np.abs(skin.carried["canon"]).T
        round_ = (y > 60) & (x < 14) & ~((z > 9) & (y < 76)) & ~((x > 7.2) & (y > 66) & (y < 76))
        ear = (x > 7.4) & (y > 66) & (y < 76) & (z < 8)
        skin = mesh.refine(skin, np.select([ear, round_], [0.0055, 0.008], 0.016))
        print(f"skin: {len(skin.triangles)} triangles before it is reduced")
        skin = mesh.reduce(skin, BUDGET[0] - rest - 60, self.freely(skin, hem))
        parts = join([skin, *cloth, cord, *small])
        parts.shapes = {name: parts.shapes[name] for name in face.SHAPES}
        # The two texture sets, then one square for the whole person.
        head = np.isin(parts.kind, IN_HEAD)
        density = np.ones(len(parts.triangles))
        for kind, scale in self.design.DENSITY.items():
            density[parts.kind == kind] = scale
        density[(parts.kind == CLOTH) & (parts.carried["cloth"][parts.triangles][:, :, 2].mean(1) > 0.5)] *= 0.45
        uv = np.empty_like(parts.uv)
        for keep in (head, ~head):
            uv[keep] = mesh.pack(parts.select(keep), density[keep], 0.006 if keep is head else 0.003)
        parts.uv2 = mesh.pack(parts, np.ones(len(parts.triangles)), 0.004)
        parts.uv = uv
        self.person = parts
        for kind, name in enumerate(("head skin", "eyes", "teeth", "mouth", "lashes", "body skin", "cloth", "cord")):
            print(f"{name}: {(parts.kind == kind).sum()} triangles")
        return parts

    def freely(self, part, hem):
        """Where triangles may go first: 1 for scalp and trunk, 0 for lids and lips."""
        c, w = part.carried["canon"], part.carried["weights"]
        x, y, z = np.abs(c[:, 0]), c[:, 1], c[:, 2]
        free = np.full(len(c), 0.85)
        front = smoothstep(8, 12, z) * smoothstep(60, 63, y) * (1 - smoothstep(77, 80, y))
        free = free * (1 - front) + 0.38 * front
        crown = smoothstep(74, 78, y) * (1 - front)
        free = free * (1 - crown) + 0.78 * crown
        ears = np.exp(-(((x - 8.2) / 1.1) ** 2)) * (y > 67.5) * (y < 74.5) * (z < 8)
        free = free * (1 - 0.92 * ears)
        lids = np.exp(-(((x - 3.2) / 2.0) ** 2 + ((y - 72.9) / 0.9) ** 2)) * (z > 11)
        lip = (1 - smoothstep(2.7, 3.6, x)) * (1 - smoothstep(1.1, 2.0, np.abs(y - 66.1))) * (z > 13.4)
        free = free * (1 - np.maximum(lids * 0.97, lip))
        nose = np.exp(-((x / 1.9) ** 2 + ((y - 68.9) / 1.2) ** 2)) * (z > 13)
        free = free * (1 - 0.55 * nose)
        inside = (y > 60) & (z < 15.2) & (np.abs(x) < 3.8) & (z > 5) & (part.carried["open"][:, 0] < 0.25)
        free[inside] = 1.0
        hands = w[:, [INDEX[b] for b in NAMES if b[:-5] in skeleton.FINGERS]].sum(1)
        free = free * (1 - 0.35 * hands)
        free[(y < 0) & (part.points[:, 1] > hem + 0.04)] = 1.0  # thigh that the wrap hides
        return np.clip(free, 0, 1)

    def levels(self):
        """Four levels of detail. The far two have no mouth, lashes or face shapes."""
        person = self.person
        gridded = np.isin(person.kind, GRIDS)
        grown = person.select(~gridded)
        _, hem = self.design.waist_and_hem(self.base, self.points)
        lips = person.points[np.argmin(np.linalg.norm(person.carried["canon"] - (0, 66.1, 15.5), axis=1))]
        out = [person]
        for count, share, give in zip(BUDGET[1:], (0.24, 0.26, 0.40), (0.0, 0.15, 0.4)):
            close = count == BUDGET[1]
            if not close and grown.shapes:
                grown = mesh.seal(grown.select(~np.isin(grown.kind, CLOSE_ONLY)), lips, 0.035)
                grown.shapes, grown.shape_normals = {}, {}
            grids = person.select(gridded & (close | (person.kind != TEETH)))
            grids = mesh.thin(grids, share * count)
            if not close:
                grids.shapes, grids.shape_normals = {}, {}
            # Everything gives way with distance, but the lips stay shut.
            mouth = np.linalg.norm(grown.points - lips, axis=1) < 0.024
            free = np.maximum(self.freely(grown, hem), np.where(mouth, give / 4, give))
            grown = mesh.reduce(grown, count - 20 - len(grids.triangles), free, ("uv", "uv2"))
            out.append(join([grown, grids]))
        return out

    # --- Textures --------------------------------------------------------

    def textures(self, folder, head_size=1024, body_size=2048):
        head = np.isin(self.person.kind, IN_HEAD)
        paths = {}
        for name, keep, size in (("head", head, head_size), ("body", ~head, body_size)):
            part = self.person.select(keep)
            texels = mesh.Texels(part.uv, size)
            with ThreadPoolExecutor(4) as pool:
                painted = list(pool.map(partial(self.paint, part=part), texels.pieces()))
            color, rough, height, openness = (np.concatenate(v) for v in zip(*painted))
            normal = mesh.relief(texels, part, part.uv, height)
            orm = np.stack([openness, rough, np.zeros(len(rough))], 1)
            paths[name] = (
                save(f"{self.design.NAME}_{name}_color", texels.image(color, srgb(self.design.TONE)), folder, True),
                save(f"{self.design.NAME}_{name}_normal", normal, folder, False),
                save(f"{self.design.NAME}_{name}_orm", texels.image(orm, (0.8, 0.6, 0.0)), folder, False),
            )
            print(f"{name}: {size} px, {texels.mask.mean():.0%} of the map used")
        return paths

    def paint(self, texels, part):
        """Runs each painter on the texels it owns."""
        kinds = part.kind[texels.rows]
        get = lambda name: texels.sample(part, part.carried[name])
        canon, masks, openness = get("canon"), get("masks"), get("open")[:, 0]
        normal = get("canon_normal")
        color, rough, height = np.zeros((len(kinds), 3)), np.zeros(len(kinds)), np.zeros(len(kinds))
        for kind in np.unique(kinds):
            on = kinds == kind
            c = canon[on]
            if kind in (SKIN_HEAD, SKIN_BODY):
                m = dict(zip(MASKS, masks[on].T))
                result = self.design.skin(c, normal[on], m, kind == SKIN_HEAD)
            elif kind == EYE:
                result = paint.eye(get("eye")[on], face.IRIS)
            elif kind == TEETH:
                result = paint.tooth(get("tooth")[on])
            elif kind == MOUTH:
                result = paint.mouth(c, get("tongue")[on][:, 0])
            elif kind == LASH:
                result = np.tile([0.006, 0.0045, 0.004], (on.sum(), 1)), np.full(on.sum(), 0.7), np.zeros(on.sum())
            elif kind == CLOTH:
                at = get("cloth")[on]
                result = paint.cloth(at[:, :2], at[:, 2], self.girth)
            else:
                result = paint.cord(get("cloth")[on])
            color[on], rough[on], height[on] = result[:3]
            if len(result) > 3:
                openness[on] *= result[3]
        return np.clip(color, 0.0015, 0.95), np.clip(rough, 0.04, 1), height, np.clip(openness, 0, 1)

    # --- Export ----------------------------------------------------------

    def covered(self, clips, looks=12):
        """Counts leg skin that has come out through the wrap, at `looks` moments of each clip."""
        person = self.person
        weights = person.carried["weights"]
        joints4, weights4 = skeleton.four(weights)
        cloth, skin = person.triangles[person.kind == CLOTH], person.triangles[person.kind == SKIN_BODY]
        leg = weights[:, [INDEX[f"{b}_{s}"] for b in ("thigh", "calf") for s in "lr"]].sum(1) > 0.6
        leg = np.intersect1d(np.where(leg)[0], skin)
        for clip in clips:
            rotation, position = clip.world()
            worst = (0, 0.0)
            for f in np.linspace(0, clip.frames - 1, looks).astype(int):
                posed = self.skeleton.skin(person.points, joints4, weights4, rotation[f : f + 1], position[f : f + 1])[0]
                around = mesh.BVHTree.FromPolygons([Vector(p) for p in posed], cloth.tolist())
                normals = human.vertex_normals(posed, skin)
                out = 0
                for i in leg:
                    at, away = Vector(posed[i]), Vector(normals[i])
                    if around.ray_cast(at + away * 5e-4, away, 0.30)[0] is None:
                        out += around.ray_cast(at - away * 5e-4, -away, 0.035)[0] is not None
                worst = max(worst, (out, round(float(clip.times[f]), 2)))
            print(f"{clip.name}: at most {worst[0]} of {len(leg)} leg points outside the wrap, at {worst[1]} s")

    def write(self, path, levels, paths, clips=()):
        """One GLB. Parts are named `head_lod0`, `body_lod0` and so on."""
        writer = glb.Writer()
        rotation, translation = self.skeleton.local()
        skin, first = writer.skeleton(NAMES, skeleton.PARENTS, rotation, translation, self.skeleton.rotation,
                                      self.skeleton.position, self.design.NAME)
        materials = {n: writer.material(f"{self.design.NAME}_{n}", *paths[n]) for n in ("head", "body")}
        counts, faces = {}, []
        for number, level in levels:
            head = np.isin(level.kind, IN_HEAD)
            for name, keep in (("head", head), ("body", ~head)):
                part = level.select(keep)
                joints4, weights4 = skeleton.four(part.carried["weights"])
                shapes = face.SHAPES if name == "head" and part.shapes else ()
                node, vertices = writer.mesh(f"{name}_lod{number}", part, mesh.tangents(part, part.uv), joints4, weights4,
                                             materials[name], skin, shapes)
                counts[f"{name}_lod{number}"] = {"triangles": len(part.triangles), "vertices": vertices}
                if shapes:
                    faces.append(node)
        for clip in clips:
            tracks = [(first + INDEX[bone], "rotation", values) for bone, values in clip.rotations.items()]
            tracks += [(first + INDEX[bone], "translation", values) for bone, values in clip.translations.items()]
            tracks += [(node, "weights", clip.face) for node in faces]
            writer.clip(clip.name, clip.times, tracks, metres_per_second=round(float(clip.speed), 3))
        size = writer.save(path)
        return {"file": os.path.basename(path), "bytes": size, "bones": len(NAMES), "shapes": len(face.SHAPES), "parts": counts,
                "clips": {c.name: {"seconds": round(float(c.times[-1]), 3), "metres_per_second": round(c.speed, 2)} for c in clips}}


def save(name, image, folder, color):
    if color:
        image = np.where(image <= 0.0031308, image * 12.92, 1.055 * np.maximum(image, 1e-6) ** (1 / 2.4) - 0.055)
    size = image.shape[0]
    rgba = np.ones((size, size, 4), dtype=np.float32)
    rgba[:, :, :3] = np.clip(image, 0, 1)
    out = bpy.data.images.new(name, size, size, is_data=not color)
    out.pixels.foreach_set(rgba.ravel())
    out.filepath_raw = os.path.join(folder, name + ".png")
    out.file_format = "PNG"
    out.save()
    bpy.data.images.remove(out)
    return os.path.join(folder, name + ".png")
