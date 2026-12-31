"""ICT displacement fields shared by the portrait and the runtime mesh."""

import bases
import face
import numpy as np
from mathutils import Matrix
from model import mesh, swap
from sculpt import smooth


def paired(**amounts):
    for name in amounts:
        for side in "LR":
            key = f"{name}_{side}"
            if not (bases.ICT / f"{key}.obj").is_file():
                raise ValueError(
                    f"Unknown paired ICT shape {key}. Check the name or supply {name} as a single weight."
                )
    return {
        f"{name}_{side}": weight
        for name, value in amounts.items()
        for side, weight in zip(
            "LR", value if isinstance(value, tuple) else (value, value)
        )
    }


SMILE = paired(
    mouthSmile=(0.91, 0.81),
    cheekSquint=(0.63, 0.54),
    eyeSquint=0.48,
    eyeBlink=(0.13, 0.16),
    mouthUpperUp=(0.25, 0.22),
    mouthLowerDown=0.1,
)
POSES = {
    "neutral": {},
    "smile": {
        **SMILE,
        "jawOpen": 0.054,
        **paired(
            mouthSmile=(0.76, 0.71),
            mouthUpperUp=(0.20, 0.18),
            eyeLookDown=0.08,
            eyeBlink=0.02,
            eyeSquint=0.12,
            eyeWide=0.20,
            cheekSquint=(0.49, 0.45),
            cheekRaiser=0.20,
        ),
    },
    "laugh": {
        **SMILE,
        "jawOpen": 0.42,
        **paired(
            mouthUpperUp=(0.47, 0.43),
            mouthLowerDown=0.33,
            cheekRaiser=0.24,
            eyeSquint=0.19,
            eyeBlink=0.015,
            eyeWide=0.085,
            cheekSquint=0.46,
        ),
    },
    "surprise": {
        "jawOpen": 0.078,
        "mouthFunnel": 0.045,
        **paired(eyeWide=0.31, browInnerUp=0.86, browOuterUp=0.69),
    },
    "anger": {
        **paired(
            browDown=(0.96, 0.9),
            eyeSquint=0.22,
            eyeWide=0.27,
            noseSneer=(0.35, 0.29),
            mouthPress=0.89,
            mouthFrown=0.16,
        )
    },
    "grief": {
        "mouthShrugLower": 0.31,
        **paired(
            browInnerUp=(1.0, 0.97),
            browDown=0.045,
            eyeBlink=0.055,
            eyeWide=0.10,
            cheekRaiser=0.135,
            mouthFrown=(0.57, 0.66),
        ),
    },
}


def smile_relief(H, side):
    """Compensate volume lost as the mouth stretches. Return metres in rest space."""
    L = H[face.L]
    seam = L[[62, 66]].mean(0)
    width = abs(L[54, 0] - L[48, 0]) * 0.5
    x, y, z = ((H[:11248] - seam) / width).T
    u = abs(x)
    half = smooth(-0.22, 0.22, side * x)
    gate = half * smooth(0.76, 0.23, y) * smooth(1.10, 0.45, u)
    # Preserve the upper roll, two peaks and a soft central tubercle.
    upper = np.exp(-(((z - 0.21 + 0.15 * u * u) / 0.17) ** 2))
    lower = np.exp(-(((z + 0.23 - 0.11 * u * u) / 0.22) ** 2))
    delta = np.zeros_like(H[:11248])
    delta[:, 1] -= gate * (0.125 * upper + 0.084 * lower)
    delta[:, 2] += gate * (
        0.064 * upper
        - 0.054 * lower
        - 0.074 * np.exp(-((u / 0.22) ** 2) - (z / 0.128) ** 2)
    )
    inner = np.exp(-((z / 0.093) ** 2)) * smooth(0.39, 0.10, y)
    delta[:, 1] += gate * inner * 0.055
    delta[:, 2] += gate * (0.055 * inner + 0.024 * upper - 0.028 * upper * u)
    # Recess the commissure so the cheeks wrap around its ends.
    corner = half * np.exp(
        -(((u - 0.99) / 0.195) ** 2) - (z / 0.235) ** 2 - ((y - 0.39) / 0.40) ** 2
    )
    delta[:, 0] -= side * corner * 0.083
    delta[:, 1] += corner * 0.112
    delta[:, 2] += corner * 0.035
    x, y, z = ((H[:11248] - L[33]) / width).T
    ridge = side * x - (0.89 - 0.56 * z - 0.18 * z * z)
    gate = smooth(0.44, -0.06, z) * smooth(-1.26, -0.70, z) * smooth(1.56, 0.48, y)
    delta[:, 1] += gate * (
        0.061 * np.exp(-((ridge / 0.17) ** 2))
        - 0.105 * np.exp(-(((ridge - 0.38) / 0.39) ** 2))
    )
    delta[:, 2] += gate * 0.051 * np.exp(-(((ridge - 0.42) / 0.54) ** 2))
    a, b, c = ((H[:11248] - L[45 if side > 0 else 36]) / width).T
    crow = np.exp(-(((side * a - 0.26) / 0.23) ** 2) - (b / 0.55) ** 2)
    for slope in (-0.38, 0.08, 0.46):
        delta[:, 1] += 0.016 * crow * np.exp(-(((c - slope * side * a) / 0.035) ** 2))
    return width * delta


