"""Material nodes shared by the portrait and its bakes."""

import bpy


class N:
    """A very small node-graph helper: every call returns a socket."""

    def __init__(s, name):
        s.m = bpy.data.materials.new(name)
        s.m.use_nodes = True
        s.t = s.m.node_tree
        s.t.nodes.clear()
        s.out = s.t.nodes.new("ShaderNodeOutputMaterial")

    def n(s, ty, out=0, set=None, **k):
        x = s.t.nodes.new("ShaderNode" + ty)
        for a, b in (set or {}).items():
            setattr(x, a, b)
        for a, b in k.items():
            i = (
                x.inputs[int(a[1:])]
                if a[0] == "_" and a[1:].isdigit()
                else x.inputs[a.replace("_", " ")]
            )
            if isinstance(b, bpy.types.NodeSocket):
                s.t.links.new(b, i)
            else:
                i.default_value = (
                    (*b, 1)
                    if isinstance(b, tuple) and len(b) == 3 and i.type == "RGBA"
                    else b
                )
        return x.outputs[out]

    def ma(s, op, a, b=0.0, c=0.0):
        return s.n("Math", set={"operation": op}, _0=a, _1=b, _2=c)

    def mul(s, a, b):
        return s.ma("MULTIPLY", a, b)

    def add(s, *a):
        r = a[0]
        for b in a[1:]:
            r = s.ma("ADD", r, b)
        return r

    def at(s, name, out=2):
        return s.n("Attribute", out, {"attribute_name": name})

    def step(s, a, b, x):
        return s.n(
            "MapRange",
            0,
            {"interpolation_type": "SMOOTHSTEP"},
            Value=x,
            From_Min=a,
            From_Max=b,
        )

    def mix(s, f, a, b):
        return s.n("Mix", 2, {"data_type": "RGBA"}, _0=f, _6=a, _7=b)

    def noise(s, v, size, det=2.0, r=0.5):
        return s.n("TexNoise", 0, Vector=v, Scale=1 / size, Detail=det, Roughness=r)

    def vor(s, v, size, out=0, feat="F1"):
        return s.n("TexVoronoi", out, {"feature": feat}, Vector=v, Scale=1 / size)

    def stretch(s, v, x, y, z):
        return s.n("VectorMath", 0, {"operation": "MULTIPLY"}, _0=v, _1=(x, y, z))

    def bump(s, h, st=1.0):
        return s.n("Bump", 0, Strength=st, Distance=0.001, Height=h)

    def done(s, sh):
        s.t.links.new(sh, s.out.inputs[0])
        return s.m


def thin(name, ior, rough=0.02):
    g = N(name)
    return g.done(
        g.n(
            "MixShader",
            _0=g.n("Fresnel", IOR=ior),
            _1=g.n("BsdfTransparent"),
            _2=g.n("BsdfGlossy", Roughness=rough),
        )
    )


def water():
    g = N("water")
    return g.done(
        g.n(
            "MixShader",
            _0=g.n("LightPath", 1),
            _1=g.n(
                "MixShader",
                _0=g.n("Fresnel", IOR=1.40),
                _1=g.n("BsdfTransparent", Color=(0.90, 0.86, 0.84)),
                _2=g.n("BsdfGlossy", Roughness=0.03),
            ),
            _2=g.n("BsdfTransparent"),
        )
    )


def tear():
    return thin("tear", 1.34)


def eyeball(sclera=1.0):
    g = N("eyeball")
    e = g.at("eye", 1)
    r = g.n("SeparateXYZ", 2, Vector=e)
    gv = g.n("NewGeometry", 0)
    lp = lambda k: g.n("LightPath", k)
    ve = g.n(
        "TexNoise", 0, Vector=e, Scale=0.55, Detail=5.0, Roughness=0.62, Distortion=1.2
    )
    ve = g.mul(
        g.ma(
            "SUBTRACT",
            1.0,
            g.step(0.0, 0.035, g.ma("ABSOLUTE", g.ma("SUBTRACT", ve, 0.5))),
        ),
        g.step(6.5, 10.5, r),
    )
    c = g.mix(g.step(6.0, 11.0, r), (0.19, 0.161, 0.142), (0.105, 0.073, 0.056))
    c = g.mix(g.mul(ve, 0.34), c, (0.135, 0.026, 0.018))
    if sclera != 1:
        c = g.n("VectorMath", 0, {"operation": "SCALE"}, _0=c, Scale=sclera)
    c = g.mix(g.ma("SUBTRACT", 1.0, g.step(5.03, 5.97, r)), c, (0.013, 0.006, 0.003))
    c = g.n(
        "VectorMath",
        0,
        {"operation": "MULTIPLY"},
        _0=c,
        _1=g.mix(
            0.70,
            (1.0, 1.0, 1.0),
            g.n(
                "AmbientOcclusion",
                0,
                {"samples": 8},
                Color=(1.0, 1.0, 1.0),
                Distance=0.006,
            ),
        ),
    )
    c = g.mix(
        g.mul(0.78, g.at("lid_shadow")),
        c,
        (0.018, 0.009, 0.005),
    )
    w = g.n(
        "BsdfPrincipled",
        0,
        Base_Color=c,
        Roughness=0.34,
        Subsurface_Weight=0.13,
        Subsurface_Scale=0.0014,
        Coat_Weight=0.55,
        Coat_Roughness=0.05,
        Coat_IOR=1.336,
        Normal=g.bump(g.mul(g.noise(gv, 0.0022), 0.07)),
    )
    see = g.ma("MAXIMUM", lp(1), g.ma("MAXIMUM", lp(2), lp(3)))
    co = g.n(
        "MixShader",
        _0=see,
        _1=g.n("BsdfGlass", Roughness=0.0, IOR=1.376),
        _2=g.n("BsdfTransparent"),
    )
    return g.done(g.n("MixShader", _0=g.step(4.82, 5.18, r), _1=co, _2=w))


