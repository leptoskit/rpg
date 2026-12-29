"""Check the game expression channels in rest space, using the portrait cameras."""

import argparse
import os
import sys
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).parent))
import studio


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path)
    parser.add_argument("--width", type=int, default=414)
    parser.add_argument("--samples", type=int, default=12)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    file = args.file.resolve()
    os.environ["PEOPLE_SOURCES"] = str(file.parent.parent / "people-study/downloads")
    import dad
    import expression
    import model

    # Recover the cameras from the same neutral fit. Discard the sculpt
    # before loading the delivery file, including all of its materials.
    studio.new(1)
    _, _, L, _, rotation, _, _, _, cameras, _ = model.build(dad, None)
    eye = Vector(L[36:48].mean(0))
    sc = studio.new(args.samples)
    sc.cycles.transparent_max_bounces = 48
    sc["portrait_scale"] = dad.HEAD_SCALE
    studio.portrait_cameras(sc, cameras, rotation, dad.CAMERAS)
    bpy.ops.import_scene.gltf(filepath=str(file))
    for obj in sc.objects:
        if obj.type == "ARMATURE":
            obj.data.pose_position = "REST"
    parts = [m.shape_keys for m in bpy.data.meshes if m.shape_keys]
    controls = {k.name for data in parts for k in data.key_blocks[1:]}
    poses = ["neutral", "smile", "surprise", "anger", "grief"]
    label = file.stem + "_expressions"
    for pose in poses:
        weights = expression.POSES[pose]
        missing = weights.keys() - controls
        if missing:
            raise ValueError(f"Missing {pose} controls {sorted(missing)}")
        for data in parts:
            data.animation_data_clear()
            for key in data.key_blocks[1:]:
                key.value = weights.get(key.name, 0)
        bpy.context.view_layer.update()
        studio.shoot(
            dad,
            sc,
            eye,
            "front",
            args.width,
            file.parent / f"cycles_{label}_{pose}_front.png",
        )
    studio.compare(dad, file.parent, label, poses, ["front"], args.width)


if __name__ == "__main__":
    main()
