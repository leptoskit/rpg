"""Fit the village skeleton to the boy and transfer the cleaned walk."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import bake
import boy
import bpy
import model
import numpy as np
import rig
from mathutils import Matrix, Quaternion, Vector
from sculpt import smooth


def drape(o):
    for v in o.data.vertices:
        x, _, z = v.co
        if o.name.startswith("Palm fibre"):
            yield {"neck_01": 0.42, "spine_03": 0.58}
        elif z > 0.65:
            low = smooth(0.65, 0.78, z)
            high = smooth(0.78, 0.94, z)
            tie = smooth(0.888, 1.014, z) * smooth(0.025, 0.105, x)
            yield {
                "pelvis": 1 - low,
                "spine_01": low - high,
                "spine_03": high - tie,
                "clavicle_l": tie,
            }
        else:
            side = smooth(-0.062, 0.062, x)
            leg = smooth(0.645, 0.516, z)
            shin = smooth(0.443, 0.283, z)
            yield {
                "pelvis": 1 - leg,
                "thigh_l": leg * (1 - shin) * side,
                "thigh_r": leg * (1 - shin) * (1 - side),
                "calf_l": leg * shin * side,
                "calf_r": leg * shin * (1 - side),
            }


def stand(sc, out, o, joints, indices, weights, nails, clothes):
    """Aim both arms down for the turnaround without changing the walk's bind pose."""
    arm, _ = rig.create(sc, out, joints, boy, retarget=False)
    rig.attach(
        o,
        arm,
        rig.skin_weights(
            o, bake.source_indices(o.data), 14062, joints, indices, weights, boy
        ),
    )
    for nail in nails:
        rig.attach(nail, arm, nail["bone"])
    for obj in clothes:
        rig.attach(obj, arm, drape(obj))
    resting_pose(arm)
    return arm


def standing_clip(sc, arm):
    """Export the stand alone. The child's shared track is already in joint space."""
    sc.render.fps = 30
    sc.frame_start, sc.frame_end = 0, 30
    resting_pose(arm)
    clip = bpy.data.actions.new("Stand")
    arm.animation_data.action = clip
    for frame in (0, 30):
        arm.pose.bones["pelvis"].keyframe_insert("location", frame=frame)
        for b in arm.pose.bones:
            if (
                b.name not in {"root", "jaw", "eye_l", "eye_r"}
                and "_twist_" not in b.name
            ):
                b.keyframe_insert("rotation_quaternion", frame=frame)
    sc.frame_set(0)
    return clip


def resting_pose(arm):
    for side, sign in (("l", 1), ("r", -1)):
        for src, end, target in [
            ("upperarm", "lowerarm", (0.160 * sign, 0.020, 0.817)),
            ("lowerarm", "hand", (0.181 * sign, -0.028, 0.61)),
            ("hand", "middle_01", (0.183 * sign, -0.033, 0.55)),
        ]:
            bone = arm.pose.bones[src + "_" + side]
            marker = arm.pose.bones[end + "_" + side]
            centre = bone.head.copy()
            rotation = (marker.head - centre).rotation_difference(
                Vector(target) - centre
            )
            bone.matrix = (
                Matrix.Translation(centre)
                @ rotation.to_matrix().to_4x4()
                @ Matrix.Translation(-centre)
                @ bone.matrix
            )
            bpy.context.view_layer.update()
        relax(arm.pose.bones, side, sign)


def relax(bones, side, sign):
    """Turn the knuckles outward, then curl each finger towards the palm."""

    def rotate(bone, axis, angle):
        pivot = bone.head.copy()
        rot = Quaternion(axis.normalized(), angle).to_matrix().to_4x4()
        bone.matrix = (
            Matrix.Translation(pivot) @ rot @ Matrix.Translation(-pivot) @ bone.matrix
        )
        bpy.context.view_layer.update()

    wrist = bones["hand_" + side]
    along = (bones["middle_01_" + side].head - wrist.head).normalized()
    across = bones["index_01_" + side].head - bones["pinky_01_" + side].head
    back = sign * across.cross(along).normalized()
    target = Vector((sign * 0.94, -0.34, 0))
    angle = np.arctan2(along.dot(back.cross(target)), back.dot(target))
    rotate(wrist, along, angle)
    thumb = bones["thumb_01_" + side]
    tip = bones["thumb_03_" + side].head
    thumb_dir = tip - thumb.head
    fold = thumb_dir.rotation_difference(Vector((-0.11 * sign, -0.23, -1.0)))
    rotate(thumb, fold.axis, fold.angle * 0.92)
    across = (
        bones["index_01_" + side].head - bones["pinky_01_" + side].head
    ).normalized()
    # Start each finger near parallel to the middle of the palm. Let the
    # shorter fingers turn in a little more as the hand hangs loose.
    for index, finger in enumerate(("index", "middle", "ring", "pinky")):
        curl = 1 + 0.19 * index
        tip = along + (index - 1.5) * 0.052 * across
        for n, bend in enumerate((0.14, 0.32, 0.16), 1):
            bone = bones[f"{finger}_0{n}_{side}"]
            if n < 3:
                next_joint = bones[f"{finger}_0{n + 1}_{side}"].head
                tip = Quaternion(across, -sign * bend * curl) @ tip
                aim = (next_joint - bone.head).rotation_difference(tip)
                rotate(bone, aim.axis, aim.angle)
            else:
                rotate(bone, across, -sign * bend * curl)


