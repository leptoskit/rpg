"""Write a set of clips on a bare skeleton, read one back, and put clips on a character for a look."""

import json
import struct

import numpy as np
from scipy.spatial.transform import Rotation, Slerp
from skeleton import HELPERS, accessor

RATE = 30


class Writer:
    def __init__(self):
        self.data = bytearray()
        self.views, self.accessors = [], []

    def add(self, rows, kind, normalized=False, bounds=False):
        rows = np.asarray(rows)
        packed = (np.round(rows * np.iinfo(kind).max) if normalized else rows).astype(
            kind
        )
        self.data += b"\0" * (-len(self.data) % 4)
        self.views.append(
            {"buffer": 0, "byteOffset": len(self.data), "byteLength": packed.nbytes}
        )
        self.data += packed.tobytes()
        width = 1 if rows.ndim == 1 else rows.shape[1]
        a = {
            "bufferView": len(self.views) - 1,
            "componentType": {"<f4": 5126, "<i2": 5122}[kind],
            "count": len(rows),
            "type": {1: "SCALAR", 3: "VEC3", 4: "VEC4", 16: "MAT4"}[width],
        }
        if normalized:
            a["normalized"] = True
        if bounds:
            a["min"] = np.atleast_1d(packed.min(0)).astype(float).tolist()
            a["max"] = np.atleast_1d(packed.max(0)).astype(float).tolist()
        self.accessors.append(a)
        return len(self.accessors) - 1


def quats(local):
    q = Rotation.from_matrix(local).as_quat()
    flip = np.cumprod(np.r_[1, np.where((q[1:] * q[:-1]).sum(1) < 0, -1, 1)])
    return q * flip[:, None]


def animation(writer, body, clip, node):
    """One clip as glTF. Bones that keep still get one key at each end."""
    frames = len(clip["hips"])
    times = np.arange(frames) * clip["step"]
    every = writer.add(times, "<f4", bounds=True)
    ends = writer.add(times[[0, -1]], "<f4", bounds=True)
    channels, samplers = [], []

    def channel(name, path, time, output):
        samplers.append({"input": time, "output": output, "interpolation": "LINEAR"})
        channels.append(
            {"sampler": len(samplers) - 1, "target": {"node": node(name), "path": path}}
        )

    for i, name in enumerate(body.names):
        if name in HELPERS or "_twist_" in name or name == "root":
            continue
        if "only" in clip and name not in clip["only"]:
            continue
        q = quats(clip["local"][:, i])
        still = np.abs(q - q[0]).max() < 2e-4
        rows = q[[0, 0]] if still else q
        channel(
            name, "rotation", ends if still else every, writer.add(rows, "<i2", True)
        )
    extras = {"labels": clip["labels"]}
    if "only" in clip:
        extras["layer"] = True
    else:
        root = body.index["root"]
        place = (clip["hips"] - body.head[root]) @ body.rest[root]
        channel("pelvis", "translation", every, writer.add(place, "<f4"))
    if "load" in clip:
        extras["load"] = clip["load"].attached()
        extras |= clip["load"].path()
    return {
        "name": clip["name"],
        "channels": channels,
        "samplers": samplers,
        "extras": extras,
    }


def pack(doc, data):
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    data = bytes(data) + b"\0" * (-len(data) % 4)
    size = 12 + 8 + len(text) + 8 + len(data)
    return (
        struct.pack("<4sIII4s", b"glTF", 2, size, len(text), b"JSON")
        + text
        + struct.pack("<I4s", len(data), b"BIN\0")
        + data
    )


