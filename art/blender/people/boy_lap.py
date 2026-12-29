"""Fit the boy's four dressed levels to one motion library after reduction."""

import argparse
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from mathutils import Matrix, Quaternion

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boy_folds as folds
import boy_scalp
import clip_proof
import cloth
import cloth_normals
import studio
import wrap_clips
from close_hair import read

WRAPPER = "Shoulder wrapper"
PANELS = (
    *folds.BEND,
    cloth.SEAT_SHAPE,
    "Seat contact",
    "Gather sides",
    "Press at waist",
)
CLIPS = folds.REACH | folds.SEATED | {"idle_look"}
# A glTF vector expressed in Blender's right-handed, Z-up frame.
UP = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0)))


def packed(doc, data, index, kind, attr):
    """Read a dense accessor from our own packed exports."""
    a = doc["accessors"][index]
    view = doc["bufferViews"][a["bufferView"]]
    if (a["componentType"], a["type"]) != (kind, attr) or "byteStride" in view:
        raise ValueError(f"Unexpected packed format at accessor {index}")
    offset = a.get("byteOffset", 0) + view.get("byteOffset", 0)
    width = {"VEC3": 3, "VEC4": 4, "MAT4": 16}[attr]
    dtype = {5121: "u1", 5122: "<i2", 5126: "<f4"}[kind]
    return np.frombuffer(data, dtype, count=a["count"] * width, offset=offset).reshape(
        -1, width
    )


def adjust(rotations, frames, basis, index):
    # Blender may aim the imported bone down a different local axis. Use
    # the inverse bind from the original glTF for this local rotation.
    for name, correction in rotations.items():
        if name not in frames:
            raise ValueError(f"No captured rotation for {name}")
        values = frames[name]
        x, y, z, w = values[index].astype(float) / 32767
        q = Quaternion((w, x, y, z)).normalized()
        axes = basis[name]
        r = (q @ axes @ correction @ axes.inverted()).normalized()
        values[index] = np.rint(np.array((r.x, r.y, r.z, r.w)) * 32767).astype("<i2")


def author(sc, arm, motion, path):
    """Keep each recorded clock and change only the named contacts."""
    _, doc, payload = read(motion)
    data = bytearray(payload[8:])
    (skin,) = doc["skins"]
    inverse = packed(doc, data, skin["inverseBindMatrices"], 5126, "MAT4")
    basis = {
        doc["nodes"][bone]["name"]: (
            Matrix(m.reshape(4, 4).T.tolist()).to_3x3() @ UP.transposed()
        ).to_quaternion()
        for bone, m in zip(skin["joints"], inverse, strict=True)
    }
    pressed = {}
    keys = {}
    for clip in doc["animations"]:
        name = clip["name"]
        if name not in CLIPS:
            continue
        clock, times = wrap_clips.timeline(clip, doc, data)
        clip_proof.select_clip(sc, arm, name)
        frames = {}
        for c in clip["channels"]:
            target = c["target"]
            sample = clip["samplers"][c["sampler"]]
            if target["path"] == "rotation" and sample["input"] == clock:
                frames[doc["nodes"][target["node"]]["name"]] = packed(
                    doc, data, sample["output"], 5122, "VEC4"
                )
        values = []
        for i, t in enumerate(times):
            frame = float(t) * sc.render.fps / sc.render.fps_base
            sc.frame_set(int(frame), subframe=frame % 1)
            pose = {
                b.name: b.matrix @ b.bone.matrix_local.inverted()
                for b in arm.pose.bones
            }
            heads = {b.name: b.head.copy() for b in arm.pose.bones}
            adjust(folds.angles(name, t, pose, heads), frames, basis, i)
            if name in folds.REACH:
                phase = 0.53 if name == "pick_up" else 0.56
                if i == round((len(times) - 1) * phase):
                    keys[name] = (pose, heads)
            elif name == "sit" and i == round((len(times) - 1) * 0.86):
                keys[name] = (pose, heads)
            values.append(folds.weights(name, t, pose, heads))
        pressed[name] = np.asarray(values, dtype="<f4")
    clip_proof.write(path, doc, data)
    return pressed, keys