LID_RELEASE = 0.14


def alert():
    """Release the portrait's partial blink for the game camera."""
    import face

    return (
        -LID_RELEASE
        * model.swap(face.delta("eyeBlink_L") + face.delta("eyeBlink_R"))
        / 1000
    )


def complexion(g, v, landmarks, colour, height, roughness):
    """Replace stretched portrait texels where the cheek turns away from the lens."""
    import skin_detail

    eye = landmarks[36:48].mean(0)
    x, y, z = (g.n("SeparateXYZ", k, Vector=v) for k in range(3))
    signed_x = x
    x = g.ma("ABSOLUTE", x)
    y = g.add(y, -eye[1])
    z = g.add(z, -eye[2])
    # Keep the scratch at the front. The whole jaw and the strip in front
    # of the ear share the outer cheek colour, with only fine pore relief.
    side = g.mul(g.step(0.012, 0.034, y), g.step(0.078, 0.053, y))
    side = g.mul(side, g.step(0.036, 0.054, x))
    jaw = g.mul(g.step(-0.041, -0.062, z), g.step(0.020, 0.041, x))
    jaw = g.mul(jaw, g.step(0.085, 0.048, y))
    flank = g.ma("MAXIMUM", side, jaw)
    flank = g.mul(flank, g.mul(g.step(-0.114, -0.081, z), g.step(0.038, 0.006, z)))
    flank = g.mul(flank, g.step(0.92, 0.21, g.at("ear")))
    colour = g.mix(flank, colour, (0.100, 0.034, 0.018))
    front = g.step(0.069, 0.018, y)
    fore = g.mul(front, g.step(0.021, 0.039, z))
    colour = g.mix(g.mul(fore, 0.80), colour, (0.132, 0.049, 0.035))
    temple = g.mul(g.step(0.026, 0.051, x), g.step(0.015, 0.034, z))
    temple = g.mul(temple, g.step(0.072, 0.045, y))
    colour = g.mix(temple, colour, g.stretch(colour, 0.52, 0.58, 0.55))
    chin = g.mul(front, g.step(0.047, 0.018, x))
    chin = g.mul(chin, g.mul(g.step(-0.066, -0.074, z), g.step(-0.106, -0.088, z)))
    colour = g.mix(g.mul(chin, 0.74), colour, (0.178, 0.072, 0.044))
    lip = g.at("lip")
    # In the drawing the rolled lower lip is only a little bluer than
    # the chin. Keep the warm channels and the upper lip unchanged.
    seam = (landmarks[62, 2] + landmarks[66, 2]) * 0.5 - eye[2]
    lower = g.mul(lip, g.step(seam + 0.0003, seam - 0.0016, z))
    colour = g.mix(lower, colour, g.stretch(colour, 1, 1, 0.66))
    region = g.ma("MAXIMUM", flank, g.ma("MAXIMUM", fore, chin))
    grain = g.add(g.noise(v, 0.0013), -0.5)

    def blend(mask, a, b):
        return g.add(a, g.mul(mask, g.ma("SUBTRACT", b, a)))

    height = blend(region, height, g.mul(grain, 0.035))
    height = g.mul(height, g.add(1, g.mul(lip, -0.65)))
    roughness = blend(g.mul(region, 0.85), roughness, 0.49)
    roughness = g.add(roughness, g.mul(g.mul(region, grain), 0.17))
    roughness = blend(lip, roughness, g.add(0.47, g.mul(g.at("lipin"), -0.14)))
    # Tiny flat flecks, including the one above the right brow in the drawing.
    for cx, cz, radius in (
        (-0.047, 0.034, 0.00115),
        (0.023, 0.048, 0.00076),
        (0.044, -0.024, 0.00094),
    ):
        dx, dz = g.add(signed_x, -cx), g.add(z, -cz)
        distance = g.add(g.mul(dx, dx), g.mul(dz, dz))
        mark = g.mul(front, g.step(radius**2, 0, distance))
        colour = g.mix(g.mul(mark, 0.75), colour, (0.026, 0.008, 0.004))
    # Tiny raised marks above the right brow and a short healed nick at
    # its tail. They catch the key as the head turns.
    for cx, cz, width, length in (
        (-0.019, 0.049, 0.0011, 0.0010),
        (-0.013, 0.046, 0.0008, 0.0007),
        (-0.042, 0.026, 0.0008, 0.0031),
    ):
        dz = g.add(z, -cz)
        dx = g.add(signed_x, -cx, g.mul(dz, -0.36))
        d = g.add(g.mul(g.mul(dx, dx), width**-2), g.mul(g.mul(dz, dz), length**-2))
        mark = g.mul(front, g.step(1.0, 0, d))
        height = g.add(height, g.mul(mark, 0.18))
        colour = g.mix(g.mul(mark, 0.32), colour, (0.22, 0.089, 0.052))
    # A pore is smaller than a body texel. Keep the broad colour changes,
    # palm and dust, but attenuate fine relief before sampling the atlas.
    body = g.ma("SUBTRACT", 1, g.at("face"))
    warm = g.noise(v, 0.043, 1.0)
    base = g.mix(warm, (0.106, 0.041, 0.020), (0.146, 0.062, 0.031))
    base = g.mix(g.mul(0.25, g.at("knuckle")), base, (0.075, 0.026, 0.014))
    palm = g.at("palm")
    base = g.mix(g.mul(0.86, palm), base, (0.284, 0.127, 0.094))
    base = g.mix(g.mul(0.54, g.at("dust")), base, (0.389, 0.175, 0.079))
    colour = g.mix(g.mul(0.85, body), colour, base)
    # The three palm folds and joint creases in skin.skin are wider than
    # pores. Retain more of their relief in the palm and on the knuckles.
    hand = g.ma("MAXIMUM", g.at("knuckle"), palm)
    arm = g.step(0.20, 0.31, x)
    keep = g.add(1, g.mul(body, -0.86), g.mul(arm, 0.18), g.mul(hand, 0.28))
    height = g.add(g.mul(height, keep), g.mul(g.mul(grain, arm), 0.13))
    roughness = blend(g.mul(body, 0.83), roughness, g.add(0.50, g.mul(0.09, warm)))
    # Keep the original cheek and scratch detail. Carry the pores past the
    # ears and down the neck, fading out before the top of the wrapper.
    neck = g.step(-0.165, -0.107, z)
    strength = g.ma("MAXIMUM", region, g.ma("MAXIMUM", temple, g.at("ear")))
    strength = g.ma("MAXIMUM", strength, g.mul(body, 0.61))
    strength = g.add(strength, g.mul(flank, -0.48), g.mul(temple, 0.15))
    strength = g.mul(
        g.add(0.26, g.mul(strength, 0.74)), g.mul(neck, g.add(1, g.mul(lip, -0.93)))
    )
    colour, height, roughness = skin_detail.grain(
        g, v, colour, height, roughness, strength=strength
    )
    height = g.mul(height, g.add(1, g.mul(chin, -0.92)))
    return colour, height, roughness


