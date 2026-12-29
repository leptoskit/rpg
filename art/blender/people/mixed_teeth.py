"""Mixed dentition on the pinned ICT topology. Work in neutral space, in mm."""

import itertools

import numpy as np
from sculpt import smooth

# ICT islands in file order. Keep a pair of incisors, a deciduous canine
# and two deciduous molars, then the first permanent molar in each quadrant.
# Omit the two adult molars at the back, roots included.
BOUNDS = (
    (377, 568, 691, 856, 952, 1028, 1104, 1180, 1256, 1352, 1517, 1640, 1831),
    (2563, 2775, 2913, 3040, 3130, 3224, 3310, 3396, 3490, 3580, 3707, 3845, 4057),
)


def shape(head):
    """Shape every crown before posing so the jaw carries it rigidly."""
    rng = np.random.default_rng(73)
    # Re-seat the scalloped gingival margin around the shorter crowns.
    gums = head[14062:14630]
    lateral, height, depth = ((gums - head[18067:18219].mean(0)) * 1000).T
    gum = smooth(26, 14, abs(lateral)) * smooth(-14, -5, depth) * smooth(12, 3, height)
    gums[:, 1] += gum * 0.00205
    # Taper back above the margin so the gum cannot break through
    # the philtrum as the lip flattens at the peak of the laugh.
    gums[:, 2] += gum * (0.00154 - 0.0011 * smooth(0, 5, height))
    p = head[17039:21451] * 1000
    for lower, row in enumerate(BOUNDS):
        for i, (a, b) in enumerate(itertools.pairwise(row)):
            side = 1 if i < 6 else -1
            rank = min(abs(i - 5), abs(i - 6))
            tooth = p[a:b]
            centre = tooth.mean(0)
            right, up, forward = (tooth - centre).T
            if lower:
                edge = up.max() - up
            else:
                edge = up - up.min()
            milk = rank in (2, 3, 4)
            # Keep the roots seated, round the smaller milk crowns, and
            # stagger the two erupting laterals above the biting plane.
            tip = smooth(10, 1, edge)
            size = 0.89 if milk else 1.0
            if not lower:
                # Restore interproximal contact across the smaller arch.
                # The central gap remains just visible after subdivision.
                size *= (1.034, 1.24, 1.29, 1.19, 1.15, 1.04)[rank]
            right *= size
            forward *= size
            if milk:
                up *= 0.79
                up += (-1 if lower else 1) * tip * 0.48 * (right / 3) ** 2
            if rank == 1 and not lower:
                up += (2.55 if side > 0 else 2.1) * tip
            if rank == 0 and not lower:
                # Three subtle mamelons on each new cutting edge.
                right *= 1.045
                up -= tip * (0.22 + 0.21 * np.cos(2 * np.pi * (right - 0.28) / 2.55))
                up += tip * (0.22 + 0.85 * (right / 4) ** 2 - 0.14 * side * right)
            angle = rng.normal(0, 0.019)
            tooth[:] = (
                centre
                + np.column_stack(
                    (
                        right * np.cos(angle) - forward * np.sin(angle),
                        up + right * rng.normal(0, 0.014),
                        right * np.sin(angle) + forward * np.cos(angle),
                    )
                )
                + rng.normal(0, 0.115, 3)
            )
            if lower:
                tooth[:, 0] += side * 0.35
            else:
                tooth[:, 0] += side * (0.18, 1.08, 1.88, 2.55, 2.61, 2.3)[rank]
                tooth[:, 2] += (-1.1, -0.30, 0.63, 1.68, 1.48, 0.83)[rank]
    head[17039:21451] = p / 1000
    # Seat the entire arch behind the lip, including the gum. From
    # profile the cutting edges should clear the corner in a laugh.
    head[14062:21451, 2] -= 0.0019


def mesh(head, faces, clay):
    from model import mesh as make_mesh

    ids = []
    tint, tip, milk = [], [], []
    rng = np.random.default_rng(19)
    for lower, row in enumerate(BOUNDS):
        for i, (a, b) in enumerate(itertools.pairwise(row)):
            z = head[17039 + a : 17039 + b, 2]
            h = z.max() - z if lower else z - z.min()
            ids.extend(range(a + 17039, b + 17039))
            tip.extend(smooth(8, 0, h * 1000))
            tint.extend([rng.uniform()] * (b - a))
            milk.extend([float(min(abs(i - 5), abs(i - 6)) in (2, 3, 4))] * (b - a))
    index = {i: j for j, i in enumerate(ids)}
    triangles = [[index[i] for i in f] for f in faces[17006:21496] if f[0] in index]
    teeth = make_mesh("Mixed dentition", head[ids], triangles, clay or enamel(), 2)
    me = teeth.data
    me.attributes.new("source", "INT", "POINT").data.foreach_set("value", ids)
    me.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set(
        "vector", head[ids].astype("f").ravel()
    )
    for name, values in (("tint", tint), ("tip", tip), ("milk", milk)):
        me.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", values)
    return teeth


def enamel():
    from materials import N

    g = N("Ivory enamel")
    v = g.at("rest", 1)
    tip = g.at("tip")
    colour = g.mix(tip, (0.165, 0.12, 0.09), (0.23, 0.191, 0.151))
    colour = g.mix(g.mul(0.36, g.at("milk")), colour, (0.26, 0.216, 0.179))
    colour = g.mix(g.mul(0.28, g.at("tint")), colour, (0.195, 0.16, 0.123))
    back = g.step(0.012, 0.023, g.ma("ABSOLUTE", g.n("SeparateXYZ", 0, Vector=v)))
    colour = g.mix(g.mul(back, 0.72), colour, (0.069, 0.049, 0.034))
    thin = g.step(0.87, 1.0, tip)
    colour = g.mix(g.mul(0.32, thin), colour, (0.19, 0.169, 0.139))
    colour = g.stretch(colour, 1.11, 1.00, 0.84)
    fleck = g.noise(v, 0.0016, 3)
    normal = g.bump(g.mul(fleck, 0.045))
    return g.done(
        g.n(
            "BsdfPrincipled",
            Base_Color=colour,
            IOR=1.52,
            Roughness=g.add(0.29, g.mul(0.21, fleck)),
            Subsurface_Weight=0.64,
            Subsurface_Scale=g.add(0.00075, g.mul(thin, 0.00065)),
            Transmission_Weight=g.mul(0.09, thin),
            Coat_Weight=g.add(0.13, g.mul(0.36, fleck)),
            Coat_Roughness=g.add(0.16, g.mul(0.14, g.noise(v, 0.0024))),
            Coat_IOR=1.34,
            Normal=normal,
            Coat_Normal=normal,
        )
    )


def tissue():
    """Soft highlights on the tongue and gingiva beneath the lip."""
    from materials import N

    g = N("Gingiva and tongue")
    v = g.at("rest", 1)
    grain = g.noise(v, 0.00076, 3)
    tint = g.noise(v, 0.005)
    colour = g.mix(tint, (0.122, 0.035, 0.027), (0.236, 0.067, 0.059))
    depth = g.n("SeparateXYZ", 1, Vector=v)
    colour = g.mix(g.step(-0.074, -0.048, depth), colour, (0.038, 0.009, 0.006))
    return g.done(
        g.n(
            "BsdfPrincipled",
            Base_Color=colour,
            Roughness=g.add(0.46, g.mul(0.19, grain)),
            IOR=1.35,
            Subsurface_Weight=0.61,
            Subsurface_Scale=0.0015,
            Coat_Weight=0.14,
            Coat_Roughness=0.39,
            Normal=g.bump(g.mul(grain, 0.075)),
        )
    )
