"""Append the straight two-step cycle while retaining the complete captured take."""

import json
import struct

import bpy
import numpy as np
import stride
from sculpt import smooth


def add(path, arm, take, body, profile, *, finish_clips=None):
    """Call finish_clips(doc, store, arm) after both walks, before packing the GLB."""
    raw = path.read_bytes()
    boundary = 20 + struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:boundary])
    data = bytearray(raw[boundary + 8 :])
    (source,) = doc["animations"]
    if source["name"] != "Walk":
        raise ValueError("The capture must be the only clip before adding a cycle")
    source["name"] = "Walk take"
    cycle = {"name": "Walk", "samplers": [], "channels": []}
    doc["animations"].insert(0, cycle)
    sc = bpy.context.scene
    # The fitted right hip brings the bare toes into contact on the
    # forward swing. Release the heel before the next planted step.
    clip = stride.clips(
        sc,
        arm,
        take.copy(),
        body,
        None,
        profile.NAME,
        toe_lift=getattr(profile, "TOE_LIFT", 0.0),
    )
    times = np.linspace(0, clip.frame_range[1] / sc.render.fps, 37)

    def store(a, kind):
        a = np.asarray(a, dtype="<f4")
        if kind == "SCALAR":
            a = a.reshape(-1, 1)
        view = len(doc["bufferViews"])
        doc["bufferViews"].append(
            {"buffer": 0, "byteOffset": len(data), "byteLength": a.nbytes}
        )
        data.extend(a.tobytes())
        doc["accessors"].append(
            {
                "bufferView": view,
                "componentType": 5126,
                "type": kind,
                "count": len(a),
                "min": a.min(0).tolist(),
                "max": a.max(0).tolist(),
            }
        )
        return len(doc["accessors"]) - 1

    timeline = store(times, "SCALAR")
    skeleton = arm.pose.bones
    channels = source["channels"]
    tracks = [[] for _ in channels]
    for t in times:
        frame = float(t * sc.render.fps)
        sc.frame_set(int(frame), subframe=frame - int(frame))
        for samples, c in zip(tracks, channels):
            target = c["target"]
            if target["path"] == "weights":
                continue
            b = skeleton[doc["nodes"][target["node"]]["name"]]
            local = b.parent.matrix.inverted() @ b.matrix
            if target["path"] == "translation":
                samples.append(list(local.translation))
            else:
                assert target["path"] == "rotation"
                q = local.to_quaternion()
                value = np.array([q.x, q.y, q.z, q.w])
                if samples and value @ samples[-1] < 0:
                    value = -value
                samples.append(value)

    for c, values in zip(channels, tracks):
        kind = c["target"]["path"]
        if kind == "weights":
            # Use the same phase and the same easing as the blended skeleton.
            original = source["samplers"][c["sampler"]]["output"]
            a = doc["accessors"][original]
            view = doc["bufferViews"][a["bufferView"]]
            offset = view.get("byteOffset", 0) + a.get("byteOffset", 0)
            node = doc["nodes"][c["target"]["node"]]
            count = len(doc["meshes"][node["mesh"]]["weights"])
            hem = (
                np.frombuffer(data, dtype="<f4", count=a["count"], offset=offset)
                .reshape(-1, count)
                .copy()
            )
            values = hem[155:192].copy()
            values[-9:] += (hem[147:156] - values[-9:]) * smooth(
                183, 191, np.arange(183, 192)
            )[:, None]
            assert np.allclose(values[0], values[-1])
        fmt = {"rotation": "VEC4", "translation": "VEC3", "weights": "SCALAR"}[kind]
        cycle["channels"].append(
            {"target": c["target"], "sampler": len(cycle["samplers"])}
        )
        cycle["samplers"].append(
            {"input": timeline, "output": store(values, fmt), "interpolation": "LINEAR"}
        )
    if finish_clips is not None:
        finish_clips(doc, store, arm)
    doc["buffers"][0]["byteLength"] = len(data)
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    path.write_bytes(
        struct.pack(
            "<4sIII4s", b"glTF", 2, len(header) + len(data) + 28, len(header), b"JSON"
        )
        + header
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )
