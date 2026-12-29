"""Reusable quadruped armature and planted-foot solver for Blender.

All authoring coordinates are in millimetres, X forward. A pose maps each
joint from bind space to animal space. Only the last step needs Blender's
bone roll and local coordinates. No runtime IK, constraints or control bones.
"""

from dataclasses import dataclass
from itertools import pairwise
from math import atan2, cos, pi, radians, sin

import bpy
from mathutils import Euler, Matrix, Vector


def translation(v):
    return Matrix.Translation(Vector(v) * 0.001)


def rotate(x=0, y=0, z=0):
    return Euler(tuple(map(radians, (x, y, z)))).to_matrix().to_4x4()


def about(p, rotation):
    return translation(p) @ rotation @ translation(-Vector(p))


@dataclass(frozen=True)
class Leg:
    name: str
    parent: str
    spread: float
    # Sagittal landmarks from shoulder/hip to wrist/hock, ankle, foot and toe.
    profile: tuple[tuple[float, float], ...]
    glide: float = 0.32  # share of stride taken up by the shoulder or hip
    clearance: float = 30  # maximum lateral travel of a folded joint
    pad_flex: float = 0  # share of ankle pitch absorbed at the pad in swing

    def points(self, side):
        return [Vector((x, self.spread * side, z)) for x, z in self.profile]

    def bones(self, side):
        suffix = ".L" if side == 1 else ".R"
        return [self.name + "_" + part + suffix for part in ("upper", "lower", "cannon", "ankle", "foot")]


def solve(chain, base, target):
    """Bend three links in their own proportions, then aim them as a group.

    The first three rest angles specify which way each joint folds. A cat can
    have a longer forearm and more flex in the wrist. Beyond extension slide
    the scapula (or hip) towards the foot, never move a planted toe.
    """
    links = [b - a for a, b in pairwise(chain[:4])]
    lengths = [v.length for v in links]
    angles = [atan2(v.x, -v.z) for v in links]
    delta = target - base
    reach = min(delta.length, sum(lengths) * 0.996)
    bend_range = max(angles) - min(angles)
    if bend_range < 1e-5:
        raise ValueError("The bind pose needs a bend to define the joint directions")
    lo, hi = 0.0, min(4.5, 3.09 / bend_range)
    for _ in range(15):
        bend = (lo + hi) / 2
        steps = [Vector((r * sin(a * bend), 0, -r * cos(a * bend))) for a, r in zip(angles, lengths)]
        end = sum(steps, Vector())
        if end.length > reach:
            lo = bend
        else:
            hi = bend
    aim = end.rotation_difference(delta)
    points = [target]
    for step in reversed(steps):
        points.insert(0, points[0] - aim @ step)
    return points


class Rig:
    def __init__(self, spine, legs):
        self.legs = legs
        self.joints = {}
        for name, parent, start, end in spine:
            self.add(name, parent, start, end)
        for leg in legs:
            for side in (1, -1):
                path = leg.points(side)
                parent = leg.parent
                for name, a, b in zip(leg.bones(side), path, path[1:]):
                    self.add(name, parent, a, b)
                    parent = name

    def add(self, name, parent, a, b):
        self.joints[name] = (parent, Vector(a), Vector(b))

    def build(self, name):
        data = bpy.data.armatures.new(name)
        obj = bpy.data.objects.new(name, data)
        bpy.context.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode="EDIT")
        for joint, (parent, a, b) in self.joints.items():
            bone = data.edit_bones.new(joint)
            bone.head, bone.tail = a * 0.001, b * 0.001
            if parent:
                bone.parent = data.edit_bones[parent]
        bpy.ops.object.mode_set(mode="OBJECT")
        self.obj = obj
        self.rest = {b.name: b.matrix_local.copy() for b in data.bones}
        return obj

    def bind(self, obj, weights):
        groups = {name: obj.vertex_groups.new(name=name) for name in self.joints}
        for i, values in enumerate(weights):
            assert len(values) <= 4 and abs(sum(values.values()) - 1) < 1e-5
            for name, w in values.items():
                if w > 0:
                    groups[name].add([i], w, "REPLACE")
        obj.parent = self.obj
        obj.modifiers.new("skin", "ARMATURE").object = self.obj

    def pose(self, turns, feet, poles):
        transforms = {None: Matrix.Identity(4)}
        for name, (parent, start, _) in self.joints.items():
            transforms[name] = transforms[parent] @ about(start, turns.get(name, Matrix.Identity(4)))
        for leg in self.legs:
            for side in (1, -1):
                path = leg.points(side)
                offset, pitch = feet.get((leg.name, side), ((0, 0, 0), 0))
                foot = translation(offset) @ about(path[4], rotate(y=pitch))
                root = transforms[leg.parent] @ (path[0] * 0.001) * 1000
                ankle = foot @ (path[3] * 0.001) * 1000
                root.x += leg.glide * (ankle.x - path[3].x)
                points = solve(path, root, ankle)
                # Keep the folding upper limb outside the rib cage.
                for j in (1, 2):
                    points[j].y += side * min(leg.clearance, max(0, (points[j].z - path[j].z) * 0.44))
                if (leg.name, side) in poles:
                    t, elbow, knee = poles[leg.name, side]
                    points[0] = points[0].lerp(root, t)
                    points[1] = points[1].lerp(Vector(elbow), t)
                    points[2] = points[2].lerp(Vector(knee), t)
                names = leg.bones(side)
                for i, name in enumerate(names[:3]):
                    q = (path[i + 1] - path[i]).rotation_difference(points[i + 1] - points[i])
                    transforms[name] = translation(points[i]) @ q.to_matrix().to_4x4() @ translation(-path[i])
                transforms[names[3]] = foot
                transforms[names[4]] = foot @ about(path[4], rotate(y=-pitch * leg.pad_flex)) if leg.pad_flex else foot
        for name, (parent, _, _) in self.joints.items():
            rest = self.rest[name]
            basis = rest.inverted() @ transforms[parent].inverted() @ transforms[name] @ rest
            bone = self.obj.pose.bones[name]
            bone.location = basis.to_translation()
            q = basis.to_quaternion()
            if q.dot(bone.rotation_quaternion) < 0:
                q.negate()
            bone.rotation_quaternion = q


@dataclass(frozen=True)
class Gait:
    frames: int
    stride: float  # millimetres
    stance: int  # ticks on ground
    rise: float
    pitch: float
    strikes: tuple[int, int, int, int]  # in leg order, left then right

    # Contact centres relative to the bind pose, (forward, outward) in
    # millimetres. Separate fore and hind tracks for a gathered bound.
    contact: tuple[tuple[float, float], tuple[float, float]] = ((0, 0), (0, 0))

    @property
    def speed(self):
        return self.stride * 0.03 / self.frames

    def targets(self, legs, frame):
        feet = {}
        for k, strike in enumerate(self.strikes):
            pair, side_index = divmod(k, 2)
            leg, side = legs[pair], (1, -1)[side_index]
            tick = (frame - strike) % self.frames
            swing = max(0, (tick - self.stance) / (self.frames - self.stance))
            # Constant backwards velocity through contact. Match that velocity
            # on both sides of the swing to avoid a hitch at touchdown.
            x = self.stride * ((self.stance * 0.5 - tick) / self.frames + swing * swing * (3 - 2 * swing))
            lift = sin(swing * pi) ** 2
            forward, outward = self.contact[pair]
            feet[leg.name, side] = (
                (x + forward, side * outward, self.rise * lift),
                self.pitch * lift * (1.4 - 1.25 * swing),
            )
        return feet
