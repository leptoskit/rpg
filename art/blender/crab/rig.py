"""The crab's joints, and how its parts are turned. No part bends: each is a shell that turns on the one before it.

Places are (left, forward, up) in centimetres, as in `anatomy`, with the ground at `-RIDE`. A turn is a rotation and
a shift, which take a part from where it lies at rest to where it is wanted.
"""

from itertools import pairwise

import anatomy as an
import body
import bpy
import numpy as np
from mathutils import Matrix

SIDES = {"l": 1, "r": -1}
STILL = (np.eye(3), np.zeros(3))


def spin(vector):
    """A turn about `vector`, by its length in radians."""
    angle = np.linalg.norm(vector)
    if angle < 1e-12:
        return np.eye(3)
    x, y, z = np.asarray(vector) / angle
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    return np.eye(3) + np.sin(angle) * cross + (1 - np.cos(angle)) * cross @ cross


def unspin(turn):
    """The vector that `spin` makes this turn from."""
    angle = np.arccos(np.clip((np.trace(turn) - 1) / 2, -1, 1))
    if angle < 1e-9:
        return np.zeros(3)
    axis = np.array([turn[2, 1] - turn[1, 2], turn[0, 2] - turn[2, 0], turn[1, 0] - turn[0, 1]])
    return axis / (2 * np.sin(angle)) * angle


def between(a, b):
    """The least turn that points `a` along `b`."""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    axis = np.cross(a, b)
    sine = np.linalg.norm(axis)
    if sine < 1e-9:
        return np.eye(3)
    return spin(axis / sine * np.arctan2(sine, a @ b))


def about(point, turn):
    """Turn about a point that stays where it is."""
    point = np.asarray(point, float)
    return turn, point - turn @ point


def then(first, second):
    """`first`, and after it `second`."""
    return second[0] @ first[0], second[0] @ first[1] + second[1]


def move(turn, point):
    return turn[0] @ np.asarray(point, float) + turn[1]


def degrees(x=0.0, f=0.0, z=0.0, side=1):
    """A turn about the three axes at once, in degrees. On the crab's right it is the mirror of the one on its left."""
    return spin(np.radians([x, side * f, side * z]))


def frame(a, b, up):
    """The axes of a part as columns: along it, its broad side, its thin side."""
    return an.frame(np.asarray(a, float), np.asarray(b, float), np.asarray(up, float)).T


def placed(rest_frame, rest_joint, new_frame, new_joint):
    """The turn that takes a part from its frame and joint at rest to new ones."""
    turn = new_frame @ rest_frame.T
    return turn, np.asarray(new_joint) - turn @ np.asarray(rest_joint)


class Leg:
    """A walking leg. Its tip is put where it is wanted by folding every joint the way it is folded at rest.

    The knee does most of the folding, as it does in a crab that walks sideways, and the leg is then swung as a
    whole from the hip.
    """

    SHARE = (1.0, 0.5, 0.65)

    def __init__(self, names, joints, up):
        self.names = names
        self.joints = np.asarray(joints, float)
        self.lengths = np.linalg.norm(np.diff(self.joints, axis=0), axis=1)
        self.frames = [frame(a, b, up) for a, b in pairwise(self.joints)]
        self.folds = [unspin(a.T @ b) for a, b in pairwise(self.frames)]
        # How far it can be folded and unfolded while its tip still comes nearer the hip, or goes further from it.
        steps = np.linspace(-0.6, 3.0, 181)
        spans = np.array([np.linalg.norm(self.bent(k)[1][-1]) for k in steps])
        rest = int(np.argmin(np.abs(steps - 1)))
        low = rest
        while low > 0 and spans[low - 1] > spans[low]:
            low -= 1
        high = rest
        while high < len(steps) - 1 and spans[high + 1] < spans[high]:
            high += 1
        self.limits = steps[low], steps[high]
        self.spans = spans[low], spans[high]

    def bent(self, fold):
        """The frames of its parts and its joints from the hip, with every joint folded `fold` times as far."""
        frames = [self.frames[0]]
        for turn, share in zip(self.folds, self.SHARE, strict=True):
            frames.append(frames[-1] @ spin(turn * (1 + share * (fold - 1))))
        points = [np.zeros(3)]
        for axes, length in zip(frames, self.lengths, strict=True):
            points.append(points[-1] + axes[:, 0] * length)
        return frames, np.array(points)

    def reach(self, hip, tip, carried):
        """The turn of each part, for a hip and a tip. `carried` is how the body is turned.

        Gives the turns, and how far short of the tip it fell: nothing, if it could reach.
        """
        want = np.linalg.norm(tip - hip)
        low, high = self.limits
        far, near = self.spans
        short = max(0.0, want - far) + max(0.0, near - want)
        for _ in range(30):
            fold = (low + high) / 2
            if np.linalg.norm(self.bent(fold)[1][-1]) > want:
                low = fold
            else:
                high = fold
        frames, points = self.bent((low + high) / 2)
        swing = between(carried @ points[-1], tip - hip) @ carried
        turns = {}
        for name, rest, joint, axes, point in zip(self.names, self.frames, self.joints, frames, points, strict=False):
            turns[name] = placed(rest, joint, swing @ axes, hip + swing @ point)
        return turns, short


