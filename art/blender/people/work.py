"""Dad's worn hands and bare feet, in the neutral body pose."""

import itertools

import numpy as np
from hands import FINGERS
from model import swap
from sculpt import smooth
from strands import norm


def reach(body, joints):
    """Lower the outer clavicles and lengthen the arms without scaling the hands."""
    vertices = body.data.vertices
    xyz = np.array([v.co[:] for v in vertices])
    bones = swap(np.array(list(joints.values())))
    points = np.vstack((xyz, bones))
    movement = np.zeros_like(points)
    x, _, z = points.T
    for side, sign in (("l", 1), ("r", -1)):
        shoulder, elbow, wrist = swap(
            np.array([joints[side + "_" + key] for key in ("uparm", "lowarm", "wrist")])
        )
        # Keep the base of the neck and the ribs below the armpit fixed.
        arm = smooth(0.055, 0.17, sign * x) * np.maximum(
            smooth(1.15, 1.365, z), smooth(0.205, 0.29, sign * x)
        )
        arm *= smooth(0.83, 0.95, z)
        movement[:, 2] -= 0.044 * arm
        for start, end, extra in ((shoulder, elbow, 0.026), (elbow, wrist, 0.013)):
            line = end - start
            along = np.clip((points - start) @ line / (line @ line), 0, 1)
            movement += (arm * along * extra)[:, None] * line / np.linalg.norm(line)
    points += movement
    vertices.foreach_set("co", points[: len(xyz)].astype("f").ravel())
    body.data.update()
    for key, (x, y, z) in zip(joints, points[len(xyz) :], strict=True):
        joints[key] = np.array([x, z, -y])


def fit_rig(joints, bind, coefficients):
    """Move only the pivots. Keep the sculpt, UVs and nail beds in bind space."""
    import bases

    fitted = bases.body(coefficients, joints="fitted")[2]
    # The fitted ICT globes and jaw already have their own pivots. Apply
    # each arm joint's authored translation on top of its new MHR pivot.
    for name, pivot in fitted.items():
        if name not in {"l_eye", "r_eye", "c_jaw"}:
            joints[name] = pivot + (joints[name] - bind[name])


def sculpt(body, joints, landmarks, *, hand_relief=1.0):
    me = body.data
    p = np.array([v.co for v in me.vertices])
    normal = np.array([v.normal for v in me.vertices])
    stain = np.zeros(len(p))
    relief = stain.copy()
    for side, sign in [("l", 1), ("r", -1)]:

        def joint(k, side=side):
            return swap(joints[side + "_" + k][None])[0]

        wrist = joint("wrist")
        along = norm(joint("middle1") - wrist)
        across = norm(joint("index1") - joint("pinky1"))
        dorsal = sign * norm(np.cross(across, along))
        a, b = (p - wrist) @ along, (p - wrist) @ across
        back = smooth(0.15, 0.7, normal @ dorsal) * smooth(
            0.15, 0.1, np.linalg.norm(p - wrist, axis=1)
        )
        thumb = joint("thumb1")
        relief += 0.0028 * smooth(0.036, 0.011, np.linalg.norm(p - thumb, axis=1))
        for finger in FINGERS[1:]:
            knuckle = joint(finger + "1")
            v = knuckle - wrist
            t = a / (v @ along)
            tendon = (
                back
                * np.exp(-(((b - (v @ across) * (0.53 + 0.47 * t)) / 0.0037) ** 2))
                * smooth(-0.4, 0.04, t)
                * smooth(1.12, 0.9, t)
            )
            relief += 0.00145 * tendon
            stain += 0.17 * tendon
            for k in (1, 2):
                delta = p - joint(finger + str(k))
                near = smooth(0.022, 0.006, np.linalg.norm(delta, axis=1))
                relief += 0.00135 * near * smooth(-0.33, 0.4, normal @ dorsal)
                fold = np.cos(1005 * (delta @ along + 0.3 * (delta @ across)))
                stain += near * (0.14 + 0.29 * np.maximum(fold, 0))
        vein = (
            back
            * np.exp(-(((b - 0.006 - 0.007 * np.sin(83 * a + sign)) / 0.0026) ** 2))
            * smooth(0.087, 0.041, a)
        )
        relief += 0.00105 * vein
        stain += 0.21 * vein
        cut = back * np.exp(
            -(((a - 0.061 + 0.44 * b) / 0.0019) ** 2)
            - ((b + 0.009 * sign) / 0.009) ** 2
        )
        relief -= 0.00075 * cut
        stain += 0.75 * cut
    p += normal * (hand_relief * relief[:, None])
    # A shadow under the hairs survives minification and follows the brow rises.
    for ids in (range(17, 22), range(26, 21, -1)):
        brow = landmarks[list(ids)]
        for a, b in itertools.pairwise(brow):
            d = b - a
            t = np.clip((p - a) @ d / (d @ d), 0, 1)[:, None]
            q = p - a - t * d
            root = np.exp(
                -(((q[:, 2] + 0.003) / 0.005) ** 2)
                - (q[:, 1] / 0.016) ** 2
                - (q[:, 0] / 0.0045) ** 2
            )
            stain = np.maximum(stain, root * 0.54 * smooth(0.061, 0.042, abs(p[:, 0])))
    # The base has a single rounded toe box. Carve four grooves into the
    # upper surface and scallop the leading edge, keeping the sole continuous.
    x, y, z = p.T.copy() * 1000
    mask = smooth(43, 26, z) * smooth(49, 85, -y)
    for edge in (186, 202, 216, 228):
        arc = abs(x) - edge - 0.15 * (y + 97)
        groove = np.exp(-((arc / 3.3) ** 2)) * mask
        p[:, 2] -= 0.009 * groove * smooth(4, 17, z)
        p[:, 1] += 0.014 * groove * smooth(77, 114, -y + 0.34 * (abs(x) - 174))
        stain += 0.85 * groove
    me.vertices.foreach_set("co", p.astype("f").ravel())
    me.attributes.new("wear", "FLOAT", "POINT").data.foreach_set(
        "value", np.clip(stain, 0, 1).astype("f")
    )
    me.update()