def iris(fibre=None):
    g = N("iris")
    e = g.at("eye", 1)
    x, y, r = (g.n("SeparateXYZ", k, Vector=e) for k in range(3))
    a = g.ma("ARCTAN2", y, x)
    p = g.n(
        "CombineXYZ",
        X=g.mul(g.ma("SINE", a), 9.0),
        Y=g.mul(g.ma("COSINE", a), 9.0),
        Z=g.mul(r, 0.5),
    )
    f = g.n("TexNoise", 0, Vector=p, Scale=1.6, Detail=5.0, Roughness=0.65)
    c = g.mix(
        g.step(0.35, 0.68, f), (0.010, 0.0046, 0.0022), fibre or (0.038, 0.017, 0.006)
    )
    c = g.mix(g.step(3.8, 5.05, r), c, (0.010, 0.0045, 0.003))
    c = g.mix(g.ma("SUBTRACT", 1.0, g.step(1.6, 2.5, r)), c, (0.018, 0.007, 0.0035))
    c = g.mix(g.mul(0.63, g.step(0.65, 3.6, y)), c, (0.004, 0.003, 0.002))
    return g.done(
        g.n(
            "BsdfPrincipled",
            0,
            Base_Color=c,
            Roughness=0.6,
            Specular_IOR_Level=0.0,
            Normal=g.bump(g.mul(f, 0.25)),
        )
    )


def black():
    g = N("black")
    return g.done(g.n("BsdfDiffuse", Color=(0.0008, 0.0006, 0.0005)))


def hairmat(mel=0.985, ro=0.28):
    g = N("hair")
    return g.done(
        g.n(
            "BsdfHairPrincipled",
            0,
            {"parametrization": "MELANIN", "model": "CHIANG"},
            Melanin=mel,
            Melanin_Redness=0.25,
            Roughness=ro,
            Radial_Roughness=0.45,
            Random_Roughness=0.2,
            Coat=0.0,
        )
    )


def gums():
    g = N("gums")
    v = g.at("rest", 1)
    c = g.mix(
        g.step(0.42, 0.66, g.noise(v, 0.007, 3.0)),
        (0.195, 0.046, 0.040),
        (0.071, 0.018, 0.016),
    )
    return g.done(
        g.n(
            "BsdfPrincipled",
            0,
            Base_Color=c,
            Roughness=0.30,
            Subsurface_Weight=0.7,
            Subsurface_Scale=0.0018,
            Coat_Weight=0.9,
            Coat_Roughness=0.10,
            Normal=g.bump(g.mul(g.noise(v, 0.0009), 0.10)),
        )
    )


def teeth():
    g = N("teeth")
    v = g.at("rest", 1)
    r, tip = g.at("tint"), g.at("tip")
    c = g.mix(g.step(0.0, 0.45, tip), (0.25, 0.145, 0.065), (0.469, 0.365, 0.224))
    c = g.mix(g.step(0.82, 0.975, tip), c, (0.318, 0.285, 0.238))
    c = g.mix(g.mul(r, 0.47), c, (0.35, 0.259, 0.151))
    # Damp indirect bounce on the posterior row inside the mouth.
    back = g.step(0.013, 0.034, g.ma("ABSOLUTE", g.n("SeparateXYZ", 0, Vector=v)))
    c = g.mix(g.mul(back, 0.69), c, (0.135, 0.105, 0.083))
    return g.done(
        g.n(
            "BsdfPrincipled",
            0,
            Base_Color=c,
            Roughness=g.add(0.21, g.mul(0.25, g.noise(v, 0.0019))),
            IOR=1.55,
            Subsurface_Weight=0.75,
            Subsurface_Radius=(1.0, 0.75, 0.5),
            Subsurface_Scale=0.0011,
            Coat_Weight=g.add(0.3, g.mul(0.7, g.noise(v, 0.0025))),
            Coat_Roughness=g.add(0.06, g.mul(0.16, g.noise(v, 0.003))),
            Coat_IOR=1.34,
            Normal=g.bump(
                g.add(
                    g.mul(
                        g.n(
                            "TexNoise",
                            0,
                            Vector=g.stretch(v, 0.35, 0.35, 1.0),
                            Scale=1 / 0.0005,
                        ),
                        0.012,
                    ),
                    g.mul(g.noise(v, 0.0022), 0.06),
                )
            ),
        )
    )