def append(doc, data, points):
    values = np.ascontiguousarray(points, dtype="<f4")
    doc["bufferViews"].append(
        {
            "buffer": 0,
            "byteOffset": len(data),
            "byteLength": values.nbytes,
            "target": 34962,
        }
    )
    doc["accessors"].append(
        {
            "bufferView": len(doc["bufferViews"]) - 1,
            "componentType": 5126,
            "count": len(values),
            "type": "VEC3",
            "min": values.min(0).tolist(),
            "max": values.max(0).tolist(),
        }
    )
    data.extend(values.tobytes())
    return len(doc["accessors"]) - 1


def apply(actor, output, keys, grid, painted):
    """Fit the reduced cloth and keep the four existing travel controls first."""
    import boy
    import game

    _, doc, payload = read(actor)
    mesh = next(m for m in doc["meshes"] if m["name"] == WRAPPER)
    (prim,) = mesh["primitives"]
    if mesh["extras"]["targetNames"] != list(cloth.HEM_SHAPES):
        raise ValueError("Start with the four walking controls")
    attr = prim["attributes"]
    scale = next(n["scale"][0] for n in doc["nodes"] if n.get("name") == "Boy")
    source = memoryview(payload)[8:]
    points = (
        packed(doc, source, attr["POSITION"], 5126, "VEC3") @ np.asarray(UP).T / scale
    )
    ids = packed(doc, source, attr["JOINTS_0"], 5121, "VEC4")
    weights = packed(doc, source, attr["WEIGHTS_0"], 5126, "VEC4")
    joints = [doc["nodes"][n]["name"] for n in doc["skins"][0]["joints"]]

    def skin_at(name):
        pose, _ = keys[name]
        matrices = np.asarray([pose[n] for n in joints])[:, :3]
        return (matrices[ids] * weights[:, :, None, None]).sum(1)

    def draw_back(name):
        _, heads = keys[name]
        return folds.draw_back(
            points, skin_at(name), heads["pelvis"], heads["thigh_l"] - heads["thigh_r"]
        )

    deltas = (
        *folds.bend(points, draw_back("put_down"), draw_back("pick_up")),
        *folds.seated(points, skin_at("sit"), grid, scale),
        folds.waist(points),
    )
    data = bytearray(source)
    for name, delta in zip(PANELS, deltas, strict=True):
        if not np.isfinite(delta).all():
            raise ValueError(f"Invalid cloth at {name}")
        mesh["extras"]["targetNames"].append(name)
        mesh["weights"].append(0.0)
        prim["targets"].append(
            {"POSITION": append(doc, data, delta @ np.asarray(UP) * scale)}
        )
    boy_scalp.replace(doc, data, painted)
    cloth_normals.add_cloth_normals(doc, data)
    clip_proof.write(output, doc, data)
    game.inspect(output, expected_clips=["Stand", "Walk"], profile=boy, panels=PANELS)


def build(folder, motion, output):
    import boy_game

    if folder.resolve() == output.resolve():
        raise ValueError("Use a separate folder for the fitted files")
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as tmp:
        stage = Path(tmp)
        sc = studio.new(1)
        sc.render.fps = 30
        arm = clip_proof.load(sc, folder / "boy_L0.glb", motion, CLIPS, scaled=True)
        corrected = stage / "corrected.glb"
        pressed, keys = author(sc, arm, motion, corrected)
        body = next(o for o in sc.objects if o.type == "MESH" and o.data.name == "Body")
        pose, heads = keys["sit"]
        grid = folds.lap(body, pose, heads["pelvis"])
        face = next(o for o in sc.objects if o.type == "MESH" and o.data.name == "Face")
        _, doc, payload = read(folder / "boy_L0.glb")
        painted = boy_scalp.paint(face, doc, memoryview(payload)[8:], stage)
        for level in range(4):
            file = f"boy_L{level}.glb"
            apply(folder / file, stage / file, keys, grid, painted)
        sc = studio.new(1)
        sc.render.fps = 30
        wrap_clips.build(
            sc,
            stage / "boy_L0.glb",
            corrected,
            stage / "boy_clips.glb",
            mesh_name=WRAPPER,
            include=CLIPS | {"run", "set_off"},
            scaled=True,
            foot_weights=boy_game.hem_weights,
            panels=PANELS,
            pressed=pressed,
        )
        for file in stage.glob("boy_*"):
            file.replace(output / file.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("motion", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    os.environ["PEOPLE_SOURCES"] = str(
        args.motion.resolve().parents[2] / "art/people-study/downloads"
    )
    build(args.folder, args.motion, args.output)
