"""Bake world-space foot targets and gaze into ordinary local glTF joint keys."""

from math import cos, sin, tau

import bpy
from mathutils import Vector
from quadruped import about, rotate, solve, translation
from steps import FRAMES, GAITS, LAND, gaze, step, stroke


def pose(rig, clip, frame):
    turns = {}
    nod = flap = tuck = glance = peck = lean = dip = 0
    if clip == "look":
        glance = 22 * (stroke(5, 9, frame) - stroke(20, 24, frame))
        nod = 4 * sin(tau * frame / 36) ** 2
    elif clip == "peck":
        peck = stroke(3, 12, frame) - stroke(13, 23, frame)
        lean = 24 * peck
        dip = 17 * peck
    elif clip in GAITS:
        phase = frame / FRAMES[clip]
        lean = 5 if clip == "walk" else 12
        dip = (5 if clip == "walk" else 12) * cos(2 * tau * phase - 1.6)
    elif clip == "flap_up":
        flap = (0.5 - 0.5 * cos(tau * frame / 10)) * (1 - stroke(LAND, 30, frame))
        tuck = stroke(20, 26, frame) - stroke(26, 30, frame)
        dip = 26 * tuck
        lean = -9 * (1 - stroke(15, LAND, frame)) + 6 * tuck
    elif clip == "settle":
        tuck = stroke(1, 15, frame) - stroke(24, 36, frame)
        dip = 44 * tuck
        lean = 9 * tuck
        glance = -19 * (stroke(8, 12, frame) - stroke(23, 28, frame))
    turns["body"] = translation((0, 0, -dip)) @ rotate(y=lean)
    body = about(rig.joints["body"][1], turns["body"])
    turns["tail"] = rotate(y=-24 * flap - 19 * peck + 7 * tuck + nod)
    turns["neck"] = rotate(y=9 * flap + nod, z=glance * 0.38)
    turns["head"] = rotate(y=6 * flap - nod * 0.7, z=glance * 0.62, x=-0.18 * glance)
    turns["comb"] = rotate(y=-7 * flap + 0.23 * glance)
    turns["jaw"] = rotate(y=8 * (stroke(9, 12, frame) - stroke(12, 15, frame)) if clip == "peck" else 0)

    def pin(name, parent, desired):
        start = rig.joints[name][1]
        turns[name] = translation(-start) @ parent.inverted() @ desired @ translation(start)

    if clip in GAITS or clip == "peck":
        # Share the reach across the cervical joints. Keeping the head
        # independent of the body cancels both the pitch and the vertical bob.
        if clip == "peck":
            head = (
                translation((185 + 78 * peck, 0, 330 - 237 * peck)) @ rotate(y=81 * peck) @ translation((-185, 0, -330))
            )
        else:
            head = translation((gaze(clip, frame) + lean * 1.8, 0, -lean * 2.1))
        parent = body
        for name, fraction in (("breast", 0.32), ("neck", 0.70), ("head", 1)):
            joint = rig.joints[name][1]
            current = body @ (joint * 0.001)
            target = head @ (joint * 0.001)
            pivot = current.lerp(target, fraction)
            turn = body.to_quaternion().slerp(head.to_quaternion(), fraction)
            desired = translation(pivot * 1000) @ turn.to_matrix().to_4x4() @ translation(-joint)
            pin(name, parent, desired)
            parent = desired

    for sign, side in ((1, ".L"), (-1, ".R")):
        turns["wing" + side] = rotate(x=sign * 13 * flap, y=60 * flap, z=-sign * 34 * flap)
        turns["wrist" + side] = translation((-99 * flap, sign * 34 * flap, -33 * flap)) @ rotate(
            y=-32 * flap, z=sign * 14 * flap
        )
        turns["middle" + side] = rotate(y=-37 * flap)
        turns["primaries" + side] = rotate(y=-67 * flap)
        names = [part + side for part in ("thigh", "shank", "foot", "toes")]
        rest = [rig.joints[name][1] for name in names]
        x, z, pitch = step(clip, frame, sign)
        # The binding is round and the west side falls away faster.
        # Draw the feet in, then close the toes on opposite sides.
        grip = stroke(16, LAND, frame) if clip == "flap_up" else float(clip == "settle")
        spread, roll = (18, -33) if sign == 1 else (34, 15)
        pad = Vector((x, sign * (48 + grip * (spread - 48)), z - sign * 5 * grip))
        hip = body @ (rest[0] * 0.001) * 1000
        hip.x += (pad.x - 10) * 0.36
        joints = solve(rest, hip, pad)
        parent = body
        for i, name in enumerate(names[:3]):
            aim = (rest[i + 1] - rest[i]).rotation_difference(joints[i + 1] - joints[i])
            desired = translation(joints[i]) @ aim.to_matrix().to_4x4() @ translation(-rest[i])
            pin(name, parent, desired)
            parent = desired
        pin(names[-1], parent, translation(pad) @ rotate(x=roll * grip, y=pitch) @ translation(-rest[-1]))
    rig.pose(turns, {}, {})


def animate(rig):
    scene = bpy.context.scene
    scene.render.fps = 30
    scene.frame_start = 0
    scene.frame_end = max(FRAMES.values())
    ad = rig.obj.animation_data_create()
    for name, frames in FRAMES.items():
        action = bpy.data.actions.new(name)
        action.use_fake_user = True
        ad.action = action
        for i in range(frames + 1):
            pose(rig, name, i)
            for bone in rig.obj.pose.bones:
                for channel in ("location", "rotation_quaternion"):
                    bone.keyframe_insert(channel, frame=i, group=bone.name)
    ad.action = bpy.data.actions["look"]
    scene.frame_set(0)
