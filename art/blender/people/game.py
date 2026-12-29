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
import dad
import expression
import face
import model
import numpy as np
import occlusion
import rig
import studio
import vertex_cache
import wrap
from mathutils.kdtree import KDTree
from sculpt import smooth
from strands import norm

BUDGETS = (80000, 25000, 8000, 2500)


def triangles(o):
    return sum(len(p.vertices) - 2 for p in o.data.polygons)


def reduce(o, count):
    before = triangles(o)
    if count >= before:
        return
    o.modifiers.clear()
    bpy.context.view_layer.objects.active = o
    mod = o.modifiers.new("Budget", "DECIMATE")
    mod.ratio = count / before
    if o.name == "Skin":
        # A collapsed atlas boundary interpolates across empty texels.
        # Preserve the bridge when shrinking the head.
        group = o.vertex_groups.new(name="Atlas borders")
        ids = bake.source_indices(o.data)
        protected = set()
        for poly in o.data.polygons:
            if len({ids[i] < 14062 for i in poly.vertices}) > 1:
                protected.update(poly.vertices)
        group.add(sorted(protected), 1.0, "REPLACE")
        mod.vertex_group = group.name
        mod.invert_vertex_group = True
        mod.vertex_group_factor = 10
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if o.name == "Skin":
        o.vertex_groups.remove(o.vertex_groups["Atlas borders"])


def index(points):
    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    return tree


def keys(o, deltas, source):
    base = np.array([v.co for v in o.data.vertices])
    o.shape_key_add(name="Basis")
    for name, delta in deltas.items():
        displacement = delta[source] * (source >= 0)[:, None]
        displacement[np.linalg.norm(displacement, axis=1) < 0.00006] = 0
        if o.name != "Skin" and not np.any(displacement):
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
            source = np.where(ids[row] < 14062, ids[row], -1)
    return body, source


def split_groom(groom, H, delta):
    """Keep the crown rigid and give each facial fibre one moving root."""
    roots = np.empty((len(groom.data.vertices), 3), dtype="f")
    groom.data.attributes["HairRoot"].data.foreach_get("vector", roots.ravel())
    moving = np.any(roots != 0, axis=1)
    facial = groom.copy()
    facial.data = groom.data.copy()
    bpy.context.collection.objects.link(facial)
    facial.name = facial.data.name = "Whiskers"
    for item in (facial, groom):
        bm = bmesh.new()
        bm.from_mesh(item.data)
        discard = [v for v in bm.verts if moving[v.index] == (item == groom)]
        bmesh.ops.delete(bm, geom=discard, context="VERTS")
        bm.to_mesh(item.data)
        bm.free()
    tree = index(H[:11248])
    source = np.array(
        [tree.find(v.vector)[1] for v in facial.data.attributes["HairRoot"].data]
    )
    keys(facial, delta, source)
    return facial


def iris_texture():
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
    colour = brightness[:, :, None] * [0.155, 0.094, 0.047]
    colour *= 1 - 0.59 * smooth(0.75, 0.88, r[:, :, None])
    pupil = smooth(0.323, 0.34, r[:, :, None])
    colour = colour * pupil + (1 - pupil) * [0.012, 0.008, 0.005]
    image = bpy.data.images.new("Umber fibres", 512, 512, alpha=False)
    image.pixels.foreach_set(np.dstack((colour, np.ones_like(r))).astype("f").ravel())
    image.pack()
    return image


