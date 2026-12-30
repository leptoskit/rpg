"""Bake the portrait skin from rest coordinates into the two source UV layouts."""

import hashlib
import time
from pathlib import Path

import bases
import bpy
import numpy as np
import studio


def source_indices(mesh):
    indices = np.empty(len(mesh.vertices), np.int32)
    mesh.attributes["source"].data.foreach_get("value", indices)
    return indices


def unwrap(o, offset):
    # Recover corner UVs by point index. Bridging can change polygon order and winding.
    coords = []
    layout = {}
    with (bases.ICT / "generic_neutral_mesh.obj").open() as stream:
        for row in stream:
            if row.startswith("vt "):
                coords.append(tuple(map(float, row.split()[1:3])))
            if row.startswith("f "):
                data = [v.split("/") for v in row.split()[1:]]
                indices = [int(v[0]) - 1 for v in data]
                if max(indices) >= 11248:
                    continue
                layout[tuple(sorted(indices))] = {
                    i: coords[int(v[1]) - 1] for i, v in zip(indices, data)
                }
    with np.load(Path(bases.D) / "mhr_lod1/x/lod1.npz") as z:
        points = z["texcoords"]
        for f, uv in zip(z["faces"] + offset, z["texcoord_faces"]):
            layout[tuple(sorted(f))] = dict(zip(f, points[uv]))
    me = o.data
    ids = source_indices(me)
    atlas = np.zeros((len(me.loops), 2), "f")
    missing = 0
    for poly in me.polygons:
        f = ids[list(poly.vertices)]
        table = layout.get(tuple(sorted(f)))
        if table is not None:
            for corner, i in zip(poly.loop_indices, f):
                u, v = table[i][:2]
                if i >= offset:
                    atlas[corner] = (0.505 + 0.488 * u, 0.045 + 0.95 * v)
                elif u < 1:
                    atlas[corner] = (0.005 + 0.488 * u, 0.311 + 0.684 * v)
                else:
                    atlas[corner] = (0.005 + 0.488 * (u - 1), 0.046 + 0.256 * v)
        elif min(f) < 11248:
            # A dedicated thin strip for each side of the low neck bridge.
            missing += 1
            # Keep the cylinder cut behind the neck and unwrap each triangle
            # locally. A triangle crossing atan2's cut used to span the atlas.
            angles = np.unwrap(
                [
                    np.arctan2(me.vertices[i].co.x, -me.vertices[i].co.y)
                    for i in poly.vertices
                ]
            )
            for corner, i, angle in zip(poly.loop_indices, poly.vertices, angles):
                atlas[corner] = (
                    0.5 + 0.137 * angle,
                    0.012 + 0.022 * (ids[i] >= offset),
                )
        else:
            for corner in poly.loop_indices:
                atlas[corner] = (0.002, 0.002)
    print("UVs", atlas.min(0), atlas.max(0), "bridge", missing, flush=True)
    me.uv_layers.new(name="Atlas").data.foreach_set("uv", atlas.ravel())


# The atlas starts at v=.045. Leave space for padding around the bridge.
# Each oral swatch stores a horizontal visibility ramp on the AO map.
NAIL = (0.013, 0.021)
ORAL = ((0.974, 0.008), (0.974, 0.021), (0.974, 0.034))


def swatches(image, channel, enamel, nail_edge):
    """Fill the two corners of the unused strip below the neck seam."""
    size = image.size[0]
    rgba = np.empty((size, size, 4), dtype="f")
    image.pixels.foreach_get(rgba.ravel())
    for (u, v), color, roughness in zip(
        [NAIL, *ORAL],
        [(0.188, 0.078, 0.052), (0.058, 0.012, 0.009), (0.095, 0.023, 0.017), enamel],
        [0.46, 0.36, 0.28, 0.28],
    ):
        nail = (u, v) == NAIL
        height = 0.015 if nail else 0.006
        x0, x1 = round(size * (u - 0.012)), round(size * (u + 0.012))
        y0, y1 = round(size * (v - height)), round(size * (v + height))
        strip = rgba[y0:y1, x0:x1, :3]
        if channel == "Base Color":
            strip[:] = np.array(color) ** (1 / 2.2)
            if nail:
                strip[round(size * (v + 0.006)) - y0 :] = np.array(nail_edge) ** (
                    1 / 2.2
                )
        elif channel == "Roughness":
            strip[:] = roughness
        elif channel == "Normal":
            strip[:] = (0.5, 0.5, 1.0)
        elif channel == "Occlusion":
            strip[:] = (
                1
                if nail
                else np.clip(
                    ((np.arange(x0, x1) + 0.5) / size - u) / 0.016 + 0.5, 0, 1
                )[None, :, None]
            )
    image.pixels.foreach_set(rgba.ravel())


