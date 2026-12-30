"""Skin masks from face landmarks, and every material. Lengths in shaders are metres, heights millimetres."""

import itertools

import numpy as np
from sculpt import smooth as ss

IOR = 1.42


def specular(profile):
    """Base level before the portrait's local forehead and nose adjustments."""
    return getattr(profile, "SPECULAR", 0.47)


def seg(p, line):
    d = np.full(len(p), 9.0)
    for a, b in itertools.pairwise(line):
        ab = b - a
        t = np.clip(((p - a) @ ab) / (ab @ ab + 1e-12), 0, 1)
        d = np.minimum(d, np.linalg.norm(p - a - t[:, None] * ab, axis=1))
    return d


def inside(p, poly):
    c = np.zeros(len(p), bool)
    for a, b in zip(poly, np.roll(poly, -1, 0)):
        m = (a[1] > p[:, 1]) != (b[1] > p[:, 1])
        c ^= m & (
            p[:, 0] < (b[0] - a[0]) * (p[:, 1] - a[1]) / (b[1] - a[1] + 1e-12) + a[0]
        )
    return c


def masks(me, L, ringz, profile):
    n = len(me.vertices)
    p = np.zeros(n * 3, np.float32)
    me.attributes["rest"].data.foreach_get("vector", p)
    p = p.reshape(-1, 3).astype(float)
    front = p[:, 1] < L[36:48, 1].max() + 0.02
    xz = p[:, [0, 2]]
    O, I = L[48:60][:, [0, 2]], L[60:68][:, [0, 2]]
    dO = seg(xz, np.vstack([O, O[:1]]))
    lip = np.where(inside(xz, O), dO, -dO)
    lipf = p[:, 1] < L[48:60, 1].max() + 0.006
    lip = ss(-0.0026, 0.0027, lip) * lipf
    inner = (
        (1 - ss(0.002, 0.008, seg(xz, np.vstack([I, I[:1]]))))
        * lip
        * np.where(xz[:, 1] < L[60, 2], 1, 0.2)
    )
    ball = lambda c, r, k=0.5: 1 - ss(r * k, r, np.linalg.norm(p - c, axis=1))
    eyeR, eyeL = L[36:42].mean(0), L[42:48].mean(0)
    dark = (
        np.maximum(ball(eyeR, 0.032, 0.35), ball(eyeL, 0.032, 0.35)) * 0.8
        + np.maximum(
            1 - ss(0.002, 0.012, seg(p, L[[31, 48]] + [0, 0, 0])),
            1 - ss(0.002, 0.012, seg(p, L[[35, 54]])),
        )
        * 0.35
    )
    nose = np.maximum(
        ball(L[30], 0.026, 0.4), np.maximum(ball(L[31], 0.016), ball(L[35], 0.016))
    )
    cR, cL = (
        L[36] * 0.45 + L[48] * 0.55 + [-0.006, 0, 0.004],
        L[45] * 0.45 + L[54] * 0.55 + [0.006, 0, 0.004],
    )
    cheek = np.maximum(ball(cR, 0.042, 0.3), ball(cL, 0.042, 0.3))
    fh = L[27] + [0, 0.006, 0.043]
    fore = ball(fh, 0.062, 0.35)
    head = p[:, 2] > L[8, 2]
    hv = p[head & (p[:, 2] > L[27, 2] + 0.03), 1]
    yc = (hv.min() + hv.max()) / 2
    phi = np.degrees(np.arctan2(np.abs(p[:, 0]), -(p[:, 1] - yc)))
    line = (
        np.interp(
            phi,
            [0, 30, 45, 58, 67, 73, 78, 92, 112, 140, 180],
            np.array([68, 67, 61, 53, 32, 6, -14, -18, -16, -46, -58]) / 1000,
        )
        + L[27, 2]
    )
    wob = 0.002 * np.sin(p[:, 0] * 260) + 0.0015 * np.sin(p[:, 0] * 610 + p[:, 1] * 330)
    scalp = (
        ss(-0.004, 0.005, p[:, 2] - line + wob)
        * (p[:, 2] > L[8, 2] - 0.02)
        * (p[:, 2] > ringz + 0.02)
    )
    for s in (-1, 1):
        i = np.argmax(np.where(head, s * p[:, 0], -9))
        d = np.linalg.norm((p - p[i])[:, 1:], axis=1)
        ear = (1 - ss(0.027, 0.034, d)) * ss(0.071, 0.076, s * p[:, 0])
        scalp *= 1 - ear
    if hasattr(profile, "hairline"):
        scalp = profile.hairline(p, L, scalp)
    jaw = (1 - ss(0.012, 0.038, seg(p, L[1:16] + [0, 0, 0.006]))) ** 1.6
    mou = 1 - ss(
        0.0035,
        0.009,
        seg(
            p,
            np.array(
                [
                    L[48] + [-0.003, 0, 0.003],
                    (L[33] + L[51]) / 2 + [-0.012, 0, 0.0],
                    (L[33] + L[51]) / 2,
                    (L[33] + L[51]) / 2 + [0.012, 0, 0],
                    L[54] + [0.003, 0, 0.003],
                ]
            ),
        ),
    )
    goat = np.maximum(
        ball(L[8] + [0, -0.002, 0.010], 0.026, 0.45),
        1
        - ss(
            0.002,
            0.008,
            seg(
                p,
                np.array(
                    [
                        L[48] + [-0.003, 0, 0],
                        L[6] * 0.5 + L[59] * 0.5,
                        L[8],
                        L[10] * 0.5 + L[55] * 0.5,
                        L[54] + [0.003, 0, 0],
                    ]
                ),
            ),
        ),
    )
    beard = (
        np.clip(np.maximum(np.maximum(jaw * 0.9, mou), goat), 0, 1)
        * (1 - ss(-0.0025, -0.0002, np.where(inside(xz, O), dO, -dO)) * lipf)
        * (p[:, 1] < yc + 0.02)
    )
    if not profile.BEARD:
        beard.fill(0)
    # Colour zones follow the unposed surface, even during a smile or walk.
    ear = (
        ss(0.062, 0.078, abs(p[:, 0]))
        * ss(0.046, 0.020, abs(p[:, 1] - yc))
        * ss(0.055, 0.025, abs(p[:, 2] - L[36, 2] + 0.015))
    )
    elbows = np.maximum(
        ball([0.348, 0.015, 1.224], 0.075), ball([-0.348, 0.015, 1.224], 0.075)
    )
    dust = ss(0.53, 0.17, p[:, 2]) * 0.66
    border = ss(0.002, 0.0001, abs(dO)) * lipf * getattr(profile, "LIP_TINT", 1.0)
    lower = np.minimum(seg(p, L[[36, 41, 40, 39]]), seg(p, L[[42, 47, 46, 45]]))
    upper = np.minimum(seg(p, L[36:40]), seg(p, L[42:46]))
    for nme, a in {
        "lash_line": 1 - ss(0.0008, 0.0039, upper),
        "tear_line": 1 - ss(0.00065, 0.0024, lower),
        "ear": ear,
        "elbows": elbows,
        "dust": dust,
        "border": border,
        "lip": lip,
        "lipin": inner,
        "wet": (1 - ss(0.001, 0.004, seg(p, np.vstack([L[60:68], L[60:61]])))) * lipf,
        "dark": dark,
        "nose": nose,
        "cheek": cheek,
        "fore": fore * front,
        "scalp": scalp,
        # Let the diffuse undercoat fade in independently of individual roots.
        "scalp_tint": ss(-0.013, 0.015, p[:, 2] - line) * (1 - ear),
        "beard": beard,
        "chest": np.exp(
            -((p[:, 0] / 0.055) ** 2 + ((p[:, 2] - ringz + 0.085) / 0.055) ** 2)
        )
        * (p[:, 1] < yc)
        * (p[:, 2] < ringz + 0.01),
        "face": ss(L[8, 2] - 0.05, L[8, 2], p[:, 2]),
    }.items():
        t = me.attributes.new(nme, "FLOAT", "POINT")
        t.data.foreach_set("value", np.clip(a, 0, 1).astype(np.float32))


