"""Lift guard hairs above the baked undercoat. Coordinates are in metres."""

from pathlib import Path

import bpy
import kit
import numpy as np
from goat_rig import weights


def atlas(folder):
    """Sixteen staggered locks. Every strand tapers off inside its own gutter."""
    rng = np.random.default_rng(810)
    size = 512
    mask = np.zeros((size, size), dtype="f")
    grey = np.ones_like(mask)
    u, v = np.meshgrid(np.arange(128) / 127, np.arange(128) / 127)
    for k in range(16):
        region = np.s_[128 * (k // 4) : 128 * (k // 4 + 1), 128 * (k % 4) : 128 * (k % 4 + 1)]
        strip = mask[region]
        count = 30 if k < 8 else 13 if k < 14 else 4
        if k >= 12:
            # A narrow continuous core survives filtering at the outline.
            pos = 0.50 + 0.09 * np.sin(v * 3 + k)
            width = (0.191 if k < 14 else 0.069) * np.maximum(0, 1 - v / 0.96) ** 0.71
            strip[:] = np.clip(0.5 + 127 * (width - abs(u - pos)), 0, 1)
            count = 4 if k < 14 else 2
        for _ in range(count):
            t = v / rng.uniform(0.55, 0.97)
            dx = (
                u - rng.uniform(0.14, 0.86) - rng.uniform(-0.12, 0.12) * v - rng.uniform(-0.12, 0.12) * np.sin(v * 3.14)
            )
            r = rng.uniform(0.006, 0.014) * (1 - t**2)
            a = np.clip(0.5 + 127 * (r - abs(dx)), 0, 1)
            grey[region][a > 0] = rng.uniform(0.55, 1)
            np.maximum(strip, a, out=strip)
    kit._save("guard", np.repeat(grey[:, :, None], 3, axis=2), str(folder), True, mask)
    image = bpy.data.images.load(str(Path(folder) / "guard.png"))
    mat = bpy.data.materials.new("Guard hairs")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = nodes["Principled BSDF"]
    shader.inputs["Roughness"].default_value = 0.7
    shader.inputs["Specular IOR Level"].default_value = 0.055
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = image
    tint = nodes.new("ShaderNodeVertexColor")
    tint.layer_name = "Color"
    mul = nodes.new("ShaderNodeMix")
    mul.data_type, mul.blend_type = "RGBA", "MULTIPLY"
    mul.inputs["Factor"].default_value = 1
    links.new(tex.outputs["Color"], mul.inputs["A"])
    links.new(tint.outputs["Color"], mul.inputs["B"])
    links.new(mul.outputs["Result"], shader.inputs["Base Color"])
    cut = nodes.new("ShaderNodeMath")
    cut.operation = "ROUND"
    links.new(tex.outputs["Alpha"], cut.inputs[0])
    links.new(cut.outputs[0], shader.inputs["Alpha"])
    return mat


def unit(v):
    return v / np.linalg.norm(v, axis=1, keepdims=True).clip(1e-9)


def groom(doe, obj, rig, guard):
    """Layer two lengths over the pelt. Each card follows its root in the skin."""
    n = (7280, 1900, 380, 0)[doe.level]
    if not n:
        return
    rng = np.random.default_rng(320)
    me = obj.data
    me.calc_loop_triangles()
    tri = np.array([t.vertices[:] for t in me.loop_triangles])
    loops = np.array([t.loops[:] for t in me.loop_triangles])
    points = np.array([v.co[:] for v in me.vertices])
    normals = np.array([v.vector[:] for v in me.corner_normals])
    uv = np.array([v.uv[:] for v in me.uv_layers[0].data])
    areas = np.array([t.area for t in me.loop_triangles])
    parts = np.array([name.split(".")[0] for name, _, _ in doe.parts])[tri[:, 0]]
    x, y, z = points[tri].mean(axis=1).T
    # Keep the low, combed hair in the bake. Only the raised fringe
    # needs cards. Keep the lids clear and root the ear hairs near the rim.
    around = np.array([u for _, _, u in doe.parts])[tri[:, 0]]
    # Cover the shoulders of each contour as well as its apex. From
    # below, the sweep across the back is seen well off the centreline.
    body = parts == "body"
    crest = body & (z > 0.39) & (x < 0.19)
    mane = body & (x >= 0.19) & (abs(y) < 0.066)
    belly = body & (z < 0.226)
    thighs = (parts == "hind") & (x < -0.17) & (z > 0.155)
    crown = (parts == "face") & (z > 0.607) & (x < 0.395)
    cheeks = (parts == "face") & (abs(y) > 0.069) & (z < 0.545) & (x < 0.406)
    rim = (parts == "ear") & (abs(np.sin(around * 2 * np.pi)) < 0.61)
    beard = (parts == "jaw") & (z < 0.467) & (x > 0.466) & (x < 0.496) & (abs(y) < 0.015)
    density = np.select(
        [crest, mane, belly, thighs, crown, cheeks, rim, beard, parts == "tail"],
        [1.9, 1.45, 1.05, 1.35, 6.3, 3.4, 5.5, 10, 8],
        0.0,
    )
    vibrissae = (parts == "face") & (x > 0.485) & (abs(y) > 0.031) & (z > 0.487) & (z < 0.516)
    density[vibrissae] = 0.67
    prob = areas * density
    pick = rng.choice(len(tri), n, p=prob / prob.sum())
    if doe.level:
        # Random thinning otherwise leaves a lone hair at L2.
        count = (0, 36, 16)[doe.level]
        pick[:count] = rng.choice(np.flatnonzero(beard), count)
    faces = tri[pick]
    corners = loops[pick]
    part = parts[pick]
    bary = rng.dirichlet([1, 1, 1], size=n)

    def sample(data):
        return np.einsum("ij,ijk->ik", bary, data)

    root = sample(points[faces])
    normal = unit(sample(normals[corners]))
    tex = sample(uv[corners])
    image = next(
        node.image
        for node in me.materials[0].node_tree.nodes
        if node.type == "TEX_IMAGE" and node.image.name.startswith("goat_color")
    )
    w, h = image.size
    pixels = np.empty(w * h * 4, dtype="f")
    image.pixels.foreach_get(pixels)
    pigment = pixels.reshape(h, w, 4)[(h * tex[:, 1]).astype(int), (w * tex[:, 0]).astype(int), :3]
    x, y, z = root.T
    # Blender stores the bytes of an sRGB PNG in transfer space.
    pigment = np.where(pigment <= 0.04045, pigment / 12.92, ((pigment + 0.055) / 1.055) ** 2.4)
    whisker = vibrissae[pick]
    tail, ear, face = part == "tail", part == "ear", part == "face"
    chin = beard[pick]
    neck = (part == "body") & (x > 0.21)
    fringe_body = (part == "body") | (part == "hind")
    # Hair lies caudally over the ribs, falling to the keel at the chest.
    flow = np.tile([-1.0, 0.0, -0.6], (n, 1))
    flow[neck] = [-0.6, 0, -1.1]
    flow[belly[pick]] = [-0.58, 0, -1]
    flow[part == "hind"] = [-0.48, 0, -1]
    # The brush fans up from the shaft. Keep it full when the tail
    # bone tips back as she gathers her feet.
    flow[tail] = [0.32, 0, 1]
    flow[tail, 1] = 15 * y[tail]
    flow[chin] = [0.23, 0.09, -1]
    flow[chin, 1] = 0.12 - y[chin] * 18
    flow[ear] = np.stack([np.zeros(ear.sum()), np.sign(y[ear]), 0.22 * np.ones(ear.sum())], axis=1)
    flow[face] = [-1, 0, -0.17]
    flow += rng.normal(0, 0.115, (n, 3))
    tangent = unit(flow - normal * np.sum(flow * normal, axis=1, keepdims=True))
    loose = rng.random(n) < 0.29
    length = np.select(
        [chin, tail, crest[pick], mane[pick], belly[pick], thighs[pick]],
        [0.064, 0.059, 0.03, 0.029, 0.027, 0.028],
        0.011,
    )
    length *= rng.uniform(0.75, 1.37, n) * np.where(loose, 1.12, 0.76)
    axis = unit(tangent + normal * np.where(loose[:, None], 0.45, 0.235))
    # Raise neighbouring locks together and leave the undercoat flat.
    clump = 0.5 + 0.5 * np.sin(199 * x + 74 * y + 108 * z + np.sin(143 * y))
    rise = 0.34 + 0.46 * clump + 0.27 * loose
    axis[fringe_body] = unit(tangent[fringe_body] + normal[fringe_body] * rise[fringe_body, None])
    fringe = ear | face
    length[fringe] = rng.uniform(0.005, 0.010, fringe.sum())
    axis[fringe] = unit(tangent[fringe] * 1.25 + normal[fringe] + rng.normal(0, 0.34, (fringe.sum(), 3)))
    axis[chin] = unit(flow[chin] + 0.09 * normal[chin])
    axis[tail] = unit(flow[tail] + 0.47 * normal[tail])
    length[tail] *= 1.13 - 0.26 * loose[tail]
    axis[whisker] = unit(normal[whisker] + rng.normal([0.05, 0, -0.18], 0.34, (whisker.sum(), 3)))
    axis[whisker, 0] = np.clip(axis[whisker, 0], -0.35, 0.29)
    axis[whisker, 2] = np.maximum(axis[whisker, 2], -0.42)
    length[whisker] = rng.uniform(0.021, 0.037, whisker.sum())
    width = np.clip(length * 0.19, 0.0019, 0.0042) * [1, 1.3, 1.6][doe.level]
    width[fringe_body] *= 1.40
    width[tail] *= 2.4
    # Rotate around the shaft, so a grazing view still catches soft tips.
    cross = unit(np.cross(axis, normal))
    spin = rng.uniform(-0.84, 0.84, (n, 1))
    side = (np.cos(spin) * cross + np.sin(spin) * np.cross(axis, cross)) * width[:, None] / 2
    start = root - normal * 0.00038 - axis * 0.0006
    end = start + length[:, None] * axis
    vertices = np.stack([start - side, start + side, end + side, end - side], axis=1)
    ids = rng.integers(0, 8, n) + loose * rng.integers(6, 9, n)
    ids = np.minimum(ids, 13)
    # Centred, tapered blades survive filtering better at a distance
    # than the very fine locks used for the beard.
    outline = (fringe_body & (clump > 0.25)) | tail
    ids[outline] = 12 + (ids[outline] % 2)
    ids[chin] = rng.integers(7, 14, chin.sum())
    if doe.level:
        ids[chin] = 12
    ids[fringe] = rng.integers(11, 14, fringe.sum())
    ids[whisker] = rng.integers(14, 16, whisker.sum())
    tile = np.stack([ids % 4, ids // 4], axis=1)[:, None, :]
    patch = (tile + np.array([[0.01, 0.01], [0.99, 0.01], [0.99, 0.99], [0.01, 0.99]])) / 4
    pigment[chin] = [0.054, 0.035, 0.026]
    pigment[tail] = [0.016, 0.012, 0.013]
    # Warm, sun-bleached ends on the outer hairs of the dark coat.
    dark = fringe_body & (pigment[:, 0] < 0.045)
    pigment[dark] = np.clip(pigment[dark] * [1.3, 1.03, 0.87], 0.006, 0.033)
    pigment[loose & dark] += [0.003, 0.002, 0.001]
    pigment[fringe] = np.clip(pigment[fringe] * 1.64, 0.006, 0.5)
    pigment[whisker] = [0.23, 0.168, 0.098]
    tint = pigment[:, None, :] * rng.lognormal(0.17, 0.2, (n, 1, 1)) * np.array([0.86, 0.86, 1.36, 1.36])[None, :, None]
    rgba = np.ones((n, 4, 4), dtype="f")
    rgba[:, :, :3] = np.clip(tint, 0, 1)
    hair = bpy.data.meshes.new("Locks")
    hair.from_pydata(vertices.reshape(-1, 3).tolist(), [], np.arange(4 * n).reshape(-1, 4).tolist())
    hair.update()
    hair.polygons.foreach_set("use_smooth", np.ones(n, dtype=bool))
    # Roots follow the skin. At the exposed ends the lit side of each
    # round lock faces across the shaft, catching skylight as it falls.
    shading = np.repeat(normal[:, None], 4, axis=1)
    strand = unit(normal - axis * np.sum(normal * axis, axis=1, keepdims=True))
    shading[fringe_body, 2:] = strand[fringe_body, None]
    shading[dark & loose, :2] = strand[dark & loose, None]
    hair.normals_split_custom_set_from_vertices(shading.reshape(-1, 3).tolist())
    for name in ("Coat", "Marks"):
        hair.uv_layers.new(name=name).data.foreach_set("uv", patch.astype("f").ravel())
    hair.color_attributes.new("Color", "FLOAT_COLOR", "POINT").data.foreach_set("color", rgba.ravel())
    locks = bpy.data.objects.new("Guard hairs", hair)
    bpy.context.collection.objects.link(locks)
    hair.materials.append(guard)
    roots = faces[np.arange(n), bary.argmax(axis=1)]
    groups = [{"beard": 1} if beard else weights(*doe.parts[j]) for j, beard in zip(roots, chin)]
    rig.bind(locks, (g for g in groups for _ in range(4)))
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = obj
    obj.select_set(True)
    locks.select_set(True)
    bpy.ops.object.join()


def undercoat(doe, obj, maps):
    """Dry guard hairs and keratin reflect less sky than the wet eyes."""
    for name, gloss in [("Undercoat", 0.019), ("Cornea", 0.205), ("Nose", 0.49)]:
        mat = kit.pbr_material(name, maps)
        mat.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = gloss
        obj.data.materials.append(mat)
    for p in obj.data.polygons:
        part, row, _ = doe.parts[p.vertices[0]]
        if part == "face" and row >= 20:
            p.material_index = 2
        if part.startswith("eye."):
            p.material_index = 1
