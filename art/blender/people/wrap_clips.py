"""Add a named wrapper track without rewriting any shared joint samples."""

import argparse
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import clip_proof
import cloth
import studio
from close_hair import read


def ankles(arm):
    """Left and right ankles in metres relative to the pelvis, in bind axes."""
    hip = arm.pose.bones["pelvis"]
    to_rest = hip.bone.matrix_local.to_3x3() @ hip.matrix.to_3x3().inverted()
    return np.array(
        [to_rest @ (arm.pose.bones["foot_" + side].head - hip.head) for side in "lr"]
    )


def timeline(clip, doc, binary):
    """Keep the source keys, including their exact final time."""
    accessors = doc["accessors"]
    index = max(
        (sampler["input"] for sampler in clip["samplers"]),
        key=lambda i: accessors[i]["count"],
    )
    accessor = accessors[index]
    if accessor["type"] != "SCALAR" or accessor["componentType"] != 5126:
        raise ValueError("Expected float times in seconds")
    view = doc["bufferViews"][accessor["bufferView"]]
    times = np.frombuffer(
        binary,
        "<f4",
        count=accessor["count"],
        offset=view.get("byteOffset", 0) + accessor.get("byteOffset", 0),
    )
    return index, times


def sample(sc, arm, clip, times, scale, foot_weights, tail):
    data = arm.animation_data
    strip = data.nla_tracks[clip["name"]].strips[0]
    data.action = strip.action
    data.action_slot = strip.action_slot
    values = []
    for frame in times.astype(float) * sc.render.fps / sc.render.fps_base:
        sc.frame_set(int(frame), subframe=frame % 1)
        hem = foot_weights(*ankles(arm), scale=scale)
        if sum(hem) > 1.00001:
            raise ValueError(f"Invalid hem weights for {clip['name']}")
        values.append([*hem, *tail(arm)] if tail else hem)
    return np.asarray(values, dtype="<f4")