def maps(o, folder, res, profile, *, projection_file=None):
    bpy.ops.object.select_all(action="DESELECT")
    o.select_set(True)
    bpy.context.view_layer.objects.active = o
    sc = bpy.context.scene
    sc.cycles.samples = 1
    t = o.data.materials[0].node_tree
    image = t.nodes.new("ShaderNodeTexImage")
    bs = next(n for n in t.nodes if n.type == "BSDF_PRINCIPLED")
    out = next(n for n in t.nodes if n.type == "OUTPUT_MATERIAL")
    emission = t.nodes.new("ShaderNodeEmission")
    m = studio.simple("Skin • atlas", (0.117, 0.054, 0.026), 0.57)
    nodes = m.node_tree
    base = nodes.nodes["Principled BSDF"]
    # Share maps between poses and levels. Invalidate them when the sculpt,
    # masks or material sources change.
    stamp = hashlib.sha256()
    root = Path(__file__).parent
    for script in (
        *profile.BAKE_SOURCES,
        "bake",
        "coils",
        "face",
        "hands",
        "materials",
        "model",
        "sculpt",
        "skin",
        "skin_detail",
    ):
        stamp.update((root / (script + ".py")).read_bytes())
    for data in ("PROFILE_FIT", "CREASES"):
        if hasattr(profile, data):
            stamp.update((root / getattr(profile, data)).read_bytes())
    roots = o.data.attributes.get("roots")
    if roots:
        values = np.empty(len(roots.data), np.float32)
        roots.data.foreach_get("value", values)
        stamp.update(values.tobytes())
    if o.data.attributes.get("portrait_front"):
        source = projection_file or folder / "projection" / "skin.npz"
        stamp.update(source.read_bytes())
        stamp.update((root / "skin_from_target.py").read_bytes())
    key = stamp.hexdigest()[:10]
    # At this point the mouth is closed, the body is in its walking bind
    # pose and there are no clothes or hair. Only self-occlusion is wanted.
    occlusion = t.nodes.new("ShaderNodeAmbientOcclusion")
    occlusion.inputs["Distance"].default_value = 0.02
    occlusion.only_local = True
    occlusion.samples = 32
    for channel in ["Base Color", "Roughness", "Normal", "Occlusion"]:
        if channel == "Occlusion":
            res = min(res, 1024)
        path = folder / f"skin_{key}_{channel.replace(' ', '_')}_{res}.png"
        if not path.exists():
            tex = bpy.data.images.new(
                channel, res, res, alpha=False, is_data=channel != "Base Color"
            )
            tex.filepath_raw = str(path)
            tex.file_format = "PNG"
            image.image = tex
            t.nodes.active = image
            if channel == "Normal":
                t.links.new(bs.outputs[0], out.inputs[0])
            else:
                source = (
                    occlusion.outputs["AO"]
                    if channel == "Occlusion"
                    else bs.inputs[channel].links[0].from_socket
                )
                t.links.new(source, emission.inputs[0])
                t.links.new(emission.outputs[0], out.inputs[0])
            start = time.perf_counter()
            bpy.ops.object.bake(
                type="NORMAL" if channel == "Normal" else "EMIT",
                margin=6,
                margin_type="EXTEND",
                use_clear=True,
            )
            swatches(
                tex,
                channel,
                profile.ENAMEL,
                getattr(profile, "NAIL_EDGE", (0.059, 0.025, 0.011)),
            )
            tex.save()
            print(
                "Baked", channel, res, round(time.perf_counter() - start, 2), flush=True
            )
        node = nodes.nodes.new("ShaderNodeTexImage")
        node.image = bpy.data.images.load(str(path))
        if channel != "Base Color":
            node.image.colorspace_settings.name = "Non-Color"
        socket = node.outputs[0]
        if channel == "Normal":
            normal = nodes.nodes.new("ShaderNodeNormalMap")
            nodes.links.new(socket, normal.inputs["Color"])
            socket = normal.outputs[0]
        if channel == "Occlusion":
            # glTF reads R in linear light. Avoid multiplying albedo by
            # occlusion, which would also darken direct light in Cycles.
            group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
            group.interface.new_socket(
                name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat"
            )
            output = nodes.nodes.new("ShaderNodeGroup")
            output.node_tree = group
            nodes.links.new(socket, output.inputs["Occlusion"])
        else:
            nodes.links.new(socket, base.inputs[channel])
    t.nodes.remove(occlusion)
    t.links.new(bs.outputs[0], out.inputs[0])
    t.nodes.remove(emission)
    t.nodes.remove(image)
    return m
