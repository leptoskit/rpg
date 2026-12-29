"""Bind a clip from art/motion to a dressed character without resampling it."""

import json
import struct

import numpy as np


def add_walk(doc, tail, path, scale):
    """Append only the shared walk and its foot labels, in character space."""
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    source = json.loads(raw[20 : 20 + size])
    data = memoryview(raw)[28 + size :]
    (walk,) = (a for a in source["animations"] if a["name"] == "walk")
    if any(a["name"] == "Walk" for a in doc["animations"]):
        raise ValueError("Export the stand alone before appending the walk")
    walk["name"] = "Walk"
    joints = {doc["nodes"][n]["name"]: n for n in doc["skins"][0]["joints"]}
    payload = bytearray(tail[8:])
    copied = {}

    def transfer(index, *, hips=False):
        if index in copied:
            return copied[index]
        accessor = source["accessors"][index]
        view = source["bufferViews"][accessor["bufferView"]]
        start = view.get("byteOffset", 0)
        values = data[start : start + view["byteLength"]]
        if hips:
            # art/motion stores absolute pelvis travel in metres. The
            # armature applies its own scale outside the root joint.
            if accessor["type"] != "VEC3" or accessor["componentType"] != 5126:
                raise ValueError("Expected a float pelvis track")
            values = (
                (np.frombuffer(values, dtype="<f4") / scale).astype("<f4").tobytes()
            )
        payload.extend(b"\0" * (-len(payload) % 4))
        accessor["bufferView"] = len(doc["bufferViews"])
        doc["bufferViews"].append({**view, "byteOffset": len(payload)})
        payload.extend(values)
        copied[index] = len(doc["accessors"])
        doc["accessors"].append(accessor)
        return copied[index]

    for channel in walk["channels"]:
        target = channel["target"]
        name = source["nodes"][target["node"]]["name"]
        target["node"] = joints[name]
        sampler = walk["samplers"][channel["sampler"]]
        sampler["input"] = transfer(sampler["input"])
        hips = (name, target["path"]) == ("pelvis", "translation")
        sampler["output"] = transfer(sampler["output"], hips=hips)
    payload.extend(b"\0" * (-len(payload) % 4))
    doc["animations"].append(walk)
    doc["asset"]["copyright"] = source["asset"]["copyright"]
    doc["buffers"][0]["byteLength"] = len(payload)
    return struct.pack("<I4s", len(payload), b"BIN\0") + payload
