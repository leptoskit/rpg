"""Register a character's invented turnaround to the neutral mesh and remove studio light."""

import argparse
import importlib
import os
import sys
from pathlib import Path

import numpy as np

VIEWS = ("front", "three", "side")


def coordinates(sc, points, eye, view, crop):
    """Use the lens shift, perspective and axes of studio.shoot. Pixels start at top left."""
    axes = np.array(sc[view + "_axes"])
    scale, cx, cy = sc[view + "_camera"]
    x, y = crop[:2]
    v = (points - eye) @ axes
    return v[:, :2] * [scale * 1000, -scale * 1000] / (1 - v[:, 2:] / 1.32) + [
        cx - x,
        cy - y,
    ]


def prepare(profile, folder):
    import bpy
    import face
    import model
    import studio

    sc = studio.new(4)
    skin = studio.simple("Registration", (0.119, 0.052, 0.024), 0.61)
    o, H, L, f, R, *_, cameras, _rest = model.build(profile, skin)
    eye = L[36:48].mean(0)
    studio.portrait_cameras(sc, cameras, R, getattr(profile, "CAMERAS", {}))
    sc["fixation"] = (
        eye
        + np.array(sc["front_axes"])[:, 2] * 1.32
        + getattr(profile, "FIXATION_OFFSET", 0)
    ).tolist()
    sc.render.film_transparent = True
    sc.render.image_settings.file_format = "OPEN_EXR"
    sc.render.image_settings.color_mode = "RGBA"
    matte = bpy.data.materials.new("Unit diffuse")
    matte.use_nodes = True
    tree = matte.node_tree
    diffuse = tree.nodes.new("ShaderNodeBsdfDiffuse")
    diffuse.inputs["Color"].default_value = (1, 1, 1, 1)
    tree.links.new(diffuse.outputs[0], tree.nodes["Material Output"].inputs[0])
    o.data.materials[0] = matte
    surface = np.array([v.co for v in o.data.vertices])
    normals = np.array([v.normal for v in o.data.vertices])
    source = np.empty(len(surface), np.int32)
    o.data.attributes["source"].data.foreach_get("value", source)
    from mathutils.bvhtree import BVHTree

    # Reject the far side of the nose, helix and jaw even if an individual
    # triangle faces the camera. This is the source cage before subdivision.
    tree = BVHTree.FromPolygons(
        surface.tolist(), [list(f.vertices) for f in o.data.polygons]
    )
    if o.modifiers:
        o.modifiers[0].render_levels = 1
    for view, measured in zip(VIEWS, (profile.FRONT, profile.THREE, profile.PROFILE)):
        crop = profile.VIEWS[view][:4]
        studio.shoot(
            profile, sc, eye, view, crop[2], folder / f"cycles_{view}_matte.exr"
        )
        uv = coordinates(sc, surface, eye, view, crop)
        axis = np.array(sc[view + "_axes"])[:, 2]
        look = eye + axis * 1.32 - surface
        cosine = (normals * look).sum(1) / np.linalg.norm(look, axis=1)
        for i in np.flatnonzero((cosine > 0.05) & (surface[:, 2] > L[8, 2] - 0.05)):
            direction = look[i] / np.linalg.norm(look[i])
            if (
                tree.ray_cast(surface[i] + direction * 0.0001, direction, 1.32)[0]
                is not None
            ):
                cosine[i] = 0
        marks = coordinates(sc, H[face.L + profile.EXTRA], eye, view, crop)
        np.savez(
            folder / f"{view}_mesh.npz",
            source=source,
            xy=uv,
            cosine=cosine,
            crop=crop,
            landmarks=marks[list(measured)],
            observed=np.array(list(measured.values())) - crop[:2],
        )
    import expression
    import eyes

    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    o.data.materials[0] = skin
    eyes.portrait(sc, H, L, f, o, profile)
    expression.mouth(H, f, profile)
    for view in VIEWS:
        studio.shoot(
            profile,
            sc,
            eye,
            view,
            profile.VIEWS[view][2],
            folder / f"cycles_{view}_guide.png",
        )


def register(folder, target, model, width=0):
    """Compute the inverse pixel correspondence with the pinned offline matcher."""
    import face_match
    from PIL import Image
    from scipy.interpolate import LinearNDInterpolator

    image = Image.open(target)
    for view in VIEWS:
        with np.load(folder / f"{view}_mesh.npz") as geometry:
            x, y, w, h = geometry["crop"]
            guide = geometry["landmarks"]
            goal = geometry["observed"]
            if view != "side":
                actual = Image.open(folder / f"cycles_{view}_guide.png")
                ref = image.crop((x, y, x + w, y + h))
                size = (width, round(width * h / w)) if width else (w, h)
                b, a, _ = face_match.detect(
                    model,
                    [im.resize(size, Image.Resampling.LANCZOS) for im in (ref, actual)],
                )
                b *= np.array([w, h]) / size
                a *= np.array([w, h]) / size
                # Use the measured ears and temples beyond the detector's oval.
                peripheral = guide[:, 0] < a[:, 0].min() - 3
                peripheral |= guide[:, 0] > a[:, 0].max() + 3
                guide = np.vstack((a, guide[peripheral]))
                goal = np.vstack((b, goal[peripheral]))
                print(
                    view,
                    "478 paired points, median offset",
                    round(float(np.median(np.linalg.norm(b - a, axis=1))), 2),
                )
            else:
                # A true profile is outside the detector's pose range. Use
                # the visible landmarks already measured for the profile fit.
                print(view, len(goal), "paired profile controls")
            corners = np.array([[0, 0], [w, 0], [0, h], [w, h]])
            transform = LinearNDInterpolator(
                np.vstack((guide, corners)), np.vstack((goal, corners))
            )
            cols, rows = np.meshgrid(np.arange(w), np.arange(h))
            uv = transform(cols, rows)
            if not np.isfinite(uv).all():
                raise ValueError("Unregistered turnaround pixels")
            np.savez_compressed(
                folder / f"{view}_warp.npz", xy=uv.astype("f"), guide=guide, goal=goal
            )


