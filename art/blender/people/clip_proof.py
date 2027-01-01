"""Retarget-free checks of the final dressed skin against the shared clips."""

import json
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from close_hair import read


def turned(doc):
    """Names of the joints a library moves, and of every joint above one of them."""
    parent = {c: i for i, n in enumerate(doc["nodes"]) for c in n.get("children", ())}
    nodes = {c["target"]["node"] for a in doc["animations"] for c in a["channels"]}
    for node in list(nodes):
        while node in parent:
            node = parent[node]
            nodes.add(node)
    return {doc["nodes"][i].get("name") for i in nodes}


def stage(file, motion, output, names, *, scaled=False, borrowed_rig=False):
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
        raise ValueError("Different joint names in motion and actor")
    factors = np.ones(16)
    if scaled:
        # The boy's height is set at the crown. The library uses his
        # skeleton at unit scale. Check the same two factors on every
        # inverse bind so a different rest pose still fails the test.
        root, _ = person["root"]
        (parent,) = (n for n in actor["nodes"] if root in n.get("children", ()))
        scale = parent["scale"][0]
        if not np.allclose(parent["scale"], scale) or scale <= 0:
            raise ValueError("Expected a uniformly scaled armature")
        factors[:12] = 1 / scale
        factors[12:15] = np.linalg.norm(person["pelvis"][1][12:15]) / np.linalg.norm(
            source["pelvis"][1][12:15]
        )
        data = bytearray(data)
    # On a borrowed rig, check every animated joint and its ancestors.
    # A character's own rig must match even at joints the clips never move.
    shared = turned(clips) if borrowed_rig else person
    for name, (_, inverse) in person.items():
        if name not in shared:
            continue
        if not np.allclose(inverse, factors * source[name][1], atol=1e-5):
            raise ValueError(f"Rest frame mismatch at {name}")
    tracks = [a for a in clips["animations"] if a["name"] in names]
    if len(tracks) != len(names):
        raise ValueError(f"Missing clip in {names}")
    rescaled = set()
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
            if scaled and (name, target["path"]) == ("pelvis", "translation"):
                index = track["samplers"][c["sampler"]]["output"]
                if index not in rescaled:
                    a = clips["accessors"][index]
                    view = clips["bufferViews"][a["bufferView"]]
                    if (
                        a["componentType"] != 5126
                        or a["type"] != "VEC3"
                        or "byteStride" in view
                    ):
                        raise ValueError("Expected packed float pelvis translations")
                    offset = 8 + view.get("byteOffset", 0) + a.get("byteOffset", 0)
                    values = np.frombuffer(
                        data, "<f4", count=3 * a["count"], offset=offset
                    )
                    values /= scale
                    for key in ("min", "max"):
                        if key in a:
                            a[key] = [v / scale for v in a[key]]
                    rescaled.add(index)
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
        if data is None:
            continue
        if name not in data.nla_tracks:
            # A walk without a cloth track must release the previous
            # run's hem. Leave controls outside that action alone.
            if data.action and data.action_slot:
                strip = data.action.layers[0].strips[0]
                curves = strip.channelbag(data.action_slot).fcurves
                paths = {curve.data_path for curve in curves}
                data.action = None
                for block in keys.key_blocks:
                    if block.path_from_id("value") in paths:
                        block.value = 0.0
            continue
        strip = data.nla_tracks[name].strips[0]
        weight_range(keys, strip)
        data.action = strip.action
        data.action_slot = strip.action_slot
    sc.frame_set(0)
    return arm.animation_data.action.frame_range[1]


def load(sc, file, motion, names, *, scaled=False, borrowed_rig=False):
    with TemporaryDirectory() as directory:
        glb = Path(directory) / "test.glb"
        stage(file, motion, glb, names, scaled=scaled, borrowed_rig=borrowed_rig)
        bpy.ops.import_scene.gltf(filepath=str(glb))
    return next(o for o in sc.objects if o.type == "ARMATURE")
