"""Shared portrait microrelief in rest space. Positions in metres, height in millimetres."""


def grain(g, v, colour, height, roughness, *, strength=1.0):
    """Fine game skin in rest space. Strength can be a number or a mask."""
    # Each pore is under half a millimetre across. Break the fine creases
    # before they join up, especially where sunlight grazes the forehead.
    cells = g.stretch(v, 0.93, 1.0, 1.13)
    pit = g.step(0.29, 0.08, g.vor(cells, 0.00072))
    groove = g.step(0.12, 0.02, g.vor(cells, 0.00086, 0, "DISTANCE_TO_EDGE"))
    grain = g.add(g.noise(v, 0.00062, 1.5), -0.5)
    groove = g.mul(groove, g.step(-0.08, 0.16, grain))
    relief = g.mul(strength, grain)
    hollow = g.mul(strength, g.add(pit, g.mul(groove, 0.50), -0.12))
    height = g.add(height, g.mul(relief, 0.058), g.mul(hollow, -0.016))
    roughness = g.add(roughness, g.mul(relief, -0.43), g.mul(hollow, 0.17))
    # Pigment varies over groups of pores, even in a smaller mip.
    pigment = g.mul(strength, g.add(g.noise(v, 0.00185, 1.7), -0.5))
    tint = g.add(1, g.mul(pigment, 0.78), g.mul(hollow, -0.09))
    colour = g.n("VectorMath", 0, {"operation": "SCALE"}, _0=colour, Scale=tint)
    return colour, height, roughness


def pores(g, v, colour, height, roughness):
    # A shallow interrupted network around pores. Both the tangent change
    # and the roughness follow the same skin cells in the rest frame.
    face = g.mul(g.at("face"), g.ma("SUBTRACT", 1, g.at("lip")))
    grain = g.noise(v, 0.00135, 2.4)
    cells = g.n(
        "VectorMath",
        0,
        {"operation": "ADD"},
        _0=v,
        _1=g.stretch(
            g.n("TexNoise", 1, Vector=v, Scale=710.0), 0.00062, 0.00062, 0.00062
        ),
    )
    grooves = g.step(0.15, 0.02, g.vor(cells, 0.00132, 0, "DISTANCE_TO_EDGE"))
    grain = g.mul(face, g.ma("SUBTRACT", grain, 0.50))
    breaks = g.mul(g.mul(face, grooves), g.step(0.24, 0.59, g.noise(v, 0.0038)))
    height = g.add(
        height,
        g.mul(breaks, -0.064),
        g.mul(grain, 0.17),
    )
    roughness = g.add(
        roughness,
        g.mul(grain, 0.66),
        g.mul(breaks, 0.12),
    )
    colour = g.mix(g.mul(breaks, 0.20), colour, g.stretch(colour, 0.4, 0.32, 0.27))
    return colour, height, roughness


def laugh_folds(g, v, L):
    """Fine compression follows the unposed landmarks and fades with the laugh."""
    eye = L[36:48].mean(0)
    span = abs(L[45, 0] - L[36, 0])
    x, y, z = (g.n("SeparateXYZ", k, Vector=v) for k in range(3))
    u = g.ma("ABSOLUTE", g.add(x, -eye[0]))
    depth = g.add(
        eye[2], g.mul(z, -1), g.mul(g.ma("SUBTRACT", g.noise(v, 0.0029), 0.5), 0.0014)
    )

    def furrow(d, w):
        return g.step(w, 0.0, g.ma("ABSOLUTE", d))

    # Broken, shallow arcs below the lower lids and across the root of the nose.
    a = g.add(u, -0.32 * span)
    lid = g.add(depth, -0.115 * span, g.mul(g.mul(a, a), 19.0))
    arc = g.mul(
        furrow(a, 0.205 * span),
        g.add(furrow(lid, 0.00125), g.mul(furrow(g.add(lid, -0.0027), 0.0009), 0.58)),
    )
    bridge = g.add(depth, g.mul(g.mul(u, u), -31), -0.004)
    nose = g.mul(
        furrow(u, 0.015),
        g.add(furrow(bridge, 0.0014), furrow(g.add(bridge, -0.0032), 0.0011)),
    )
    wing = abs(L[35, 0] - L[31, 0]) / 2
    fold = g.add(u, -wing - 0.001, g.mul(g.add(depth, L[33, 2] - eye[2]), -0.52))
    side = g.mul(
        furrow(fold, 0.002), furrow(g.add(depth, L[33, 2] - eye[2] - 0.009), 0.019)
    )
    active = g.n(
        "Attribute", 2, {"attribute_type": "OBJECT", "attribute_name": "laugh"}
    )
    face = g.step(eye[1] + 0.023, eye[1] + 0.008, y)
    return g.mul(g.mul(active, face), g.add(arc, g.mul(nose, 0.82), side))
