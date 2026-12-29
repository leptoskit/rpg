"""Retarget-free checks of the final dressed skin against the shared adult clips."""

import json
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from close_hair import read


def stage(file, motion, output, names):
    """Copy only the requested tracks into a scratch GLB, remapping by joint name."""
    _, actor, mesh = read(file)
    _, clips, data = read(motion)

    def joints(doc, binary):
        (skin,) = doc["skins"]
        accessor = doc["accessors"][skin["inverseBindMatrices"]]
        view = doc["bufferViews"][accessor["bufferView"]]
        offset = 8 + view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
        matrices = np.frombuffer(
            binary, "<f4", offset=offset, count=16 * len(skin["joints"])
        ).reshape(-1, 16)
        return {
            doc["nodes"][i]["name"]: (i, m) for i, m in zip(skin["joints"], matrices)
        }

    person, source = joints(actor, mesh), joints(clips, data)
    if person.keys() != source.keys():
        raise ValueError("Different joint names in adult motion and actor")
    for name, (_, inverse) in person.items():
        if not np.allclose(inverse, source[name][1], atol=1e-5):
            raise ValueError(f"Rest frame mismatch at {name}")
    tracks = [a for a in clips["animations"] if a["name"] in names]
    if len(tracks) != len(names):
        raise ValueError(f"Missing adult clip in {names}")
    for track in tracks:
        for c in track["channels"]:
            target = c["target"]
            name = clips["nodes"][target["node"]]["name"]
            if target["path"] == "weights":
                node = next(
                    i for i, n in enumerate(actor["nodes"]) if n.get("name") == name
                )
                actual = actor["meshes"][actor["nodes"][node]["mesh"]]["extras"][
                    "targetNames"
                ]
                control = clips["meshes"][clips["nodes"][target["node"]]["mesh"]][
                    "extras"
                ]["targetNames"]
                if control != actual:
                    raise ValueError(f"Cloth control mismatch at {name}")
                target["node"] = node
            else:
                target["node"] = person[name][0]
        for sampler in track["samplers"]:
            for field in ("input", "output"):
                sampler[field] += len(actor["accessors"])
    for a in clips["accessors"]:
        a["bufferView"] += len(actor["bufferViews"])
    for view in clips["bufferViews"]:
        view["byteOffset"] = view.get("byteOffset", 0) + len(mesh) - 8
    actor["bufferViews"].extend(clips["bufferViews"])
    actor["accessors"].extend(clips["accessors"])
    actor["animations"] = tracks
    binary = mesh[8:] + data[8:]
    write(output, actor, binary)


def write(output, doc, binary):
    doc["buffers"][0]["byteLength"] = len(binary)
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    output.write_bytes(
        struct.pack(
            "<4sIII4s", b"glTF", 2, len(header) + len(binary) + 28, len(header), b"JSON"
        )
        + header
        + struct.pack("<I4s", len(binary), b"BIN\0")
        + binary
    )


def weight_range(keys, strip):
    """Allow the complete signed range of an imported morph track."""
    # Blender 5.1's glTF importer sets the slider limits from only the
    # first sample. A later negative weight then silently plays as zero.
    blocks = {b.path_from_id("value"): b for b in keys.key_blocks}
    channels = strip.action.layers[0].strips[0].channelbag(strip.action_slot)
    for curve in channels.fcurves:
        block = blocks.get(curve.data_path)
        if block is None or not curve.keyframe_points:
            continue
        weights = [p.co.y for p in curve.keyframe_points]
        block.slider_min = min(block.slider_min, min(weights))
        block.slider_max = max(block.slider_max, max(weights))


def select_clip(sc, arm, name):
    """Activate an imported action and its morph slots on this actor."""
    track = arm.animation_data.nla_tracks[name]
    strip = track.strips[0]
    arm.animation_data.action = strip.action
    arm.animation_data.action_slot = strip.action_slot
    for obj in arm.children_recursive:
        if obj.type != "MESH" or not obj.data.shape_keys:
            continue
        keys = obj.data.shape_keys
        data = keys.animation_data
        if data is None or name not in data.nla_tracks:
            continue
        strip = data.nla_tracks[name].strips[0]
        weight_range(keys, strip)
        data.action = strip.action
        data.action_slot = strip.action_slot
    sc.frame_set(0)
    return arm.animation_data.action.frame_range[1]


def load(sc, file, motion, names):
    with TemporaryDirectory() as directory:
        glb = Path(directory) / "test.glb"
        stage(file, motion, glb, names)
        bpy.ops.import_scene.gltf(filepath=str(glb))
    return next(o for o in sc.objects if o.type == "ARMATURE")
