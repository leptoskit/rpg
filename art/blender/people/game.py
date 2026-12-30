"""Portable character construction and checks against the serialized GLB."""

import hashlib
import json
import struct
from pathlib import Path
from tempfile import TemporaryDirectory

import bake
import bases
import bmesh
import bpy
import clip_proof
import cloth_normals
import expression
import face
import model
import numpy as np
import occlusion
import rig
import skin
import studio
import vertex_cache
from mathutils.kdtree import KDTree
from sculpt import smooth
from strands import norm

BUDGETS = (80000, 25000, 8000, 2500)
CORNEA_IOR = 1.376
TEAR_ROUGHNESS = 0.04


def triangle_limit(profile, level):
    return BUDGETS[level] if level else getattr(profile, "L0_BUDGET", BUDGETS[0])


def triangles(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def reduce(o, count, protected=()):
    before = triangles(o)
    if count >= before:
        return
    o.modifiers.clear()
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Budget", "DECIMATE")
    mod.ratio = count / before
    protected = set(protected)
    if o.name == "Skin":
        # A collapsed atlas boundary interpolates across empty texels.
        # Preserve the bridge when shrinking the head.
        ids = bake.source_indices(o.data)
        for poly in o.data.polygons:
            if len({ids[i] < 14062 for i in poly.vertices}) > 1:
                protected.update(poly.vertices)
    if protected:
        group = o.vertex_groups.new(name="Preserve borders and folds")
        group.add(sorted(protected), 1.0, "REPLACE")
        mod.vertex_group = group.name
        mod.invert_vertex_group = True
        mod.vertex_group_factor = 10
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if protected:
        o.vertex_groups.remove(o.vertex_groups["Preserve borders and folds"])


def index(points):
    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    return tree


def longest(points, faces):
    triangles = points[faces]
    return np.linalg.norm(triangles - np.roll(triangles, 1, axis=1), axis=2).max(axis=1)


def triangle_lengths(mesh, points, *, both_diagonals=False):
    mesh.calc_loop_triangles()
    faces = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices", faces.ravel())
    if both_diagonals:
        # The collapse modifier may choose the opposite diagonal of a quad.
        # Test both ways of opening the same fold before reducing the mesh.
        quads = np.array(
            [q.vertices[:] for q in mesh.polygons if len(q.vertices) == 4],
            dtype=np.int32,
        )
        if quads.size:
            faces = np.vstack(
                (
                    faces,
                    quads[:, [0, 1, 2]],
                    quads[:, [0, 2, 3]],
                    quads[:, [0, 1, 3]],
                    quads[:, [1, 2, 3]],
                )
            )
    return faces, longest(points, faces)


def check_motion(name, points, faces, rest, motion, folds):
    """A compressed mouth corner may only stretch as far as its source fold."""
    posed = longest(points + motion, faces)
    for i in np.flatnonzero(posed > 4 * rest + 1e-7):
        centre = points[faces[i]].mean(axis=0)
        limit = 4
        if folds:
            # The source and reduced triangles can meet at a corner.
            # Search at most one edge length on each side of that corner.
            tree, growth = folds
            for _, j, _ in tree.find_range(centre, 2 * rest[i]):
                limit = max(limit, growth[j])
        if posed[i] > rest[i] * limit + 1e-6:
            raise ValueError(
                f"{name} stretches triangle {faces[i].tolist()} "
                f"from {rest[i] * 1000:.2f} to {posed[i] * 1000:.2f} mm "
                f"(source limit {limit:.2f}x at {centre})"
            )


def reduce_shapes(o, count, deltas, source, *, neck=False, preserve=None):
    """Carry motion along collapsed edges. Closed lips touch across different jaws."""
    if not deltas:
        reduce(o, count)
        return {}
    rest = np.array([v.co[:] for v in o.data.vertices])
    moving = source >= 0
    if neck:
        # Ease the jaw motion to zero before the stationary body seam.
        bottom = rest[moving, 2].min()
        moving = moving * smooth(bottom, bottom + 0.034, rest[:, 2])
    faces, lengths = triangle_lengths(o.data, rest, both_diagonals=True)
    protected = np.zeros(len(rest), dtype=bool) if preserve is None else preserve
    folds = {}
    for name, delta in deltas.items():
        displacement = (delta[source] * moving[:, None]).astype("f")
        displacement[np.linalg.norm(displacement, axis=1) < 0.00006] = 0
        attr = o.data.attributes.new("motion_" + name, "FLOAT_VECTOR", "POINT")
        attr.data.foreach_set("vector", displacement.ravel())
        if name.startswith(("jaw", "mouth", "tongue")):
            growth = longest(rest + displacement, faces) / np.maximum(lengths, 1e-7)
            stretched = growth > 4
            folds[name] = None
            if stretched.any():
                patch = faces[stretched]
                # Preserve the transition into this fold, including the
                # adjacent ring, so reduction cannot shorten its rest edges.
                protected[faces[growth > 2]] = True
                folds[name] = index(rest[patch].mean(axis=1)), growth[stretched]
    ring = faces[protected[faces].any(axis=1)]
    reduce(o, count, ring.ravel().tolist())
    base = np.array([v.co[:] for v in o.data.vertices])
    faces, lengths = triangle_lengths(o.data, base)
    motions = {}
    for name in deltas:
        attr = o.data.attributes["motion_" + name]
        d = np.empty((len(base), 3), dtype="f")
        attr.data.foreach_get("vector", d.ravel())
        o.data.attributes.remove(attr)
        d[np.linalg.norm(d, axis=1) < 0.00006] = 0
        if name in folds:
            check_motion(f"{o.name} {name}", base, faces, lengths, d, folds[name])
        motions[name] = d
    return motions


def keys(o, deltas, source=slice(None)):
    base = np.array([v.co for v in o.data.vertices])
    o.shape_key_add(name="Basis")
    for name, delta in deltas.items():
        # Eye bones steer the globes. Only the lids follow the gaze.
        if o.data.name != "Face" and name.startswith("eyeLook"):
            continue
        if o.data.name in {"Gums and tongue", "Teeth"} and name.startswith("eye"):
            continue
        displacement = delta[source]
        displacement[np.linalg.norm(displacement, axis=1) < 0.00006] = 0
        if not np.any(displacement):
            continue
        coords = base + displacement
        block = o.shape_key_add(name=name, from_mix=False)
        block.value = 0.0
        block.data.foreach_set("co", coords.astype("f").ravel())


def split_face(o, ids):
    """Leave all moving points on the head. Match both normals at the neck ring."""
    normals = np.array([v.normal for v in o.data.vertices])
    body = o.copy()
    body.data = o.data.copy()
    bpy.context.collection.objects.link(body)
    body.name = body.data.name = "Body"
    o.data.name = "Face"
    for part in (o, body):
        bm = bmesh.new()
        bm.from_mesh(part.data)
        before = bm.verts.layers.int.new("before")
        for v in bm.verts:
            v[before] = v.index
        discard = [
            f
            for f in bm.faces
            if any(ids[v.index] < 14062 for v in f.verts) == (part == body)
        ]
        bmesh.ops.delete(bm, geom=discard, context="FACES")
        bm.to_mesh(part.data)
        bm.free()
        row = np.array([p.value for p in part.data.attributes["before"].data])
        part.data.attributes.remove(part.data.attributes["before"])
        part.data.normals_split_custom_set_from_vertices(normals[row].tolist())
        if part == o:
            source = row
    return body, source


def let_through(doc, sheets):
    """Light passes through some materials, which Blender's exporter leaves out."""
    name = "KHR_materials_diffuse_transmission"
    for material in doc["materials"]:
        if material.get("name") in sheets:
            share, colour = sheets[material["name"]]
            picture = material["pbrMetallicRoughness"]["baseColorTexture"]
            material.setdefault("extensions", {})[name] = {
                "diffuseTransmissionFactor": share,
                "diffuseTransmissionColorFactor": list(colour),
                "diffuseTransmissionColorTexture": picture.copy(),
            }
            doc["extensionsUsed"] = sorted({*doc.get("extensionsUsed", []), name})


def split_groom(groom, H, delta):
    """Keep the crown rigid and give each facial fibre one moving root."""
    roots = np.empty((len(groom.data.vertices), 3), dtype="f")
    groom.data.attributes["HairRoot"].data.foreach_get("vector", roots.ravel())
    moving = np.any(roots != 0, axis=1)
    # Store the *split* normals, not the geometric vertex normals. The
    # latter point out of the cards instead of out of the skin below.
    normals = np.empty((len(groom.data.loops), 3), dtype="f")
    groom.data.corner_normals.foreach_get("vector", normals.ravel())
    facial = groom.copy()
    facial.data = groom.data.copy()
    bpy.context.collection.objects.link(facial)
    facial.name = facial.data.name = "Whiskers"
    for item in (facial, groom):
        original = item.data.attributes.new("Original loop", "INT", "CORNER")
        original.data.foreach_set("value", np.arange(len(normals), dtype=np.int32))
        bm = bmesh.new()
        bm.from_mesh(item.data)
        discard = [v for v in bm.verts if moving[v.index] == (item == groom)]
        bmesh.ops.delete(bm, geom=discard, context="VERTS")
        bm.to_mesh(item.data)
        bm.free()
        attr = item.data.attributes["Original loop"]
        ids = np.empty(len(attr.data), dtype=np.int32)
        attr.data.foreach_get("value", ids)
        item.data.attributes.remove(attr)
        # Re-encode from the original directions. Feeding the compressed
        # loop normals back into Blender loses precision on narrow cards.
        direction = item.data.attributes["FibreNormal"]
        item.data.normals_split_custom_set_from_vertices(
            [v.vector[:] for v in direction.data]
        )
        item.data.attributes.remove(direction)
        check = np.empty((len(ids), 3), dtype="f")
        item.data.corner_normals.foreach_get("vector", check.ravel())
        error = np.max(np.linalg.norm(check - normals[ids], axis=1))
        print(item.name, "maximum fibre normal change", error)
        if error > 0.001:
            raise ValueError("Lost the groom's split normals")
    tree = index(H[:11248])
    source = np.array(
        [tree.find(v.vector)[1] for v in facial.data.attributes["HairRoot"].data]
    )
    keys(facial, delta, source)
    return facial


SCLERA_WHITE = (0.165, 0.115, 0.075)


def iris_texture(white=SCLERA_WHITE, stroma=(0.155, 0.094, 0.047)):
    """Radial stroma, dark limbus and pupil on a single shared disc."""
    y, x = (np.mgrid[:512, :512] + 0.5) / 256 - 1
    r = np.hypot(x, y)
    theta = np.arctan2(y, x)
    rng = np.random.default_rng(967)
    fibres = np.zeros_like(r)
    for frequency in (61, 109, 241, 367, 531):
        noise = rng.normal(size=frequency)
        angle = (
            theta
            + 0.009 * np.sin(11 * r + np.cos(35 * theta))
            + 0.003 * np.sin(71 * theta + 4 * r)
        )
        k = angle * frequency / (2 * np.pi)
        fibres += np.interp(k, np.arange(frequency), noise, period=frequency)
    band = 0.12 * np.sin(27 * r + 0.32 * fibres)
    brightness = np.clip(0.80 + 0.15 * fibres + band, 0.42, 1.48)
    colour = brightness[:, :, None] * stroma
    colour *= 1 - 0.59 * smooth(0.75, 0.88, r[:, :, None])
    pupil = smooth(0.323, 0.34, r[:, :, None])
    colour = colour * pupil + (1 - pupil) * [0.012, 0.008, 0.005]
    # The eye white has its own UV island in a corner of the same texture.
    colour[r > 1] = np.array(white) ** (1 / 2.2)
    image = bpy.data.images.new("Umber fibres", 512, 512, alpha=False)
    image.pixels.foreach_set(np.dstack((colour, np.ones_like(r))).astype("f").ravel())
    image.pack()
    return image


def cornea_depth(radius, theta, rim_angle, rise, recess=0.0):
    """Fit a steeper clear dome without widening the coloured disk or moving the pivot."""
    base = radius * np.cos(theta)
    rim = radius * np.sin(rim_angle)
    r = radius * np.sin(theta)
    # The fitted globe is broad. Use the curvature of a 29-degree
    # aperture only across the iris, fading into the existing sclera.
    lens = rim / np.sin(np.deg2rad(29))
    sag = radius - lens + np.sqrt(np.maximum(0, lens * lens - r * r))
    dome = rise * np.maximum(0, 1 - (r / rim) ** 2) ** 2
    depth = base + smooth(1.66 * rim_angle, rim_angle, theta) * (sag + dome - base)
    # A single opaque surface stands in for the iris seen through a clear
    # dome. Recess the coloured rim to keep that depth in profile when
    # the apex has to sit lower to clear a moving lid.
    border = np.minimum(1, (r / rim) ** 2) * smooth(1.77 * rim, rim, r)
    return depth - recess * border * (theta < np.pi / 2)


def eyes(H, level, profile):
    from eyes import sphere

    image = iris_texture(
        getattr(profile, "SCLERA_WHITE", SCLERA_WHITE),
        getattr(profile, "IRIS_STROMA", (0.155, 0.094, 0.047)),
    )
    disc = studio.simple("Iris beneath cornea", (1, 1, 1), TEAR_ROUGHNESS)
    tree = disc.node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    shader = tree.nodes["Principled BSDF"]
    shader.inputs["IOR"].default_value = CORNEA_IOR
    tree.links.new(tex.outputs["Color"], shader.inputs["Base Color"])
    for side, start in [("l", 21451), ("r", 23021)]:
        p = H[start : start + 770]
        c, radius = sphere(p)
        u = np.r_[
            0.0001,
            0.098,
            0.142,
            0.267,
            0.344,
            0.373,
            0.51,
            0.68,
            1.04,
            1.41,
            1.8,
            2.2,
            2.65,
            3.14,
        ]
        if level > 1:
            u = np.array([0.0001, 0.373, 0.71, 1.42, 2.4])
        rim = 1 if level > 1 else 5
        if hasattr(profile, "IRIS_RADIUS"):
            u[rim] = np.arcsin(profile.IRIS_RADIUS / radius)
        n = (26, 16, 12, 6)[level]
        th, a = np.meshgrid(u, np.arange(n) * np.pi * 2 / n, indexing="ij")
        r = radius * np.sin(th)
        # Aim both optical axes at one point just above the horizon.
        gx, gy, lift = profile.GAZE
        gaze = norm(np.array([[gx, gy, c[2] + lift]]) - c)[0]
        right = norm(np.cross(gaze, [0, 0, -1]))
        up = np.cross(gaze, right)
        if hasattr(profile, "CORNEA_RISE"):
            depth = cornea_depth(
                radius,
                th,
                u[rim],
                profile.CORNEA_RISE[level],
                getattr(profile, "LIMBUS_RECESS", 0.0),
            )
        else:
            depth = radius * np.cos(th) + 0.00082 * np.exp(-((th / 0.41) ** 2))
        verts = (
            c
            + depth[:, :, None] * gaze
            + (r * np.cos(a))[:, :, None] * right
            + (r * np.sin(a))[:, :, None] * up
        )
        faces = [
            (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
            for i in range(len(u) - 1)
            for j in range(n)
        ]
        o = model.mesh(
            "Eye " + side, verts.reshape(-1, 3), [q[::-1] for q in faces], None, 0
        )
        # The white takes its shadow from the actual upper and lower
        # lid, expressed as a fraction of the opening rather than millimetres.
        lids = H[face.L][42:48] if side == "l" else H[face.L][36:42]
        from eyes import lid_shadow

        x = verts[:, :, 0].ravel()
        shadow = lid_shadow(verts.reshape(-1, 3), lids)
        corners = smooth(0.006, 0.013, abs(x - c[0]))
        sclera = smooth(0.33, 0.51, th.ravel())
        stain = 1 - corners[:, None] * np.array([0.16, 0.39, 0.51])
        if hasattr(profile, "sclera_stain"):
            stain = profile.sclera_stain(x, c[0], corners)
        lid = getattr(profile, "SCLERA_SHADOW", 1.0)
        if not lid:
            shadow = np.zeros_like(shadow)
        falloff = 1 - 0.72 * lid * shadow[:, None]
        color = 1 + (profile.SCLERA * falloff * stain - 1) * sclera[:, None]
        rgba = np.column_stack((color, np.ones(th.size)))
        o.data.color_attributes.new(
            name="Sclera", type="FLOAT_COLOR", domain="POINT"
        ).data.foreach_set("color", rgba.astype("f").ravel())
        o.data.materials.append(disc)
        uv = (
            np.stack((np.cos(a), np.sin(a)), 2)
            * (0.46 * r[:, :, None] / (radius * np.sin(u[rim])))
            + 0.5
        )
        indices = np.empty(len(o.data.loops), np.int32)
        o.data.loops.foreach_get("vertex_index", indices)
        coords = uv.reshape(-1, 2)[indices]
        coords[4 * n * rim :] = (0.055, 0.055)
        o.data.uv_layers.new(name="Cornea").data.foreach_set(
            "uv", coords.astype("f").ravel()
        )
        # The lid hides the sky at the top of the iris. Let its reflection
        # recover sooner over the convex cornea than at the recessed corners.
        cover = 0.58 * shadow**2 * (1 - sclera) + 0.89 * lid * shadow * sclera
        # Brow, nose, cheek and lashes hide more of the sky from a deep-set
        # eye. Without them a dark iris turns grey under a bright sky.
        cover = np.maximum(cover, getattr(profile, "IRIS_SHADE", 0) * (1 - sclera))
        occlusion.visibility(
            o.data,
            1 - cover,
            materials=[disc] if side == "l" else [],
            reflections=True,
        )
        yield o, side


def oral_parts(o, H, f, profile, level):
    """Keep the gum line and the small independent tooth rotations at both levels."""
    o.data.materials.append(studio.simple("Mouth", (0.058, 0.012, 0.009), 0.36))
    for poly, k in zip(o.data.polygons, o.data.attributes["part"].data):
        poly.material_index = k.value
    parts = expression.mouth(H, f, profile)
    for obj, tint, budget in zip(
        parts,
        [(0.095, 0.023, 0.017), profile.ENAMEL],
        [(2250, 650), getattr(profile, "TEETH_BUDGET", (4800, 1700))],
    ):
        obj.data.materials[0] = studio.simple(obj.name, tint, 0.28)
        obj["budget"] = budget[level]
    if hasattr(profile, "ENAMEL_SPECULAR"):
        enamel = parts[1].data.materials[0].node_tree.nodes["Principled BSDF"]
        enamel.inputs["Specular IOR Level"].default_value = profile.ENAMEL_SPECULAR
    parts[1].name = parts[1].data.name = "Teeth"
    return parts


def mouth_surface(obj, laugh):
    """Sample the reduced shape keys in bind space, before the rig moves."""
    mesh = obj.data
    if not mesh.shape_keys:
        return [(v.co.copy(), v.normal.copy()) for v in mesh.vertices]
    blocks = mesh.shape_keys.key_blocks
    saved = {k.name: k.value for k in list(blocks)[1:]}
    pose = None
    try:
        for name in saved:
            blocks[name].value = 0.5 * laugh.get(name, 0.0)
        pose = obj.shape_key_add(name="Half laugh", from_mix=True)
        normals = np.asarray(pose.normals_vertex_get()).reshape(-1, 3)
        return [(v.co.copy(), n) for v, n in zip(pose.data, normals)]
    finally:
        if pose is not None:
            obj.shape_key_remove(pose)
        for name, weight in saved.items():
            blocks[name].value = weight


def mouth_shadows(
    head,
    parts,
    *,
    pack=False,
    laugh=expression.POSES["laugh"],
    enamel_visibility=1.0,
    enamel_floor=1.0,
):
    """Bake indirect visibility when the teeth first show through the lips."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    objects = [head, *parts]
    surfaces = [mouth_surface(obj, laugh) for obj in objects]
    skin = head.data.materials[0]
    points, polygons = [], []
    for obj, surface in zip(objects, surfaces):
        start = len(points)
        points.extend(p for p, _ in surface)
        polygons.extend([start + i for i in f.vertices] for f in obj.data.polygons)
    shell = BVHTree.FromPolygons(points, polygons)
    # Sample a cosine-weighted hemisphere. Count rays that reach beyond
    # 20 mm, the same neighbourhood as the surface atlas.
    k = np.arange(48) + 0.5
    phi = k * np.pi * (3 - np.sqrt(5))
    r = np.sqrt(k / len(k))
    samples = [
        Vector(d)
        for d in np.stack((r * np.cos(phi), r * np.sin(phi), np.sqrt(1 - r * r)), 1)
    ]
    for index, obj in enumerate(objects):
        mesh = obj.data
        slot = int(obj == head)
        keep = {
            i for f in mesh.polygons if f.material_index == slot for i in f.vertices
        }
        if not keep:
            raise ValueError("Missing oral surface on " + obj.name)
        values = np.ones(len(mesh.vertices))
        surface = surfaces[index]
        teeth = index == 2
        if teeth:
            front = min(p.y for p, _ in surface)
        for i in keep:
            point, normal = surface[i]
            n = Vector(normal)
            turn = n.to_track_quat("Z", "Y")
            origin = point + n * 0.00004
            values[i] = sum(
                shell.ray_cast(origin, turn @ d, 0.02)[0] is None for d in samples
            ) / len(samples)
            if teeth:
                # One static map must also work with the mouth wide open.
                # The outward enamel faces the opening. Round off into
                # shade between teeth and fade the allowance at the molars.
                near = smooth(0.012, 0.004, point.y - front)
                floor = near * (0.35 + 0.20 * smooth(0.0, 0.55, -n.y))
                floor *= enamel_floor
                values[i] = enamel_visibility * min(
                    0.06 + 0.49 * near, max(values[i], floor)
                )
        print(
            "Mouth visibility",
            obj.name,
            len(keep),
            round(float(values[list(keep)].mean()), 3),
            flush=True,
        )
        if not pack:
            occlusion.visibility(mesh, values, materials=[mesh.materials[slot]])
            continue
        # The lining shares a rim with the lip. Set UVs per corner to
        # preserve both sides of the seam when they use one material.
        atlas = mesh.uv_layers.get("Atlas") or mesh.uv_layers.new(name="Atlas")
        u, v = bake.ORAL[index]
        for poly in mesh.polygons:
            if poly.material_index != slot:
                continue
            for loop in poly.loop_indices:
                i = mesh.loops[loop].vertex_index
                atlas.data[loop].uv = (u + (values[i] - 0.5) * 0.016, v)
        mesh.materials.clear()
        mesh.materials.append(skin)


def serialize_pose(path, arm, sitting, hem_motion, motion_path=None, *, profile=None):
    """Keep the inverse binds. The GLTF exporter resets unanimated bones to their rest transforms."""
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + size])
    strengths = getattr(profile, "OCCLUSION_STRENGTH", {})
    for material in doc["materials"]:
        if material.get("name") in strengths:
            material["occlusionTexture"]["strength"] = strengths[material["name"]]
    let_through(doc, getattr(profile, "THIN", {}))
    if sitting:
        rig.sit(arm)
        for node in doc["nodes"]:
            b = arm.pose.bones.get(node.get("name", ""))
            if b is None or b.parent is None:
                continue
            local = b.parent.matrix.inverted() @ b.matrix
            location, q, scale = local.decompose()
            node.update(
                translation=list(location),
                rotation=[q.x, q.y, q.z, q.w],
                scale=list(scale),
            )
    for mesh in doc["meshes"]:
        if "weights" in mesh:
            mesh["weights"] = [0.0] * len(mesh["weights"])
    for image in doc.get("images", []):
        source = bpy.data.images.get(image.get("name", ""))
        if source is not None and "alphaTiles" in source:
            extras = image.setdefault("extras", {})
            extras["alphaTiles"] = source["alphaTiles"].to_dict()
            if "alphaRidge" in source:
                extras["alphaRidge"] = source["alphaRidge"]
    tail = raw[20 + size :]
    if motion_path is not None:
        import movement

        tail = movement.add_walk(doc, tail, motion_path, arm.scale.x)
    if hem_motion is not None:
        doc["animations"][0]["name"] = "Walk"
    if sitting or hem_motion is not None:
        tail = animate(doc, tail, hem_motion, arm if sitting else None)
    if path.stem.endswith("_L3") and not sitting:
        # Keep the same bind skeleton for interchange. Distant hands
        # follow the wrist without evaluating thirty moving fingers.
        for clip in doc["animations"]:
            clip["channels"] = [
                c
                for c in clip["channels"]
                if not doc["nodes"][c["target"]["node"]]["name"].startswith(
                    ("thumb_", "index_", "middle_", "ring_", "pinky_")
                )
            ]
            used = [c["sampler"] for c in clip["channels"]]
            clip["samplers"] = [clip["samplers"][s] for s in used]
            for i, channel in enumerate(clip["channels"]):
                channel["sampler"] = i
    tail, cache = vertex_cache.optimise(doc, tail)
    print("Cache FIFO32", [row for row in cache if row[1] > 250], flush=True)
    binary = bytearray(tail[8:])
    cloth_normals.add_cloth_normals(doc, binary)
    if hasattr(profile, "face_normals"):
        profile.face_normals(doc, binary)
    clip_proof.write(path, doc, binary)


def check_cornea(doc, material):
    """A single wet surface. The upper lid shades its reflection as well as the white."""
    extensions = material.get("extensions", {})
    specular = extensions.get("KHR_materials_specular", {})
    reflection = specular.get("specularTexture", {})
    pbr = material["pbrMetallicRoughness"]
    occlusion_map = doc["textures"][material["occlusionTexture"]["index"]]
    if (
        not {"KHR_materials_ior", "KHR_materials_specular"}
        <= set(doc.get("extensionsUsed", []))
        or abs(extensions.get("KHR_materials_ior", {}).get("ior", 1.5) - CORNEA_IOR)
        > 1e-6
        or specular.get("specularFactor", 1) != 1
        or reflection.get("texCoord") != 1
        or doc["textures"][reflection["index"]]["source"] != occlusion_map["source"]
        or extensions.get("KHR_materials_clearcoat", {}).get("clearcoatFactor", 0)
        or abs(pbr.get("roughnessFactor", 1) - TEAR_ROUGHNESS) > 1e-6
    ):
        raise ValueError("Lost the tear film or lid visibility on the exported eye")


def inspect(path, *, expected_clips, profile=None, panels=()):
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + size])
    acc = doc["accessors"]
    totals = {
        o["name"]: sum(acc[p["indices"]]["count"] // 3 for p in o["primitives"])
        for o in doc["meshes"]
    }
    targets = {
        o["name"]: o["extras"]["targetNames"]
        for o in doc["meshes"]
        if "targetNames" in o.get("extras", {})
    }
    poses = [
        (doc["nodes"][c["target"]["node"]]["name"], c["target"]["path"])
        for a in doc.get("animations", [])
        for c in a["channels"]
    ]
    bones = [len(s["joints"]) for s in doc.get("skins", [])]
    sizes = {}
    for image in doc.get("images", []):
        view = doc["bufferViews"][image["bufferView"]]
        start = 28 + size + view.get("byteOffset", 0)
        if raw[start : start + 8] != b"\x89PNG\r\n\x1a\n":
            raise ValueError("Expected an embedded PNG for " + image["name"])
        sizes[image["name"]] = struct.unpack_from(">II", raw, start + 16)
    assert all(max(dims) <= 2048 for dims in sizes.values())
    groom = next(m for m in doc["meshes"] if m["name"] == "Coils")
    level = int(path.stem[-1])
    hair_limit = 15000 if level else getattr(profile, "L0_HAIR_BUDGET", 15000)
    assert totals["Coils"] + totals.get("Whiskers", 0) <= hair_limit
    atlas = set()
    for primitive in groom["primitives"]:
        material = doc["materials"][primitive["material"]]
        assert material["alphaMode"] == "MASK" and "COLOR_0" in primitive["attributes"]
        for channel in (
            material["pbrMetallicRoughness"]["baseColorTexture"],
            material["normalTexture"],
        ):
            atlas.add(
                doc["images"][doc["textures"][channel["index"]]["source"]]["name"]
            )
    assert len(atlas) == 2 and all(sizes[t] == (1024, 1024) for t in atlas)
    atlas_skin = next(m for m in doc["materials"] if m["name"].startswith("Skin"))
    if profile is not None:
        # Blender's level 0.5 corresponds to a glTF specular factor of 1.
        for extension, field, expected in (
            ("KHR_materials_ior", "ior", skin.IOR),
            ("KHR_materials_specular", "specularFactor", 2 * skin.specular(profile)),
        ):
            value = atlas_skin.get("extensions", {}).get(extension, {}).get(field)
            if (
                extension not in doc.get("extensionsUsed", [])
                or value is None
                or not np.isclose(value, expected, atol=1e-6, rtol=0)
            ):
                raise ValueError(
                    f"Skin {extension}.{field} expected {expected}, got {value}"
                )
    ao = doc["textures"][atlas_skin["occlusionTexture"]["index"]]["source"]
    ao_name = doc["images"][ao]["name"]
    assert max(sizes[ao_name]) <= 1024
    for mesh in doc["meshes"]:
        if mesh["name"] in {"Lap wrap", "Shoulder wrapper"}:
            for part in mesh["primitives"]:
                for target in part.get("targets", []):
                    if "NORMAL" not in target or (
                        acc[target["NORMAL"]]["count"]
                        != acc[target["POSITION"]]["count"]
                    ):
                        raise ValueError("Missing or incomplete cloth normal target")
        if mesh["name"] not in {
            "Coils",
            "Whiskers",
            "Face",
            "Teeth",
            "Gums and tongue",
            "Eye l",
            "Eye r",
            "Eyes",
        }:
            continue
        for part in mesh["primitives"]:
            mat = doc["materials"][part["material"]]
            if profile is not None and mesh["name"].startswith("Eye"):
                check_cornea(doc, mat)
            channel = mat["occlusionTexture"]
            uv = channel.get("texCoord", 0)
            assert "TEXCOORD_" + str(uv) in part["attributes"]
            if mesh["name"] in {"Coils", "Whiskers"} or mesh["name"].startswith("Eye"):
                assert uv == 1
            image = doc["textures"][channel["index"]]["source"]
            assert max(sizes[doc["images"][image]["name"]]) <= 1024
    result = {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "triangles": sum(totals.values()),
        "primitives": totals,
        "draws": sum(len(m["primitives"]) for m in doc["meshes"]),
        "bytes": len(raw),
        "shapes": targets,
        "joints": bones,
        "tracks": len(poses),
        "twist_tracks": [k for k in poses if "twist" in k[0]],
        "textures": sizes,
        "skin_occlusion": ao_name,
        "clips": [a["name"] for a in doc.get("animations", [])],
    }
    print(
        "File",
        path.name,
        result["triangles"],
        "triangles",
        bones,
        "joints",
        len(raw),
        "bytes",
        flush=True,
    )
    path.with_suffix(".json").write_text(json.dumps(result, indent=2))
    assert bones and set(bones) == {64}
    assert all(
        not any(item.get("weights", []))
        for key in ("meshes", "nodes")
        for item in doc[key]
    )
    assert sorted(result["clips"]) == sorted(expected_clips), result["clips"]
    assert not result["twist_tracks"]
    assert not any(name in {"eye_l", "eye_r", "jaw"} for name, _ in poses)
    # Some shapes (pupil dilation in particular) move just the eyeball.
    # Count the union of *nonzero* deltas, not the labels on the head.
    moving = set()
    joints = {doc["nodes"][i]["name"] for skin in doc["skins"] for i in skin["joints"]}
    for mesh in doc["meshes"]:
        names = targets.get(mesh["name"], [])
        if {"eye_l", "eye_r"} <= joints and mesh["name"] != "Face":
            assert not any(name.startswith("eyeLook") for name in names), mesh["name"]
        changed = set()
        for primitive in mesh["primitives"]:
            for name, target in zip(names, primitive.get("targets", []), strict=True):
                a = acc[target["POSITION"]]
                if any(a["min"] + a["max"]):
                    changed.add(name)
        assert changed == set(names), (mesh["name"], set(names) - changed)
        if mesh["name"] == "Shoulder wrapper" and names:
            import cloth

            assert names == [*cloth.HEM_SHAPES, *panels], names
        elif mesh["name"] != "Lap wrap":
            moving.update(changed)
    assert moving == set(targets.get("Face", [])) | {
        n for n in moving if n.startswith("PupilDilate")
    }
    assert len(moving) == (57, 25, 0, 0)[level]
    assert result["triangles"] <= triangle_limit(profile, level)
    # A seated craft scene can also contain a board, tools and shavings.
    # Report those draws, but budget a walking character by itself.
    if "Walk" in expected_clips:
        assert result["draws"] <= (12, 6, 6, 6)[level], result["draws"]
    assert not ("Body" in targets or "Coils" in targets)
    return doc


def join_parts(base, others):
    """Keep the base armature and combine matching materials and morph names."""
    bpy.ops.object.select_all(action="DESELECT")
    for obj in [base, *others]:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = base
    bpy.ops.object.join()


def trim_hidden(obj, bounds):
    """Keep a garment-specific overlap at every opening, in the bind pose.

    The limits are the intersection of covered regions over the whole clip
    set. Disable a cut when adding an untested pose to that set.
    """
    if bounds is None:
        return
    width, low, high = bounds
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    try:
        inside = [v for v in bm.verts if abs(v.co.x) < width and low < v.co.z < high]
        bmesh.ops.delete(bm, geom=inside, context="VERTS")
        # An orphan outside the garment never intersects its surface.
        # Every fragment in this band must lead out to an exposed limb.
        pending = {v for v in bm.verts if low < v.co.z < high}
        while pending:
            stack = [pending.pop()]
            connected = False
            while stack:
                for edge in stack.pop().link_edges:
                    for v in edge.verts:
                        if v in pending:
                            pending.remove(v)
                            stack.append(v)
                        elif not low < v.co.z < high:
                            connected = True
            if not connected:
                raise ValueError("Detached skin inside the covered band")
        bm.to_mesh(obj.data)
    finally:
        bm.free()


def fit_head(objects, eye, scale):
    """Scale the fitted head and every expression together in bind space.

    Keep the shoulder seam fixed. A single weight per neutral vertex
    prevents expressions from sliding through the feathered neck region.
    model.build applies the same HEAD_SCALE to eye and jaw pivots before binding.
    """
    if scale == 1:
        return
    for obj in objects:
        mesh = obj.data
        p = np.empty((len(mesh.vertices), 3), dtype="f")
        mesh.vertices.foreach_get("co", p.ravel())
        x, _, z = (p - eye).T
        amount = smooth(-0.168, -0.106, z) * smooth(0.125, 0.084, abs(x))
        if not amount.any():
            continue
        factor = ((scale - 1) * amount)[:, None]
        blocks = [mesh.vertices]
        if mesh.shape_keys:
            blocks.extend(key.data for key in mesh.shape_keys.key_blocks)
        for block in blocks:
            block.foreach_get("co", p.ravel())
            p += (p - eye) * factor
            block.foreach_set("co", p.ravel())
        mesh.update()


def build(
    args,
    sc,
    out,
    arm,
    walk,
    o,
    H,
    L,
    f,
    R,
    joints,
    indices,
    weights,
    rest,
    mat,
    nails,
    groom,
    *,
    profile,
    outfit,
    hem_motion,
    offset,
    motion_path=None,
    finish_clips=None,
):
    """Run finish_clips after a travelling cycle is built, before file inspection."""
    level = args.level
    sitting = args.stage.startswith("sit")
    pose = "sit" if sitting else "walk"
    trim_hidden(o, profile.COVERED.get(pose))
    objects = [o, *outfit]
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["IOR"].default_value = skin.IOR
    shader.inputs["Specular IOR Level"].default_value = skin.specular(profile)
    o.data.materials[0] = mat
    if level < 2:
        parts = oral_parts(o, H, f, profile, level)
    else:
        parts = []
        o.data.materials.append(studio.simple("Mouth", (0.009, 0.002, 0.002), 0.65))
        for poly, k in zip(o.data.polygons, o.data.attributes["part"].data):
            poly.material_index = k.value
    objects.append(groom)
    rig.attach(groom, arm, "Head")
    for eye, side in eyes(H, level, profile):
        objects.append(eye)
        rig.attach(eye, arm, "eye_" + side)
    plates = nails if level < 2 else []
    for nail in plates:
        nail.data.materials[0] = mat
        # The 11 columns and 9 rows follow hands.build from cuticle to tip.
        uv = nail.data.uv_layers.new(name="Atlas")
        for loop in nail.data.loops:
            row, col = divmod(loop.vertex_index, 11)
            uv.data[loop.index].uv = (
                bake.NAIL[0] + (col - 5) * 0.0015,
                bake.NAIL[1] + (row - 4) * 0.002,
            )
        reduce(nail, 76 if not level else 28)
        rig.attach(nail, arm, nail["bone"])
        objects.append(nail)
    names = sorted(
        p.stem
        for p in bases.ICT.glob("*.obj")
        if not p.stem.startswith(("generic_", "identity"))
    )
    assert len(names) == 57
    if level:
        names = [
            n
            for n in names
            if n.startswith(
                (
                    "eyeBlink",
                    "eyeWide",
                    "eyeSquint",
                    "browDown",
                    "browInnerUp",
                    "eyeLookDown",
                    "browOuterUp",
                    "mouthSmile",
                    "mouthFrown",
                    "mouthLowerDown",
                    "mouthUpperUp",
                    "jawOpen",
                    "cheekSquint",
                )
            )
        ]
    if level >= 2:
        names = []
    if names and hasattr(profile, "shapes"):
        delta = profile.shapes(H, names, level, out)
    else:
        delta = {key: expression.displacement(key, H, R, rest) for key in names}
    if names and hasattr(profile, "correct_shapes"):
        profile.correct_shapes(H, delta)
    if names:
        whiskers = split_groom(groom, H, delta)
        # The copy already carries the same Head weights and armature.
        objects.append(whiskers)
    for obj in objects:
        if level == 0 and obj.name.startswith("Eye "):
            pupil_target(obj)
    for obj in parts:
        ids = (
            bake.source_indices(obj.data)
            if "source" in obj.data.attributes
            else np.arange(len(obj.data.vertices)) + obj["start"]
        )
        motion = reduce_shapes(obj, obj["budget"], delta, ids)
        rig.attach(obj, arm, "Head")
        keys(obj, motion)
        objects.append(obj)
    points = np.array([v.co[:] for v in o.data.vertices])
    original = index(points)
    ids = bake.source_indices(o.data)
    room = triangle_limit(profile, level) - sum(triangles(item) for item in objects[1:])
    if level == 0:
        room = min(room, getattr(profile, "L0_SKIN_BUDGET", room))
    print("Skin target", room, "available", triangles(o), flush=True)
    preserve = None
    if names and hasattr(profile, "preserve_face"):
        preserve = profile.preserve_face(points, L)
    motion = reduce_shapes(
        o, room, delta, np.where(ids < offset, ids, -1), neck=True, preserve=preserve
    )
    ids = np.array([ids[original.find(v.co)[1]] for v in o.data.vertices])
    weights_by_vertex = rig.skin_weights(
        o, ids, offset, joints, indices, weights, profile
    )
    if level == 2:
        for vertex, source_id, mix in zip(o.data.vertices, ids, weights_by_vertex):
            if source_id < 14062 and "Head" in mix:
                _, y, z = vertex.co
                jaw = smooth(L[62, 2], L[57, 2] - 0.012, z) * smooth(
                    L[8, 1] + 0.088, L[8, 1], y
                )
                mix["jaw"] = mix["Head"] * jaw
                mix["Head"] -= mix["jaw"]
    rig.attach(o, arm, weights_by_vertex)
    body, rows = split_face(o, ids)
    objects.append(body)
    if plates:
        objects = [item for item in objects if item not in plates]
        join_parts(body, plates)
    if names:
        keys(o, motion, rows)
    mouth_shadows(
        o,
        parts,
        pack=level > 0,
        enamel_visibility=getattr(profile, "ENAMEL_VISIBILITY", 1.0),
        enamel_floor=getattr(profile, "ENAMEL_FLOOR", 1.0),
        laugh=getattr(profile, "LAUGH_WEIGHTS", expression.POSES["laugh"]),
    )
    if level:
        left, right = [item for item in objects if item.name.startswith("Eye ")]
        objects.remove(right)
        join_parts(left, [right])
        left.name = left.data.name = "Eyes"
        if parts:
            objects = [item for item in objects if item not in parts]
            join_parts(o, parts)
    if hasattr(profile, "HEAD_SCALE"):
        from eyes import sphere

        pivot = L[36:48].mean(0)
        for side, start in (("l", 21451), ("r", 23021)):
            centre, _ = sphere(H[start : start + 770])
            scaled = pivot + profile.HEAD_SCALE * (centre - pivot)
            joint = arm.data.bones["eye_" + side].head_local
            error = np.linalg.norm(np.asarray(joint) - scaled)
            if error > 0.001:
                raise ValueError(
                    f"Eye {side} pivot misses the globe by {1000 * error:.2f} mm"
                )
    fit_head(
        [item for item in objects if item not in outfit],
        L[36:48].mean(0),
        getattr(profile, "HEAD_SCALE", 1.0),
    )
    for item in sc.objects:
        if item not in objects + [arm]:
            item.hide_render = True
    if sitting:
        rig.sit(arm)
    elif walk is not None:
        arm.animation_data.action = walk
        arm.animation_data.action_slot = walk.slots[0]
        sc.frame_set(0)
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action="DESELECT")
    for item in objects + [arm]:
        item.select_set(True)
    bpy.context.view_layer.objects.active = arm
    out = args.output or out
    out.mkdir(parents=True, exist_ok=True)
    name = profile.NAME + ("_seated" if sitting else "")
    path = out / f"{name}_L{level}.glb"
    clips = profile.CLIPS[pose]
    # A live scene may hold this path. Publish only the inspected GLB,
    # after restoring the default pose and appending the extra animation.
    with TemporaryDirectory(dir=out) as folder:
        pending = Path(folder) / path.name
        bpy.ops.export_scene.gltf(
            filepath=str(pending),
            export_format="GLB",
            export_vertex_color="ACTIVE",
            use_selection=True,
            export_animations=not sitting and walk is not None,
            export_animation_mode="ACTIONS"
            if "Stand" in clips and not finish_clips
            else "ACTIVE_ACTIONS",
            export_current_frame=sitting,
            export_force_sampling=False,
            export_optimize_animation_size=False,
            # Bake selected normal targets after triangulation.
            export_morph_normal=False,
            export_try_sparse_sk=True,
            export_yup=True,
            export_def_bones=False,
        )
        serialize_pose(pending, arm, sitting, hem_motion, motion_path, profile=profile)
        if "Walk take" in clips:
            import travelling

            travelling.add(pending, arm, walk, body, profile, finish_clips=finish_clips)
        inspect(pending, expected_clips=clips, profile=profile)
        pending.replace(path)
        pending.with_suffix(".json").replace(path.with_suffix(".json"))


def pupil_target(o):
    """Only the pupil changes shape. Eye rotation is skeletal."""
    p = np.array([v.co for v in o.data.vertices])
    c = (p.min(0) + p.max(0)) * 0.5
    d = p - c
    r = np.linalg.norm(d[:, [0, 2]], axis=1)
    d[:, [0, 2]] *= 1 + 0.58 * (1 - smooth(0.0019, 0.0048, r[:, None]))
    d = norm(d) * np.linalg.norm(p - c, axis=1)[:, None]
    o.shape_key_add(name="Basis")
    key = o.shape_key_add(name="PupilDilate_" + o.name[-1].upper(), from_mix=False)
    key.data.foreach_set("co", (c + d).astype("f").ravel())


def animate(doc, tail, hem_motion, seated=None):
    """Append facial animation or hem movement, keeping neutral morph weights zero."""
    data = bytearray(tail[8:])

    def accessor(values):
        values = np.asarray(values, dtype="<f4").ravel()
        view = len(doc["bufferViews"])
        doc["bufferViews"].append(
            {"buffer": 0, "byteOffset": len(data), "byteLength": values.nbytes}
        )
        data.extend(values.tobytes())
        doc["accessors"].append(
            {
                "bufferView": view,
                "componentType": 5126,
                "count": len(values),
                "type": "SCALAR",
                "min": [float(values.min())],
                "max": [float(values.max())],
            }
        )
        return len(doc["accessors"]) - 1

    if hem_motion is not None:
        i = next(
            i for i, node in enumerate(doc["nodes"]) if node.get("name") == "Lap wrap"
        )
        motion = doc["animations"][0]
        motion["channels"].append(
            {
                "sampler": len(motion["samplers"]),
                "target": {"node": i, "path": "weights"},
            }
        )
        motion["samplers"].append(
            {
                "input": accessor(np.arange(len(hem_motion)) / 30),
                "output": accessor(hem_motion),
                "interpolation": "LINEAR",
            }
        )
        doc["buffers"][0]["byteLength"] = len(data)
        return struct.pack("<I4s", len(data), b"BIN\0") + data
    times = [0.0, 1.0, 1.75, 1.84, 1.96, 3.0, 4.0]
    timeline = accessor(times)
    motion = {"name": "Carve", "channels": [], "samplers": []}
    for i, node in enumerate(doc["nodes"]):
        if "mesh" not in node:
            continue
        names = doc["meshes"][node["mesh"]].get("extras", {}).get("targetNames", [])
        if not names:
            continue
        weights = []
        for t, smile in zip(times, [0.24, 0.30, 0.32, 0.32, 0.31, 0.27, 0.24]):
            pose = expression.paired(
                mouthSmile=(smile, smile * 0.88),
                cheekSquint=smile * 0.65,
                browInnerUp=0.54,
                eyeLookDown=0.54,
                eyeBlink=0.87 if t == 1.84 else 0.065,
            )
            weights.extend(pose.get(name, 0.0) for name in names)
        motion["channels"].append(
            {
                "sampler": len(motion["samplers"]),
                "target": {"node": i, "path": "weights"},
            }
        )
        motion["samplers"].append(
            {"input": timeline, "output": accessor(weights), "interpolation": "LINEAR"}
        )
    if seated:
        # The right hand and knife move together along the paddle grain.
        # Lift the edge on the return. Keep the left grip planted.
        tracks = {name: [] for name in ("upperarm_r", "lowerarm_r", "hand_r")}
        for dx, lift in [
            (0, 0),
            (0.016, 0),
            (-0.012, 0.008),
            (-0.012, 0.008),
            (-0.012, 0.004),
            (0.018, 0),
            (0, 0),
        ]:
            rig.sit(seated, (dx, -lift * 0.4, dx * 0.225 + lift))
            for name, keys in tracks.items():
                bone = seated.pose.bones[name]
                q = (bone.parent.matrix.inverted() @ bone.matrix).to_quaternion()
                if keys and np.dot(keys[-1], [q.x, q.y, q.z, q.w]) < 0:
                    q.negate()
                keys.append([q.x, q.y, q.z, q.w])
        for name, values in tracks.items():
            node = next(i for i, n in enumerate(doc["nodes"]) if n["name"] == name)
            output = accessor(values)
            a = doc["accessors"][output]
            a.update(
                type="VEC4",
                count=len(values),
                min=np.min(values, axis=0).tolist(),
                max=np.max(values, axis=0).tolist(),
            )
            motion["channels"].append(
                {
                    "sampler": len(motion["samplers"]),
                    "target": {"node": node, "path": "rotation"},
                }
            )
            motion["samplers"].append(
                {"input": timeline, "output": output, "interpolation": "LINEAR"}
            )
        rig.sit(seated)
    doc["animations"] = [motion]
    doc["buffers"][0]["byteLength"] = len(data)
    return struct.pack("<I4s", len(data), b"BIN\0") + data