from materials import N
from skin_detail import laugh_folds


def skin(L, profile, projection=(), *, finish=None):
    mature = float(np.clip((profile.AGE - 14) / 21, 0, 1))
    g = N("skin")
    v = g.at("rest", 1)
    A = {
        k: g.at(k)
        for k in (
            "lip",
            "lipin",
            "dark",
            "nose",
            "cheek",
            "fore",
            "scalp",
            "beard",
            "face",
        )
    }
    inv = lambda x: g.ma("SUBTRACT", 1.0, x)
    c = lambda x: g.ma("SUBTRACT", x, 0.5)
    wv = g.n(
        "VectorMath",
        0,
        {"operation": "ADD"},
        _0=v,
        _1=g.n(
            "VectorMath",
            0,
            {"operation": "SCALE"},
            _0=g.n("TexNoise", 1, Vector=v, Scale=500.0),
            Scale=0.0005,
        ),
    )
    # ---- relief, in millimetres
    po = g.add(
        g.mul(A["nose"], 1.0), g.mul(A["cheek"], 1.04), g.mul(A["fore"], 0.70), 0.32
    )
    po = g.mul(po, inv(A["lip"]))
    pore = g.mul(
        inv(g.step(0.02, 0.24, g.vor(wv, getattr(profile, "PORE_SPACING", 0.00105)))),
        g.step(0.15, 0.6, g.noise(v, 0.004)),
    )
    fine = g.mul(
        inv(g.step(0.0, 0.16, g.vor(wv, 0.00055, 0, "DISTANCE_TO_EDGE"))), 0.015
    )
    lines = g.mul(
        inv(g.step(0.0, 0.10, g.vor(wv, 0.0011, 0, "DISTANCE_TO_EDGE"))),
        g.mul(inv(A["face"]), 0.022),
    )
    lump = g.add(
        g.mul(c(g.noise(v, 0.0045, 3.0)), 0.22), g.mul(c(g.noise(v, 0.0017, 2.0)), 0.13)
    )
    pc = g.n("TexVoronoi", 0, Vector=wv, Scale=1 / 0.0085)
    pcol = g.n(
        "SeparateColor", 0, Color=g.n("TexVoronoi", 1, Vector=wv, Scale=1 / 0.0085)
    )
    spot = g.mul(inv(g.step(0.06, 0.17, pc)), g.step(0.80, 0.82, pcol))
    if projection and hasattr(profile, "closeup"):
        spot = g.mul(spot, inv(A["face"]))
    pit = g.mul(spot, g.mul(A["cheek"], -0.07))
    sep = lambda k: g.n("SeparateXYZ", k, Vector=v)
    wr = g.n(
        "TexNoise",
        0,
        Vector=g.stretch(v, 0.12, 0.12, 1.0),
        Scale=1 / 0.0115,
        Detail=2.0,
    )
    wr = g.mul(
        inv(g.step(0.0, 0.075, g.ma("ABSOLUTE", c(wr)))),
        g.mul(A["fore"], -0.116 * mature),
    )
    lc = g.n(
        "TexNoise",
        0,
        Vector=g.stretch(wv, 1.0, 0.16, 0.16),
        Scale=1 / 0.0021,
        Detail=3.0,
    )
    lcr = g.mul(
        inv(g.step(0.0, 0.10, g.ma("ABSOLUTE", c(lc)))), g.mul(A["lip"], -0.075)
    )
    h = g.add(
        g.mul(g.mul(pore, po), -0.108),
        g.mul(fine, -1.0),
        g.mul(lines, -1.0),
        g.mul(lump, inv(g.mul(A["lip"], 0.6))),
        pit,
        wr,
        lcr,
    )

    # Local raised scars and the cephalic veins in rest coordinates.
    def stripe(point, direction, length, radius):
        direction = np.array(direction, dtype=float)
        direction /= np.linalg.norm(direction)
        offset = g.n("VectorMath", 0, {"operation": "SUBTRACT"}, _0=v, _1=tuple(point))
        along = g.n(
            "VectorMath",
            1,
            {"operation": "DOT_PRODUCT"},
            _0=offset,
            _1=tuple(direction),
        )
        away = g.n(
            "VectorMath",
            0,
            {"operation": "CROSS_PRODUCT"},
            _0=offset,
            _1=tuple(direction),
        )
        radius_at = g.n("VectorMath", 1, {"operation": "LENGTH"}, _0=away)
        return g.mul(
            inv(g.step(0.0, radius, radius_at)),
            inv(g.step(0.42 * length, 0.5 * length, g.ma("ABSOLUTE", along))),
        )

    mark = stripe([-0.452, -0.095, 1.19], [0.37, 0.2, 1], 0.029, 0.0024)
    scars = g.mul(mark, mature)
    # Vary projection across a forearm rather than drawing a straight line.
    x, _y, z = (sep(i) for i in range(3))
    ax = g.ma("ABSOLUTE", x)
    wide = g.mul(g.step(0.34, 0.39, ax), inv(g.step(0.487, 0.54, ax)))
    path = g.add(1.466, g.mul(ax, -0.61), g.mul(c(g.noise(v, 0.08)), 0.017))
    vein = g.mul(
        wide, inv(g.step(0.0004, 0.004, g.ma("ABSOLUTE", g.ma("SUBTRACT", z, path))))
    )
    h = g.add(h, g.mul(scars, 0.28), g.mul(vein, 0.45), g.mul(g.at("border"), 0.14))
    fold = g.add(z, g.mul(c(g.noise(v, 0.044)), 0.0035), g.mul(ax, 0.041))
    for offset in (0.026, 0.033, 0.041, 0.051):
        groove = inv(
            g.step(
                0.0001,
                0.00095,
                g.ma("ABSOLUTE", g.ma("SUBTRACT", fold, L[27, 2] + offset)),
            )
        )
        h = g.add(h, g.mul(g.mul(groove, A["fore"]), -0.125 * mature))
    knuckle = g.at("knuckle")
    hand_axis = g.add(
        g.mul(ax, 0.62),
        g.mul(sep(1), -0.36),
        g.mul(z, -0.67),
        g.mul(c(g.noise(v, 0.007)), 0.0018),
    )
    cracks = g.ma("ABSOLUTE", g.ma("SINE", g.mul(hand_axis, 1290.0)))
    fold = g.mul(knuckle, inv(g.step(0.01, 0.54, cracks)))
    plane = g.at("hand", 1)
    a, b = [g.n("SeparateXYZ", i, Vector=plane) for i in (0, 1)]
    for centre, slope, curve in [
        (0.056, -0.18, -3.0),
        (0.043, 0.35, -6.0),
        (0.030, 0.81, 15.0),
    ]:
        gap = g.add(
            a,
            -centre,
            g.mul(b, slope),
            g.mul(curve * getattr(profile, "PALM_CURVATURE", 1.0), g.mul(b, b)),
            g.mul(c(g.noise(v, 0.015)), 0.003),
        )
        line = inv(g.step(0.0, 0.0015, g.ma("ABSOLUTE", gap)))
        fold = g.add(fold, g.mul(g.at("palm"), line))
    crease = getattr(profile, "HAND_CREASE", 1.0)
    h = g.add(h, g.mul(fold, -0.15 * crease))
    # ---- colour
    n1, n2, n3 = g.noise(v, 0.035, 3.0), g.noise(v, 0.008, 3.0), g.noise(v, 0.0018, 2.0)
    col = g.mix(g.step(0.3, 0.7, n1), (0.095, 0.047, 0.021), (0.158, 0.086, 0.043))
    col = g.mix(g.mul(g.step(0.35, 0.75, n2), 0.55), col, (0.095, 0.040, 0.025))
    col = g.mix(g.mul(g.step(0.45, 0.7, n3), 0.34), col, (0.190, 0.095, 0.061))
    tint = getattr(profile, "SKIN_TINT", None)
    if tint is None:
        col = g.mix(g.mul(A["cheek"], 0.41), col, (0.158, 0.066, 0.039))
        col = g.mix(g.mul(A["nose"], 0.4), col, (0.140, 0.054, 0.034))
        col = g.mix(g.mul(A["fore"], 0.25), col, (0.146, 0.081, 0.046))
    col = g.mix(
        g.mul(A["dark"], getattr(profile, "EYE_STAIN", 0.72)),
        col,
        (0.070, 0.028, 0.018),
    )
    mole = g.mul(
        inv(g.step(0.05, 0.11, g.vor(wv, 0.013))),
        g.step(
            0.86,
            0.88,
            g.n(
                "SeparateColor",
                1,
                Color=g.n("TexVoronoi", 1, Vector=wv, Scale=1 / 0.013),
            ),
        ),
    )
    col = g.mix(g.mul(spot, 0.54), col, (0.060, 0.024, 0.017))
    if projection and hasattr(profile, "closeup"):
        mole = g.mul(mole, inv(A["face"]))
    col = g.mix(g.mul(mole, 0.8), col, (0.030, 0.013, 0.010))
    col = g.mix(g.mul(g.mul(pore, po), 0.44), col, (0.055, 0.022, 0.014))
    lipc = g.mix(
        g.step(0.35, 0.7, g.noise(v, 0.006, 3.0)),
        (0.079, 0.029, 0.021),
        (0.115, 0.055, 0.041),
    )
    lipc = g.mix(g.mul(A["lipin"], 0.75), lipc, (0.153, 0.062, 0.047))
    col = g.n(
        "VectorMath",
        0,
        {"operation": "MULTIPLY"},
        _0=col,
        _1=tint or (1.04, 0.85, 0.78),
    )
    col = g.mix(g.mul(A["lip"], getattr(profile, "LIP_TINT", 1.0)), col, lipc)
    col = g.mix(g.mul(g.at("wet"), 0.69), col, (0.062, 0.017, 0.010))
    hairy = g.add(g.mul(g.at("scalp_tint"), 0.62), g.mul(A["beard"], 0.55))
    col = g.mix(hairy, col, (0.030, 0.016, 0.012))
    if tint is None:
        temple = g.mul(g.step(0.042, 0.073, ax), g.mul(A["face"], g.at("fore")))
        col = g.mix(g.mul(temple, 0.55), col, (0.068, 0.033, 0.016))
    col = g.mix(g.mul(g.at("ear"), 0.58), col, (0.148, 0.043, 0.026))
    col = g.mix(g.mul(g.at("elbows"), 0.68), col, (0.05, 0.019, 0.009))
    col = g.mix(g.mul(vein, 0.33), col, (0.052, 0.041, 0.022))
    col = g.mix(g.mul(scars, 0.76), col, (0.20, 0.112, 0.071))
    col = g.mix(g.mul(knuckle, 0.58), col, (0.063, 0.024, 0.014))
    col = g.mix(g.mul(g.at("palm"), 0.84), col, (0.293, 0.139, 0.077))
    col = g.mix(g.mul(fold, 0.17 * crease), col, (0.054, 0.020, 0.009))
    dry = g.step(0.53, 0.75, g.noise(v, 0.019))
    col = g.mix(
        g.mul(g.at("dust"), g.add(0.42, g.mul(dry, 0.50))), col, (0.389, 0.175, 0.079)
    )
    # ---- shine: oily centre of the face, drier cheeks and body
    oil = g.ma(
        "MINIMUM",
        g.add(
            g.mul(A["nose"], 0.9), g.mul(A["fore"], 0.16), g.mul(A["cheek"], 0.22), 0.1
        ),
        1.0,
    )
    br = g.noise(v, 0.0060, 3.0)
    ro = g.add(
        0.548,
        g.mul(oil, -0.135),
        g.mul(c(br), 0.38),
        g.mul(dry, 0.08),
        g.mul(g.mul(pore, po), 0.14),
        g.mul(A["lip"], -0.08),
        g.mul(g.at("wet"), -0.16),
    )
    if hasattr(profile, "complexion"):
        col, h, ro = profile.complexion(g, v, L, col, h, ro)
    if projection:
        import skin_from_target

        col, h, ro = skin_from_target.apply(g, projection, col, h, ro, profile)
    if finish is not None:
        col, h, ro = finish(g, v, L, col, h, ro)
    tear = g.at("tear_line")
    lash = g.at("lash_line")
    col = g.mix(
        g.mul(lash, getattr(profile, "LASH_TINT", 0.88)), col, (0.029, 0.012, 0.009)
    )
    ro = g.add(ro, g.mul(tear, -0.36))
    h = g.add(h, g.mul(tear, 0.28))
    col = g.mix(g.mul(tear, 0.48), col, (0.093, 0.045, 0.037))
    nrm = g.bump(g.add(h, g.mul(laugh_folds(g, v, L), -0.19)), 0.95)
    coat = g.mul(oil, g.mul(g.step(0.54, 0.63, br), 0.35))
    gloss = 0.30
    if hasattr(profile, "LIP_COAT"):
        # The moist inner roll catches a tighter reflection at rest.
        laugh = g.n(
            "Attribute", 2, {"attribute_type": "OBJECT", "attribute_name": "laugh"}
        )
        film = g.mul(A["lipin"], inv(laugh))
        coat = g.add(coat, g.mul(film, profile.LIP_COAT))
        gloss = g.add(gloss, g.mul(film, -0.17))
    b = g.n(
        "BsdfPrincipled",
        0,
        {"subsurface_method": "RANDOM_WALK_SKIN"},
        Base_Color=col,
        Roughness=ro,
        IOR=IOR,
        Normal=nrm,
        Specular_IOR_Level=g.add(
            specular(profile),
            g.mul(A["fore"], getattr(profile, "FOREHEAD_SPECULAR", -0.24)),
            g.mul(A["nose"], getattr(profile, "NOSE_SPECULAR", 0)),
        ),
        Subsurface_Weight=g.add(
            0.64, g.mul(lash, getattr(profile, "LASH_SCATTER", 0.17) - 0.64)
        ),
        Subsurface_Radius=(1.0, 0.34, 0.19),
        Subsurface_Scale=g.add(
            getattr(profile, "SCATTER_DEPTH", 0.0013), g.mul(g.at("ear"), 0.002)
        ),
        Coat_Weight=coat,
        Coat_Roughness=gloss,
        Coat_IOR=1.40,
        Coat_Normal=nrm,
    )
    return g.done(b)


def mouth():
    g = N("mouth")
    v = g.at("rest", 1)
    return g.done(
        g.n(
            "BsdfPrincipled",
            0,
            Base_Color=(0.068, 0.012, 0.014),
            Roughness=0.32,
            Subsurface_Weight=0.4,
            Subsurface_Scale=0.002,
            Coat_Weight=0.7,
            Coat_Roughness=0.12,
            Normal=g.bump(g.mul(g.noise(v, 0.0015), 0.15)),
        )
    )