class Claw:
    """A claw on its arm. The wrist is put where it is wanted, the palm is aimed, and the elbow goes where it must."""

    def __init__(self, side, joints):
        s = "l" if side == 1 else "r"
        self.names = [f"claw_{s}_{k}" for k in ("arm", "wrist", "palm", "finger")]
        arm, hand, palm, finger = (joints[name] for name in self.names)
        self.side = side
        self.shoulder, self.elbow, self.wrist, self.tip = arm[1], arm[2], hand[2], palm[2]
        self.pin, self.end = finger[1], finger[2]
        self.ups = body.ARM_UP * [side, 1, 1], body.UP, body.UP
        self.frames = [
            frame(self.shoulder, self.elbow, self.ups[0]),
            frame(self.elbow, self.wrist, self.ups[1]),
            frame(self.wrist, self.tip, self.ups[2]),
        ]
        self.lengths = np.linalg.norm(self.elbow - self.shoulder), np.linalg.norm(self.wrist - self.elbow)
        self.long = np.linalg.norm(self.tip - self.wrist)
        reach = self.wrist - self.shoulder
        self.pole = self.elbow - self.shoulder - reach * ((self.elbow - self.shoulder) @ reach) / (reach @ reach)
        # What it holds lies between the two fingers, most of the way to their tips.
        palm_frame = self.frames[2]
        self.bite = np.array([0.80, 0.05, 0.0]) * self.long
        self.grip = self.wrist + palm_frame @ self.bite

    def rest(self):
        """Where its wrist is, the way its palm points and the way its broad side faces, as the body carries it."""
        axes = self.frames[2]
        return self.wrist, axes[:, 0], axes[:, 1]

    def pose(self, carried, wrist, along, broad, gape=0.0, pole=None):
        """The turn of each part. `wrist`, `along`, `broad` and `pole` are in the world, and `gape` is in degrees.

        Gives the turns, and how far short of the wrist the arm fell.
        """
        shoulder = move(carried, self.shoulder)
        pole = carried[0] @ self.pole if pole is None else np.asarray(pole, float)
        first, second = self.lengths
        way = wrist - shoulder
        far = np.linalg.norm(way)
        want = float(np.clip(far, abs(first - second) + 1e-3, first + second - 1e-3))
        short = abs(far - want)
        way = way / far
        wrist = shoulder + way * want
        out = pole - way * (pole @ way)
        out /= np.linalg.norm(out)
        part = (first**2 - second**2 + want**2) / (2 * want)
        elbow = shoulder + way * part + out * np.sqrt(max(first**2 - part**2, 0.0))
        arm = frame(shoulder, elbow, carried[0] @ self.ups[0])
        hand = frame(elbow, wrist, carried[0] @ self.ups[1])
        palm = frame(wrist, wrist + along, broad)
        turns = {
            self.names[0]: placed(self.frames[0], self.shoulder, arm, shoulder),
            self.names[1]: placed(self.frames[1], self.elbow, hand, elbow),
            self.names[2]: placed(self.frames[2], self.wrist, palm, wrist),
        }
        opened = about(self.pin, spin(self.frames[2][:, 2] * np.radians(gape)))
        turns[self.names[3]] = then(opened, turns[self.names[2]])
        return turns, short

    def held(self, turns):
        """Where the thing it holds is, once it is posed."""
        return move(turns[self.names[2]], self.grip)