def write(path, body, clips, credits):
    """The skeleton at rest, no mesh, and every clip. Returns the bytes each clip takes."""
    writer = Writer()
    nodes = []
    for i, (name, p) in enumerate(zip(body.names, body.parents)):
        turn = body.rest[i] if p < 0 else body.rest[p].T @ body.rest[i]
        node = {
            "name": name,
            "rotation": Rotation.from_matrix(turn).as_quat().round(7).tolist(),
            "translation": body.offset[i].round(6).tolist(),
        }
        below = [k for k, q in enumerate(body.parents) if q == i]
        if below:
            node["children"] = below
        nodes.append(node)
    inverse = np.zeros((len(nodes), 4, 4))
    inverse[:, 3, 3] = 1
    inverse[:, :3, :3] = np.swapaxes(body.rest, 1, 2)
    inverse[:, :3, 3] = -np.einsum("nji,nj->ni", body.rest, body.head)
    binds = writer.add(inverse.transpose(0, 2, 1).reshape(-1, 16), "<f4")
    animations, sizes = [], {}
    for clip in clips:
        before = len(writer.data)
        made = animation(writer, body, clip, body.index.__getitem__)
        animations.append(made)
        sizes[clip["name"]] = len(writer.data) - before + len(json.dumps(made))
    doc = {
        "asset": {"version": "2.0", "generator": "art/motion", "copyright": credits},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": nodes,
        "skins": [
            {
                "joints": list(range(len(nodes))),
                "skeleton": 0,
                "inverseBindMatrices": binds,
            }
        ],
        "accessors": writer.accessors,
        "bufferViews": writer.views,
        "animations": animations,
    }
    doc["buffers"] = [{"byteLength": len(writer.data) + (-len(writer.data) % 4)}]
    path.write_bytes(pack(doc, writer.data))
    return sizes


def read(doc, data, name, body, rate=None):
    """A clip from a file as local turns and the pelvis place, at its keys or `rate` times a second."""
    clip = next(a for a in doc["animations"] if a["name"] == name)
    tracks = {}
    for c in clip["channels"]:
        s = clip["samplers"][c["sampler"]]
        bone = doc["nodes"][c["target"]["node"]]["name"]
        tracks[bone, c["target"]["path"]] = (
            accessor(doc, data, s["input"])[:, 0].astype(float),
            accessor(doc, data, s["output"]).astype(float),
        )
    length = max(t[-1] for t, _ in tracks.values())
    keys = max((t for t, _ in tracks.values()), key=len)
    times = (
        keys
        if rate is None
        else np.linspace(0, length, max(2, round(length * rate) + 1))
    )
    local = np.empty((len(times), len(body.names), 3, 3))
    for i, (bone, p) in enumerate(zip(body.names, body.parents)):
        rest = body.rest[i] if p < 0 else body.rest[p].T @ body.rest[i]
        local[:, i] = rest
        if (bone, "rotation") in tracks:
            t, q = tracks[bone, "rotation"]
            local[:, i] = Slerp(t, Rotation.from_quat(q))(times).as_matrix()
    t, place = tracks["pelvis", "translation"]
    place = np.stack([np.interp(times, t, place[:, k]) for k in range(3)], 1)
    root = body.index["root"]
    hips = place @ body.rest[root].T + body.head[root]
    return times, local, hips, clip.get("extras", {}).get("labels", [])


def dress(path, body, clips):
    """A copy of the character that carries these clips in place of its own."""
    doc = json.loads(json.dumps(body.doc))
    writer = Writer()
    writer.data = bytearray(body.data[: doc["buffers"][0]["byteLength"]])
    writer.views, writer.accessors = doc["bufferViews"], doc["accessors"]
    node = {doc["nodes"][n]["name"]: n for n in body.nodes}
    # The boy's armature is scaled, and a clip is written inside it.
    scale = np.cbrt(np.linalg.det(body.root_above[:3, :3]))
    fitted = [
        {**c, "hips": body.head[0] + (c["hips"] - body.head[0]) / scale} for c in clips
    ]
    doc["animations"] = [animation(writer, body, c, node.__getitem__) for c in fitted]
    doc["buffers"][0]["byteLength"] = len(writer.data) + (-len(writer.data) % 4)
    path.write_bytes(pack(doc, writer.data))