def curls(surface, landmarks):
    """Match the crown against the front outline and grow sparse, short temples."""
    import coils

    roots, beard, _ = coils.groom(surface, landmarks)
    x, y, z = (surface[0] - landmarks[36:48].mean(0)).T
    # Signed distance into the curls. At the side of the forehead the
    # perimeter turns down, so measure from the temple instead of the brow.
    front = z - 0.088 + 0.019 * (x / 0.058) ** 2
    side = y - 0.053 + 0.28 * (z - 0.028)
    edge = np.maximum(front, side)
    ripple = 0.0028 * np.sin(476 * x + 238 * y - z * 185)
    ripple += 0.0021 * np.cos(219 * x - 730 * y + 467 * z)
    edge += ripple
    fringe = smooth(-0.016, 0.014, edge)
    # Continue the hair over the ear without growing on the ear itself.
    above_ear = smooth(0.003, 0.016, z) * smooth(0.050, 0.065, y)
    bridge = above_ear * smooth(0.124, 0.107, y)
    rim = smooth(0.068, 0.075, abs(x)) * smooth(0.018, 0.011, z)
    rim *= smooth(0.057, 0.068, y) * smooth(0.127, 0.111, y)
    roots = np.maximum(roots, bridge) * (1 - rim)
    roots *= 1 - (1 - fringe) * smooth(0.081, 0.055, y)
    # Carry the short fringe past the denser portrait hairline.
    down = smooth(-0.024, 0.003, edge) * smooth(0.0, 0.023, z)
    roots = np.maximum(roots, 0.58 * down * smooth(0.070, 0.046, y))
    # Continue the temple down in front of the ear. The taper widens
    # into the hair above the ear rather than ending in a separate spot.
    temple = smooth(0.042, 0.058, abs(x)) * smooth(0.093, 0.072, y)
    front_edge = 0.044 - 0.27 * z + 1.24 * ripple
    lower_edge = -0.010 + 1.04 * abs(y - 0.056) + 0.46 * ripple
    point = smooth(front_edge - 0.010, front_edge + 0.013, y)
    point *= smooth(lower_edge - 0.006, lower_edge + 0.015, z)
    point *= smooth(0.068, 0.039, z) * temple * (1 - rim)
    roots = np.maximum(roots, 0.85 * point)
    # Carry a few hooks in front of the line above each temple.
    fringe = smooth(front_edge - 0.018, front_edge + 0.004, y)
    fringe *= temple * smooth(0.006, 0.026, z) * smooth(0.080, 0.047, z)
    roots = np.maximum(roots, 0.54 * fringe)
    # The rendered fibres reach about four fifths of this height. Keep
    # short uneven tips at the hairline and a round, broken silhouette.
    length = 0.004 + 0.010 * smooth(-0.018, 0.040, z)
    length += 0.010 * smooth(0.007, 0.086, z)
    length += 0.002 * np.sin(391 * x + 386 * y + 257 * z)
    # Keep the front 11 mm flush with the scalp. Only the short hooks
    # continue to the forehead. Take a few millimetres off above each ear.
    length *= smooth(0.009, 0.022, edge)
    length *= 1 - 0.44 * smooth(0.049, 0.070, abs(x)) * smooth(0.082, 0.039, z)
    length = 0.001 + smooth(0.04, 0.97, roots) * length
    return roots, beard, length