def displacement(name, H, R, rest, *, profile=None):
    v = swap(face.delta(name) @ R.T) / 1000
    key = name.split("_")[0]
    if key in rest:
        # An uneven face has already spent a little more of one side's travel.
        v *= 1 - rest[key] - getattr(profile, "UNEVEN", {}).get(name, 0)
    if key == "eyeBlink" and hasattr(profile, "blink_travel"):
        sign = 1 if name.endswith("_L") else -1
        v[:11248, 2] *= profile.blink_travel(sign * H[:11248, 0])
    if key in ("eyeWide", "mouthSmile", "jawOpen", "browInnerUp"):
        counter = {
            "eyeWide": "eyeBlink",
            "mouthSmile": "mouthPress",
            "jawOpen": "mouthPress",
            "browInnerUp": "browDown",
        }[key]
        for side in "LR" if key == "jawOpen" else name[-1]:
            v -= (
                swap(face.delta(counter + "_" + side) @ R.T)
                / 1000
                * rest[counter]
                * (0.42 if counter == "mouthPress" else 1)
            )
    if key in ("browDown", "browInnerUp"):
        # Draw a short crease on either side of the glabella on compression.
        # Lift only the medial brow on a worried face. Use eye spacing for scale.
        landmarks = H[face.L]
        span = np.linalg.norm(landmarks[42] - landmarks[39])
        side = 1 if name.endswith("_L") else -1
        x, y, z = ((H[:11248] - landmarks[27]) / span).T
        u = side * x
        inner = np.exp(
            -(((u - 0.41) / 0.38) ** 2) - ((z - 0.48) / 0.43) ** 2 - (y / 0.64) ** 2
        )
        if key == "browDown":
            v[:11248, 0] -= side * 0.062 * span * inner
            v[:11248, 2] -= 0.035 * span * inner
            fold = np.exp(
                -(((u - 0.083 - 0.061 * z) / 0.061) ** 2)
                - ((z - 0.54) / 0.46) ** 2
                - (y / 0.48) ** 2
            )
            v[:11248, 1] += 0.035 * span * fold
        else:
            v[:11248, 2] += 0.109 * span * inner
    if key == "mouthSmile":
        side = 1 if name.endswith("_L") else -1
        v[:11248] += smile_relief(H, side)
    if key == "jawOpen":
        # One degree of roll in the open laugh, tapering out with jaw influence.
        x, y, z = (H[:11248] - H[face.L[66]]).T
        lower = (
            smooth(0.006, 0.018, -v[:11248, 2])
            * np.exp(-((x / 0.019) ** 4) - (z / 0.013) ** 2)
            * smooth(0.013, 0.005, y)
        )
        v[:11248, 2] -= 0.006 * lower
        v[:, 2] += np.radians(2.4) * H[:, 0] * smooth(0.003, 0.028, -v[:, 2])
    return v