def colour(material):
    tree = material.node_tree
    bs = next(n for n in tree.nodes if n.type == "BSDF_PRINCIPLED")
    color = bs.inputs["Base Color"]
    attr = tree.nodes.new("ShaderNodeAttribute")
    attr.attribute_name = "wear"
    mix = tree.nodes.new("ShaderNodeMixRGB")
    tree.links.new(attr.outputs["Fac"], mix.inputs[0])
    tree.links.new(color.links[0].from_socket, mix.inputs[1])
    mix.inputs[2].default_value = (0.008, 0.004, 0.003, 1.0)
    tree.links.new(mix.outputs[0], color)


def prepare(sc, o, H, L, joints, out, size):
    """Build all the same skin inputs for the portrait crop and the dressed export."""
    import bake
    import beard
    import bpy
    import coils
    import dad
    import hands
    import skin
    import skin_from_target
    import strands

    bind = joints.copy()
    reach(o, joints)
    sculpt(o, joints, L)
    nails = hands.build(sc, o, joints)
    fit_rig(joints, bind, dad.BODY)
    skin.masks(o.data, L, L[8, 2] - 0.060, dad)
    dust = o.data.attributes["dust"]
    for v, a in zip(o.data.vertices, dust.data):
        if v.co.z < 0.53:
            a.value *= 0.26 + max(0.0, 1 - v.co.z / 0.047) * 0.34
    projection = skin_from_target.bind(o.data, L, out / "projection")
    o.data.materials[0] = skin.skin(L, dad, projection)
    colour(o.data.materials[0])
    bake.unwrap(o, len(H))
    o.modifiers.clear()
    bpy.context.view_layer.update()
    surface = strands.surface(o)
    coverage = beard.project(
        o.data,
        surface[0],
        L,
        out / "projection",
        out.parent / "targets" / dad.TURNAROUND,
        shape=dad.shape_beard,
    )
    growth = coils.groom(surface, L, dad.BEARD, beard_density=coverage)
    # Close crop at the back of the crown. Preserve the front hairline and
    # the short taper where the temple joins the sideburn.
    from sculpt import smooth

    crown, beard, lengths = growth
    x, y, z = (surface[0] - L[36:48].mean(0)).T
    # The beard gets longer under the chin and sweeps past the jaw.
    lengths += 0.0052 * smooth(-0.060, -0.093, z) * smooth(0.053, 0.029, abs(x)) * beard
    crop = smooth(0.018, 0.092, y) * smooth(0.044, 0.102, z)
    lengths *= 1 - 0.72 * crop
    # Soften the corner of the temple over the neighbouring scalp faces.
    # Both the baked shadow and the projected fibres use this same taper.
    triangles = surface[2]
    boundary = smooth(0.071, 0.047, y) * smooth(0.004, 0.028, z)
    neighbours = np.bincount(triangles.ravel(), minlength=len(crown))
    for _ in range(2):
        mean = np.bincount(
            triangles.ravel(),
            np.repeat(crown[triangles].mean(1), 3),
            minlength=len(crown),
        ) / np.maximum(1, neighbours)
        crown += boundary * (mean - crown)
    crown *= 1 - 0.18 * boundary * (1 - crown)
    coils.undercoat(o, L, growth=growth, beard=dad.BEARD)
    mat = bake.maps(o, out, size, dad)
    return mat, growth, nails