def blur(data, r):
    """Three separable box passes approximate a Gaussian without an add-on."""
    result = data.astype(float)
    for _ in range(3):
        for axis in (0, 1):
            a = np.moveaxis(result, axis, 0)
            pad = [(r + 1, r)] + [(0, 0)] * (a.ndim - 1)
            c = np.pad(a, pad, mode="edge").cumsum(0)
            result = np.moveaxis(
                (c[2 * r + 1 :] - c[: -2 * r - 1]) / (2 * r + 1), 0, axis
            )
    return result


def pixels(path):
    """Read scene-linear colour, top row first."""
    import bpy

    image = bpy.data.images.load(str(path), check_existing=False)
    w, h = image.size
    data = np.empty((h, w, 4), np.float32)
    image.pixels.foreach_get(data.ravel())
    bpy.data.images.remove(image)
    return data[::-1].copy()


def sample(data, xy):
    h, w = data.shape[:2]
    u, v = np.clip(xy, [0, 0], [w - 1, h - 1]).transpose(2, 0, 1)
    x = np.clip(u.astype(int), 0, w - 2)
    y = np.clip(v.astype(int), 0, h - 2)
    dx = (u - x)[:, :, None]
    dy = (v - y)[:, :, None]
    return ((1 - dx) * data[y, x] + dx * data[y, x + 1]) * (1 - dy) + (
        (1 - dx) * data[y + 1, x] + dx * data[y + 1, x + 1]
    ) * dy


def unlight(ref, white):
    """Remove broad illumination and reject glare, occlusions and near-black hair."""
    from sculpt import smooth

    luma = ref @ [0.2126, 0.7152, 0.0722]
    skin = (
        smooth(0.026, 0.085, luma)
        * smooth(0.70, 0.42, luma)
        * smooth(0.015, 0.083, ref[:, :, 0] - ref[:, :, 2])
    )
    skin *= smooth(0.58, 0.97, white[:, :, 3])

    # Normalised convolution keeps the background and rejected features
    # out of the low frequencies on either side of the silhouette.
    def low(colour, r):
        return blur(colour * skin[:, :, None], r) / np.maximum(
            blur(skin, r)[:, :, None], 0.002
        )

    base = low(ref, 6)
    lighting = low(white[:, :, :3], 6)
    pigment = base / np.maximum(lighting, 0.08)
    broad = low(pigment, 23)
    ratio = pigment / np.maximum(broad, 0.008)
    # Keep local hue, suppress broad light gradients left by the area-light fit.
    ratio = np.clip(ratio, 0.62, 1.42)
    log = np.log(np.maximum(luma, 0.018))
    sharp = log - blur(log, 1)
    grain = log - blur(log, 4)
    valid = skin * smooth(0.53, 0.25, abs(grain))
    ratio *= np.exp(np.clip(0.62 * grain, -0.18, 0.14))[:, :, None]
    relief = np.clip(1.24 * sharp + 0.28 * grain, -0.24, 0.24)
    colour = 1 + (ratio - 1) * valid[:, :, None]
    return np.dstack((colour, 0.5 + relief * valid)).astype("f")


def process(folder, target, profile):
    from sculpt import smooth

    image = pixels(target)
    weights = []
    fields = {}
    for view in VIEWS:
        with np.load(folder / f"{view}_mesh.npz") as mesh:
            x, y, w, h = mesh["crop"]
            matte = pixels(folder / f"cycles_{view}_matte.exr")
            with np.load(folder / f"{view}_warp.npz") as warp:
                ref = image[y : y + h, x : x + w, :3]
                if hasattr(profile, "closeup"):
                    result = profile.closeup(target.parent, view, warp["xy"], matte)
                else:
                    result = unlight(sample(ref, warp["xy"]), matte)
            fields[view + "_map"] = result[::-1]
            if "source" in fields and not np.array_equal(
                fields["source"], mesh["source"]
            ):
                raise ValueError("Mesh changed between views")
            fields["source"] = mesh["source"]
            uv = (mesh["xy"] + 0.5) / [w, h]
            uv[:, 1] = 1 - uv[:, 1]
            fields[view + "_uv"] = uv.astype("f")
            edge = np.min(np.minimum(uv, 1 - uv), axis=1)
            weights.append(
                smooth(0.002, 0.04, edge) * np.maximum(mesh["cosine"], 0) ** 5
            )
    w = np.stack(weights, axis=1)
    if hasattr(profile, "coverage"):
        w = profile.coverage(w)
        fields["masked_closeups"] = True
    else:
        w = w / np.maximum(w.sum(1, keepdims=True), 0.23)
    fields["weights"] = w.astype("f")
    print("Projected points by view", (w > 0.1).sum(0), flush=True)
    np.savez_compressed(folder / "skin.npz", **fields)