def pose(o, H, R, rest, name, weight_scale=1, *, profile=None):
    o["laugh"] = float(weight_scale) if name == "laugh" else 0.0
    if name == "laugh" and hasattr(profile, "laugh"):
        delta = profile.laugh(H)
    else:
        delta = sum(
            (
                weight * displacement(key, H, R, rest, profile=profile)
                for key, weight in POSES[name].items()
            ),
            np.zeros_like(H),
        )
    delta *= weight_scale
    source = np.empty(len(o.data.vertices), np.int32)
    o.data.attributes["source"].data.foreach_get("value", source)
    p = np.array([v.co for v in o.data.vertices])
    mask = source < 14062
    p[mask] += delta[source[mask]]
    o.data.vertices.foreach_set("co", p.astype("f").ravel())
    o.data.update()
    H = H + delta
    return H, H[face.L]


def mouth(H, faces, profile, clay=None):
    parts = []
    # The first five contiguous ICT oral UV islands are the gum arches.
    # End on their seam, before the throat, tongue and floor of the mouth.
    gums = ("Gums and tongue", 14062, 17039, 14034, 17006)
    if not getattr(profile, "TONGUE", True):
        gums = ("Gums", 14062, 15823, 14034, 15750)
    for name, start, end, a, b in [
        gums,
        ("Teeth", 17039, 21451, 17006, 21496),
    ]:
        if name == "Teeth" and hasattr(profile, "TEETH"):
            if not clay:
                parts[0].data.materials.append(profile.TEETH.tissue())
            return [*parts, profile.TEETH.mesh(H, faces, clay)]
        o = mesh(
            name, H[start:end], [[i - start for i in f] for f in faces[a:b]], clay, 2
        )
        o["start"] = start
        o.data.attributes.new("rest", "FLOAT_VECTOR", "POINT").data.foreach_set(
            "vector", H[start:end].astype("f").ravel()
        )
        parts.append(o)
    teeth = parts[-1].data
    p = np.array([v.co for v in teeth.vertices])
    lab = np.arange(len(p))
    i, j = np.array([e.vertices[:] for e in teeth.edges]).T
    while True:
        before = lab.copy()
        np.minimum.at(lab, i, lab[j])
        np.minimum.at(lab, j, lab[i])
        if np.array_equal(before, lab):
            break
    ids = np.unique(lab)
    print("separate dental islands", len(ids))
    rng = np.random.default_rng(4)
    tint = np.zeros(len(p), "f")
    edge = tint.copy()
    for k in ids:
        sel = lab == k
        tooth = p[sel]
        centre = tooth.mean(0)
        z = (tooth[:, 2] - tooth[:, 2].min()) / np.ptp(tooth[:, 2])
        edge[sel] = 1 - z if centre[2] > np.median(p[:, 2]) else z
        tint[sel] = rng.uniform()
        rotation = Matrix.Rotation(rng.normal(0, 0.022), 3, "Z") @ Matrix.Rotation(
            rng.normal(0, 0.019), 3, "Y"
        )
        if 0.007 < centre[0] < 0.014 and centre[2] > np.median(p[:, 2]):
            rotation = Matrix.Rotation(0.069, 3, "Z") @ rotation
        p[sel] = (
            (tooth - centre) * [profile.TOOTH_WIDTH, 1, 1] @ np.array(rotation).T
            + centre
            + rng.normal(0, 0.00017, 3)
        )
    teeth.vertices.foreach_set("co", p.astype("f").ravel())
    for name, data in [("tint", tint), ("tip", edge)]:
        teeth.attributes.new(name, "FLOAT", "POINT").data.foreach_set("value", data)
    if not clay:
        import materials

        parts[0].data.materials.append(materials.gums())
        teeth.materials.append(materials.teeth())
    return parts
