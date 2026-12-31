"""Indexed surfaces and swept sections. UVs are measured along the grain."""

import math

import bmesh
import bpy
import numpy as np
from mathutils import Vector


def link(name, data):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def colour(mesh, name, rgb):
    attr = mesh.color_attributes.new(name, "FLOAT_COLOR", "POINT")
    rgba = np.ones((len(mesh.vertices), 4), np.float32)
    rgba[:, :3] = rgb
    attr.data.foreach_set("color", rgba.ravel())


def mesh(name, material, points, faces, uv, tint=1, wet=None):
    """`uv` is per vertex, or per face corner where a sheet meets its own edge."""
    data = bpy.data.meshes.new(name)
    data.vertices.add(len(points))
    data.vertices.foreach_set("co", np.asarray(points, np.float32).ravel())
    faces = np.asarray(faces, np.int32)
    data.loops.add(faces.size)
    data.loops.foreach_set("vertex_index", faces.ravel())
    data.polygons.add(len(faces))
    data.polygons.foreach_set("loop_start", np.arange(len(faces), dtype=np.int32) * faces.shape[1])
    data.polygons.foreach_set("use_smooth", np.ones(len(faces), bool))
    data.update()
    uv_layer = data.uv_layers.new()
    uv = np.asarray(uv, np.float32)
    uv_layer.data.foreach_set("uv", (uv if len(uv) == faces.size else uv[faces.ravel()]).ravel())
    colour(data, "tint", tint)
    if wet is not None:
        colour(data, "wet", wet)
    data.color_attributes.active_color_index = 0
    data.color_attributes.render_color_index = 0
    data.materials.append(material)
    return link(name, data)


class Batch:
    def __init__(self, *, weld=False):
        self.weld = weld
        self.v = []
        self.uv = []
        self.f = []
        self.c = []

    def grid(self, p, tint, uv=None):
        p = np.asarray(p)
        m, n = p.shape[:2]
        start = len(self.v)
        self.v.extend(p.reshape(-1, 3))
        self.c.extend(np.broadcast_to(tint, p.shape).reshape(-1, 3))
        if uv is None:
            uv = np.stack(np.meshgrid(np.linspace(0, 1, n), np.linspace(0, 1, m)), axis=-1)
        self.uv.extend(uv.reshape(-1, 2))
        for j in range(m - 1):
            for i in range(n - 1):
                a = start + j * n + i
                self.f.extend(((a, a + 1, a + n + 1), (a, a + n + 1, a + n)))

    def tube(self, path, radius, tint, sides=7, scale=1, caps=True, rough=0):
        path = np.asarray(path, float)
        axis = np.empty_like(path)
        axis[1:-1] = path[2:] - path[:-2]
        axis[0], axis[-1] = path[1] - path[0], path[-1] - path[-2]
        # A closed reed has a single tangent at its join and no cut faces.
        loop = self.weld and len(path) > 3 and np.linalg.norm(path[-1] - path[0]) < 1e-7
        if loop:
            axis[0] = axis[-1] = path[1] - path[-2]
        axis /= np.linalg.norm(axis, axis=1, keepdims=True).clip(1e-8)
        # Parallel transport keeps the seam on the same side through a bend.
        tangent = Vector(axis[0]).orthogonal().normalized()
        basis = []
        for a in axis:
            v = Vector(a)
            tangent = (tangent - v * tangent.dot(v)).normalized()
            basis.append(tuple(tangent))
        u = np.asarray(basis)[:, None, :]
        if loop:
            u[-1] = u[0]
        v = np.cross(axis[:, None, :], u)
        angle = np.linspace(0, 2 * math.pi, sides + 1)[None, :, None]
        direction = u * np.cos(angle) + v * np.sin(angle)
        distance = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        rad = np.broadcast_to(radius, len(path))[:, None, None]
        uneven = 1 + rough * (np.sin(3 * angle + distance[:, None, None] * 4) + 0.6 * np.cos(7 * angle - 1.3))
        p = path[:, None, :] + direction * rad * uneven
        uv = np.stack(np.meshgrid(angle.ravel() * rad.mean(), distance), axis=-1) * scale
        if loop:
            # Repeat a whole number of grain tiles along the circumference.
            uv[..., 1] *= max(1, round(distance[-1] * scale)) / (distance[-1] * scale)
        c = np.broadcast_to(tint, p.shape)
        start = len(self.v)
        self.grid(p, c, uv)
        if caps and not loop:
            for end in (0, -1):
                a = start if end == 0 else start + (len(path) - 1) * (sides + 1)
                k = len(self.v)
                self.v.append(path[end])
                self.uv.append(uv[end, sides // 2])
                self.c.append(c[end, 0])
                for i in range(sides):
                    self.f.append((k, a + i + 1, a + i) if end == 0 else (k, a + i, a + i + 1))

    def make(self, name, material, origin=None):
        points = self.v if origin is None else np.asarray(self.v) - origin
        obj = mesh(name, material, points, self.f, self.uv, self.c)
        if self.weld:
            # Keep UV splits on loops but let both sides share a smooth normal.
            edit = bmesh.new()
            edit.from_mesh(obj.data)
            bmesh.ops.remove_doubles(edit, verts=list(edit.verts), dist=1e-6)
            edit.to_mesh(obj.data)
            edit.free()
            obj.data.update()
        if origin is not None:
            obj.location = origin
        return obj


def unit(angle):
    return np.array([math.cos(angle), math.sin(angle), 0.0])