def build(
    sc,
    actor,
    source,
    output,
    scale=1.0,
    *,
    mesh_name="Lap wrap",
    include=None,
    foot_weights=cloth.foot_weights,
    scaled=False,
    borrowed_rig=False,
    panels=(),
    pressed=None,
    keep=None,
):
    """Add cloth to the included actions. Optionally restrict the output library.

    By default keep every action, including unmodified additive layers.
    An explicit keep set names every action and layer permitted for playback.
    """
    if output.resolve() in {actor.resolve(), source.resolve()}:
        raise ValueError(
            "The output must be separate from the actor and motion library"
        )
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Expected a positive leg scale")
    _, doc, payload = read(source)
    if doc.get("meshes"):
        raise ValueError("Expected a motion library with just a skeleton")
    if keep is not None:
        doc["animations"] = [a for a in doc["animations"] if a["name"] in keep]
        if {a["name"] for a in doc["animations"]} != set(keep):
            raise ValueError("Missing requested action or layer")
    clips = [
        c
        for c in doc["animations"]
        if not c.get("extras", {}).get("layer")
        and (include is None or c["name"] in include)
    ]
    if not clips or (include is not None and len(clips) != len(include)):
        raise ValueError("Expected a full body clip for each requested cloth track")
    selected = {c["name"] for c in clips}
    arm = clip_proof.load(
        sc, actor, source, selected, scaled=scaled, borrowed_rig=borrowed_rig
    )
    meshes = [o for o in sc.objects if o.type == "MESH"]
    wrap = next(o for o in meshes if o.data.name == mesh_name)
    names = [k.name for k in wrap.data.shape_keys.key_blocks[1:]]
    tail = None
    resting = [*cloth.HEM_SHAPES, cloth.SEAT_SHAPE]
    if borrowed_rig:
        import efiong_wrap

        if names == [*resting, *efiong_wrap.TAIL_KEYS]:
            tail = efiong_wrap.tail_weights
            resting.extend(efiong_wrap.TAIL_KEYS)
    if names == resting and foot_weights is cloth.foot_weights:
        foot_weights = cloth.resting_weights
    elif names != [*cloth.HEM_SHAPES, *panels]:
        raise ValueError(f"Unexpected cloth controls {names}")
    if panels and (not pressed or not pressed.keys() <= selected):
        raise ValueError("Missing motion for the pressed panels")
    # Only bones are needed to sample the ankles.
    for obj in meshes:
        bpy.data.objects.remove(obj, do_unlink=True)
    data = bytearray(payload[8:])

    def store(rows, kind):
        rows = np.asarray(rows, dtype="<f4")
        view = len(doc["bufferViews"])
        doc["bufferViews"].append(
            {"buffer": 0, "byteLength": rows.nbytes, "byteOffset": len(data)}
        )
        data.extend(rows.tobytes())
        doc["accessors"].append(
            {
                "bufferView": view,
                "componentType": 5126,
                "type": kind,
                "count": len(rows),
                "min": rows.min(axis=0).tolist(),
                "max": rows.max(axis=0).tolist(),
            }
        )
        return len(doc["accessors"]) - 1

    # The engine binds weights by target name. A single triangle carries
    # those names, with no copy of any character mesh or material.
    pos = store([[0, 0, 0], [0.001, 0, 0], [0, 0.001, 0]], "VEC3")
    zero = store(np.zeros((3, 3)), "VEC3")
    doc["meshes"] = [
        {
            "name": mesh_name,
            "extras": {"targetNames": names},
            "weights": [0.0] * len(names),
            "primitives": [
                {
                    "attributes": {"POSITION": pos},
                    "targets": [{"POSITION": zero} for _ in names],
                }
            ],
        }
    ]
    node = len(doc["nodes"])
    doc["nodes"].append({"name": mesh_name, "mesh": 0})
    doc["scenes"][doc["scene"]]["nodes"].append(node)
    for clip in clips:
        index, times = timeline(clip, doc, payload[8:])
        if pressed and clip["name"] in pressed:
            # Independent panels can move together. None of the travel
            # controls should lift the hem while the hands press it down.
            values = pressed[clip["name"]]
            if values.shape != (len(times), len(panels)) or np.any(values > 1):
                raise ValueError(f"Invalid panel weights for {clip['name']}")
            weights = np.pad(values, ((0, 0), (len(cloth.HEM_SHAPES), 0)))
        else:
            values = sample(sc, arm, clip, times, scale, foot_weights, tail)
            weights = np.pad(values, ((0, 0), (0, len(panels))))
        if (
            weights.shape[1] != len(names)
            or not np.isfinite(weights).all()
            or np.any(weights < 0)
            or np.any(weights > 1.00001)
        ):
            raise ValueError(f"Invalid cloth controls for {clip['name']}")
        clip["channels"].append(
            {
                "target": {"node": node, "path": "weights"},
                "sampler": len(clip["samplers"]),
            }
        )
        clip["samplers"].append(
            {
                "input": index,
                "output": store(weights.reshape(-1, 1), "SCALAR"),
                "interpolation": "LINEAR",
            }
        )
    clip_proof.write(output, doc, data)
    _, before, raw = read(source)
    _, after, result = read(output)
    if result[8 : len(raw)] != raw[8:]:
        raise ValueError("The shared binary samples changed")
    original = [a for a in before["animations"] if keep is None or a["name"] in keep]
    for old, new in zip(original, after["animations"], strict=True):
        if old["name"] != new["name"]:
            raise ValueError("Unexpected action in the exported library")
        if old["name"] not in selected:
            if new != old:
                raise ValueError(f"Changed unselected clip {old['name']}")
            continue
        for key in ("channels", "samplers"):
            if new[key][:-1] != old[key]:
                raise ValueError(f"Changed {key} in {old['name']}")
    print(
        f"{output.name} added {len(clips)} cloth tracks, original joint channels and data unchanged"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("actor", type=Path)
    parser.add_argument("motion", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--profile", default="dad", help="Efiong borrows Dad's rig")
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--keep", nargs="+", help="Ship only these clips and layers")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    sc = studio.new(1)
    sc.render.fps = 30
    build(
        sc,
        args.actor,
        args.motion,
        args.output,
        args.scale,
        keep=args.keep,
        borrowed_rig=args.profile == "efiong",
    )