def bind(mesh, L, folder):
    """Bind by stable source vertex. New or unseen skin keeps its procedural colour."""
    import bpy
    from sculpt import smooth
    from skin import seg

    n = len(mesh.vertices)
    source = np.empty(n, np.int32)
    mesh.attributes["source"].data.foreach_get("value", source)
    p = np.empty((n, 3), np.float32)
    mesh.attributes["rest"].data.foreach_get("vector", p.ravel())

    def mask(key):
        values = np.empty(n, np.float32)
        mesh.attributes[key].data.foreach_get("value", values)
        return values

    use = mask("face") * (1 - mask("scalp")) * (1 - mask("beard")) * (1 - mask("lip"))
    # A close-up includes its own per-texel guard around overhanging
    # lashes and hair. A second, wider vertex mask leaves a smooth halo.
    images = []
    with np.load(folder / "skin.npz") as data:
        if "masked_closeups" not in data:
            for edge, radius in [
                (L[17:22] + [0, 0, 0.002], 0.016),
                (L[22:27] + [0, 0, 0.002], 0.016),
                (L[36:42], 0.009),
                (L[42:48], 0.009),
                (L[48:60], 0.006),
                (L[31:36], 0.004),
            ]:
                use *= smooth(0.46 * radius, radius, seg(p, edge))
        ids = data["source"]
        order = np.argsort(ids)
        ix = order[np.minimum(np.searchsorted(ids[order], source), len(ids) - 1)]
        use *= ids[ix] == source
        for i, view in enumerate(VIEWS):
            uv = np.column_stack((data[view + "_uv"][ix], use * data["weights"][ix, i]))
            name = "portrait_" + view
            a = mesh.attributes.new(name, "FLOAT_VECTOR", "POINT")
            a.data.foreach_set("vector", uv.astype("f").ravel())
            pixels = data[view + "_map"]
            h, w = pixels.shape[:2]
            tile = bpy.data.images.new(
                name, w, h, alpha=True, float_buffer=True, is_data=True
            )
            tile.alpha_mode = "CHANNEL_PACKED"
            tile.pixels.foreach_set(pixels.ravel())
            images.append((name, tile))
    return images


def apply(g, images, colour, height, roughness, profile=None):
    base = colour
    for name, image in images:
        uv = g.at(name, 1)
        weight = g.n("SeparateXYZ", 2, Vector=uv)
        if name == "portrait_front" and hasattr(profile, "front_weight"):
            weight = profile.front_weight(g, weight)
        tex = g.n("TexImage", 0, {"image": image, "extension": "EXTEND"}, Vector=uv)
        delta = g.n("VectorMath", 0, {"operation": "SUBTRACT"}, _0=tex, _1=(1, 1, 1))
        change = g.n("VectorMath", 0, {"operation": "MULTIPLY"}, _0=base, _1=delta)
        change = g.n("VectorMath", 0, {"operation": "SCALE"}, _0=change, Scale=weight)
        colour = g.n("VectorMath", 0, {"operation": "ADD"}, _0=colour, _1=change)
        grain = g.mul(g.add(tex.node.outputs["Alpha"], -0.5), weight)
        height = g.add(height, g.mul(grain, 0.60))
        roughness = g.add(
            roughness, g.mul(grain, getattr(profile, "GRAIN_ROUGHNESS", -0.91))
        )
    return colour, height, roughness


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("art", type=Path)
    parser.add_argument("--person", default="dad")
    parser.add_argument("--reuse-guides", action="store_true")
    parser.add_argument("--matcher", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    art = args.art.resolve()
    os.environ["PEOPLE_SOURCES"] = str(art / "people-study/downloads")
    profile = importlib.import_module(args.person)
    folder = art / (profile.NAME + "-real") / "projection"
    folder.mkdir(exist_ok=True, parents=True)
    if not args.reuse_guides:
        prepare(profile, folder)
    matcher = args.matcher or art / "boy-real" / "face_match"
    target = art / "targets" / profile.TURNAROUND
    import subprocess

    subprocess.run(
        [
            str(matcher / ".venv/bin/python"),
            __file__,
            "--register",
            str(folder),
            str(target),
            str(matcher / "face_landmarker.task"),
            str(getattr(profile, "MATCH_WIDTH", 0)),
        ],
        check=True,
        timeout=90,
    )
    process(folder, target, profile)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--register"]:
        register(*map(Path, sys.argv[2:5]), int(sys.argv[5]))
    else:
        main()
