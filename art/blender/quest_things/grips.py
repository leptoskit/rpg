"""Rest-skin contact fixtures. All placement math is in metres and glTF hand space."""

import hashlib

import bpy
import gpu_textures
import numpy as np
from mathutils import Matrix
from place.geometry import mesh

HANDS = {
    "boy": "boy-real/cotton01/shipping/boy/boy_L0.glb",
    "dad": "dad-carve/shipping/dad/dad_L0.glb",
    "mum": "mum-real/worn02/game/mum_L0.glb",
}
SKIN_SOURCES = {
    "boy": "boy-real/fitted01/boy_L0.glb",
    "dad": "dad-ready/dad_L0.glb",
    "mum": "mum-real/release/final/mum_L0.glb",
}
TO_GAME = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]])


def unit(v):
    return v / np.linalg.norm(v)


def read(art, who, *, textures=False):
    path = art / HANDS[who]
    doc, b = gpu_textures.read(path)

    def view(i):
        v = doc["bufferViews"][i]
        start = v.get("byteOffset", 0)
        return memoryview(b)[start : start + v["byteLength"]]

    def acc(i):
        a = doc["accessors"][i]
        kind = {5126: "<f4", 5123: "<u2", 5125: "<u4", 5121: "u1"}[a["componentType"]]
        width = {"VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16, "SCALAR": 1}[a["type"]]
        return np.ndarray((a["count"], width), kind, view(a["bufferView"]), a.get("byteOffset", 0))

    sk = doc["skins"][0]
    rest = np.linalg.inv(acc(sk["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1))
    joints = {doc["nodes"][i]["name"]: m.astype(float) for i, m in zip(sk["joints"], rest, strict=True)}
    body = next(m for m in doc["meshes"] if m["name"] == "Body")["primitives"][0]
    pos = acc(body["attributes"]["POSITION"])
    uv = acc(body["attributes"]["TEXCOORD_0"]) * [1, -1] + [0, 1]
    faces = acc(body["indices"]).reshape(-1, 3)
    mat = doc["materials"][body["material"]]
    pbr = mat["pbrMetallicRoughness"]
    maps = {}
    if textures:
        # Keep shipping vertices and joint frames. Blender needs the source PNGs.
        source, data = gpu_textures.read(art / SKIN_SOURCES[who])
        originals = {image["name"]: image for image in source["images"]}
        for name, slot in [
            ("color", pbr["baseColorTexture"]),
            ("normal", mat["normalTexture"]),
            ("orm", pbr["metallicRoughnessTexture"]),
        ]:
            texture = doc["textures"][slot["index"]]
            key = doc["images"][texture["extensions"]["KHR_texture_basisu"]["source"]]["name"]
            buf = source["bufferViews"][originals[key]["bufferView"]]
            start = buf.get("byteOffset", 0)
            maps[name] = data[start : start + buf["byteLength"]]
    return joints, pos, uv, faces, maps, hashlib.sha256(path.read_bytes()).hexdigest()


def skin(folder, who, maps):
    import kit

    images = {}
    for name, data in maps.items():
        path = folder / f"{who}_{name}.png"
        path.write_bytes(data)
        image = bpy.data.images.load(str(path), check_existing=True)
        if name != "color":
            image.colorspace_settings.name = "Non-Color"
        images[name] = image
    mat = kit.pbr_material(who, images)
    for n in mat.node_tree.nodes:
        if n.type == "VERTEX_COLOR":
            n.layer_name = "tint"
        if n.type == "BSDF_PRINCIPLED":
            n.inputs["IOR"].default_value = 1.42
            n.inputs["Specular IOR Level"].default_value = 0.254
    return mat


def fit(hand, asset, side, contact, material=None, *, pair=True):
    joints, pos, uv, faces, _, _ = hand
    sign = 1 if side == "l" else -1
    wrist = joints["hand_" + side]
    origin = wrist[:3, 3]

    def joint(name):
        return joints[name + "_" + side][:3, 3]

    forward = unit(joint("middle_01") - origin)
    across = unit(joint("index_01") - joint("pinky_01"))
    palm = unit(np.cross(forward, across)) * sign
    across = unit(np.cross(palm, forward)) * sign
    span = np.linalg.norm(joint("index_01") - joint("pinky_01"))
    angle = (0.44 if asset == "shy" else 0.015) if pair else 0
    # A palm faces up. Its thumb lies on the outside of the two-hand cradle.
    normal = np.array([sign * np.sin(angle), 0, np.cos(angle)])
    ahead = np.array([0.0, 1.0, 0.0])
    radial = np.cross(normal, ahead) * sign
    rotation = np.column_stack((ahead, radial, normal)) @ np.array([forward, across, palm])
    local = (pos - origin) @ rotation.T
    keep = (local[:, 1] > -span * 3.9) & (np.linalg.norm(local, axis=1) < span * 4.4)
    faces = faces[keep[faces].all(axis=1)]
    ids, faces = np.unique(faces.ravel(), return_inverse=True)
    faces = faces.reshape(-1, 3)
    xyz = local[ids]
    middle = (joint("middle_01") - origin) @ rotation.T
    offsets = np.array([-sign * span * 1.03 if pair else 0, -middle[1] * 0.92, 0.0])
    xyz += offsets
    # Translate only along the up axis until a skin vertex touches the
    # actual underside. Ignore the foliage above the soil line.
    distances = []
    for x, y, z in xyz:
        hit = contact.ray_cast((x, y, -0.18), (0, 0, 1), 0.21)[0]
        if hit is not None:
            distances.append(hit.z - z)
    if not distances:
        raise ValueError(f"No support for {asset} on {side}")
    offsets[2] = min(distances) + (0.0022 if asset == "shy" else 0)
    xyz[:, 2] += offsets[2]
    if material is not None:
        mesh("proof_hand_" + side, material, xyz, faces, uv[ids])
    world = np.eye(4)
    world[:3, :3] = TO_GAME @ rotation @ wrist[:3, :3]
    world[:3, 3] = TO_GAME @ offsets
    rel = np.linalg.inv(world)
    q = Matrix(rel.tolist()).to_quaternion()
    return {"joint": "hand_" + side, "translation": rel[:3, 3].tolist(), "rotation_xyzw": [q.x, q.y, q.z, q.w]}


def underside(asset, batch):
    from mathutils.bvhtree import BVHTree

    vertices = np.asarray(batch.v)
    faces = np.asarray(batch.f)
    if asset == "shy":
        # Clod only. Thin roots flex between the fingers.
        faces = faces[: batch.clod_faces]
    if asset == "fish":
        faces = faces[(vertices[faces, 0] < 0.019).all(axis=1)]
    return BVHTree.FromPolygons(vertices, faces, all_triangles=True)