class Skeleton:
    """Every joint of the crab, and the solvers for its legs and claws."""

    def __init__(self, joints):
        self.joints = joints
        self.legs = {}
        for leg in an.LEGS:
            for s, side in SIDES.items():
                names = [f"{leg}_{s}_{part}" for part in body.SEGMENTS]
                points = [joints[names[0]][1], *(joints[name][2] for name in names)]
                self.legs[leg, side] = Leg(names, points, body.LEG_UP * [side, 1, 1])
        self.claws = {side: Claw(side, joints) for side in SIDES.values()}
        self.eyes = {side: (f"eye_{s}", joints[f"eye_{s}"][1]) for s, side in SIDES.items()}

    def tips(self):
        """Where each leg's tip stands at rest."""
        return {key: leg.joints[-1].copy() for key, leg in self.legs.items()}

    def solve(self, pose):
        """The turn of every joint for a pose, and the furthest that any limb fell short of what was asked."""
        carried = pose["body"]
        turns = {"body": carried}
        worst = 0.0
        for key, leg in self.legs.items():
            found, short = leg.reach(move(carried, leg.joints[0]), np.asarray(pose["tips"][key], float), carried[0])
            turns.update(found)
            worst = max(worst, short)
        for side, claw in self.claws.items():
            found, short = claw.pose(carried, **pose["claws"][side])
            turns.update(found)
            worst = max(worst, short)
        for side, (name, root) in self.eyes.items():
            turns[name] = then(about(root, pose["eyes"][side]), carried)
        return turns, worst


# --- In Blender ----------------------------------------------------------

_FLIP = np.diag([1.0, -1.0, 1.0])


def _matrix(turn):
    """A turn as Blender has it, in metres, with the front at -Y and the ground at 0."""
    rise = np.array([0, 0, an.RIDE * body.CM])
    spun = _FLIP @ turn[0] @ _FLIP
    out = np.eye(4)
    out[:3, :3] = spun
    out[:3, 3] = body.CM * _FLIP @ turn[1] + rise - spun @ rise
    return Matrix(out.tolist())


def armature(joints, name="ghost_crab_rig"):
    """A bone for each joint, from where it starts to where it ends at rest."""
    data = bpy.data.armatures.new(name)
    rig = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    for joint, (parent, a, b) in joints.items():
        bone = data.edit_bones.new(joint)
        bone.head, bone.tail = body.world(a * body.CM), body.world(b * body.CM)
        if parent:
            bone.parent = data.edit_bones[parent]
    bpy.ops.object.mode_set(mode="OBJECT")
    for bone in rig.pose.bones:
        bone.rotation_mode = "QUATERNION"
    return rig


def bind(obj, rig, joints):
    """Hang every point on its one joint."""
    names = list(joints)
    carried = np.empty(len(obj.data.vertices), np.int32)
    obj.data.attributes["joint"].data.foreach_get("value", carried)
    groups = [obj.vertex_groups.new(name=name) for name in names]
    for index in np.unique(carried):
        groups[index].add(np.flatnonzero(carried == index).tolist(), 1.0, "REPLACE")
    obj.data.attributes.remove(obj.data.attributes["joint"])
    obj.parent = rig
    obj.modifiers.new("skin", "ARMATURE").object = rig


def pose(rig, joints, turns):
    """Turn every bone. Only the body is shifted; a joint that would come apart is a fault in the pose."""
    world = {name: _matrix(turn) for name, turn in turns.items()}
    apart = 0.0
    for name, (parent, _, _) in joints.items():
        rest = rig.data.bones[name].matrix_local
        basis = rest.inverted() @ (world[parent].inverted() if parent else Matrix.Identity(4)) @ world[name] @ rest
        bone = rig.pose.bones[name]
        if parent:
            apart = max(apart, basis.to_translation().length)
        else:
            bone.location = basis.to_translation()
        q = basis.to_quaternion()
        if q.dot(bone.rotation_quaternion) < 0:
            q.negate()
        bone.rotation_quaternion = q
    return apart
