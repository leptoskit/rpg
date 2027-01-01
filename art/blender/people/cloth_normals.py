"""Bake cloth normals after export and fit them to the combined, skinned poses."""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix

sys.path.insert(0, str(Path(__file__).resolve().parent))
import clip_proof
from close_hair import read


def field(doc, data, index):
    """Read a Blender scalar index or vector, including sparse position deltas."""
    acc = doc["accessors"][index]
    width = {"VEC3": 3, "SCALAR": 1}[acc["type"]]

    def rows(ref, count, kind, size):
        dtype = np.dtype({5121: "u1", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[kind])
        view = doc["bufferViews"][ref["bufferView"]]
        return np.ndarray(
            (count, size),
            dtype,
            data,
            view.get("byteOffset", 0) + ref.get("byteOffset", 0),
            (view.get("byteStride", size * dtype.itemsize), dtype.itemsize),
        )

    n, kind = acc["count"], acc["componentType"]
    result = (
        rows(acc, n, kind, width).copy()
        if "bufferView" in acc
        else np.zeros((n, width), "f")
    )
    if sparse := acc.get("sparse"):
        ids = sparse["indices"]
        indices = rows(ids, sparse["count"], ids["componentType"], 1)
        result[indices.ravel()] = rows(sparse["values"], sparse["count"], kind, width)
    return result


def add_cloth_normals(doc, data, *, lap=None, lap_blend=1.0):
    """Append NORMAL to each exported cloth target. data is the mutable BIN body.

    The seated lap may supply bind-space normals on its grid. Keep the
    ordinary mesh normals for the roll and the other parts of that draw.
    """
    for mesh in doc.get("meshes", []):
        if mesh["name"] not in {"Lap wrap", "Shoulder wrapper"}:
            continue
        for part in mesh["primitives"]:
            missing = [t for t in part.get("targets", []) if "NORMAL" not in t]
            if not missing:
                continue
            attrs = part["attributes"]
            rest = field(doc, data, attrs["POSITION"])
            normal = field(doc, data, attrs["NORMAL"])
            tri = field(doc, data, part["indices"]).reshape(-1, 3)
            surface = bpy.data.meshes.new("Cloth normal bake")
            try:
                surface.from_pydata(rest.tolist(), [], tri.tolist())
                for target in missing:
                    move = field(doc, data, target["POSITION"])
                    surface.vertices.foreach_set("co", (rest + move).ravel())
                    surface.update()
                    posed = np.empty_like(normal)
                    surface.vertices.foreach_get("normal", posed.ravel())
                    if lap is not None and mesh["name"] == "Lap wrap":
                        ids, normals = lap
                        posed[ids] = (1 - lap_blend) * posed[ids] + lap_blend * normals
                    delta = posed - normal
                    # The shoulder wrap and tie may share this draw.
                    # Preserve their authored split normals exactly.
                    moved = np.any(move != 0, axis=1)
                    active = np.unique(tri[moved[tri].any(axis=1)])
                    delta[~np.isin(np.arange(len(rest)), active)] = 0
                    if not np.isfinite(delta).all():
                        raise ValueError("Non-finite cloth normal")
                    target["NORMAL"] = len(doc["accessors"])
                    doc["accessors"].append(
                        {
                            "componentType": 5126,
                            "count": len(rest),
                            "type": "VEC3",
                            "bufferView": len(doc["bufferViews"]),
                        }
                    )
                    doc["bufferViews"].append(
                        {
                            "buffer": 0,
                            "byteOffset": len(data),
                            "byteLength": delta.nbytes,
                            "target": 34962,
                        }
                    )
                    data.extend(delta.tobytes())
            finally:
                bpy.data.meshes.remove(surface)
    doc["buffers"][0]["byteLength"] = len(data)


def samples(actor, library, mesh, joints, scaled):
    """Read only the keyed cloth tracks. A zero row cannot change the fit."""
    import wrap_clips

    _, doc, raw = read(library)
    tracks = {}
    for clip in doc["animations"]:
        for channel in clip["channels"]:
            target = channel["target"]
            if (
                target["path"] != "weights"
                or doc["nodes"][target["node"]].get("name") != mesh["name"]
            ):
                continue
            sample = clip["samplers"][channel["sampler"]]
            clock, times = wrap_clips.timeline(clip, doc, raw[8:])
            if sample["input"] != clock:
                raise ValueError("Expected cloth and joints on the same clock")
            weights = field(doc, raw[8:], sample["output"]).reshape(len(times), -1)
            tracks[clip["name"]] = (times, weights)
    if not tracks:
        raise ValueError(f"No cloth tracks for {mesh['name']}")

    scene = bpy.context.scene
    scene.render.fps = 30
    arm = clip_proof.load(scene, actor, library, set(tracks), scaled=scaled)
    # Change the skinning transforms back to the exported Y-up coordinates.
    frame = Matrix(((1, 0, 0), (0, 0, 1), (0, -1, 0))).to_4x4() @ arm.matrix_world
    # JOINTS_0 indexes the actor, whose bone order differs from the library.
    bones = [arm.pose.bones[name] for name in joints]
    inverse = [(frame @ bone.bone.matrix_local).inverted() for bone in bones]
    for name, (times, weights) in tracks.items():
        clip_proof.select_clip(scene, arm, name)
        # Give each clip one vote plus the distance travelled by its
        # controls. A long static hold must not drown out the entry fold.
        step = np.linalg.norm(np.diff(weights, axis=0), axis=1)
        mass = 1 / len(times) + (np.r_[step, 0] + np.r_[0, step]) / 2
        for t, row, importance in zip(times, weights, mass, strict=True):
            if not row.any():
                continue
            tick = float(t) * scene.render.fps / scene.render.fps_base
            scene.frame_set(int(tick), subframe=tick % 1)
            matrices = [frame @ bone.matrix @ inv for bone, inv in zip(bones, inverse)]
            yield row, np.asarray(matrices, dtype="f")[:, :3], importance


def unskin_normals(linear, posed):
    """Pull the surface normals back through the shader's inverse transpose."""
    desired = np.einsum("ijk,ij->ik", linear, posed)
    return desired / np.linalg.norm(desired, axis=1, keepdims=True).clip(1e-9)


def fit(doc, data, part, poses):
    """Minimise normal error without changing positions, clocks or the rest pose."""
    from lap_shape import accessor

    attrs = part["attributes"]
    rest = field(doc, data, attrs["POSITION"])
    normal = field(doc, data, attrs["NORMAL"])
    faces = field(doc, data, part["indices"]).reshape(-1, 3)
    joints = accessor(doc, data, attrs["JOINTS_0"])
    weights = accessor(doc, data, attrs["WEIGHTS_0"])
    shapes = part["targets"]
    offsets = np.stack([field(doc, data, t["POSITION"]) for t in shapes])
    fields = [accessor(doc, data, t["NORMAL"]) for t in shapes]
    # Accumulate the small shape × shape system. No frame × vertex cache
    # is needed even for the full seated and walking motion libraries.
    gram = np.zeros((len(shapes), len(shapes)))
    rhs = np.zeros((len(shapes), len(rest), 3))
    surface = bpy.data.meshes.new("Posed cloth")
    try:
        surface.from_pydata(rest.tolist(), [], faces.tolist())
        posed = np.empty_like(normal)
        for row, matrices, importance in poses:
            skin = (matrices[joints] * weights[:, :, None, None]).sum(axis=1)
            linear = skin[:, :, :3]
            points = rest + np.einsum("i,ijk->jk", row, offsets)
            points = np.einsum("ijk,ik->ij", linear, points) + skin[:, :, 3]
            surface.vertices.foreach_set("co", points.ravel())
            surface.update()
            surface.vertices.foreach_get("normal", posed.ravel())
            desired = unskin_normals(linear, posed)
            gram += importance * np.outer(row, row)
            rhs += importance * row[:, None, None] * (desired - normal)
    finally:
        bpy.data.meshes.remove(surface)
    prior = np.stack(fields).reshape(len(fields), -1).astype(float)
    residual = rhs.reshape(prior.shape) - gram @ prior
    result = prior + np.linalg.lstsq(gram, residual, rcond=1e-8)[0]
    if not np.isfinite(result).all():
        raise ValueError("Non-finite fitted cloth normals")
    for dest, values in zip(fields, result, strict=True):
        dest[:] = values.reshape(normal.shape)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("actors", type=Path, nargs="+")
    parser.add_argument("--scaled", action="store_true")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.output.mkdir(parents=True, exist_ok=True)
    for actor in args.actors:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        path = args.output / actor.name
        if path.exists():
            raise FileExistsError(path)
        _, doc, raw = read(actor)
        data = bytearray(raw[8:])
        add_cloth_normals(doc, data)
        (mesh,) = (
            m for m in doc["meshes"] if m["name"] in {"Lap wrap", "Shoulder wrapper"}
        )
        (part,) = mesh["primitives"]
        joints = [doc["nodes"][j]["name"] for j in doc["skins"][0]["joints"]]
        fit(doc, data, part, samples(actor, args.library, mesh, joints, args.scaled))
        clip_proof.write(path, doc, data)
        print("Fitted", path.name, flush=True)


if __name__ == "__main__":
    main()
