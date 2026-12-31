"""Bake Uyai's eyes, face and curls for the dressed portrait."""

from functools import partial

import bake
import boy_body
import bpy
import coils
import eyes
import hands
import materials
import model
import numpy as np
import skin
import skin_detail
import strands
import studio
import uyai
import uyai_body
import uyai_hair

# Pigment of her upper and her lower lip, linear.
LIPS = ((0.079, 0.033, 0.029), (0.226, 0.066, 0.049))
# The share of a brow's width kept at its inner end: of the shadow painted
# under it, and of its cards.
INNER_BROW = (0.38, 0.43)


def finish(g, v, landmarks, colour, height, roughness, lips=LIPS):
    lip = g.at("lip")
    z = g.n("SeparateXYZ", 2, Vector=v)
    seam = float(landmarks[62, 2])
    # Soften the broad colour variation without losing the lips or eyelids.
    skin_base = g.mix(g.at("cheek"), (0.175, 0.068, 0.034), (0.211, 0.079, 0.043))
    skin_base = g.mix(g.at("dark"), skin_base, (0.121, 0.049, 0.024))
    skin_base = g.mix(g.at("nose"), skin_base, (0.199, 0.072, 0.032))
    colour = g.mix(0.74, colour, skin_base)
    high = g.mul(
        g.step(seam - 0.009, seam - 0.019, z), g.step(seam - 0.037, seam - 0.026, z)
    )
    chin = g.mul(
        high, g.step(0.029, 0.017, g.ma("ABSOLUTE", g.n("SeparateXYZ", 0, Vector=v)))
    )
    colour = g.mix(chin, colour, g.stretch(colour, 1.046, 1.008, 0.851))
    lower = g.step(seam + 0.0001, seam - 0.0019, z)
    tint = g.mix(lower, *lips)
    colour = g.mix(g.mul(lip, 0.89), colour, tint)
    strokes = g.noise(g.stretch(v, 2.2, 0.15, 0.46), 0.0024)
    grain = g.mul(lip, g.add(strokes, -0.46))
    height = g.add(height, g.mul(grain, 0.61))
    colour = g.mix(grain, colour, g.stretch(colour, 1.7, 1.8, 1.82))
    height = g.mul(height, 0.35)
    roughness = g.add(0.204, g.mul(0.62, roughness), g.mul(0.024, lip))
    warmth = g.ma("MAXIMUM", g.at("ear"), g.mul(0.78, g.at("cheek")))
    colour = g.mix(warmth, colour, g.stretch(colour, 1.075, 0.935, 0.975))
    colour = g.mix(g.mul(0.72, g.at("lash_line")), colour, (0.028, 0.009, 0.005))
    centre = g.ma("ABSOLUTE", g.ma("SUBTRACT", z, seam))
    seal = g.mul(g.step(0.0023, 0.0003, centre), g.at("wet"))
    colour = g.mix(seal, colour, (0.018, 0.004, 0.003))
    # Separate little changes in surface direction from the larger pigment marks.
    pores, height, roughness = skin_detail.pores(g, v, colour, height, roughness)
    colour = g.mix(0.48, colour, pores)
    small = g.ma("MAXIMUM", g.at("nose"), g.at("fore"))
    seed = g.step(0.22, 0.041, g.vor(v, 0.0045))
    bumps = g.mul(seed, g.mul(small, g.step(0.56, 0.66, g.noise(v, 0.0038))))
    height = g.add(height, g.mul(0.12, bumps))
    colour = g.mix(g.mul(0.43, bumps), colour, (0.09, 0.033, 0.012))
    for dx, dz, r in [
        (-0.006, 0.034, 0.00084),
        (0.028, 0.021, 0.00049),
        (-0.047, -0.018, 0.00062),
        (0.042, -0.04, 0.00046),
    ]:
        d = g.n(
            "VectorMath",
            1,
            {"operation": "DISTANCE"},
            _0=g.stretch(v, 1, 0, 1),
            _1=(dx, 0, float(landmarks[27, 2]) + dz),
        )
        spot = g.mul(g.step(r * 1.7, r * 0.25, d), g.at("face"))
        colour = g.mix(g.mul(0.72, spot), colour, (0.031, 0.012, 0.005))
        height = g.add(height, g.mul(0.126, spot))
    fine, height, roughness = skin_detail.grain(
        g, v, colour, height, roughness, strength=0.9
    )
    return g.mix(0.48, colour, fine), height, roughness