def shapes(H, names, level, out):
    import boy
    import boy_body
    import boy_laugh
    import face

    deltas = {name: model.swap(face.delta(name)) / 1000 for name in names}
    # Project the final laugh correction onto its component channels. This keeps
    # the standard names, with no extra target to fire or double-count in game.
    weights = {k: v for k, v in boy_laugh.WEIGHTS.items() if k in names}
    neutral = boy_body.PIVOT + (H - boy_body.PIVOT) / boy_body.HEAD_SCALE
    # Both locomotion clips start from the open lids. Release that offset
    # for the fitted laugh and take up its travel in a full blink.
    lift = alert()
    for side in "LR":
        deltas["eyeBlink_" + side] *= 1 + LID_RELEASE
    residual = (
        boy.laugh(neutral - lift)
        - lift
        - sum(deltas[k] * w for k, w in weights.items())
    )
    energy = sum(w * w for w in weights.values())
    for key, w in weights.items():
        deltas[key] += residual * (w / energy)
    (out / f"laugh_L{level}.json").write_text(json.dumps(weights, indent=2))
    return {k: d * boy_body.HEAD_SCALE for k, d in deltas.items()}


def cloth_visibility(obj):
    """Sample the weave, fringe and knot together before attaching the rig."""
    import occlusion
    from mathutils.bvhtree import BVHTree

    me = obj.data
    tree = BVHTree.FromPolygons(
        [v.co for v in me.vertices], [p.vertices[:] for p in me.polygons]
    )
    phase = np.arange(16) + 0.5
    angle = phase * (np.pi * (3 - np.sqrt(5)))
    r = np.sqrt(phase / len(phase))
    rays = [
        Vector(p)
        for p in np.stack((r * np.cos(angle), r * np.sin(angle), np.sqrt(1 - r * r)), 1)
    ]
    values = []
    for v in me.vertices:
        start = v.co + v.normal * 0.0001
        rot = v.normal.to_track_quat("Z", "Y")
        count = sum(tree.ray_cast(start, rot @ d, 0.038)[0] is not None for d in rays)
        values.append(1 - 0.85 * count / len(rays))
    occlusion.visibility(me, np.array(values))