def eyes(H, level):
    image = iris_texture()
    for side, start in [("l", 21451), ("r", 23021)]:
        p = H[start : start + 770]
        A = np.c_[2 * p, np.ones(len(p))]
        eq = np.linalg.lstsq(A, (p * p).sum(1), rcond=None)[0]
        c = eq[:3]
        radius = np.sqrt(eq[3] + c @ c)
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
        n = (26, 16, 12, 6)[level]
        th, a = np.meshgrid(u, np.arange(n) * np.pi * 2 / n, indexing="ij")
        r = radius * np.sin(th)
        # Aim both optical axes at one point just above the horizon.
        gaze = norm(np.array([[0.0, -1.28, c[2] + 0.038]]) - c)[0]
        right = norm(np.cross(gaze, [0, 0, -1]))
        up = np.cross(gaze, right)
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
        falloff = 1 - 0.72 * shadow[:, None]
        color = 1 + (falloff * stain - 1) * sclera[:, None]
        rgba = np.column_stack((color, np.ones(th.size)))
        o.data.color_attributes.new(
            name="Sclera", type="FLOAT_COLOR", domain="POINT"
        ).data.foreach_set("color", rgba.astype("f").ravel())
        disc = studio.simple("Iris beneath cornea", (1, 1, 1), 0.064)
        tree = disc.node_tree
        tex = tree.nodes.new("ShaderNodeTexImage")
        tex.image = image
        tree.links.new(
            tex.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"]
        )
        o.data.materials.append(disc)
        o.data.materials.append(
            studio.simple("Warm sclera", (0.165, 0.115, 0.075), 0.21)
        )
        rim = 1 if level > 1 else 5
        for poly in o.data.polygons:
            poly.material_index = int(poly.index // n >= rim)
        uv = (
            np.stack((np.cos(a), np.sin(a)), 2)
            * (0.46 * r[:, :, None] / (radius * np.sin(u[rim])))
            + 0.5
        )
        indices = np.empty(len(o.data.loops), np.int32)
        o.data.loops.foreach_get("vertex_index", indices)
        o.data.uv_layers.new(name="Cornea").data.foreach_set(
            "uv", uv.reshape(-1, 2)[indices].astype("f").ravel()
        )
        occlusion.visibility(
            o.data, 1 - 0.89 * shadow * smooth(0.374, 0.49, th.ravel())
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
        [(0.095, 0.023, 0.017), (0.41, 0.314, 0.212)],
        [(2250, 650), (4800, 1700)],
    ):
        obj.data.materials[0] = studio.simple(obj.name, tint, 0.28)
        reduce(obj, budget[level])
    return parts


def mouth_shadows(head, parts):
    """Bake indirect visibility against the closed mouth, in bind space."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    objects = [head, *parts]
    points, polygons = [], []
    for obj in objects:
        start = len(points)
        points.extend(v.co[:] for v in obj.data.vertices)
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
    for obj in objects:
        mesh = obj.data
        slot = int(obj == head)
        keep = {
            i for f in mesh.polygons if f.material_index == slot for i in f.vertices
        }
        if not keep:
            raise ValueError("Missing oral surface on " + obj.name)
        values = np.ones(len(mesh.vertices))
        for i in keep:
            v = mesh.vertices[i]
            n = v.normal
            turn = n.to_track_quat("Z", "Y")
            origin = v.co + n * 0.00004
            values[i] = sum(
                shell.ray_cast(origin, turn @ d, 0.02)[0] is None for d in samples
            ) / len(samples)
        print(
            "Mouth visibility",
            obj.name,
            len(keep),
            round(float(values[list(keep)].mean()), 3),
            flush=True,
        )
        occlusion.visibility(mesh, values, materials=[mesh.materials[slot]])


def serialize_pose(path, arm, sitting, hem_motion):
    """Keep the inverse binds. The GLTF exporter resets unanimated bones to their rest transforms."""
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + size])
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
    for animation in doc.get("animations", []):
        if not sitting:
            animation["name"] = "Walk"
    tail = animate(doc, raw[20 + size :], hem_motion, arm if sitting else None)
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
    data = json.dumps(doc, separators=(",", ":")).encode()
    data += b" " * (-len(data) % 4)
    packet = (
        struct.pack(
            "<4sIII4s", b"glTF", 2, len(data) + len(tail) + 20, len(data), b"JSON"
        )
        + data
        + tail
    )
    path.write_bytes(packet)


def inspect(path, *, expected_clips=None):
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
    assert totals["Coils"] + totals.get("Whiskers", 0) <= 15000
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
    skin = next(m for m in doc["materials"] if m["name"].startswith("Skin"))
    ao = doc["textures"][skin["occlusionTexture"]["index"]]["source"]
    ao_name = doc["images"][ao]["name"]
    assert max(sizes[ao_name]) <= 1024
    for mesh in doc["meshes"]:
        if mesh["name"] not in {
            "Coils",
            "Whiskers",
            "Face",
            "Teeth",
            "Gums and tongue",
            "Eye l",
            "Eye r",
        }:
            continue
        for part in mesh["primitives"]:
            mat = doc["materials"][part["material"]]
            channel = mat["occlusionTexture"]
            uv = channel.get("texCoord", 0)
            assert "TEXCOORD_" + str(uv) in part["attributes"]
            if mesh["name"] in {"Coils", "Whiskers"} or mesh["name"].startswith("Eye "):
                assert uv == 1
            image = doc["textures"][channel["index"]]["source"]
            assert max(sizes[doc["images"][image]["name"]]) <= 1024
    result = {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "triangles": sum(totals.values()),
        "primitives": totals,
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
    if expected_clips is None:
        expected_clips = ["Carve"] if "seated" in path.name else ["Walk", "Walk take"]
    assert sorted(result["clips"]) == sorted(expected_clips), result["clips"]
    assert not result["twist_tracks"]
    assert not any(name in {"eye_l", "eye_r", "jaw"} for name, _ in poses)
    # Some shapes (pupil dilation in particular) move just the eyeball.
    # Count the union of *nonzero* deltas, not the labels on the head.
    moving = set()
    for mesh in doc["meshes"]:
        names = targets.get(mesh["name"], [])
        if mesh["name"] == "Lap wrap":
            continue
        for primitive in mesh["primitives"]:
            for name, target in zip(names, primitive.get("targets", []), strict=True):
                a = acc[target["POSITION"]]
                if any(a["min"] + a["max"]):
                    moving.add(name)
    level = int(path.stem[-1])
    assert moving == set(targets.get("Face", []))
    assert len(moving) == (57, 25, 0, 0)[level]
    assert result["triangles"] <= BUDGETS[level]
    assert not ("Body" in targets or "Coils" in targets)
    return doc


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
):
    level = args.level
    sitting = args.stage.startswith("sit")
    cloth = wrap.cotton(out)
    sash = wrap.drape(o, cloth, sitting)
    skirt = wrap.skirt(cloth, sitting)
    objects = [o, sash, skirt]
    hem_motion = None

    def shoulder(v):
        x, _, z = v.co
        a = smooth(1.11, 1.29, z)
        b = smooth(1.32, 1.46, z) * smooth(0.07, 0.2, x)
        return {"spine_01": 1 - a, "spine_03": a - b, "clavicle_l": b}

    rig.attach(sash, arm, (shoulder(v) for v in sash.data.vertices))
    if sitting:
        rig.sit(arm)
    wrap.settle(sc, arm, o, skirt, sash, len(H), joints, indices, weights, sitting)
    if level:
        wrap.fold_map(skirt, sitting)
        reduce(sash, [0, 1400 if sitting else 1700, 635, 204][level])
        reduce(skirt, [0, 1750, 690, 232][level])
    else:
        wrap.finish(sash, False)
        wrap.finish(skirt, True)
    if sitting:
        paddle = wrap.paddle(out)
        if level:
            reduce(paddle, [0, 448, 178, 66][level])
        objects.append(paddle)
        hand = arm.pose.bones["hand_r"]
        to_rest = hand.bone.matrix_local @ hand.matrix.inverted()
        for tool in wrap.knife():
            if level and tool.name.startswith("Shaving"):
                continue
            if level:
                reduce(tool, [0, 76, 32, 14][level])
            if tool.name in {"Handle", "Knife"}:
                tool.data.transform(to_rest)
                rig.attach(tool, arm, "hand_r")
            objects.append(tool)
    else:
        sash.vertex_groups.clear()
        rig.attach(sash, arm, (shoulder(v) for v in sash.data.vertices))

        def hem(v):
            x, _y, z = v.co
            a = smooth(1.01, 0.66, z) * 0.975
            calf = smooth(0.61, 0.30, z) * 0.81
            b = smooth(-0.155, 0.155, x)
            return {
                "pelvis": 1 - a,
                "thigh_l": a * b * (1 - calf),
                "thigh_r": a * (1 - b) * (1 - calf),
                "calf_l": a * b * calf,
                "calf_r": a * (1 - b) * calf,
            }

        rig.attach(skirt, arm, (hem(v) for v in skirt.data.vertices))
        hem_motion = wrap.swing(skirt, walk["strides"])
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.delete(
        bm,
        geom=[
            v
            for v in bm.verts
            if abs(v.co.x) < 0.30 and (0.34 if sitting else 0.585) < v.co.z < 0.972
        ],
        context="VERTS",
    )
    bm.to_mesh(o.data)
    bm.free()
    o.data.materials[0] = mat
    if level < 2:
        parts = oral_parts(o, H, f, dad, level)
    else:
        parts = []
        o.data.materials.append(studio.simple("Mouth", (0.009, 0.002, 0.002), 0.65))
        for poly, k in zip(o.data.polygons, o.data.attributes["part"].data):
            poly.material_index = k.value
    objects.append(groom)
    rig.attach(groom, arm, "Head")
    for eye, side in eyes(H, level):
        objects.append(eye)
        rig.attach(eye, arm, "eye_" + side)
    keratin = studio.simple("Horn", (0.188, 0.078, 0.052), 0.46)
    edge = studio.simple("Nail edge", (0.059, 0.025, 0.011), 0.64)
    for nail in nails if level < 2 else []:
        nail.data.materials[0] = keratin
        nail.data.materials.append(edge)
        for poly in nail.data.polygons:
            poly.material_index = int(poly.index // 10 == 7)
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
    delta = {key: expression.displacement(key, H, R, rest) for key in names}
    if names:
        whiskers = split_groom(groom, H, delta)
        # The copy already carries the same Head weights and armature.
        objects.append(whiskers)
    for obj in objects:
        if names and obj.name.startswith("Eye "):
            eye_targets(obj, names)
    for obj in parts:
        rig.attach(obj, arm, "Head")
        start = obj["start"]
        tree = index(H[start : start + (2977 if start == 14062 else 4412)])
        ids = np.array([start + tree.find(v.co)[1] for v in obj.data.vertices])
        keys(obj, delta, ids)
        objects.append(obj)
    original = index([v.co[:] for v in o.data.vertices])
    ids = bake.source_indices(o.data)
    room = BUDGETS[level] - sum(triangles(item) for item in objects[1:])
    print("Skin target", room, "available", triangles(o), flush=True)
    reduce(o, room)
    ids = np.array([ids[original.find(v.co)[1]] for v in o.data.vertices])
    weights_by_vertex = rig.skin_weights(o, ids, len(H), joints, indices, weights)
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
    body, source = split_face(o, ids)
    objects.append(body)
    mouth_shadows(o, parts)
    if names:
        keys(o, delta, source)
    for item in sc.objects:
        if item not in objects + [arm]:
            item.hide_render = True
    if sitting:
        rig.sit(arm)
    else:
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
    path = out / (("dad_seated" if sitting else "dad") + f"_L{level}.glb")
    # A live scene may hold this path. Publish only the inspected GLB,
    # after restoring the default pose and appending the extra animation.
    with TemporaryDirectory(dir=out) as folder:
        pending = Path(folder) / path.name
        bpy.ops.export_scene.gltf(
            filepath=str(pending),
            export_format="GLB",
            export_vertex_color="ACTIVE",
            use_selection=True,
            export_animations=not sitting,
            export_animation_mode="ACTIVE_ACTIONS",
            export_current_frame=sitting,
            export_force_sampling=False,
            export_optimize_animation_size=False,
            export_morph_normal=False,
            export_try_sparse_sk=True,
            export_yup=True,
            export_def_bones=False,
        )
        serialize_pose(pending, arm, sitting, hem_motion)
        if not sitting:
            import travelling

            travelling.add(pending, arm, walk, body, dad.NAME)
        inspect(pending)
        pending.replace(path)
        pending.with_suffix(".json").replace(path.with_suffix(".json"))


def eye_targets(o, names):
    from mathutils import Matrix

    side = o.name[-1].upper()
    p = np.array([v.co for v in o.data.vertices])
    c = (p.min(0) + p.max(0)) * 0.5
    o.shape_key_add(name="Basis")
    for name in names:
        if not name.endswith("_" + side):
            continue
        key = name[:-2]
        if key == "PupilDilate":
            d = p - c
            r = np.linalg.norm(d[:, [0, 2]], axis=1)
            d[:, [0, 2]] *= 1 + 0.58 * (1 - smooth(0.0019, 0.0048, r[:, None]))
            d = norm(d) * np.linalg.norm(p - c, axis=1)[:, None]
        elif key.startswith("eyeLook"):
            sign = 1 if side == "L" else -1
            axis, angle = {
                "eyeLookIn": ("Z", -sign * 0.45),
                "eyeLookOut": ("Z", sign * 0.45),
                "eyeLookDown": ("X", 0.42),
                "eyeLookUp": ("X", -0.43),
            }[key]
            d = (p - c) @ np.array(Matrix.Rotation(angle, 3, axis)).T
        else:
            continue
        k = o.shape_key_add(name=name, from_mix=False)
        k.value = 0
        k.data.foreach_set("co", (c + d).astype("f").ravel())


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
