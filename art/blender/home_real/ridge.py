"""Small, untextured section of the actual roof for placing the goat's hooves."""

import json
import math

import bpy
import courses
import numpy as np
from mathutils.bvhtree import BVHTree
from place.geometry import Batch
from survey import AT

ROUTE = ("roof_back", "roof_corner", "roof_edge")


def export(out):
    from houses import MAIN

    straw, frame = Batch(), Batch()
    courses.build(straw, frame, 0, True, MAIN)
    origin = np.array(AT["roof_edge"])
    vertices, faces = [], []
    for part in (straw, frame):
        # Keep whole faces within a metre of either leg of the walk.
        points = np.asarray(part.v) - origin
        x, y, z = points.T
        near = (z > -1.4) & ((abs(x) < 1.1) & (y > -1.15) | (abs(y - 3.4) < 1.1) & (x > -1.1) & (x < 12.1))
        tri = np.asarray(part.f)
        ids, remap = np.unique(tri[near[tri].any(axis=1)], return_inverse=True)
        faces.extend(remap.reshape(-1, 3) + len(vertices))
        vertices.extend(points[ids])
    mesh = bpy.data.meshes.new("ridge")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("ridge", mesh))
    path = out / "roof_edge.glb"
    bpy.ops.export_scene.gltf(filepath=str(path), export_format="GLB", export_normals=False, export_animations=False)
    tree = BVHTree.FromPolygons(vertices, faces, all_triangles=True)

    def height(x, y):
        hit = tree.ray_cast((x, y, 2), (0, 0, -1))[0]
        if hit is None:
            raise ValueError(f"No roof under {(x, y)}")
        return round(hit.z, 5)

    report = {"village_origin": origin.tolist(), "glTF_axes": ["east", "up", "south"], "anchors": {}}
    for name in ROUTE:
        x, y, z = np.array(AT[name]) - origin
        report["anchors"][name] = {"gltf": [x, z, -y], "top_relative_to_edge_m": height(x, y)}
    for side in (-1, 1):
        samples = [(side * dx, height(side * dx, 0)) for dx in (0.05, 0.15, 0.25, 0.4, 0.65, 0.9)]
        slope = np.polyfit(*zip(*samples[2:], strict=True), 1)[0]
        report["west" if side < 0 else "east"] = {
            "sample_x_z": samples,
            "pitch_degrees": round(math.degrees(math.atan(abs(slope))), 2),
        }
    (out / "roof_edge.json").write_text(json.dumps(report, indent=2) + "\n")
    print("Ridge", path.stat().st_size, "bytes", report)