def outfit(clothes, arm, level):
    """Keep the silhouette, shoulder knot and cord on the skeleton at every distance."""
    from game import join_parts, reduce

    for obj in clothes:
        obj.modifiers.clear()
        if level:
            budget = (0, 2250, 826, 282) if obj == clothes[0] else (0, 168, 76, 30)
            reduce(obj, budget[level])
    fabric, knot, fringe, cord = clothes
    if not level:
        reduce(cord, 490)
    pieces = [knot, fringe]
    if level:
        # On distant rigs, tint the cord in the cloth draw using a
        # sample from the plain flax between two stripes.
        for obj, color in [
            (fabric, (1, 1, 1)),
            (knot, (1, 1, 1)),
            (fringe, (1, 1, 1)),
            (cord, (0.036, 0.031, 0.028)),
        ]:
            attr = obj.data.color_attributes.new(
                name="Thread", type="FLOAT_COLOR", domain="POINT"
            )
            attr.data.foreach_set(
                "color", np.tile([*color, 1], len(obj.data.vertices)).astype("f")
            )
        cord.data.materials[0] = fabric.data.materials[0]
        layer = cord.data.uv_layers[0]
        layer.data.foreach_set("uv", np.tile([0.4, 0.36], len(layer.data)).astype("f"))
        pieces.append(cord)
    for obj in clothes:
        rig.attach(obj, arm, drape(obj))
    join_parts(fabric, pieces)
    cloth_visibility(fabric)
    hem_shapes(fabric)
    return [fabric] if level else [fabric, cord]


def hem_offsets(points):
    """A short hem folds over a bent knee and opens behind a trailing foot."""
    x, y, z = points.T
    rear = smooth(0.003, 0.063, y)
    # Cross-section of the folded panel in bind space, in millimetres.
    # At the deepest bend the thigh and calf rotate in opposite directions.
    # Roll the loose edge back while the cloth above it rides up the calf.
    height, back, up = (
        np.array(
            [
                (350, 230, -41),
                (361, 220, 7),
                (372, 190, 65),
                (382, 125, 110),
                (394, 36, 105),
                (412, 0, 82),
                (435, -14, 50),
                (460, 0, 22),
                (486, 0, 0),
            ]
        ).T
        * 0.001
    )
    fold = np.column_stack(
        (np.zeros_like(x), np.interp(z, height, back), np.interp(z, height, up))
    )
    for side in (x, -x):
        yield fold * (rear * smooth(-0.016, 0.050, side))[:, None]
    open_edge = np.column_stack((0.014 * x / 0.130, 0.030 * rear, 0.028 * rear))
    for side in (x, -x):
        yield (
            open_edge * (smooth(0.456, 0.360, z) * smooth(-0.076, 0.033, side))[:, None]
        )


def hem_weights(left, right, *, scale):
    """Ankle height drives the fold. Travel behind the hip opens the slack edge."""
    ankles = np.array((left, right)) / scale
    # The overlap has more ease on the left. The cloth only rolls up
    # once the raised heel starts coming back underneath the knee.
    passing = smooth(-0.500, -0.312, ankles[:, 2]) * [0.87, 1.0]
    passing *= smooth(0.354, 0.208, ankles[:, 1])
    passing /= max(1, passing.sum())
    reaching = smooth(0.030, 0.171, ankles[:, 1])
    # The right panel can fall back as the heel lowers into the walk.
    reaching[1] *= smooth(-0.500, -0.425, ankles[1, 2])
    reaching *= max(0, 1 - passing.sum()) / max(1, reaching.sum())
    return [*passing, *reaching]


def hem_shapes(fabric):
    """The woven panel and the loose ends move together, even after reduction."""
    import cloth

    points = np.array([v.co[:] for v in fabric.data.vertices])
    fabric.shape_key_add(name="Basis")
    for name, delta in zip(cloth.HEM_SHAPES, hem_offsets(points), strict=True):
        key = fabric.shape_key_add(name=name, from_mix=False)
        key.data.foreach_set("co", (points + delta).astype("f").ravel())


def clips(folder, motion):
    """Sample the fitted skeleton once for the shared four-level clip file."""
    import studio
    import wrap_clips

    path = folder / "boy_clips.glb"
    if path.resolve() == motion.resolve():
        raise ValueError("Keep the original child motion library separate")
    sc = studio.new(1)
    sc.render.fps = 30
    with TemporaryDirectory(dir=folder) as directory:
        pending = Path(directory) / path.name
        wrap_clips.build(
            sc,
            folder / "boy_L0.glb",
            motion,
            pending,
            mesh_name="Shoulder wrapper",
            include={"run", "set_off"},
            foot_weights=hem_weights,
            scaled=True,
        )
        pending.replace(path)