def painted(g, v, landmarks, colour, height, roughness, lips=LIPS):
    """A fingertip left a thin wipe of kaolin on her nose at the wall."""
    colour, height, roughness = finish(g, v, landmarks, colour, height, roughness, lips)
    centre = landmarks[30] + [-0.0005, 0.0, 0.001]
    radius = g.n(
        "VectorMath",
        1,
        {"operation": "DISTANCE"},
        _0=g.stretch(v, 1, 0.48, 1.38),
        _1=tuple(centre * [1, 0.48, 1.38]),
    )
    streak = g.noise(g.stretch(v, 0.55, 1, 1.3), 0.0017)
    grit = g.noise(v, 0.00055)
    edge = g.add(
        radius,
        g.mul(0.0072, g.add(streak, -0.48)),
        g.mul(0.0028, g.add(grit, -0.50)),
    )
    wipe = g.mul(
        g.step(0.0056, 0.0019, edge),
        g.step(0.29, 0.72, g.add(grit, g.mul(0.15, streak))),
    )
    colour = g.mix(g.mul(0.37, wipe), colour, (0.67, 0.49, 0.41))
    return colour, height, g.add(roughness, g.mul(0.145, wipe))


def build(
    sc,
    out,
    size,
    level,
    *,
    clean=False,
    profile=uyai,
    growth=uyai_hair.growth,
    tufts=uyai_hair.Puffs,
    brows=None,
    inner_brow=INNER_BROW,
    lips=LIPS,
):
    """Her head, hands and hair on her body, with the skin baked into `out`.

    The defaults build her first head. A second head passes its own profile,
    where the hair grows, the layers over the scalp, the ten points of its
    brows, which replace the brow landmarks of the mesh, how full the brows
    stay towards the nose, and the pigment of its lips.
    """
    obj, H, L, faces, rotation, *_, rest = model.build(
        profile, studio.simple("Guide", (0.16, 0.08, 0.05), 0.5)
    )
    joints, indices, weights = uyai_body.join(obj, H)
    skin.masks(obj.data, L, L[8, 2] - 0.05, profile)
    nails = hands.build(sc, obj, joints, scale=0.55)
    boy_body.dust(obj.data, joints)
    paint = partial(finish if clean else painted, lips=lips)
    obj.data.materials[0] = skin.skin(L, profile, finish=paint)
    bpy.context.view_layer.update()
    bake.unwrap(obj, 14062)
    # Subdivide before computing the scalp mask. It has one weight per vertex.
    plates = list(uyai_body.toes(obj, nails[0].data.materials[0]))
    if level < 2:
        nails.extend(plates)
    growth = growth(strands.surface(obj), L)
    brow = L.copy()
    if brows is None:
        brow[17:27, 2] += np.array([0, -1, -1.5, 0, 2, 2, 0, -1.5, -1, 0]) * 0.001
    else:
        brow[17:27] = brows
    coils.undercoat(obj, brow, growth=growth, inner_brow=inner_brow[0], tufts=tufts)
    # Extend the neck's own UV strip around its offset centre. The seam is
    # behind the nape, so the two sides never borrow colour from the oral swatches.
    me = obj.data
    ids = bake.source_indices(me)
    for poly in me.polygons:
        if not min(ids[list(poly.vertices)]) < 14062 <= max(ids[list(poly.vertices)]):
            continue
        points = np.array([me.vertices[i].co[:] for i in poly.vertices])
        angles = np.unwrap(np.arctan2(points[:, 0], 0.011 - points[:, 1]))
        for loop, angle in zip(poly.loop_indices, angles, strict=True):
            i = me.loops[loop].vertex_index
            me.uv_layers.active.data[loop].uv = (
                0.50 + 0.126 * angle,
                0.010 + 0.025 * (ids[i] >= 14062),
            )
    atlas = out / ("clean" if clean else "painted")
    atlas.mkdir(exist_ok=True)
    mat = bake.maps(obj, atlas, size, profile)
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["IOR"].default_value = skin.IOR
    shader.inputs["Specular IOR Level"].default_value = skin.specular(profile)
    obj.data.materials[0] = mat
    bpy.context.view_layer.update()
    strands.brows(sc, obj, brow, 0.76, swept=True)
    eyes.lashes(sc, L, materials, obj)
    # Follow the existing roots. Longer tips at the upper rim break its
    # unbroken arc without making the lower lashes heavier.
    lashes = bpy.data.objects["hair_lashes"].data
    paths = np.empty((len(lashes.points), 3), dtype="f")
    lashes.attributes["position"].data.foreach_get("vector", paths.ravel())
    groups = paths.reshape(-1, 9, 3)
    upper = groups[:, -1, 2] > groups[:, 0, 2]
    tips = groups[upper, 1:] - groups[upper, :1]
    groups[upper, 1:] += tips * [0.32, 0.16, 1.31]
    lashes.attributes["position"].data.foreach_set("vector", paths.ravel())
    hair = coils.build(
        obj,
        L,
        out,
        level,
        growth=growth,
        batch=True,
        brow_width=0.72,
        inner_brow=inner_brow[1],
        tufts=tufts,
        pigment=(0.23, 0.209, 0.207),
    )
    return obj, H, L, faces, rotation, joints, indices, weights, rest, mat, nails, hair
