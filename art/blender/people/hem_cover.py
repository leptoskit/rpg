"""Refit Dad's existing seated control where the hem crosses the calf or belt."""

import argparse
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import clip_proof
import cloth
import lap_shape
import motion_proof
import proof
import studio
import thread_length
from close_hair import read
from lap_pose import BONES, LENGTH, WIDTH
from lap_shape import accessor
from sash_cover import primitive, skinned
from sculpt import smooth


def drape(grid, level):
    """Give the back of the calves room and tuck the rear edge under the sash."""
    x, y, z = grid.copy().transpose(2, 0, 1)
    back = smooth(-0.035, 0.076, y)
    calf = smooth(-0.39, -0.285, y)
    if level < 2:
        grid[:, :, 1] += 0.010 * smooth(0.45, 0.35, z) * calf
        grid[:, :, 0] += (
            0.006 * np.sign(x) * smooth(0.105, 0.172, abs(x)) * smooth(0.50, 0.35, z)
        )
        grid[:, :, 1] += 0.024 * back * smooth(0.392, 0.50, z)
        grid[:, :, 2] += 0.026 * back * smooth(0.49, 0.57, z)
    else:
        # The coarse panels span the hollows between folds. Leave the
        # lowest fringe free of the log and correct the seat against its bark.
        low = smooth(0.475, 0.33, z) * calf
        grid[:, :, 1] += 0.043 * low * smooth(0.18, 0.28, z) * smooth(-0.16, -0.24, y)
        grid[:, :, 0] += (
            0.023 * np.sign(x) * smooth(0.103, 0.174, abs(x)) * smooth(0.50, 0.346, z)
        )
        grid[:, :, 1] += (
            (0.030 if level == 2 else 0.054) * back * smooth(0.35, 0.472, z)
        )
        grid[:, :, 2] += 0.029 * back * smooth(0.478, 0.57, z)
        seat = smooth(-0.25, -0.11, y) * smooth(0.53, 0.42, z) * smooth(0.27, 0.37, z)
        grid[:, :, 2] += (0.009 if level == 2 else -0.008) * seat
    v, u = np.mgrid[0 : 1 : complex(len(grid)), 0 : 1 : complex(grid.shape[1])]
    flat = np.stack((u * WIDTH, v * LENGTH), 2)
    thread_length.constrain(grid, flat)
    if level == 1:
        # Bring both layers of the left hem together. The outer corner
        # used to stand off the shin and cast a triangular black shadow.
        if grid.shape[:2] != (21, 43):
            raise ValueError("Expected Dad's 42 by 20 lap at L1")
        grid[17:21, 40:, 1] += np.linspace(0.005, 0.028, 3)
        grid[16:19, 6:9, 1] -= 0.009
        thread_length.constrain(grid, flat)


def fit(actor, library, output):
    if output.exists():
        raise FileExistsError(output)
    level = [f"dad_L{i}.glb" for i in range(4)].index(actor.name)
    sc = studio.new(1)
    sc.render.fps = 30
    arm = clip_proof.load(sc, actor, library, ["carve"])
    clip_proof.select_clip(sc, arm, "carve")
    sc.frame_set(0)
    _, doc, chunk = read(actor)
    data = bytearray(chunk[8:])
    mesh = next(m for m in doc["meshes"] if m["name"] == "Lap wrap")
    (part,) = mesh["primitives"]
    rest, weights, ids, roots = lap_shape.panel(doc, data, part, BONES)
    bones = [arm.pose.bones[n] for n in BONES]
    matrices = np.stack(
        [np.array(b.matrix @ b.bone.matrix_local.inverted())[:3] for b in bones]
    )
    key = mesh["extras"]["targetNames"].index(cloth.SEAT_SHAPE)
    target = part["targets"][key]["POSITION"]
    delta = accessor(doc, data, target)
    # The facing and fringe share their root's delta. Restore one value
    # per grid point before measuring the actual seated yarn lengths.
    offset = np.zeros((rest.size // 3, 3))
    offset[roots] = delta[ids][:, [0, 2, 1]] * [1, -1, 1]
    transform = (weights @ matrices.reshape(-1, 12)).reshape(-1, 3, 4)
    posed = np.einsum("ijk,ik->ij", transform[:, :, :3], rest.reshape(-1, 3) + offset)
    grid = (posed + transform[:, :, 3]).reshape(rest.shape)
    drape(grid, level)
    fitted = lap_shape.shape(rest, weights, grid, matrices)
    delta[ids] = fitted[roots][:, [0, 2, 1]] * [1, 1, -1]
    doc["accessors"][target].update(
        min=delta.min(0).tolist(), max=delta.max(0).tolist()
    )
    if level == 1:
        # Only get_up at L1 still catches the hidden top of the knee.
        with TemporaryDirectory() as folder:
            staged = Path(folder) / actor.name
            clip_proof.write(staged, doc, data)
            trim(staged, library, output)
    else:
        clip_proof.write(output, doc, data)


def trim(actor, library, output):
    if output.exists():
        raise FileExistsError(output)
    _, doc, chunk = read(actor)
    data = bytearray(chunk[8:])
    body = primitive(doc, "Body")
    y = accessor(doc, data, body["attributes"]["POSITION"])[:, 1]
    # Keep the shin below the knee, even where it never breaks the hem.
    knee = np.flatnonzero((y > 0.50) & (y < 0.60))
    follow = skinned(doc, data, body, knee)
    sc = studio.new(1)
    sc.render.fps = 30
    actions = read(library)[1]["animations"]
    names = [a["name"] for a in actions if not a.get("extras", {}).get("layer")]
    arm = clip_proof.load(sc, actor, library, names)
    panel = next(
        o for o in sc.objects if o.type == "MESH" and o.data.name == "Lap wrap"
    )
    rim = proof.lap_grid(panel.data)[0][-1]
    for obj in sc.objects:
        if obj.type == "MESH" and obj != panel:
            obj.hide_set(True)
    graph = bpy.context.evaluated_depsgraph_get()
    margin = np.full(len(y), -np.inf)
    margin[knee] = np.inf
    for name in names:
        end = clip_proof.select_clip(sc, arm, name)
        for t in np.linspace(0, end, round(end) + 1):
            sc.frame_set(int(t), subframe=t % 1)
            edge = motion_proof.coords(panel.evaluated_get(graph))[rim, 2].max()
            skin, _ = follow(arm)
            margin[knee] = np.minimum(margin[knee], skin[:, 2] - edge)
    index = body["indices"]
    faces = accessor(doc, data, index).reshape(-1, 3)
    inside = (margin[faces] > 0.025).all(1)
    if not inside.any() or inside.all():
        raise ValueError("Expected an intact lower leg and a covered knee")
    keep = faces[~inside]
    print(
        actor.name,
        len(names),
        "actions,",
        int(inside.sum()),
        "hidden triangles,",
        round(1000 * margin[faces[inside]].min(), 1),
        "mm minimum hem clearance",
    )
    faces[: len(keep)] = keep
    faces[len(keep) :] = 0
    doc["accessors"][index].update(
        count=keep.size, min=[int(keep.min())], max=[int(keep.max())]
    )
    clip_proof.write(output, doc, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("library", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("actors", nargs="+", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    args.output.mkdir(parents=True, exist_ok=True)
    for actor in args.actors:
        fit(actor, args.library, args.output / actor.name)
