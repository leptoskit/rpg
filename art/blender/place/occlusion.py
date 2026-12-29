"""Store local visibility separately from albedo, once per shared mesh."""

import math

import bpy
import gpu_textures
import numpy as np
from mathutils.bvhtree import BVHTree
from place.earth import png


def hemisphere(samples):
    """Cosine-weighted directions around local +Z."""
    for i in range(samples):
        r = math.sqrt((i + 0.5) / samples)
        angle = i * 2.39996323
        yield r * math.cos(angle), r * math.sin(angle), math.sqrt(1 - r * r)


def store(mesh, visibility):
    uv = np.empty((len(mesh.vertices), 2), dtype=np.float32)
    uv[:, 0] = (0.5 + 255 * visibility) / 256
    uv[:, 1] = 0.5
    ids = np.empty(len(mesh.loops), np.int32)
    mesh.loops.foreach_get("vertex_index", ids)
    mesh.uv_layers.new(name="visibility").data.foreach_set("uv", uv[ids].ravel())
    mesh.uv_layers.active_index = 0
    return uv[:, 0]


def bake(movable, *, radius=1e18):
    # Trace only the object itself, including its interior. Props may travel.
    directions = list(hemisphere(32))
    done = set()
    for name in sorted(movable):
        obj = bpy.data.objects[name]
        mesh = obj.data
        if mesh in done:
            continue
        done.add(mesh)
        tree = BVHTree.FromPolygons(
            [v.co for v in mesh.vertices], [f.vertices[:] for f in mesh.polygons], all_triangles=True
        )
        visibility = np.ones(len(mesh.vertices))
        for i, vertex in enumerate(mesh.vertices):
            n = vertex.normal.copy()
            if n.length_squared < 1e-8:
                continue
            p = vertex.co + n * 0.00045
            u = n.orthogonal().normalized()
            v = n.cross(u)
            visible = sum(tree.ray_cast(p, x * u + y * v + z * n, radius)[0] is None for x, y, z in directions)
            visibility[i] = visible / len(directions)
        coordinate = store(mesh, visibility)
        if name in ("basket_1", "drum", "pot_1", "stool_guest"):
            print(name, "self visibility 5/50/95", np.percentile(coordinate, [5, 50, 95]).round(3), flush=True)


def bind(path, movable=(), *, material=None):
    # glTF has no vertex occlusion attribute. Sampling a single linear ramp
    # with UV1.x preserves the full interpolated result on all four levels.
    ramp = path.parent / "prop_visibility.png"
    png(ramp, np.broadcast_to(np.linspace(0, 1, 256)[None, :, None], (256, 256, 3)))
    pixels = ramp.read_bytes()
    doc, blob = gpu_textures.read(path)
    doc["bufferViews"].append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(pixels)})
    doc["buffers"][0]["byteLength"] = len(blob) + len(pixels)
    doc["images"].append({"name": ramp.stem, "bufferView": len(doc["bufferViews"]) - 1, "mimeType": "image/png"})
    doc["samplers"].append({"minFilter": 9729, "magFilter": 9729, "wrapS": 33071, "wrapT": 33071})
    doc["textures"].append({"source": len(doc["images"]) - 1, "sampler": len(doc["samplers"]) - 1})
    ao = {"index": len(doc["textures"]) - 1, "texCoord": 1}
    isolated = {}
    meshes = {n["mesh"] for n in doc["nodes"] if n["name"] in movable}
    if material is not None:
        (index,) = (i for i, mat in enumerate(doc["materials"]) if mat["name"] == material)
        mat = doc["materials"][index]
        # Thin fibres pass part of the light through the adjacent blade.
        transmission = mat.get("extensions", {}).get("KHR_materials_diffuse_transmission", {})
        mat["occlusionTexture"] = {**ao, "strength": 1 - transmission.get("diffuseTransmissionFactor", 0)}
    for i in sorted(meshes):
        for prim in doc["meshes"][i]["primitives"]:
            if "TEXCOORD_1" not in prim["attributes"]:
                raise ValueError(f"Missing visibility on {doc['meshes'][i]['name']}")
            old = prim["material"]
            if old not in isolated:
                mat = doc["materials"][old]
                isolated[old] = len(doc["materials"])
                doc["materials"].append({**mat, "name": mat["name"] + " movable", "occlusionTexture": ao})
            prim["material"] = isolated[old]
    gpu_textures.write(path, doc, blob + pixels)
